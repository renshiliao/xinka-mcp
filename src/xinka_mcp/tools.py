# -*- coding: utf-8 -*-
# 信卡库 MCP Server · 四口工具实现（写卡/读卡/检索/验证）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波新增（四口封装：一波 Store + 二波拉布引擎 → 标准 MCP 工具）。
#   2026-12-03 M 批 1 修刺：M1 常规写口落账不再 force（水位只前进不后退，force 留管理/测试口）；
#   M4 读卡 not_found 回执合契约规范形态；M5 入参类型闸（string 字段非 string 直接拒，
#   回执写明实收类型，禁静默强转）。；2026-12-03 M 批 2 修刺 N3：rejected 回执可带
#   说明（缺什么/版本头拒因）；N6：写口可选共享密钥（env XINKA_WRITE_TOKEN 才开闸，
#   未配置=维持现状；配置后 _auth 不合即拒）。
"""四口工具实现。整体件语义：调用方只见四个口，闸门/存储/拉布四段全在内部。

数据程序分离（E3）：用户数据（卡/标签/账）全在库目录明文落盘；
打分权重/代谢参数等算法常量只活在代码与内存，任何算法件不写进库目录。
"""
import json
import os

from xinka_core import clock, schema, validator
from xinka_core.storage import Store, ValidationError, ZombieError
from xinka_cd import rabu

from . import bridge


def _author_side(args):
    """作者面草稿视图：剥旁账/凭据键（source_updated_at=水位旁账，_auth=写口凭据）——
    这两键不入卡身、不进校验面（未知键闸不误拦传输件）。"""
    return {k: v for k, v in args.items() if k not in ("source_updated_at", "_auth")}


class 工具箱:
    """四口 + F2 桥。一个库一个工具箱（MCP 进程级单例，由 server.py 持有）。

    写口信任边界（N6 可选小件）：默认（未配置 XINKA_WRITE_TOKEN）=本地 stdio 信任
    边界，维持现状；配置了共享密钥则写口收 `_auth` 校验——不合即拒（R12）。"""

    def __init__(self, library_root, anchor_base=None, write_token=None):
        self.store = Store(library_root, anchor_base=anchor_base)
        self.引擎 = rabu.拉布引擎(self.store)
        self.桥 = bridge.记忆器官桥(self.store)
        self.write_token = (write_token if write_token is not None
                            else (os.environ.get("XINKA_WRITE_TOKEN") or None))

    # ---------- 口一：写卡 ----------
    def 写卡(self, args):
        # 写口可选共享密钥（N6）：配置才开闸——未配置=维持现状；配置后 _auth 不合即拒。
        if self.write_token:
            auth = args.get("_auth") if isinstance(args, dict) else None
            if auth != self.write_token:
                return {"status": "rejected", "card_id": None, "拦因码": ["R12"],
                        "说明": "写口凭据不合（XINKA_WRITE_TOKEN 已配置，_auth 必带且须合）"}
        # 入参类型闸（M5 三刀同源：contract DRAFT_SCHEMA 同口径）：string 字段非 string
        # 直接拒（R01）+ 回执写明实收类型——禁静默强转，也不走水位/落账。
        type_errs = validator.find_type_errors(args)
        if type_errs:
            draft = _author_side(args)
            _ok, reasons, _per_tag = validator.validate_draft(draft, self.store.anchor_base)
            return {"status": "rejected", "card_id": None,
                    "拦因码": sorted(set(reasons) | {"R01"}),
                    "类型误": type_errs}
        draft = _author_side(args)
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
            out = {"status": "rejected", "card_id": None,
                   "拦因码": sorted(set(e.reasons))}
            if getattr(e, "detail", ""):
                out["说明"] = e.detail      # 回执缺什么/版本头拒因（N1/N4）
            return out
        except ZombieError as e:
            return {"status": "rejected", "card_id": draft.get("card_id"),
                    "拦因码": ["ZOMBIE"], "墓碑": str(e)}
        if water and r.get("card_id"):
            # M1 修刺：常规写口落账不 force——水位只前进不后退（旧水位不回写）。
            # force=True 是显式管理/测试口（bridge.水位前进 签名保留），常规通道禁用。
            self.桥.水位前进(r["card_id"], water)
        out = {"status": r["status"], "card_id": r["card_id"],
               "revision": r["revision"]}
        card = r.get("card") or self.store.get(r["card_id"])
        if card:
            out["content_hash"] = card["账"]["content_hash"]
        return out

    # ---------- 口二：读卡 ----------
    def 读卡(self, args):
        card_id = args.get("card_id")
        # 入参类型闸（M5 同刀）：card_id 必填非空字符串——禁静默强转
        if not isinstance(card_id, str) or not card_id:
            raise ValueError('xinka_read_card: card_id 必填非空字符串（实收 %s）——'
                             '自纠：{"card_id":"xc-<hash12>"}' % validator.json_type(card_id))
        card = self.store.get(card_id)
        if not card:
            # M4 修刺：not_found 规范形态（契约 READ_OUT_SCHEMA oneOf 第二支）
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
        # 入参类型闸（M5 三刀同源）：string 字段非 string → R01 + 回执写明实收类型
        type_errs = validator.find_type_errors(args)
        draft = _author_side(args)
        ok, reasons, per_tag = validator.validate_draft(draft, self.store.anchor_base)
        if type_errs:
            ok = False
            reasons = sorted(set(reasons) | {"R01"})
        tags = draft.get("标签集") if isinstance(draft.get("标签集"), list) else []
        return {"ok": ok, "拦因码": reasons, "逐标签判词": per_tag,
                "标签数": len(tags), "类型误": type_errs}


TOOL_IMPLS = {
    "xinka_write_card": ("写卡", lambda box, args: box.写卡(args)),
    "xinka_read_card": ("读卡", lambda box, args: box.读卡(args)),
    "xinka_search": ("检索", lambda box, args: box.检索(args)),
    "xinka_validate": ("验证", lambda box, args: box.验证(args)),
}
