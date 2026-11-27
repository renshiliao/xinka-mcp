# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波返工后 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明；逻辑改动见 CHANGES.md，本件逻辑与基线副本一致）；2026-11-27 最终收针（零宽归一收口：提取面 strip/空值判同口径剥零宽（norm_name/split_items/_ok_value/_tail_trim/_clip）——与二波原件同步改、剥头 diff=0 保持），见 最终收针/01-收针报告.md。
"""C1 · 对话提取器（目标识别 → 标签抽取：对象/属性/关系/置信度）+ C2 提取规则内联。

设计文档 C1：真对话 → 标签；C2：提取规则按教材（标签学口径）。
三段工序：parse_turns（切对话） → identify_targets（目标识别） → extract_tags（标签抽取），
产出 = 信卡草稿（信卡标准 v1.0.0 草稿形制：维度/key/值/验证{凭证锚,来源档}），
可直接喂一波 xinka_core.validator + Store.upsert（真跑入卡）。

教材口径（规则出处全文见 C2-提取规则-按教材.md，此处只留规则本体）：
  R-C2-01 一卡一事：值≤400 字符，超长即拆          ← 标签学（前置）+ A1 schema
  R-C2-02 置信度=标签的标签，落位 验证.置信度       ← 标签学（知识点）
  R-C2-03 无锚不贴：每标签必挂对话行号指针          ← 标签方法卡·禁则3
  R-C2-04 置信级≤证据级：提取方未亲验，封顶转述      ← 标签方法卡·五步5 + 标签学·规则2
  R-C2-05 三不写：总评/定型/无锚 一律不提           ← 标签方法卡·一（三不写）
  R-C2-06 合格形态=条件句+大概率行为                ← 标签方法卡·书写公式
  R-C2-07 转述封顶中位：转述/听者复述不进高置信      ← 标签学·规则2
  R-C2-08 对象=属性集：标签落属性维，泛指不立卡      ← 标签学·规则11
  R-C2-09 关系标签=属性维「关系/」键（布面模型连线） ← 标签学·规则8/14
  R-C2-10 时间戳机械：草稿零机管字段（R09 反例）    ← 信卡标准 v1.0.0 §5.5 + B1 判据

纪律：纯文本白箱、零第三方（Python 标准库）；规则改口径先改 RULES 再改代码。
金标（samples/金标-抽验.json）先于提取器首跑落盘——提取器按金标规格造，跑数不回调金标。
"""
import re

from xinka_core import schema

# ============================================================
# C2 · 规则表（机器档执行口径；出处逐条见 C2 文档）
# ============================================================
RULES = {
    "R-C2-01": {"口径": "一卡一事：单标签值 ≤400 字符，超长即拆", "机判": "_clip() 截断+拆分标记"},
    "R-C2-02": {"口径": "置信度=标签的标签，落位验证.置信度，不另立独立账", "机判": "G 段产 维度=置信度 标签；数值由引擎按来源档注入"},
    "R-C2-03": {"口径": "无锚不贴：每条标签挂对话行号指针", "机判": "anchor() 机械生成 file:...#L<行号>，无锚即弃"},
    "R-C2-04": {"口径": "置信级≤证据级：机器提取封顶转述（0.55），亲验只留人审", "机判": "tier_of() 永不返回亲验"},
    "R-C2-05": {"口径": "三不写：总评词/定型句/纯评语 不提", "机判": "FILTER_PATTERNS 拦（T01/T02/T03）"},
    "R-C2-06": {"口径": "合格形态=条件句+大概率行为", "机判": "RE_COND 模式直取整句成标签"},
    "R-C2-07": {"口径": "转述封顶中位：听者复述/推测→待验", "机判": "tier_of() 听者一律待验"},
    "R-C2-08": {"口径": "对象=属性集；泛指（每一/任何/不管/人们）不立卡", "机判": "GENERIC 过滤 + 目标分组建卡"},
    "R-C2-09": {"口径": "关系=属性维『关系/』键，值形如 A—B：描述（布面连线）", "机判": "RE_EQ/RE_MAP/RE_LINK 产 关系/ 前缀标签"},
    "R-C2-10": {"口径": "时间戳机械，草稿零机管字段", "机判": "build_draft() 不产出 tag_id/时间/账/置信度数值"},
}

