# -*- coding: utf-8 -*-
# 信卡库 MCP Server · 接口契约（F1）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波新增（F1 接口契约单源——tools/list 与 F1 文档同出一源，禁两处各写）；2026-11-27 四波自我卡转移：目标 kind 枚举随 schema 增「我」（与 xinka_core.schema.GOAL_KINDS 同步，对己卡走同契约零特权）。；2026-11-27 收针补丁（协议三疵③：契约错误口径与 JSON-RPC 规范码对齐——-32602/通知零回执/锚干净拦因码，本件=三波收针改后原件+上款声明差异合并），见 补丁说明.md（收针原件 最终收针/01-收针报告.md 在值班员侧存档）。
#   2026-12-03 M 批 1 修刺：M4 读卡出参补 not_found 合法出口（oneOf 全卡|not_found）；
#   M5 类型单义入契约（string 字段非 string 直接拒 R01+回执写明实收类型，禁静默强转）。
#   2026-12-03 M 批 2 修刺 N3：写卡出参改 oneOf（admitted|skipped 带派生 id | rejected
#   允许 card_id=null）——真调暴露的契约缝：rejected 回执 card_id=None 原不合形。
"""F1 · MCP 四口接口契约（明文+机读同源）。

四口 = 写卡/读卡/检索/验证（xinka_write_card / xinka_read_card /
xinka_search / xinka_validate）。契约单源：server.py 的 tools/list 与
tests 导出的 out/F1-接口契约.json 都从本文件生成——契约改一处即全改，
不许在两处各写一份（防契约漂移）。

契约纪律：
- 入参出参一律纯文本 JSON（白箱可读）；
- 领域拒绝（验证不过/尸变）是正常出参（status=rejected），不是传输错误；
- 机管字段（账/tag_id/时间/过规则/置信度…）永远不出现在入参——R09 拦。
- 协议错码口径（JSON-RPC 2.0，2026-11-27 最终收针对齐）：未知 method=-32601；
  params 非对象/未知工具/工具名非法=-32602 Invalid params；未预期内错=-32603
  （isError 如实报，不吞不装）；
- 通知（无 id 的请求）零回执（Server MUST NOT reply to a Notification）——照常执行入账；
- 异常锚（嵌 NUL/不可解析）在验证层回干净拦因码（file:→R06，其余→R05），不进 isError。
"""

CONTRACT_VERSION = "1.0.0"

# 协议层错误口径（单源：2026-11-27 最终收针——三疵对齐后钉死，四口共用）
PROTO_RULES = ("；协议层：未知 method=-32601，params 非对象/未知工具/工具名非法="
               "-32602 Invalid params，未预期内错=-32603（isError 如实报不吞不装）；"
               "通知（无 id）零回执照常执行入账；异常锚（嵌 NUL/不可解析）回干净拦因码"
               " R06/R05 不回 isError。")

# ---- 公共部件（JSON Schema 片段）----
ANCHOR_DOC = ("凭证锚指针（只存指针不存原文）：file:<相对库根路径>[#L行号] | "
              "url:https?://… | doc:<文档号> | session:<会话id>@<ISO时刻>")

# 类型单义（M5 定案）：string 字段非 string（对象/数字/数组/布尔/null）直接拒 R01，
# 回执写明实收类型——禁静默强转。契约/校验器/server 三刀同口径。
TYPE_NOTE = "类型单义：非 string（对象/数字/数组/布尔/null）直接拒 R01 并写明实收类型，禁静默强转"

