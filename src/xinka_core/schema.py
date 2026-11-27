# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波残留收口后 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明）；2026-11-27 补拷复验重拷——本件=一波残留收口后原件（F09 锚归一化/R08 补伞/M21 来源交叉校验随件入包），剥头 diff=0 验真拷对，逻辑改动见 CHANGES.md 与 补拷复验/01-补拷复验报告.md；2026-11-27 四波自我卡转移：GOAL_KINDS 增「我」（设计定案件《最新信卡模式》§3 schema 定稿：目标={实体/对象/任务/概念/"我"}，对己卡目标=我，同 schema 零特权——除此一行外逻辑零改，剥头 diff=声明差异闭合可验）。；2026-11-27 收针补丁（零宽归一收口①：strip_invisible/is_blank 全库唯一零宽口径——空值判/扫描面同口径，本件=三波收针改后原件+上款声明差异合并），见 补丁说明.md（收针原件 最终收针/01-收针报告.md 在值班员侧存档）。
"""A1 · 信卡 schema 常量与派生（设计文档 1.2 三层结构，核心定义一字不改）。

信卡 = 目标 + 标签集
目标 = {实体/对象/任务/概念——"谁"}
标签 = {维度: 属性|置信度|来源|凭证|时间, 值, 验证: {过规则, 凭证锚, 置信度}}

置信度 = 目标 的属性标签（不是独立账）——落位在每个标签的 验证.置信度。
记忆 = 写卡，认知 = 读卡；标签 = 最小记忆单元（验证器验的是标签不是卡）。
"""
import hashlib
import json
import re

SCHEMA_VERSION = "1.0.0"          # 本 schema 版本头（卡上必带）
XINKA_COMPAT = "0.3"              # 与 xinka-standard v0.3 字段对照（见 A1 文档）

CARD_TYPES = ("对象卡", "对己卡组", "课卡", "刀谱卡", "基础卡", "坑账卡")
GOAL_KINDS = ("实体", "对象", "任务", "概念", "我")  # 「我」=对己卡目标（来源件 §3，2026-11-27 四波转入）
TAG_DIMS = ("属性", "置信度", "来源", "凭证", "时间")
SOURCE_TIERS = ("亲验", "转述", "待验")      # 来源三档（B1）
# 来源档强度序（2026-11-27 残留收口③·M21 交叉校验用）：亲验>转述>待验
SOURCE_TIER_RANK = {"亲验": 3, "转述": 2, "待验": 1}
CARD_TIERS = ("活", "休眠", "归档")          # 三档沉底（B3，只沉底不删档）

# 初置信度（按来源档）〔未钉死·待实测联调〕——方向：亲验>转述>待验
INIT_CONF = {"亲验": 0.8, "转述": 0.55, "待验": 0.3}

# 机管字段：草稿私填即拒（R09）——时间戳机械注入 / 置信度=引擎账 / card_id=引擎派生，禁手编
# 2026-11-27 返工②：card_id 列机管字段——身份只认引擎派生（按目标 kind|name），草稿自带即拒，
#   堵"草稿自带 card_id 顶替他人身份写修订"（验收 P1）。
MACHINE_CARD_FIELDS = ("账", "card_id")
MACHINE_TAG_FIELDS = ("tag_id", "时间")
MACHINE_VERIFY_FIELDS = ("过规则", "置信度", "证据数", "反例数", "强制重写")
# 2026-11-27 返工③：机管锁扩到目标块（验收 M20：目标私填 时间/tier/usage_count 原样落盘）
MACHINE_GOAL_FIELDS = ("时间", "账", "tier", "usage_count", "last_usage",
                       "created_at", "updated_at", "last_evidence_at", "half_life_days",
                       "revision", "content_hash", "tag_id", "card_id", "card_schema_version",
                       "xinka_compat", "过规则", "置信度", "证据数", "反例数", "强制重写")


def canonical(obj):
    """规范化 JSON（定序定形）——哈希与去重的唯一口径。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


_ANCHOR_EDGE_WS = re.compile(r"^[\s\u200b\u200c\u200d\ufeff]+|[\s\u200b\u200c\u200d\ufeff]+$")


def norm_anchor(anchor):
    """凭证锚归一化：剥首尾空白（Unicode 空白/零宽）——判定与落盘同一口径
    （2026-11-27 残留收口①：堵「前导空白+file: 穿越」strip 判形 vs startswith 判支
    的一行级口径分叉，F09；锚落盘亦存归一化指针，不落含前导空白的原串）。"""
    if not isinstance(anchor, str):
        return anchor
    return _ANCHOR_EDGE_WS.sub("", anchor)


# 2026-11-27 最终收针①（零宽归一收口）：零宽/不可见格式字符剥除集——全库唯一口径。
# 空值判与 R08 扫描面先剥零宽再判（堵「零宽拆词绕 R08」「纯零宽值/名放行」），
# 与 norm_anchor 的零宽剥除同款同源；只进判定，不改写直写落盘原文。
_INVISIBLE_RE = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e"
    "\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f"
    "\ufe00-\ufe0f\ufeff\uffa0\U000E0100-\U000E01EF]")


def strip_invisible(text):
    """零宽/不可见字符剥除（全文位）——空值判/扫描面/整形面的同口径归一。"""
    if not isinstance(text, str):
        return text
    return _INVISIBLE_RE.sub("", text)


def is_blank(text):
    """空值判同口径：零宽剥除后判空白——纯零宽串=空串（零宽空值全堵）。"""
    return not strip_invisible(str(text or "")).strip()


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tag_semantic(tag):
    """标签的作者语义件（机管字段不算内容）——幂等哈希/亡标签比对的口径。"""
    return {
        "维度": tag.get("维度"),
        "key": tag.get("key"),
        "值": tag.get("值"),
        "验证": {
            "凭证锚": norm_anchor((tag.get("验证") or {}).get("凭证锚")),
            "来源档": (tag.get("验证") or {}).get("来源档"),
        },
    }


def body_hash(draft):
    """卡身哈希（card_type+目标+标签语义件）——幂等判重用。"""
    body = {
        "card_type": draft.get("card_type"),
        "目标": draft.get("目标"),
        "标签集": [tag_semantic(t) for t in (draft.get("标签集") or [])],
    }
    return "h-" + sha(canonical(body))[:24]


def derive_card_id(draft):
    """card_id 唯一来源=引擎派生（按 目标(kind|name)）——同一目标=同一卡，天然 upsert 键。
    2026-11-27 返工②：草稿自带 card_id 一律 R09 拒（机管字段），身份不可劫持。"""
    goal = draft.get("目标") or {}
    raw = canonical([goal.get("kind"), goal.get("name")])
    return "xc-" + sha(raw)[:12]


def claim_key(goal_name, key, value):
    """亡标签指纹（防尸变比对键）：目标名|标签名|值 三元组哈希。"""
    return "ck-" + sha(canonical([goal_name, key, value]))[:16]