MAX_VALUE_CHARS = 400   # R-C2-01

# 三不写拦因（R-C2-05）：T01 总评词 / T02 定型句 / T03 纯评语
FILTER_PATTERNS = [
    ("T01", re.compile(r"^(好|坏|好人|坏人|圣人|君子|小人)$")),
    ("T01", re.compile(r"(很|非常|太|挺|真)?(好|坏|厉害|善良|邪恶|完美|伟大)的人")),
    ("T01", re.compile(r"^(很|非常|太|挺|真)(好|坏|厉害|善良|邪恶|完美|伟大)$")),
    ("T02", re.compile(r"就是那种人|天生就是|骨子里就是")),
    ("T03", re.compile(r"^(很|非常|太)?(复杂|简单|困难|容易|不错|一般)$")),
    ("T03", re.compile(r"不需要很|不需要|说不上|不好说")),
    ("T03", re.compile(r"(很|非常|太|挺)[\u4e00-\u9fff]{1,4}$")),
]

# 泛指不立卡（R-C2-08）
GENERIC = {"人", "人们", "大家", "别人", "对方", "自己", "东西", "什么",
           "这", "那", "他", "她", "它", "你们", "我们", "我", "你", "咱"}
GENERIC_PREFIX = re.compile(r"^(每一|任何|所有|那些|这些|这个|那个|这种|那种|"
                            r"一名|一个|一位|一张|一件|一篇|真正的|你|我|他|她|"
                            r"贴|给|对|把|发现|看到)+(都)?")
STOP_COMPL = re.compile(r"^(真|假|这|那|什么|怎样|怎么|一个|一种|属于|可以)")

# ============================================================
# 工具
# ============================================================
CJK = r"\u4e00-\u9fff"
NP = rf"[{CJK}A-Za-z0-9_]+"
SELF_RE = re.compile(r"自己|我|咱")


def anchor(dialogue_path, line_no):
    """R-C2-03：凭证锚只存指针（file:相对路径#L行号），绝不存原文。"""
    return f"file:{dialogue_path}#L{line_no}"


SELF_WORDS = {"我", "咱", "自己", "我们", "咱们"}
FILLERS = ["所以", "其实", "当然", "然后", "总之", "真正", "比如", "例如",
           "每一张", "每一件", "每一个", "每一", "任何", "所有",
           "那些", "这些", "这个", "那个", "这种", "那种",
           "我", "你", "他", "她", "我们", "你们", "咱们", "咱", "自己",
           "贴", "给", "对", "把", "发现", "看到", "张", "个", "位", "条", "都"]
MID_FILLERS = ("这种", "那种", "这个", "那个", "这些", "那些")


def norm_name(cand):
    """候选名规范化：填充词前缀逐个剥 → 中缀泛指截头 → 『就是/是』截头 →
    的字结构取尾 → 自称归讲者/听者 → 泛指/过短/三不写丢弃。"""
    s = schema.strip_invisible(cand or "").strip()
    if not s:
        return None
    has_self = bool(SELF_RE.search(s))
    changed = True
    while changed:                       # 前缀填充词逐个剥（如 比如你对C语言 → C语言）
        changed = False
        for f in FILLERS:
            if s.startswith(f) and len(s) > len(f):
                s = s[len(f):]
                changed = True
    for mid in MID_FILLERS:              # 中缀泛指结构（洗脑这种事情 → 洗脑）
        if mid in s:
            s = s.split(mid)[0]
    for sep in ("就是", "是"):            # 映射链左截头（印象就是标签集加更新史 → 印象）
        if sep in s:
            s = s.split(sep)[0]
    if "的" in s:                        # 的字结构取尾（一个人的印象 → 印象）
        s = s.rsplit("的", 1)[-1]
    s = re.sub(r"都$", "", s)
    if not s:
        return "__SPEAKER__" if has_self else None
    if s in SELF_WORDS:
        return "__SPEAKER__"
    if len(s) < 2 or s in GENERIC or STOP_COMPL.match(s):
        return None
    for _code, pat in FILTER_PATTERNS:
        if pat.match(s):
            return None
    return s


