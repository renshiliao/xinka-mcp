# -*- coding: utf-8 -*-
# 信卡库程序化（开源发版：星轴线兼容口·可选层）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 新增（AGPL §5(a)(b)）：星轴线兼容口（可选层）——两口结构契约 + 插桩点 + 过闸约束；
#   星轴线独立成仓，本件只留接口位，不被 src/ 主件引用，删掉本目录主件不受影响。
"""星轴线兼容口（可选层，extras/star-axis-compat/）。

双线一刀（发版口径）：A 线=贴卡式（对己信卡组，长在信卡库里）；
B 线=星轴自叙事（方向+来路+叙事沉淀），已独立成仓，**不入本仓**。

本件只做 **对接口预留**（结构契约 + 插桩点 + 过闸约束）：
- B→A 口（叙事蒸馏口）：叙事条 →（蒸馏器，星轴线侧插件）→ 对己卡草稿 →
  **必过与他卡同款闸门**（validator.validate_draft），不过闸不出口；
- A→B 口（供魂口）：读卡库 → 星卡（九类之一）+ 自我剖面快照 → 喂星轴线叙事沉淀。

可选层定义：
- 不被 src/ 主件 import；不用星轴线的用户可整目录删除，主件功能不变
  （tests/test_compat_ports.py 机械验）；
- 蒸馏器/叙事实现 = 星轴线侧插件，插桩点接入，**不在本仓**；
- 本仓内的冒烟只用机械测试桩（tests 侧），不冒充真实现——未达如实。
"""
import re

from xinka_core import validator

# ---- 对接口契约（明文+机读同源）----
PORTS = {
    "B→A 叙事蒸馏口": {
        "方向": "星轴线叙事条 → 信卡库对己卡草稿",
        "入": {"叙事条": {"时间": "ISO-8601 机钟形", "事件": "str（叙事正文，≤400 字）",
                       "情感弧": "str（可空）", "指针": "str（凭证锚语法，只存指针）",
                       "场景": "str（可空，缺省=通用）"}},
        "出": {"草稿": "对己卡草稿（card_type=对己卡组，目标.kind=我——同 schema 零特权）",
              "过闸": "bool（validate_draft 结果，不过闸不出口）", "拦因码": "list[str]"},
        "扩展件": "蒸馏器（叙事→标签的转换）=星轴线侧插件，插桩点接入，不在本仓",
    },
    "A→B 供魂口": {
        "方向": "信卡库 → 星轴线叙事沉淀",
        "入": {"store": "卡库读口"},
        "出": {"星卡": "北极星卡全文或 None（九类之一，长在对己卡组里，不外挂）",
              "自我剖面": "selfcards.自我剖面() 快照（自下而上累计数）"},
        "扩展件": "叙事器（剖面→叙事的渲染）=星轴线侧插件，插桩点接入，不在本仓",
    },
}

_蒸馏器 = None
_叙事器 = None


def 注册蒸馏器(fn):
    """B→A 插桩点（fn: 叙事条 → 对己卡草稿）。返回旧件。
    信任边界（可选层自担）：注册面无鉴权、信任注册者——主件不受此信任面影响。"""
    global _蒸馏器
    old = _蒸馏器
    _蒸馏器 = fn
    return old


def 注册叙事器(fn):
    """A→B 插桩点（fn: (星卡, 自我剖面) → str）。返回旧件。
    信任边界（可选层自担）：注册面无鉴权、信任注册者——主件不受此信任面影响。"""
    global _叙事器
    old = _叙事器
    _叙事器 = fn
    return old


_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")


def 叙事条校验(beat):
    """叙事条结构判（机械）：键在场/时间机钟形/事件非空 ≤400 字。返回拦因列表（空=过）。"""
    reasons = []
    if not isinstance(beat, dict):
        return ["结构非对象"]
    if not _TS_RE.match(str(beat.get("时间", ""))):
        reasons.append("时间非机钟形")
    ev = str(beat.get("事件", "")).strip()
    if not ev:
        reasons.append("事件空")
    elif len(ev) > 400:
        reasons.append("事件超长")
    for k in ("指针", "情感弧", "场景"):
        if k in beat and not isinstance(beat[k], str):
            reasons.append("字段非字符串: %s" % k)
    return reasons


def B入A(beat, anchor_base, 蒸馏器=None):
    """B→A 口：叙事条 → 草稿 → 同闸门。不过闸不出口（返回 ok=False+拦因码）。
    蒸馏器缺省取注册件（星轴线侧插件）；两者皆无=插件未接，如实返回。"""
    结构 = 叙事条校验(beat)
    if 结构:
        return {"过闸": False, "拦因码": 结构, "草稿": None, "扩展件": False}
    fn = 蒸馏器 or _蒸馏器
    if fn is None:
        return {"过闸": False, "拦因码": ["未接扩展件蒸馏器（星轴线侧插件不在本仓）"],
                "草稿": None, "扩展件": False}
    draft = fn(beat)
    ok, reasons, per_tag = validator.validate_draft(draft, anchor_base)
    return {"过闸": ok, "拦因码": reasons, "逐标签判词": per_tag,
            "草稿": draft, "扩展件": True}


def A供魂(store):
    """A→B 口：星卡（九类之一）+ 自我剖面快照 → 喂叙事沉淀（渲染走星轴线侧插件）。"""
    from xinka_self import selfcards
    star = None
    for card in selfcards.活对己卡(store):
        if selfcards.卡类别(card) == selfcards.STAR_CATEGORY:
            star = card
            break
    profile = selfcards.自我剖面(store)
    return {"星卡": star, "自我剖面": profile, "叙事器在场": _叙事器 is not None}
