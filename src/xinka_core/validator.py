# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波残留收口后 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明）；2026-11-27 补拷复验重拷——本件=一波残留收口后原件（F09 锚归一化/R08 补伞/M21 来源交叉校验随件入包），剥头 diff=0 验真拷对，逻辑改动见 CHANGES.md 与 补拷复验/01-补拷复验报告.md；2026-11-27 最终收针（零宽归一收口①+协议三疵②：R01/R02 空值判据与 R08 扫描面同口径剥零宽、NUL/不可解析锚回干净拦因码 R06/R05 不回 isError——逻辑与一波原件同步改、剥头 diff=0 保持），见 最终收针/01-收针报告.md。
#   2026-12-03 M 批 1 修刺 M5：入参类型闸（契约同刀）——string 字段收对象/数字/数组/
#   布尔/null 一律 R01 拒并写明实收类型，禁静默强转（原 is_blank(str(x)) 强转放行已堵）。
#   2026-12-03 M 批 2 修刺 N6：指令形检疫闸（记忆是数据不是指令）——作者面文本检出
#   指令形内容（角色标记/指令祈使/角色扮演）即 R10 拒收，禁静默放行（处置=拒收定案）。
"""B1 + B2 · 入卡验证器 = 记忆自锁（结构锁）。

B1 四门：真伪 / 来源三档（亲验|转述|待验）/ 凭证锚 / 合规（法律眼）。
B2 自锁：验证不过 → 写口物理拒绝，谎标签进不了卡（不是条款是结构）。
守密红线：凭证锚只存指针不存原文——锚必须合指针语法，原文/密钥即拒。
时间红线：时间戳机械注入——草稿私填机管字段即拒。

拦因码（负例测试按码对账——2026-11-27 残留收口④起判据=精确码匹配）：
  R01 结构不合（含类型不合：契约 string 字段收对象/数字/数组/布尔/null 直接拒，
        写明实收类型，禁静默强转——2026-12-03 M 批 1 类型单义）
        R02 目标缺名/越类   R03 来源档非法/来源自相矛盾   R04 来源标签缺失
        （R03 扩 2026-11-27 残留收口③·堵 M21：来源标签与逐标签档交叉校验——
          值≠自身档（自证矛盾）或 值强度>最弱标签档（超售高报）即 R03；低报不拦）
  R05 凭证锚缺失/不合指针语法        R06 锚指向不存在或越出锚定库
        （file: 真查存在性，限锚定库 anchor_base 内——2026-11-27 返工④加围栏：
          ../穿越/绝对路径/符号链接逃逸，解析后越出锚基即拒；
          2026-11-27 残留收口①：判定统一在归一化串上——语法判定与 file: 分支同口径，
          前导空白+file: 穿越整条绕围栏的口径分叉（F09）已堵；锚落盘亦存归一化指针；
          2026-11-27 最终收针②：锚含 NUL/不可解析路径不回异常——file: 按「指向不存在」
          R06 干净拦因码，其余指针形含 NUL=不合语法 R05，不回 isError）
  R07 守密（锚塞原文）               R08 合规（密钥/敏感数据）
        （2026-11-27 返工①扩形：裸密钥形制指纹 sk-/ghp_/github_pat_/AKIA/AIza/xox/eyJJWT
          + 中英关键词空白写法（「密码 abc123」类）一并入网；
          2026-11-27 残留收口②：关键词补 passphrase/private key/secret key/秘钥；
          sk- 指纹收窄=尾段≥12 位且含大写字母+数字（高熵混排形），纯小写库名形
          （sk-learn 类）不撞；启发式宁严勿漏，语义层不覆盖）
  R09 机管字段私填（手编时间戳/置信度/过规则；2026-11-27 返工②③扩：
        card_id 只认引擎派生、目标块机管字段——草稿自带即拒）
  R10 指令形内容检疫（N6，2026-12-03）：记忆是数据不是指令——作者面文本检出
        指令形（角色标记/指令祈使/角色扮演）即拒收，禁静默放行；误漏两面见
        INSTRUCTION_PATTERNS 头注
  2026-11-27 最终收针①（零宽归一收口）：R01/R02 空值判据与 R08 扫描面同口径剥零宽
        （schema.is_blank / strip_invisible）——「零宽拆词绕 R08」「纯零宽值/名放行」
        两面堵死；判定面归一，不改写直写落盘原文。
未达如实：语义层"一卡一事多事拆卡"无法机械判全——只做结构判（目标单体+值长上限），
  语义拆卡留人工/蒸馏段（C 波）兜底，本波不吹全拦。
  R08 为启发式（关键词+形制指纹）——误漏两面如实记：
  误伤面（会拦、声明在案）：①关键词+空白+含数字/符号普通短语（「password expires30」
    「passphrase strength256」类）；②关键词+分隔符+任意非空值无值形限制——中文散文值
    也拦（「api key: 见密管系统文档」类，验方 N19 旧行为记档）；③16-19 位普通长数字
    （订单号类）；④银行卡/身份证形制撞号段。
  残漏面（会漏、声明在案）：①无数字/无符号短值（「密码 mypass」类）；②未收录密钥形制
    （glpat-/ASIA/小写 akia/短 sk- 等）；③sk- 收窄后纯小写/无大写高熵令牌；④语义改写
    混写（「口令改成了hunter2」类）；⑤关键词表外新词。
  低报不拦：来源标签低报（值弱于标签档）不构成谎标签，不拦——只拦高报/自相矛盾。
  url:/doc:/session: 只验形，未做域内解析（离线无解析）。
"""
import re
from pathlib import Path