def split_items(text):
    return [s for s in (schema.strip_invisible(x).strip()
                        for x in re.split(r"[、，,；;]", text or "")) if s]


def _tail_trim(s):
    return re.sub(r"(等等|等|之类|什么的)$", "", schema.strip_invisible(s or "").strip())


# ============================================================
# ① 切对话（真对话输入）
# ============================================================
TURN_RE = re.compile(r"^\[(讲者|听者)\|(TURN-\d+)\]\s*(.*)$")


def parse_turns(text):
    """把对话摘录切成 turn 表：[{turn, speaker, text, line}]（line=行号=锚点）。"""
    turns = []
    for i, raw in enumerate(text.splitlines(), 1):
        m = TURN_RE.match(raw.strip())
        if m:
            turns.append({"speaker": m.group(1), "turn": m.group(2),
                          "text": m.group(3).strip(), "line": i})
    return turns


# ============================================================
# ② 目标识别（R-C2-08）
# ============================================================
RE_LIST = re.compile(rf"(?:比如|例如|像)({NP})(?=[、，。；：])")              # 比如X、
RE_LABEL_OWNER = re.compile(rf"({NP}?)的(?:标签|信卡)")                      # X的标签
RE_IS = re.compile(rf"这就是({NP})")                                         # 这就是X
RE_TOPIC = re.compile(rf"({NP}?)[，,](?:是|就是)({NP})")                     # X，是Y
RE_MAP = re.compile(rf"({NP})(?:是|就是|对上了|对应|相当于|等于)({NP})(?=[，。；])")  # X是Y，
RE_COMPL = re.compile(rf"(?:是|就是)([{CJK}]{{2,8}})(?=[，。；])")            # 是X（补语目标）
RE_EQ2 = re.compile(rf"({NP})\s*[=＝]\s*({NP})")                             # X=Y

TYPE_RULES = [
    ("人", re.compile(r"人$|老板|朋友|同事|客户|老师|家人|^[一-龥]{2,3}$")),
    ("知识", re.compile(r"学$|知识|逻辑|C语言|标签学|心理学|模型$")),
    ("工具", re.compile(r"心网|信卡|标签库|参数库|引擎|库$|目录$")),
    ("物", re.compile(r"布$|名字|物品|产品|节点")),
    ("事", re.compile(r"印象$|标签$|洗脑|修正|派单|激活|预测|熟络|轴$|圈$|点$")),
]
KIND_MAP = {"人": "实体", "物": "对象", "事": "对象", "知识": "概念", "工具": "对象"}


def type_of(name):
    for t, pat in TYPE_RULES:
        if pat.search(name):
            return t
    return "事"


