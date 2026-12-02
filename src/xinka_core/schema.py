# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波残留收口后 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明）；2026-11-27 补拷复验重拷——本件=一波残留收口后原件（F09 锚归一化/R08 补伞/M21 来源交叉校验随件入包），剥头 diff=0 验真拷对，逻辑改动见 CHANGES.md 与 补拷复验/01-补拷复验报告.md；2026-11-27 四波自我卡转移：GOAL_KINDS 增「我」（设计定案件《最新信卡模式》§3 schema 定稿：目标={实体/对象/任务/概念/"我"}，对己卡目标=我，同 schema 零特权——除此一行外逻辑零改，剥头 diff=声明差异闭合可验）。；2026-11-27 收针补丁（零宽归一收口①：strip_invisible/is_blank 全库唯一零宽口径——空值判/扫描面同口径，本件=三波收针改后原件+上款声明差异合并），见 补丁说明.md（收针原件 最终收针/01-收针报告.md 在值班员侧存档）。；2026-12-02 v2.0.0 落仓（schema 2.0.0 入仓；v1 面零改——tests/test_schema_v2.py 36 项检查全过，证据 docs/releases/v2/schema-v2.0.0-测试证据-20261202.txt）：实体体系（upsert_entity/record_kind/entity_id/seq）+ 开放卡类词表（卡型 5 式）+ 记录A 结构块规格（信头/业务块/证据块/正身层/账块）入 schema 常量与判形助手，分面判版（记录A 2.0.0 / 记录B 1.0.0 禁混判）；v1 常量与派生函数逐字保留、判定逻辑零改。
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


# =====================================================================
# v2.0.0 预备升级段（2026-12-02）——信卡机读标准 v2.0.0 追平口径
# 本件=升级副本（升级预备-v2.0.0-20261202/xinka_core/schema.py），现役 schema.py 零改动。
# 依据：《信卡标准-v2.0.0-追平草案》§2–§5 +《追平对账表-20261202》（乙/丙/丁/戊/己/庚/辛 诸行）。
# 纪律：零造字段——只收实测命中者（语料①大师卡 30 + 语料②词库 13958 + 语料③卡记录 10）；
#       挖不准/多式并存/零命中照录并注〔候核〕，不擅定案；草案 §7 提案码（P1–P7）未落码，
#       本段只立常量与判形助手（干跑/校对用），validator.py 判定逻辑零改——落码前按 v1.0.0 执行。
# =====================================================================

# ---- 版本面（分面判版，禁按单一版本头混判——草案 §2.1 / 提案 P7）----
STD_VERSION = "2.0.0"                # 信卡机读标准版本（标准文书版本号）
# SCHEMA_VERSION = "1.0.0"（上文）保留不动 = 记录B（卡记录）卡版本头
ENTITY_SCHEMA_VERSION = "2.0.0"     # 记录A（实体正身卡）card_schema_version
VERSION_BY_FORM = {"A": ENTITY_SCHEMA_VERSION, "B": SCHEMA_VERSION}

# ---- 记录形与操作词表（草案 §2.1/§3）----
FORM_ENTITY = "A"   # 记录A·实体正身卡：op=upsert_entity，平铺记录（信头+业务块+正身层+证据+账）
FORM_CARD = "B"     # 记录B·卡记录：op=upsert，信封 {op,card,seq}，v1.0.0 三层 card{card_type,目标,标签集,账}
OPS = ("upsert", "upsert_entity")
OP_RECORD_FORM = {"upsert_entity": FORM_ENTITY, "upsert": FORM_CARD}
OPS_DELETED_V1 = ("delete", "delete_claim")  # v1.0.0 §7.3 在列、实卡零命中〔候核〕——照录不删
RECORD_KINDS = ("正身卡",)  # 开放词表：实测单式 13988/13988；新值先入表再写卡（提案）〔候核：是否扩表〕

# ---- 实体身份与 id 形制（草案 §2.2/§2.3；对账表序 32/33/34）----
ENTITY_HEADER_FIELDS = ("id", "op", "record_kind", "card_schema_version",
                        "xinka_compat", "entity_id", "card_id", "seq")