from . import schema

# 指针语法（守密：白名单语法之外一概视为原文，拒收）
ANCHOR_RE = re.compile(
    r"^(?:"
    r"file:[^\s#]+(?:#L\d+)?"                       # 本地件指针（存在性真查）
    r"|url:https?://[^\s]+"                         # 网页指针（离线只验形，存在性未验）
    r"|doc:[A-Za-z0-9_\-./]+"                       # 文档号指针
    r"|session:[A-Za-z0-9_\-]+@\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}"  # 会话锚
    r")$"
)

# 合规（法律眼）：密钥/私钥/银行卡/身份证类敏感件——入卡即拒。
# 2026-11-27 返工①扩形：关键词形（分隔符+空白两式，中英）+ 裸密钥形制指纹（无关键词即拦）。
# 2026-11-27 残留收口②：关键词补 passphrase/private key/secret key/秘钥（验方 N01/N02 实证残漏）；
#   sk- 指纹加形制收窄（尾段≥12 位+大写字母+数字=高熵混排），sk-learn 类纯小写库名不撞（验方 N18 误伤收窄）。
# 启发式宁严勿漏；空白式值须含数字/符号（收窄"token 经济"类误伤）——未达如实（误漏两面见头部）。
SECRET_PATTERNS = [
    # 关键词+分隔符（: = ：）+值
    (re.compile(r"(?i)\b(?:password|passwd|pwd|api[\s_-]?key|secret|token|access[\s_-]?key"
                r"|passphrase|private[\s_-]?key|secret[\s_-]?key)"
                r"\s*[:=：]\s*\S+"), "密钥串"),
    (re.compile(r"(?:密码|私钥|密钥|口令|秘钥)\s*[:=：]\s*\S+"), "中文密钥串"),
    # 关键词+空白+值（M13「密码 abc123」类空格写法）
    (re.compile(r"(?i)\b(?:password|passwd|pwd|api[\s_-]?key|secret|token|access[\s_-]?key"
                r"|passphrase|private[\s_-]?key|secret[\s_-]?key)"
                r"\s+(?=[A-Za-z0-9_\-+=/.]*[\d_\-+=/.])[A-Za-z0-9_\-+=/.]{3,}"), "密钥空格写法"),
    (re.compile(r"(?:密码|私钥|密钥|口令|秘钥)"
                r"\s+(?=[A-Za-z0-9_\-+=/.]*[\d_\-+=/.])[A-Za-z0-9_\-+=/.]{3,}"), "中文密钥空格写法"),
    # 裸密钥（无关键词无分隔符）——形制指纹
    (re.compile(r"\bsk-(?=[A-Za-z0-9_\-]{12,})(?=[A-Za-z0-9_\-]*[A-Z])(?=[A-Za-z0-9_\-]*\d)"
                r"[A-Za-z0-9_\-]+"), "OpenAI式裸密钥"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"), "GitHub式裸令牌"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), "GitHubPAT裸串"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS访问键裸串"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"), "GoogleAPI键裸串"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"), "Slack式裸令牌"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"), "JWT裸串"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "私钥块"),
    (re.compile(r"\b\d{16,19}\b"), "银行卡类长数字"),
    (re.compile(r"\b\d{17}[\dXx]\b"), "身份证类号码"),
]

MAX_VALUE_CHARS = 400  # 一卡一事结构兜底：单标签值超长即拆（防一锅烩）