def identify_targets(turns):
    """目标识别：比如X / X的标签（属有者）/ 这就是X / X，是Y / X是Y（映射链左+短右）/
    是X（补语）/ X=Y / 自称；泛指与三不写候选不立卡。返回 (targets, focus)。"""
    found = {}
    focus = None

    def add(cand, turn, via):
        nonlocal focus
        name = norm_name(cand)
        if not name:
            return
        if name == "__SPEAKER__":
            name = turn["speaker"]
        t = found.setdefault(name, {"name": name, "type": type_of(name),
                                    "turns": [], "line": turn["line"], "via": set()})
        if turn["turn"] not in t["turns"]:
            t["turns"].append(turn["turn"])
        t["via"].add(via)
        focus = name

    for turn in turns:
        text = turn["text"]
        for m in RE_LIST.finditer(text):
            if "的" not in m.group(1) and not SELF_RE.search(m.group(1)):
                add(m.group(1), turn, "比如")
        for m in RE_LABEL_OWNER.finditer(text):
            add(m.group(1), turn, "X的标签")
        for m in RE_IS.finditer(text):
            add(m.group(1), turn, "这就是")
        for m in RE_TOPIC.finditer(text):
            add(m.group(1), turn, "话题句")
        for m in RE_MAP.finditer(text):
            add(m.group(1), turn, "映射链左")
            if len(m.group(2)) <= 4:
                add(m.group(2), turn, "映射链右")
        for m in RE_COMPL.finditer(text):
            add(m.group(1), turn, "补语")
        for m in RE_EQ2.finditer(text):
            add(m.group(1), turn, "等式左")
            if len(m.group(2)) <= 4:
                add(m.group(2), turn, "等式右")
        if SELF_RE.search(text):
            add("__SPEAKER__", turn, "自称")

    for t in found.values():
        t["kind"] = KIND_MAP[t["type"]]
        t["via"] = sorted(t["via"])
    return found, focus


# ============================================================
# ③ 标签抽取：属性 / 关系 / 置信度
# ============================================================
RE_COND = re.compile(rf"凡([^，。；]{{2,20}})时[，,]\s*大概率([^。；]{{2,24}})")   # R-C2-06
RE_LIST_ATTR = re.compile(rf"(?:的标签|标签)[是：:]\s*([^。；]{{2,80}})")
RE_QUANT = re.compile(r"([一二三四五六七八九十两\d]+[万亿千百十]?[张条个])")     # 规模属性
RE_CONF = re.compile(r"([低高])置信")                                            # 置信度抽取
RE_CONF_CUE = re.compile(r"假设级|可能|大概率|似乎|不是什么.*都是真的|可以预测")
RE_LINK = re.compile(rf"({NP})(?:牵动|连[到着])(?:着)?(其他)?({NP})")           # R-C2-09
RE_SELF_TAG = re.compile(r"(?:给自己贴标签|自贴|给自己立卡)[，,]?\s*(?:比如)?([^。；]+)")
CLAUSE_CUES = re.compile(r"是|有|会|能|等于|可以|都|越|需要|不|多到")
SENT_SPLIT = re.compile(r"[。；！？]")
FINE_SPLIT = re.compile(r"[。；！？，、]")


def tier_of(speaker, text):
    """R-C2-04/07：置信级≤证据级。机器提取永不产亲验；
    讲者直陈→转述（封顶中位 0.55）；听者复述/推测/明示不确定→待验（0.3）。"""
    if speaker == "听者" or RE_CONF_CUE.search(text):
        return "待验"
    return "转述"


def _ok_value(v):
    """三不写过滤（R-C2-05）。返回 (是否合格, 拦因码)。"""
    v = re.sub(r"[。！？；，、]+$", "", schema.strip_invisible(v or "").strip())
    if not v:
        return False, "T03"
    for code, pat in FILTER_PATTERNS:
        if pat.search(v):
            return False, code
    return True, None


def _clip(v):
    """R-C2-01：值≤400 字符，超长截断并标记拆分。"""
    v = schema.strip_invisible(v).strip()
    if len(v) > MAX_VALUE_CHARS:
        return v[:MAX_VALUE_CHARS], True
    return v, False


def _seg_ok(seg, name, speaker, targets):
    """句段合格判：含目标名（自称段归讲者/听者）+ 有谓语线索 + 最长名优先。"""
    if len(seg) < 4 or not CLAUSE_CUES.search(seg):
        return False
    in_seg = (name in seg) or (name == speaker and bool(SELF_RE.search(seg)))
    if not in_seg:
        return False
    longer = [o for o in targets if o != name and name in o and o in seg]
    return not longer