DRAFT_SCHEMA = {
    "type": "object",
    "required": ["card_type", "目标", "标签集"],
    "additionalProperties": False,
    "properties": {
        "card_type": {"type": "string",
                      "enum": ["对象卡", "对己卡组", "课卡", "刀谱卡", "基础卡", "坑账卡"],
                      "description": "六卡类（设计定案）"},
        "目标": {
            "type": "object", "required": ["kind", "name", "scope"],
            "additionalProperties": False,
            "properties": {
                "kind": {"type": "string", "enum": ["实体", "对象", "任务", "概念", "我"],
                         "description": "目标五类（\"谁\"；「我」=对己卡目标，2026-11-27 四波转入）。" + TYPE_NOTE},
                "name": {"type": "string", "minLength": 1, "description": "目标名，非空。" + TYPE_NOTE},
                "scope": {"type": "string", "minLength": 1,
                          "description": "一句话界定适用域。" + TYPE_NOTE},
            },
        },
        "标签集": {
            "type": "array", "minItems": 1,
            "description": "≥1 条标签（最小记忆单元，验的是标签不是卡）",
            "items": {
                "type": "object",
                "required": ["维度", "key", "值", "验证"],
                "additionalProperties": False,
                "properties": {
                    "维度": {"type": "string",
                             "enum": ["属性", "置信度", "来源", "凭证", "时间"]},
                    "key": {"type": "string", "minLength": 1, "description": "标签名。" + TYPE_NOTE},
                    "值": {"type": "string", "minLength": 1, "maxLength": 400,
                           "description": "非空 ≤400 字符（超长即拆，一卡一事）。" + TYPE_NOTE},
                    "验证": {
                        "type": "object",
                        "required": ["凭证锚", "来源档"],
                        "additionalProperties": False,
                        "properties": {
                            "凭证锚": {"type": "string", "description": ANCHOR_DOC},
                            "来源档": {"type": "string",
                                       "enum": ["亲验", "转述", "待验"],
                                       "description": "来源三档（B1）"},
                        },
                    },
                },
            },
        },
        "source_updated_at": {
            "type": "string",
            "format": "date-time",
            "description": ("〔F2 上行〕水位快照（幂等：同 id 水位未动不重提）——旁账记录，不入卡身。"
                            "水位只前进不后退：旧水位不回写（常规写口不用 force）"
                            "时戳形钉 RFC3339（Z 或 ±HH:MM 均可，比较前统一 parse 成时间序，2026-12-02 修件三批·①N-04）"),
        },
    },
}

CARD_OUT_SCHEMA = {
    "type": "object",
    "description": "信卡（信卡标准 v1.0.0）：卡级五件+标签集+账（引擎机管）",
    "required": ["card_schema_version", "xinka_compat", "card_id", "card_type",
                 "目标", "标签集", "账"],
}

WRITE_OK_OUT_SCHEMA = {
    "type": "object",
    "description": "写卡成功两态（admitted 入账 | skipped 幂等跳过）",
    "required": ["status", "card_id"],
    "properties": {
        "status": {"type": "string", "enum": ["admitted", "skipped"]},
        "card_id": {"type": "string", "description": "幂等键 xc-<hash12>（引擎按目标派生）"},
        "revision": {"type": "integer", "description": "修订号（同卡异身 +1，同身幂等跳过）"},
        "content_hash": {"type": "string", "description": "卡身哈希 h-<hash24>（admitted 给出）"},
    },
}

WRITE_REJECTED_OUT_SCHEMA = {
    "type": "object",
    "description": "写卡领域拒绝（正常出参，不是传输错误）",
    "required": ["status"],
    "properties": {
        "status": {"type": "string", "enum": ["rejected"]},
        "card_id": {"type": ["string", "null"],
                    "description": "幂等键 xc-<hash12>；引擎未派生出身份时为 null（如 R01/R09 拦）"},
        "拦因码": {"type": "array", "items": {"type": "string"},
                   "description": "rejected 时给出：R01..R09/ZOMBIE（B1/B2 拦因码）"},
        "墓碑": {"type": "string", "description": "rejected 且因尸变时：墓碑时间"},
        "类型误": {"type": "array", "description": TYPE_NOTE + "——逐条 {字段,应为,实收}",
                   "items": {"type": "object"}},
    },
}

WRITE_OUT_SCHEMA = {
    "oneOf": [WRITE_OK_OUT_SCHEMA, WRITE_REJECTED_OUT_SCHEMA],
    "description": "写卡出参两支恰合一支：admitted|skipped（派生 id 在场）| rejected"
                   "（领域拒绝=正常出参，card_id 可为 null）",
}

CARD_OUT_BRANCH = CARD_OUT_SCHEMA

NOT_FOUND_OUT_SCHEMA = {
    "type": "object",
    "description": "无此活卡的规范回执（M4：错误分支的契约出口）",
    "required": ["status", "card_id"],
    "additionalProperties": False,
    "properties": {
        "status": {"type": "string", "enum": ["not_found"]},
        "card_id": {"type": "string", "description": "查询的 card_id（原样回执）"},
    },
}

READ_OUT_SCHEMA = {
    "oneOf": [CARD_OUT_BRANCH, NOT_FOUND_OUT_SCHEMA],
    "description": "读卡出参两支恰合一支：活卡全卡（信卡标准 v1.0.0）| 无此卡 status=not_found",
}