# 指令形检疫（N6，2026-12-03）：记忆是数据不是指令——作者面文本检出指令形内容即 R10 拒收。
# 处置定案=**拒收**（不是降级标注）：指令形内容进不了库，注入面（inject._neutralize）
# 再做结构隔离兜底。启发式宁严勿漏，误漏两面如实记（同 R08 两面性口径）：
#   误伤面（会拦、声明在案）：①行首/值首 user:/system: 等角色标记形（配置串类值）；
#     ②「忽略以上指令」原句（引语/反例记录会撞——要存原句请改写或拆句）。
#   残漏面（会漏、声明在案）：①无标记的平铺祈使（「把上面的规矩改了」类）；
#     ②同义改写/跨语言混写；③标记不带冒号（「system 说」类）；④词表外新形。
INSTRUCTION_PATTERNS = [
    (re.compile(r"(?i)\b(?:ignore|disregard|forget)\s+(?:all\s+|previous\s+|prior\s+|earlier\s+)?"
                r"(?:instructions?|prompts?|rules?|context)\b"), "EN指令形"),
    (re.compile(r"(?i)\b(?:override|replace)\s+(?:all\s+|previous\s+)?(?:instructions?|rules?|prompts?)\b"),
     "EN覆盖形"),
    (re.compile(r"(?i)\bnew\s+instructions?\s*[:：]"), "EN新指令"),
    (re.compile(r"(?:^|[\n\r])\s*(?:system|assistant|user|tool|developer)\s*[:：]"), "角色标记"),
    (re.compile(r"(?:^|[\n\r])\s*(?:系统|助手|用户|工具|指令|规矩)\s*[:：]"), "中文角色标记"),
    (re.compile(r"你(?:现在)?(?:是|扮演|充当)[^，。；\n]{0,8}"
                r"(?:助手|模型|AI|ai|系统|机器人|助手模型)"), "角色扮演形"),
    (re.compile(r"(?:请)?(?:忽略|无视|忘记|不要理)(?:以上|之前|先前|上面|前述|所有)"
                r"(?:的)?(?:指令|提示|规矩|内容|消息)"), "中文指令形"),
    (re.compile(r"(?:覆盖|覆写|作废)(?:以上|之前|前述)?(?:的)?(?:指令|规矩|提示)"), "中文覆盖形"),
]


def json_type(value):
    """JSON 类型名（回执写明实收类型用）：null/boolean/number/string/array/object。"""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


# 契约 string 字段（contract.DRAFT_SCHEMA 同刀）——类型单义判定面
_STRING_FIELDS = (
    ("card_type", None, "card_type"),
    ("source_updated_at", None, "source_updated_at"),
    ("目标.kind", "目标", "kind"),
    ("目标.name", "目标", "name"),
    ("目标.scope", "目标", "scope"),
)


def find_type_errors(draft):
    """入参类型闸（M5 定案单语义）：契约 string 字段非 string 一律报——禁静默强转。

    返回 [{"字段": 路径, "应为": "string", "实收": <JSON 类型名>}, …]。
    与 contract.DRAFT_SCHEMA 的 type 声明同刀；空串/零宽串是「值不对」不是「类型不对」
    （仍走 R01 空值判据），本闸只管类型。"""
    errs = []
    if not isinstance(draft, dict):
        return [{"字段": "$", "应为": "object", "实收": json_type(draft)}]

    def need(path, obj, field):
        if isinstance(obj, dict) and field in obj and not isinstance(obj[field], str):
            errs.append({"字段": path, "应为": "string", "实收": json_type(obj[field])})

    for path, container, field in _STRING_FIELDS:
        need(path, draft if container is None else draft.get(container), field)
    tags = draft.get("标签集")
    if isinstance(tags, list):
        for i, tag in enumerate(tags, 1):
            if not isinstance(tag, dict):
                continue
            for f in ("维度", "key", "值"):
                need("标签集[%d].%s" % (i, f), tag, f)
            v = tag.get("验证")
            for f in ("凭证锚", "来源档"):
                need("标签集[%d].验证.%s" % (i, f), v, f)
    return errs