def extract_tags(turn, targets, focus, dialogue_path):
    """单轮标签抽取。返回 (tags, dropped)。
    tags: [{维度,key,值,验证:{凭证锚,来源档},_target,_turn}]（_ 前缀=内部记账，入卡前剥）。"""
    text, line = turn["text"], turn["line"]
    speaker = turn["speaker"]
    tier = tier_of(speaker, text)
    anchor_ptr = anchor(dialogue_path, line)
    tags, dropped = [], []
    seen = set()

    def emit(dim, key, value, target, note_tier=None):
        if not target or target not in targets:
            return
        ok, why = _ok_value(value)
        if not ok:
            dropped.append({"turn": turn["turn"], "值": value, "拦因": why, "规则": "R-C2-05"})
            return
        value, clipped = _clip(value)
        sig = (dim, key, value, target)
        if sig in seen:
            return
        seen.add(sig)
        tags.append({"维度": dim, "key": key, "值": value,
                     "验证": {"凭证锚": anchor_ptr, "来源档": note_tier or tier},
                     "_target": target, "_turn": turn["turn"], "_clipped": clipped})

    # 本轮在场目标（点名的优先，否则会话焦点承接——跨轮共指）
    named = [n for n in targets if n in text or
             (n == speaker and SELF_RE.search(text))]
    local = named or ([focus] if focus in targets else [])

    # A. 条件句+大概率行为（R-C2-06 合格形态，整句成标签）
    for m in RE_COND.finditer(text):
        tgt = local[0] if local else focus
        emit("属性", "条件行为", f"凡{m.group(1)}时，大概率{m.group(2)}", tgt)

    # B. 列举属性（"贴X的标签：A、B、C" / "标签：…"）
    for m in RE_LIST_ATTR.finditer(text):
        tgt = local[0] if local else focus
        for item in split_items(m.group(1)):
            emit("属性", "印象", _tail_trim(item), tgt)

    # B2. 自我贴标内容（"给自己贴标签，比如发现自己的天赋、…"）→ 讲者属性
    for m in RE_SELF_TAG.finditer(text):
        for item in split_items(m.group(1)):
            item = _tail_trim(item)
            if item:
                emit("属性", "自贴", item, speaker)

    # C. 等式/映射链（X就是Y / X=Y / X对上了Y）→ 定义属性 + 关系边（R-C2-09）
    eq_pairs = list(RE_EQ2.finditer(text)) + list(RE_MAP.finditer(text))
    for m in eq_pairs:
        a, b = m.group(1), m.group(2)
        for side in (a, b):
            nn = norm_name(side)
            tgt = nn if nn in targets else (local[0] if local else focus)
            emit("属性", "定义", f"{a}={b}", tgt)
            emit("属性", "关系/等价", f"{a}—{b}：等价映射（映射链）", tgt)

    # D. 谓语属性：整句（。；！？切）全收 + 细句（含逗号切）取最长 1 条；
    #    最长目标名优先（"知识标签"在场时短名"标签"让位，防子串串台）
    for name in local:
        sent_segs = [s.strip() for s in SENT_SPLIT.split(text)]
        fine_segs = [s.strip() for s in FINE_SPLIT.split(text)]
        picked = [s for s in sent_segs if _seg_ok(s, name, speaker, targets)]
        fine_cand = sorted({s for s in fine_segs if _seg_ok(s, name, speaker, targets)},
                           key=lambda s: (-len(s), s))
        picked.extend(fine_cand[:1])
        for seg in picked:
            emit("属性", "表现", seg[:80], name)

    # E. 规模属性（两万张/两千条 → 数量事实）
    for m in RE_QUANT.finditer(text):
        tgt = local[0] if local else focus
        seg = [s for s in SENT_SPLIT.split(text) if m.group(1) in s]
        emit("属性", "规模", _tail_trim(seg[0][:80] if seg else m.group(1)), tgt)

    # F. 关系抽取（布面连线：X牵动Y / X连Y，R-C2-09）
    for m in RE_LINK.finditer(text):
        a, b = m.group(1), (m.group(3) or "其他标签")
        nn = norm_name(a)
        tgt = nn if nn in targets else (local[0] if local else focus)
        seg = [s for s in SENT_SPLIT.split(text) if m.group(0) in s]
        emit("属性", "关系/牵动", f"{a}—{b}：{(seg[0][:50] if seg else '牵动成网')}", tgt)

    # G. 置信度抽取（R-C2-02：置信度=标签的标签，单列 维度=置信度 标签）
    for m in RE_CONF.finditer(text):
        tgt = local[0] if local else focus
        seg = [s for s in FINE_SPLIT.split(text) if m.group(0) in s]
        strength = "低置信" if m.group(1) == "低" else "高置信"
        basis = "说出来的（言辞线索）" if "说出来的" in text else (
            "行为核出来的" if "行为核" in text else "未标依据")
        emit("置信度", f"置信度/{strength}",
             f"{strength}：{(seg[0][:60] if seg else '')}（依据：{basis}）", tgt, note_tier="待验")
    if RE_CONF_CUE.search(text) and "置信" not in text:
        tgt = local[0] if local else focus
        seg = [s for s in SENT_SPLIT.split(text) if RE_CONF_CUE.search(s)]
        emit("置信度", "置信度/不确定标注", f"待验：{(seg[0][:60] if seg else text[:60])}",
             tgt, note_tier="待验")

    return tags, dropped