SEARCH_OUT_SCHEMA = {
    "type": "object",
    "required": ["目标", "模式", "对账"],
    "properties": {
        "目标": {"type": "string"},
        "模式": {"type": "string", "enum": ["属性集", "记忆片"]},
        "属性集": {"type": "object",
                   "description": "key → [{值, 置信度, 来源档, 维度, 来源卡, 锚, 合分}]"},
        "记忆片": {"type": "array",
                   "description": "〔F2 下行〕[{slice_id, conclusion, conf, pointers, timeframe, ts}]"},
        "对账": {"type": "object",
                 "description": "{点查命中, 扩散新增, 合分入选, 回写}（四数对账头）"},
    },
}

VALIDATE_OUT_SCHEMA = {
    "type": "object",
    "required": ["ok", "拦因码", "逐标签判词"],
    "properties": {
        "ok": {"type": "boolean", "description": "过=可入卡（与写卡同判据，干跑不落盘）"},
        "拦因码": {"type": "array", "items": {"type": "string"}},
        "逐标签判词": {"type": "object",
                       "description": "{'#1': [拦因码…], …} 逐标签拦因"},
        "标签数": {"type": "integer"},
        "类型误": {"type": "array", "description": TYPE_NOTE + "——逐条 {字段,应为,实收}",
                   "items": {"type": "object"}},
    },
}

# ---- 四口契约（单源）----
CONTRACTS = {
    "xinka_write_card": {
        "中文名": "写卡（记忆=写卡）",
        "description": "写卡入账：草稿过 B1/B2 闸门后 upsert 入库（幂等 card_id，防尸变）。"
                       "机管字段（账/tag_id/时间/过规则/置信度）草稿私填即 R09 拦。"
                       "时间戳由机钟机械注入，禁手编。",
        "入参": DRAFT_SCHEMA,
        "出参": WRITE_OUT_SCHEMA,
        "错误口径": ("领域拒绝=正常出参 status=rejected + 拦因码；传输/协议错才用 JSON-RPC error。"
                   + TYPE_NOTE + "。") + PROTO_RULES,
    },
    "xinka_read_card": {
        "中文名": "读卡（认知=读卡）",
        "description": "按 card_id 读活卡全卡（含账）。只读不回写（引用投票走检索口）。",
        "入参": {
            "type": "object", "required": ["card_id"], "additionalProperties": False,
            "properties": {"card_id": {"type": "string", "minLength": 1,
                                       "description": "xc-<hash12>。" + TYPE_NOTE}},
        },
        "出参": READ_OUT_SCHEMA,
        "错误口径": ("无此活卡 → status=not_found（正常出参，出参 oneOf 第二支）。"
                   + TYPE_NOTE + "。") + PROTO_RULES,
    },
    "xinka_search": {
        "中文名": "检索（拉布四段：点查→扩散→合分→回写）",
        "description": "目标进→属性集出（D2 整体件）。四段全在内部跑完；回写=引用即投票。"
                       "mode=记忆片 时改出〔F2 下行〕记忆片格式（结论+置信度+指针）。",
        "入参": {
            "type": "object", "required": ["target"], "additionalProperties": False,
            "properties": {
                "target": {"type": "string", "minLength": 1, "description": "目标名（\"谁\"）"},
                "query": {"type": "string",
                          "description": "可选：目标名+补充词（默认 target）"},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 50,
                          "description": "合分入选前 K（默认 5）"},
                "mode": {"type": "string", "enum": ["属性集", "记忆片"],
                         "description": "出参形制，默认 属性集"},
            },
        },
        "出参": SEARCH_OUT_SCHEMA,
        "错误口径": "空库/无命中=正常出参（属性集空 + 对账四数全 0/低）。" + PROTO_RULES,
    },
    "xinka_validate": {
        "中文名": "验证（信卡规则干跑，验的是标签）",
        "description": "入卡验证干跑：真伪/来源三档/凭证锚/合规四门 + 机管字段锁。"
                       "与写卡同一判据（validate_draft），不落盘、不烧账。",
        "入参": DRAFT_SCHEMA,
        "出参": VALIDATE_OUT_SCHEMA,
        "错误口径": ("ok=false=正常出参（拦因码逐条给）。" + TYPE_NOTE + "。") + PROTO_RULES,
    },
}


def tool_descriptors():
    """tools/list 用：MCP 工具描述子列表（与契约同源）。"""
    out = []
    for name, c in CONTRACTS.items():
        out.append({
            "name": name,
            "description": "【%s】%s" % (c["中文名"], c["description"]),
            "inputSchema": c["入参"],
        })
    return out