ENTITY_ID_RE = re.compile(r"^en-[0-9a-f]{8,12}$")  # 8hex（语料②）/12hex（语料①）双长并存〔候核：归一〕
CARD_ID_RE = re.compile(r"^xc-[0-9a-f]{8,12}$")    # 实体记录实测 8hex、卡记录 12hex 双长并存〔候核：归一〕
# entity_id 派生算法未从实卡反推确证〔候核〕——零造纪律：不设派生函数，只设形制判。
# card_id 派生沿用 derive_card_id（记录B，xc-+hash12）；实体记录 card_id 派生口径〔候核〕待裁后补。

# ---- 开放卡类词表（草案 §4.1：卡型 5 式实测挖全；新类先进表（值+结构块组合登记）再开卡——提案）----
CARD_FORMS = ("大师卡", "成语卡", "词组卡", "外语卡", "谚语卡")
CARD_FORM_COUNTS = {"大师卡": 30, "成语卡": 4013, "词组卡": 8741, "外语卡": 1200, "谚语卡": 4}

# ---- 附带小词表（草案 §4.3；证据级三档承 v1，其余单值/少值实测——开放性〔候核〕照登）----
OPS_OWNERSHIP = ("分析", "推理", "规划", "分类", "归纳", "类比", "溯因", "反证", "枚举", "递归")
PIT_ROLES = ("主治", "兼治")
PIT_MAP_NATURES = ("推断",)
EVIDENCE_INJECT_MODES = ("机器",)
DISAMBIG_STATES = ("已确认",)
REL_NATURES = ("推断",)
REL_STATES = ("已验",)
EVENT_CHAIN_TYPES = ("立约",)
OPEN_PENDING_VOCABS = ("record_kind", "操作归属", "案例名", "坑角色", "映射性质", "注入方式",
                       "验证方式", "正身关系.性质", "正身关系.状态", "失效条件", "事件链类型",
                       "消歧状态")  # 词表开放性〔候核〕清单——未裁前按开放词表收值照登，不擅拒

# ---- 结构块规格（草案 §5；记录A）----
LEDGER_FIELDS = ("revision", "content_hash", "created_at", "updated_at",
                 "usage_count", "last_usage", "tier")   # 账块（记录A/B 同构，v1.0.0 §2.2）
EVIDENCE_FIELDS = ("证据id", "引文", "出处", "证据级", "注入方式", "时戳")   # 证据块
ENTITY_LAYER_FIELDS = ("名目", "别名列表", "标签", "标签属性集", "正身关系", "置信度",
                       "时态", "证据级", "验证方式", "事件链指针", "指针", "消歧键")  # 正身层 12 字段
DISAMBIG_KEY_FIELDS = ("mention字面", "entity_id", "消歧状态", "确认依据", "排除项", "备注")
ENTITY_REL_FIELDS = ("关系", "对象", "性质", "置信度", "状态", "备注")
ENTITY_TENSE_FIELDS = ("成立时戳", "失效条件", "保鲜期天")
EVENT_CHAIN_FIELDS = ("事件", "出处", "类型", "时戳")

# 业务块·大师卡式（语料① N=30；案例格为开放键，实测仅「经典方法案例」——新案例名是否入表〔候核〕）
MASTER_BLOCK_FIELDS = ("名目", "别名", "操作归属", "生卒", "方法标签", "案例格",
                       "对治的坑", "出处实存", "置信度", "证据级", "来源", "指针")
MASTER_CASE_FIELDS = ("名", "前提", "结论", "骨架", "来源")
PIT_FIELDS = ("坑", "角色", "机理", "映射性质")
BIRTH_DEATH_FIELDS = ("值", "来源", "口径")

# 业务块·词库式（语料② N=13958；案例格五格定式，外语卡 1200 全 null）
LEXICON_BLOCK_FIELDS = ("词", "别名", "读法", "例句", "成分标签", "案例格",
                        "单字标签", "单字权重", "置信度", "证据级", "来源", "指针")