# ============================================================
# ④ 组卡（草稿形制：零机管字段，R-C2-10）
# ============================================================
def build_drafts(targets, tags, dialogue_path):
    """按目标分组出信卡草稿。机器档一律对象卡（世界印象）；
    课卡/刀谱卡/坑账卡改类留人审（未达如实）。每卡必带 来源 标签（B1 R04）。"""
    by_target = {}
    for t in tags:
        by_target.setdefault(t["_target"], []).append(t)

    drafts = []
    for name, ttags in sorted(by_target.items()):
        meta = targets.get(name, {"kind": "概念", "type": "事"})
        line = ttags[0]["验证"]["凭证锚"].rsplit("#L", 1)[-1]
        body = [{"维度": t["维度"], "key": t["key"], "值": t["值"],
                 "验证": {"凭证锚": t["验证"]["凭证锚"],
                          "来源档": t["验证"]["来源档"]}} for t in ttags]
        tiers = {t["验证"]["来源档"] for t in ttags}
        src_tier = "待验" if "待验" in tiers else "转述"
        body.append({"维度": "来源", "key": "来源", "值": src_tier,
                     "验证": {"凭证锚": ttags[0]["验证"]["凭证锚"], "来源档": src_tier}})
        drafts.append({
            "card_type": "对象卡",
            "目标": {"kind": meta.get("kind", "概念"), "name": name,
                     "scope": f"对话蒸馏目标（{meta.get('type','事')}类，锚 {dialogue_path}#L{line}）"},
            "标签集": body,
        })
    return drafts


def distill(text, dialogue_path):
    """C1 总口：真对话进 → 目标/标签/草稿/拦账 全套出（D 波蒸馏原料）。"""
    turns = parse_turns(text)
    targets, focus = identify_targets(turns)
    tags, dropped = [], []
    for turn in turns:
        tt, dd = extract_tags(turn, targets, focus, dialogue_path)
        tags.extend(tt)
        dropped.extend(dd)
    drafts = build_drafts(targets, tags, dialogue_path)
    return {"turns": turns, "targets": targets, "tags": tags,
            "dropped": dropped, "drafts": drafts}
