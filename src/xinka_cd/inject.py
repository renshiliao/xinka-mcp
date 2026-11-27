# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明；逻辑改动见 CHANGES.md，本件逻辑与二波副本一致）。
"""D3 · 三层注入预算（常驻 2500 tok / 按需 20K / search 200）。

设计文档 D3：给壳注入记忆时分三层控预算——
  常驻层  2500 tok   对己卡组/底线/北极星/口径——每轮都在场，超一 token 都不塞
  按需层  20K tok    拉布结果（D2 属性集）按需整段注入，单次封顶 20K
  search 层 200 tok  检索片段（搜索命中/远圈联想）轻量进，总预算 200
装载原则：
  ① 标签是注入最小单元——装不下就整条不装（一卡一事/标签完整，禁腰斩）
  ② 优先级：置信度降序、再按合分/新旧——高置信先进场
  ③ 装不下的记淘汰账（条数+tok 数），如实报，不静默丢

token 估算口径〔未达如实〕：零第三方红线不接真 tokenizer，用保守折算
  est_tok = CJK 字符数 × 1.0 + 其他字符数 × 0.4（向上取整）
  —— 中文 1 字≈1 tok 偏大取整，宁可少装不冒充精确。真 tokenizer 接入留 E 波联调。
search 200 口径〔未钉死〕：本波取『search 层总预算 200 tok』；另一口径
  （每条 snippet ≤200）已备参数 PER_ITEM_CAP，配置可切，不冒充定案。
"""
import math

BUDGETS = {"常驻": 2500, "按需": 20000, "search": 200}   # tok（设计文档定案数字）
PER_ITEM_CAP = 80        # search 单条上限（总预算口径下的默认切法）
SEARCH_MODE = "总预算"   # 可切"每条200"


def est_tokens(text):
    """保守 token 折算（偏大不偏小）。〔未达〕真 tokenizer 未接。"""
    t = text or ""
    cjk = sum(1 for ch in t if "\u4e00" <= ch <= "\u9fff")
    other = len(t) - cjk
    return math.ceil(cjk * 1.0 + other * 0.4)


def _render(tag_rows):
    """标签行渲染（注入最小单元=一条标签一行：key=值（置信度/档/锚））。"""
    return "\n".join(
        f"- {r['key']}={r['值']}（置信度 {r['置信度']:.2f}｜{r['来源档']}｜{r['锚']}）"
        for r in tag_rows)


def pack(resident, ondemand, search_items):
    """三层装载。resident/ondemand=标签行列表（含 key/值/置信度/来源档/锚），
    search_items=检索片段串列表。返回 {层: {文本, tok, 条数}, 淘汰账}。
    装载规则：按 置信度降序（search 按原文序），整条装/整条不装，预算封顶。"""
    out = {"层": {}, "淘汰账": {}}

    def load(layer, rows, budget, per_item=None):
        rows_sorted = sorted(rows, key=lambda r: -r.get("置信度", 0)) if rows and \
            isinstance(rows[0], dict) else list(rows)
        kept, used, dropped, dropped_tok = [], 0, 0, 0
        for r in rows_sorted:
            line = _render([r]) if isinstance(r, dict) else str(r)
            tok = est_tokens(line)
            if per_item:
                line, tok = line[:per_item * 2], est_tokens(line)  # 搜索片段轻量切
            if used + tok > budget:
                dropped += 1
                dropped_tok += tok
                continue
            kept.append(line)
            used += tok
        out["层"][layer] = {"文本": "\n".join(kept), "tok": used,
                            "预算": budget, "条数": len(kept)}
        out["淘汰账"][layer] = {"淘汰条数": dropped, "淘汰tok": dropped_tok}

    load("常驻", resident, BUDGETS["常驻"])
    load("按需", ondemand, BUDGETS["按需"])
    load("search", search_items, BUDGETS["search"],
         per_item=PER_ITEM_CAP if SEARCH_MODE == "总预算" else None)

    # 预算硬校验：任何层超预算即标失败（验收按此判）
    out["过预算"] = any(v["tok"] > v["预算"] for v in out["层"].values())
    return out