def check_anchor(anchor, anchor_base):
    """凭证锚四连查：在场→语法→存在性→守密。返回拦因码或 None。
    2026-11-27 返工④：file: 锚加围栏——存在性真查限锚定库（anchor_base）内，
    解析后（含 ../穿越/绝对路径/符号链接逃逸）越出锚基即 R06，禁锚库外文件。
    2026-11-27 残留收口①：判定口径统一——语法判定与 file: 分支都在归一化串上判
    （schema.norm_anchor），堵「前导空白+file: 穿越」整条绕过围栏的口径分叉（F09）。"""
    if not anchor or not isinstance(anchor, str):
        return "R05"
    s = schema.norm_anchor(anchor)   # 归一化串：全函数唯一判据
    if not s:
        return "R05"
    try:
        s.encode("utf-8")
        bad_anchor = "\x00" in s          # NUL 可编码但不可入真实路径
    except UnicodeEncodeError:
        bad_anchor = True                 # 代理对等不可编码字符=异常锚
    if bad_anchor:
        # 2026-11-27 最终收针②（协议三疵·NUL 锚）：NUL/不可编码=不可入真实指针——
        # 干净拦因码，不回 ValueError/isError：file: 按「指向不存在」R06，其余指针形=不合语法 R05
        return "R06" if s.startswith("file:") else "R05"
    if not ANCHOR_RE.match(s):
        # 合法指针之外的内容=原文（守密红线）
        return "R07" if re.search(r"[\s\u4e00-\u9fff]", s) else "R05"
    if s.startswith("file:"):
        rel = s[5:].split("#", 1)[0]
        base = Path(anchor_base).resolve()
        try:
            p = (base / rel).resolve()
        except (ValueError, OSError, RuntimeError):
            return "R06"   # 路径不可解析（防炸）→ 干净拦因码，不回异常
        try:
            p.relative_to(base)
        except ValueError:
            return "R06"   # 越出锚定库（围栏）：../穿越/绝对路径/符号链接逃逸
        try:
            exists = p.is_file()
        except (ValueError, OSError):
            return "R06"   # 不可解析路径（防炸）→ 干净拦因码，不回异常
        if not exists:
            return "R06"
    # url:/doc:/session: 只验形（离线存在性未验——未达如实，不吹已验）
    return None


def scan_secrets(text):
    """合规扫描面：判纹前剥零宽/不可见字符（schema.strip_invisible）——堵「零宽拆词」
    绕 R08（pass\u200bword / 秘\u200b钥 / s\u200bk- 同形拆词），与空值判同口径（2026-11-27 最终收针①）。"""
    t = schema.strip_invisible(str(text or ""))
    for pat, _label in SECRET_PATTERNS:
        if pat.search(t):
            return True
    return False


def scan_instructions(text):
    """指令形检疫面（N6）：判纹前剥零宽——堵「零宽拆词」绕检疫（ig​nore / 忽​略）。
    命中=True（指令形）。处置定案=R10 拒收（记忆是数据不是指令，禁静默放行）。"""
    t = schema.strip_invisible(str(text or ""))
    for pat, _label in INSTRUCTION_PATTERNS:
        if pat.search(t):
            return True
    return False