LEXICON_READ_FIELDS = ("标签集", "意图方向", "情绪向", "边界", "引申义照录",
                       "继承自", "继承相似度", "读法口径")
LEXICON_QUOTE_FIELDS = ("值", "来源", "口径")  # 引申义照录；口径外语卡 1200/1200 全缺〔候核：必填性〕
LEXICON_CASE_CELLS = ("故事梗概", "寓意", "适用场景", "用例", "反例")  # 各 {值,来源}，来源可 null
LEXICON_CASE_FIELDS = ("值", "来源")
COMPONENT_FIELDS = ("成分", "字位", "词性", "六镜簇签", "繁形")  # 繁形可缺 10652/34993
# 标签属性集=镜像开放块（草案 §5.4/对账表序 118）：①式 7 键 / ②式 9 键，键表定式与镜像一致性〔候核〕

# 记录A 机管面（草案 §7 提案 P5——常量先立未落码：entity_id/card_id/seq/账/证据机器件
# （证据id/注入方式/时戳）草稿私填即拒；时戳机管性〔候核〕）
MACHINE_ENTITY_HEADER_FIELDS = ("op", "record_kind", "card_schema_version", "xinka_compat",
                                "entity_id", "card_id", "seq")
MACHINE_ENTITY_BLOCK_FIELDS = ("账", "证据")
MACHINE_EVIDENCE_FIELDS = ("证据id", "注入方式", "时戳")


# ---- v2 判形助手（干跑/校对用；未接管 validator.py 判定——提案码落码前按 v1.0.0 执行）----

def record_form(record):
    """分面判版（提案 P7）：先按 op/record_kind 判记录形，再按对应版本头校验——禁混判。"""
    if not isinstance(record, dict):
        return None
    op = record.get("op")
    if op in OP_RECORD_FORM:
        return OP_RECORD_FORM[op]
    return None


def version_for(form):
    """记录形→该形卡版本头（记录A 2.0.0 / 记录B 1.0.0）。"""
    return VERSION_BY_FORM.get(form)


# xinka_compat 版本头分流表（2026-12-03 M 批 2 修刺 N4：真选行为，不是装饰）。
# 已知头 → 对应记录形制/卡版本；不在表的头=另一个世界的形制（多世界并存、无自动转换）。
# 引擎盖章（XINKA_COMPAT）与存量卡修订都按本表分流——改 xinka_compat 值，行为真的不同。
COMPAT_TABLE = {
    "0.3": {"form": FORM_CARD, "card_schema_version": SCHEMA_VERSION},
}


def route_compat(xinka_compat):
    """版本头分流（真选行为）：已知头 → (形制条目, None)；未知头 → (None, 拒因句)。

    调用点（真分流，不是注释承诺）：
      - storage._admit 按本表盖章（引擎头不合表=RuntimeError，禁静默盖章）；
      - storage.upsert 修订存量卡前过本表（存量卡版本头不合表=拒修订 R11）。
    未达如实：本表只认 0.3（记录B·卡记录 v1.0.0）；记录A 2.0.0 实体正身卡的
    互通分流留后续（表可扩，行为随表走）。"""
    key = "" if xinka_compat is None else str(xinka_compat)
    entry = COMPAT_TABLE.get(key)
    if entry is None:
        return None, "版本头 %r 不在互通表（多世界并存、无自动转换）" % key
    return entry, None


def entity_header_missing(record):
    """记录A 信头必带件（提案 P1 判据）：返回缺失字段元组，全带=()。"""
    return tuple(f for f in ENTITY_HEADER_FIELDS if f not in record)


def id_form_ok(record):
    """entity_id/card_id 形制判（双长并存〔候核〕期 8hex/12hex 两式都收）。返回 (entity_ok, card_ok)。"""
    e, c = record.get("entity_id"), record.get("card_id")
    return (bool(e and ENTITY_ID_RE.match(str(e))), bool(c and CARD_ID_RE.match(str(c))))


def card_form_ok(record):
    """卡型越词表即拒（提案 P2 判据）；卡型=开放词表，新值先入表再开卡。"""
    return record.get("卡型") in CARD_FORMS
