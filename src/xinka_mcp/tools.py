# -*- coding: utf-8 -*-
# 信卡库 MCP Server · 四口工具实现（写卡/读卡/检索/验证）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波新增（四口封装：一波 Store + 二波拉布引擎 → 标准 MCP 工具）。
"""四口工具实现。整体件语义：调用方只见四个口，闸门/存储/拉布四段全在内部。

数据程序分离（E3）：用户数据（卡/标签/账）全在库目录明文落盘；
打分权重/代谢参数等算法常量只活在代码与内存，任何算法件不写进库目录。
"""
import json

from xinka_core import clock, schema, validator
from xinka_core.storage import Store, ValidationError, ZombieError
from xinka_cd import rabu

from . import bridge


class 工具箱:
    """四口 + F2 桥。一个库一个工具箱（MCP 进程级单例，由 server.py 持有）。"""

    def __init__(self, library_root, anchor_base=None):
        self.store = Store(library_root, anchor_base=anchor_base)
        self.引擎 = rabu.拉布引擎(self.store)
        self.桥 = bridge.记忆器官桥(self.store)

    # ---------- 口一：写卡 ----------
    def 写卡(self, args):
        draft = {k: v for k, v in args.items() if k != "source_updated_at"}
        # 水位幂等（F2 上行纪律 2）：同 card_id 同水位不重提
        water = args.get("source_updated_at")
        if water:
            cid_guess = None
            try:
                cid_guess = schema.derive_card_id(draft)
            except Exception:
                pass
            # 只查不落账：水位落账挪到 upsert 成功之后——rejected 不推进水位（防静默丢件）
            if cid_guess and not self.桥.水位前进(cid_guess, water, check_only=True):
                return {"status": "skipped", "card_id": cid_guess,
                        "水位": water, "说明": "source_updated_at 水位未动，幂等跳过（上行纪律 2）"}
        try:
            r = self.store.upsert(draft)
        except ValidationError as e:
            return {"status": "rejected", "card_id": None,
                    "拦因码": sorted(set(e.reasons))}
        except ZombieError as e:
            return {"status": "rejected", "card_id": draft.get("card_id"),
                    "拦因码": ["ZOMBIE"], "墓碑": str(e)}
        if water and r.get("card_id"):
            self.桥.水位前进(r["card_id"], water, force=True)
        out = {"status": r["status"], "card_id": r["card_id"],
               "revision": r["revision"]}
        card = r.get("card") or self.store.get(r["card_id"])
        if card:
            out["content_hash"] = card["账"]["content_hash"]
        return out

    # ---------- 口二：读卡 ----------
    def 读卡(self, args):
        card_id = args.get("card_id") or ""
        card = self.store.get(card_id)
        if not card:
            return {"status": "not_found", "card_id": card_id}
        return json.loads(json.dumps(card, ensure_ascii=False))

    # ---------- 口三：检索（拉布四段整体件） ----------
    def 检索(self, args):
        target = args.get("target") or ""
        query = args.get("query") or None
        top_k = args.get("top_k")
        mode = args.get("mode") or "属性集"
        # 入参闸（契约 inputSchema 机械落地）：非法入参 fail loudly，不裸崩不静默放行
        if not isinstance(target, str) or not target.strip():
            raise ValueError('xinka_search: target 必填非空字符串——自纠：{"target":"目标名"}')
        if query is not None and not isinstance(query, str):
            raise ValueError('xinka_search: query 须为字符串——自纠：{"query":"补充词"}')
        if top_k is not None and (isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 50):
            raise ValueError('xinka_search: top_k 只收 1-50 整数（契约 minimum/maximum 落地）——自纠：{"top_k":5}')
        if mode not in ("属性集", "记忆片"):
            raise ValueError('xinka_search: mode 只收 属性集|记忆片（契约 enum 落地）——自纠：{"mode":"属性集"}')
        引擎 = self.引擎 if top_k is None else rabu.拉布引擎(self.store, top_k=top_k)
        r = 引擎.拉布(target, query=query)
        if mode == "记忆片":
            return {"目标": target, "模式": "记忆片",
                    "记忆片": self.桥.下行记忆片(r),
                    "对账": r["对账"]}
        return {"目标": target, "模式": "属性集",
                "属性集": r["属性集"], "对账": r["对账"]}

    # ---------- 口四：验证（干跑，验的是标签） ----------
    def 验证(self, args):
        draft = {k: v for k, v in args.items() if k != "source_updated_at"}
        ok, reasons, per_tag = validator.validate_draft(draft, self.store.anchor_base)
        tags = draft.get("标签集") if isinstance(draft.get("标签集"), list) else []
        return {"ok": ok, "拦因码": reasons, "逐标签判词": per_tag,
                "标签数": len(tags)}


TOOL_IMPLS = {
    "xinka_write_card": ("写卡", lambda box, args: box.写卡(args)),
    "xinka_read_card": ("读卡", lambda box, args: box.读卡(args)),
    "xinka_search": ("检索", lambda box, args: box.检索(args)),
    "xinka_validate": ("验证", lambda box, args: box.验证(args)),
}