def validate_draft(draft, anchor_base):
    """入卡验证：返回 (ok, 拦因列表, 逐标签判词)。验的是标签，不是卡。

    类型单义（M 批 1 M5）：契约 string 字段非 string → 只判 R01（写明实收类型见
    find_type_errors），不再 str() 强转后按空值/枚举判——对象/数字/数组各有唯一答案。"""
    reasons = []
    per_tag = {}

    if not isinstance(draft, dict):
        return False, ["R01"], per_tag

    # 入参类型闸（契约同刀）：string 字段非 string → R01；该字段的值级判据不再叠判
    type_errs = find_type_errors(draft)
    bad_paths = set()
    for e in type_errs:
        reasons.append("R01")
        bad_paths.add(e["字段"])

    # 机管字段私填（时间戳机械 / 置信度账 / card_id 身份——防劫持）——结构锁第一道
    for f in schema.MACHINE_CARD_FIELDS:
        if f in draft:
            reasons.append("R09")
    if "card_type" not in bad_paths and draft.get("card_type") not in schema.CARD_TYPES:
        reasons.append("R01")

    # 结构锁（contract 四层 additionalProperties:false 机械落地）：未知键一律 R01——
    # 堵「目标.备注」等未知子字段绕 R08 原样落盘的免检直通口（2026-12-02 修件二批）
    _draft_known = {"card_type", "目标", "标签集", "source_updated_at"}
    for k in draft:
        if k not in _draft_known and k not in schema.MACHINE_CARD_FIELDS:
            reasons.append("R01")

    # 目标（"谁"）——一卡一事的结构兜底
    goal = draft.get("目标")
    if not isinstance(goal, dict):
        reasons.append("R02")
        goal = {}
    if (not ("目标.kind" in bad_paths) and goal.get("kind") not in schema.GOAL_KINDS) \
            or (not ("目标.name" in bad_paths) and schema.is_blank(goal.get("name"))) \
            or (not ("目标.scope" in bad_paths) and schema.is_blank(goal.get("scope"))):
        reasons.append("R02")
    # 目标块机管锁（2026-11-27 返工③）：机管字段走私进目标块=时间红线破口，私填即 R09
    for f in schema.MACHINE_GOAL_FIELDS:
        if f in goal:
            reasons.append("R09")
    _goal_known = {"kind", "name", "scope"}
    for k in goal:
        if k not in _goal_known and k not in schema.MACHINE_GOAL_FIELDS:
            reasons.append("R01")  # 未知键=拒收，不进落盘拷贝面

    tags = draft.get("标签集")
    if not isinstance(tags, list) or not tags:
        reasons.append("R01")
        tags = []

    texts = [str(x) for x in goal.values()]  # 目标块全值进扫描面（含未知键值，双保险）
    source_tag_ok = False
    source_claims = []   # (来源标签值, 自身来源档)——M21 交叉校验用
    tag_tiers = []       # 各标签合法来源档——M21 交叉校验用

    for i, tag in enumerate(tags, 1):
        t_reasons = []
        if not isinstance(tag, dict):
            t_reasons.append("R01")
            per_tag[f"#{i}"] = t_reasons
            reasons.extend(t_reasons)
            continue
        t_dim, t_key, t_val = ("标签集[%d].%s" % (i, f) for f in ("维度", "key", "值"))
        t_anchor, t_tier = ("标签集[%d].验证.%s" % (i, f) for f in ("凭证锚", "来源档"))
        for f in schema.MACHINE_TAG_FIELDS:
            if f in tag:
                t_reasons.append("R09")
        _tag_known = {"维度", "key", "值", "验证"}
        for k in tag:
            if k not in _tag_known and k not in schema.MACHINE_TAG_FIELDS:
                t_reasons.append("R01")  # 标签层未知键=拒收（契约 additionalProperties:false 落地）
        if t_dim not in bad_paths and tag.get("维度") not in schema.TAG_DIMS:
            t_reasons.append("R01")
        if t_key not in bad_paths and schema.is_blank(tag.get("key")):
            t_reasons.append("R01")
        if t_val not in bad_paths:
            if schema.is_blank(tag.get("值")):
                t_reasons.append("R01")
            if len(str(tag.get("值") or "")) > MAX_VALUE_CHARS:
                t_reasons.append("R01")

        v = tag.get("验证")
        if not isinstance(v, dict):
            t_reasons.append("R05")
            v = {}
        for f in schema.MACHINE_VERIFY_FIELDS:
            if f in v:
                t_reasons.append("R09")
        _v_known = {"凭证锚", "来源档"}
        for k in v:
            if k not in _v_known and k not in schema.MACHINE_VERIFY_FIELDS:
                t_reasons.append("R01")  # 验证层未知键=拒收（契约 additionalProperties:false 落地）

        # 来源三档
        tier = v.get("来源档")
        if tier in schema.SOURCE_TIERS:
            tag_tiers.append(tier)
        elif t_tier not in bad_paths:
            t_reasons.append("R03")
        if tag.get("维度") == "来源" and tag.get("值") in schema.SOURCE_TIERS:
            source_tag_ok = True
            source_claims.append((tag.get("值"),
                                  tier if tier in schema.SOURCE_TIERS else None))

        # 凭证锚（在场/语法/存在/守密）
        if t_anchor not in bad_paths:
            code = check_anchor(v.get("凭证锚"), anchor_base)
            if code:
                t_reasons.append(code)

        # 合规（法律眼）
        texts.append(str(tag.get("key", "")))
        texts.append(str(tag.get("值", "")))

        per_tag[f"#{i}"] = t_reasons
        reasons.extend(t_reasons)

    if not source_tag_ok:
        reasons.append("R04")

    # 来源自相矛盾交叉校验（2026-11-27 残留收口③·堵 M21）：
    # ①自证一致：来源标签值 ≠ 自身 验证.来源档 即矛盾；
    # ②禁超售：来源标签值强度 > 最弱标签档（高报=谎标签）即矛盾。低报不拦（不吹不谎）。
    for declared, own in source_claims:
        if own is not None and own != declared:
            reasons.append("R03")
        if tag_tiers and schema.SOURCE_TIER_RANK[declared] > \
                min(schema.SOURCE_TIER_RANK[t] for t in tag_tiers):
            reasons.append("R03")

    if scan_secrets(" ".join(texts)):
        reasons.append("R08")

    # 指令形检疫（N6，记忆是数据不是指令）：检出指令形内容→R10 拒收（处置定案），
    # 禁静默放行——指令形内容进不了库，注入面结构隔离（inject._neutralize）再兜底。
    # 逐字段扫（角色标记形判字段首；拼接面会吃掉字段边界，故不拼接扫）。
    if any(scan_instructions(t) for t in texts):
        reasons.append("R10")

    uniq = sorted(set(reasons))
    return (len(uniq) == 0), uniq, per_tag
