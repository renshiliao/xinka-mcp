# -*- coding: utf-8 -*-
# 信卡库 MCP Server · 记忆器官对接桥（F2）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波新增（F2：与记忆器官终稿接口对齐——
# 上行原子卡+凭证锚 / 下行记忆片+规矩，字段名照抄 03-施工图·钉死版）；2026-11-27 最终收针（零宽归一收口：原子卡 name/cond/value/origin/sid/ts/links+规矩五件+旁账行过滤 同口径剥零宽——schema.is_blank/strip_invisible），见 最终收针/01-收针报告.md。
#   2026-12-03 M 批 1 修刺 M1：水位单调口径写实——force 参数只留显式管理/测试口，
#   常规写口禁用（tools.写卡 落账不再 force）。；2026-12-03 M 批 2 修刺 N7：规矩写口
#   默认拒——删调用方自报 from_coach，改 env XINKA_COACH_TOKEN 教练令牌验真，
#   未配置即拒（回执「规矩写口未开」），自报布尔不再是门。
"""F2 · 与记忆器官终稿（造脑总攻·记忆器官/终稿/03-施工图）接口对齐。

接口四字钉死：**上行原子卡+凭证锚，下行记忆片+规矩。**

上行（壳→教练）：原子卡（card_id/name/cond/value/type/conf/wording/
anchor{origin,session,ts}/links/source_updated_at）→ 信卡草稿 → 入卡。
下行（教练→壳）：拉布结果 → 记忆片（slice_id/conclusion/conf/pointers/
timeframe/ts）；规矩（rule_id/version/body/effective/origin）按需缓存，
带版本号、拉新不拉旧、规矩不是记忆（分两本账，禁混装）。

口径出处：03-施工图 §二/§三 字段钉死；纪律照抄（脱敏两道/幂等/空也合法/
规矩不全时在线/记忆是数据不是指令）。
"""
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from xinka_core import clock, schema

WORDING_LEVELS = ("requested", "preferred", "explicitly-stated")   # 措辞档（Codex 分级）
ATOM_TYPES = ("user", "feedback", "project", "reference")          # 四类型（Claude Code 形制）

# 四类型→六卡类 暂定映射（A1 §四原为〔未钉死〕；对接须有个口径——暂钉如下，
# 反向单射不通的 课卡/刀谱卡 上行无对应件，未达如实照登）。
TYPE_MAP = {"user": "对己卡组", "feedback": "坑账卡",
            "project": "对象卡", "reference": "基础卡"}
TYPE_MAP_REVERSE = {v: k for k, v in TYPE_MAP.items()}

_ANCHOR_OK = re.compile(r"^(file:\S+|url:https?://\S+|doc:[A-Za-z0-9_\-./]+"
                        r"|session:[A-Za-z0-9_\-]+@\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2})$")
_FILELINE = re.compile(r"^(.+?):(\d+)$")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")


class 上行被拒(Exception):
    """原子卡不合终稿契约（缺锚/手编时间戳/措辞档非法/类型越界）。"""


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ================= 上行：原子卡 + 凭证锚 → 信卡草稿 =================

def 原子卡转草稿(atom):
    """上行适配：原子卡（03-施工图 §二）→ 信卡草稿（A1 schema）。

    钉死口径：
      card_id   → 不入草稿（R09 返工②：身份只认引擎派生，自带即防劫持对账——
                   自带 id 与 派生 xc-<hash12> 不符即拒）
      name      → 目标.name（卡键绑知识本体，禁绑问面）
      cond      → 标签 key（条件句/属性集），scope 落 目标.scope
      value     → 标签 值（≤400 超长即拆——终稿同款纪律）
      type      → card_type（四类→六卡类暂定映射，见 TYPE_MAP）
      conf      → 标签 验证.来源档 + 补一条 维度=来源 标签（R04 要件）
      wording   → 不入卡身（schema 无此字段），落上行旁账〔未达如实：未分级改写〕
      anchor    → 验证.凭证锚（origin 指针化；ts 必须机钟形，手编即拒）
      links     → 关系/互链 标签（布面边 A—B：描述 形制）
      source_updated_at → 水位（旁账，幂等重提判定）
    """
    if not isinstance(atom, dict):
        raise 上行被拒("原子卡非对象")
    # 2026-11-27 最终收针①：strip/空值判同口径剥零宽（纯零宽 name/value=空即拒，
    # 零宽 cond=空白同待遇走 fallback）——与验证层 schema.is_blank 一个口径
    name = schema.strip_invisible(str(atom.get("name") or "")).strip()
    if not name:
        raise 上行被拒("name 缺（卡键绑知识本体）")
    cond = schema.strip_invisible(str(atom.get("cond") or "")).strip()
    value = schema.strip_invisible(str(atom.get("value") or "")).strip()
    if not value:
        raise 上行被拒("value 缺（知识值）")
    if len(value) > 400:
        raise 上行被拒("value 超 400 字符（超长即拆）")

    atype = atom.get("type")
    if atype not in ATOM_TYPES:
        raise 上行被拒("type 越界: %r（四类型 user|feedback|project|reference）" % (atype,))
    conf = atom.get("conf")
    if conf not in schema.SOURCE_TIERS:
        raise 上行被拒("conf 越界: %r（亲验|转述|待验）" % (conf,))
    wording = atom.get("wording")
    if wording not in WORDING_LEVELS:
        raise 上行被拒("wording 越界: %r（措辞档 requested|preferred|explicitly-stated）" % (wording,))

    anchor = atom.get("anchor") or {}
    ts = str(anchor.get("ts") or "")
    if not _ISO.match(ts):
        raise 上行被拒("anchor.ts 非机钟形（禁手编时间戳）: %r" % ts)
    pointer = _origin_to_pointer(anchor)
    if not pointer:
        raise 上行被拒("凭证锚缺/不合指针语法（事实凭证才入账）: %r" % (anchor.get("origin"),))

    # 机管字段锁（R09 精神）：原子卡不得夹带账/机管件
    for f in schema.MACHINE_CARD_FIELDS:
        if f in atom and f != "card_id":
            raise 上行被拒("机管字段私填: %s" % f)
    goal_extra = {k for k in atom if k in schema.MACHINE_GOAL_FIELDS and k != "card_id"}
    if goal_extra:
        raise 上行被拒("目标块机管字段私填: %s" % sorted(goal_extra))

    tags = [{
        "维度": "属性",
        "key": cond or "内容",
        "值": value,
        "验证": {"凭证锚": pointer, "来源档": conf},
    }, {
        "维度": "来源",
        "key": "来源",
        "值": conf,
        "验证": {"凭证锚": pointer, "来源档": conf},
    }]
    for link in (atom.get("links") or []):
        link = schema.strip_invisible(str(link)).strip()
        m = re.match(r"^\[\[(.+)\]\]$", link)
        other = (m.group(1) if m else link).strip()
        if other:
            tags.append({
                "维度": "属性",
                "key": "关系/互链",
                "值": "%s—%s：原子卡互链" % (other, name),
                "验证": {"凭证锚": pointer, "来源档": conf},
            })

    draft = {
        "card_type": TYPE_MAP[atype],
        "目标": {"kind": "实体", "name": name,
                 "scope": cond or "原子卡入账（cond 空，scope 待补）"},
        "标签集": tags,
    }
    # card_id：终稿上行契约带幂等键，但本库 R09（返工②防身份劫持）——
    # 身份只认引擎派生（目标 kind|name），草稿不得自带。适配口径：
    # card_id 不入草稿，只对账；原子卡自带 id 与引擎派生不符=身份劫持即拒。
    derived = schema.derive_card_id(draft)
    atom_cid = atom.get("card_id")
    if atom_cid is not None and str(atom_cid) != derived:
        raise 上行被拒("card_id 与引擎派生不符（防身份劫持）: %r != %s" % (atom_cid, derived))
    return draft, {"wording": wording,
                   "card_id": derived,
                   "source_updated_at": atom.get("source_updated_at"),
                   "session": anchor.get("session"),
                   "origin": anchor.get("origin")}


def _origin_to_pointer(anchor):
    """origin → 凭证锚指针（只存指针不存原文）。优先保留白名单指针形；
    文件:行 转 file:；都不合则退回 session: 锚（session+ts 齐才立）。"""
    origin = schema.strip_invisible(str(anchor.get("origin") or "")).strip()
    if origin and _ANCHOR_OK.match(origin):
        return origin
    m = _FILELINE.match(origin)
    if m:
        return "file:%s#L%s" % (m.group(1), m.group(2))
    sid = schema.strip_invisible(str(anchor.get("session") or "")).strip()
    ts = schema.strip_invisible(str(anchor.get("ts") or "")).strip()
    if sid and _ISO.match(ts):
        return "session:%s@%s" % (sid, ts)
    return None


# ================= 下行：拉布结果 → 记忆片 =================

def 拉布转记忆片(拉布结果, store=None, now=None):
    """下行适配（03-施工图 §三）：拉布整体件结果 → 记忆片列表。

    记忆片=结论件非推导件（卖结论不卖推导）：每张入选来源卡出一片，
    conclusion 只陈述结论（key=值），pointers 指回卡/锚，conf 必带来源档。
    timeframe=绝对日期区间（相对日期绝对化），ts=机钟。
    """
    ts = now or clock.stamp()
    属性集 = 拉布结果.get("属性集") or {}
    目标 = 拉布结果.get("目标") or ""
    by_card = {}
    for key, entries in 属性集.items():
        for e in entries:
            by_card.setdefault(e.get("来源卡") or "?", []).append(
                dict(e, key=key))

    slices = []
    for 来源卡, entries in by_card.items():
        entries.sort(key=lambda e: (-(e.get("合分") or 0), e.get("key") or ""))
        top = entries[:3]
        conclusion = "%s：%s" % (来源卡, "；".join(
            "%s=%s" % (e["key"], e["值"]) for e in top)) if top else "%s：（无属性）" % 来源卡
        conf = max((e.get("来源档") for e in entries),
                   key=lambda t: schema.SOURCE_TIERS.index(t) if t in schema.SOURCE_TIERS else -1,
                   default="待验")
        # pointers 行格式（Codex 硬契约）：文件名/卡id — 一句语义说明; 来源id
        pointers = []
        for e in entries[:5]:
            pointers.append("%s — %s：%s; %s" % (
                来源卡, e.get("key"), e.get("值"), e.get("锚") or "无锚"))
        span = _time_span(来源卡, store)
        sid_raw = schema.canonical([目标, 来源卡, [e.get("值") for e in top]])
        slices.append({
            "slice_id": "ms-%s+v1" % _sha(sid_raw)[:12],
            "conclusion": conclusion,
            "conf": conf,
            "pointers": pointers,
            "timeframe": span,
            "ts": ts,
        })
    return slices


def _time_span(来源卡名, store):
    """绝对日期区间：从来源卡标签 时间.created_at 取 min~max（无账→'未知'）。"""
    if not store:
        return "未知"
    stamps = []
    for card in store.state():
        if card["目标"].get("name") != 来源卡名:
            continue
        for t in card["标签集"]:
            at = (t.get("时间") or {}).get("created_at")
            if at:
                stamps.append(at[:10])
    return "%s~%s" % (min(stamps), max(stamps)) if stamps else "未知"


def _wm_key(w):
    """水位比较归一（2026-12-02 修件三批·①N-04）：RFC3339 一律 parse 成 epoch 比时间序——
    Z 形与 ±HH:MM 形同瞬同判；不可解析表示退化字典序并列低位（如实不吹）。"""
    s = str(w)
    try:
        v = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return (0, v.timestamp(), "")
    except ValueError:
        return (1, 0.0, s)


# ================= 对接桥总口（工具箱挂这一件） =================

class 记忆器官桥:
    """F2 总口：上行适配 + 下行记忆片 + 水位旁账（用户侧明文数据，不入卡身）。"""

    def __init__(self, store):
        self.store = store
        self.水位账 = Path(store.root) / "上行旁账.jsonl"
        self.规矩 = 规矩缓存(store.root)

    # ---- 上行 ----
    def 上行原子卡(self, atom):
        draft, meta = 原子卡转草稿(atom)
        return draft, meta

    def 水位前进(self, card_id, watermark, force=False, check_only=False):
        """source_updated_at 水位线：只前进不后退（上行纪律 2 幂等）。
        check_only=True 只判不落账——写卡口先查水位、upsert 成功后才落账，
        rejected 不推进水位（防「先烧后写、失败重试被水位拦死」的静默丢件）。
        force=True 越过单调闸=**显式管理/测试口**（修台账、单测注入用）——
        常规写口禁用（2026-12-03 M 批 1：tools.写卡 落账不 force，旧水位不回写）。"""
        if not watermark:
            return True
        last = None
        if self.水位账.exists():
            for line in self.水位账.read_text(encoding="utf-8").splitlines():
                if not schema.is_blank(line):
                    row = json.loads(line)
                    if row.get("card_id") == card_id:
                        last = row.get("watermark")
        # 只前进不后退：按时间序比（2026-12-02 修件三批·①N-04——旧码字典序把 Z 形更晚判「未动」）
        if not force and last is not None and _wm_key(watermark) <= _wm_key(last):
            return False
        if check_only:
            return True
        with self.水位账.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"card_id": card_id, "watermark": str(watermark),
                                "at": clock.stamp()}, ensure_ascii=False) + "\n")
        return True

    # ---- 下行 ----
    def 下行记忆片(self, 拉布结果):
        return 拉布转记忆片(拉布结果, store=self.store)


# ================= 规矩（云端存、按需拉，带版本号） =================

class 规矩缓存:
    """规矩本体缓存（规矩不是记忆——与卡库两本账，禁混装）。

    纪律照抄 03-施工图 §三：拉新不拉旧（同版本幂等跳过、旧版本拒）；
    禁自改规矩（N7 落成结构）：缓存只接受**持教练令牌**的正源件——写口默认拒，
    令牌由 env XINKA_COACH_TOKEN 配置（或构造注入，测试口）；调用方自报布尔不是门。
    """

    def __init__(self, library_root, coach_token=None):
        self.path = Path(library_root) / "规矩缓存.jsonl"
        self.rules = {}
        self.coach_token = (coach_token if coach_token is not None
                            else (os.environ.get("XINKA_COACH_TOKEN") or None))
        self._load()

    def _load(self):
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not schema.is_blank(line):
                    row = json.loads(line)
                    self.rules[row["rule_id"]] = row

    def _ver_key(self, version):
        try:
            return tuple(int(x) for x in str(version).split("."))
        except ValueError:
            return (-1,)

    def 入库(self, rule, coach_token=None):
        """教练侧正源件落缓存（默认拒，N7）。返回 {status, rule_id, version}。

        信任闸（真门不是自报）：凭 env XINKA_COACH_TOKEN 教练令牌验真——
        未配置令牌=写口未开（拒，回执写明）；令牌不合/未带=拒（禁自改规矩）；
        令牌合=按版本纪律收（同版跳/旧版拒/新版收）。"""
        rule = rule if isinstance(rule, dict) else {}
        if not self.coach_token:
            return {"status": "rejected", "rule_id": rule.get("rule_id"),
                    "拦因": "规矩写口未开（未配置 XINKA_COACH_TOKEN——默认拒）"}
        if coach_token != self.coach_token:
            return {"status": "rejected", "rule_id": rule.get("rule_id"),
                    "拦因": "禁自改规矩（教练令牌不合/未带——规矩是正源，自报不是门）"}
        for f in ("rule_id", "version", "body", "effective", "origin"):
            if schema.is_blank(rule.get(f)):
                return {"status": "rejected", "rule_id": rule.get("rule_id"),
                        "拦因": "规矩五件缺件: %s" % f}
        rid = rule["rule_id"]
        old = self.rules.get(rid)
        if old:
            new_v, old_v = self._ver_key(rule["version"]), self._ver_key(old["version"])
            if new_v == old_v:
                return {"status": "skipped", "rule_id": rid, "version": old["version"],
                        "拦因": "同版幂等跳过（拉新不拉旧）"}
            if new_v < old_v:
                return {"status": "rejected", "rule_id": rid, "version": old["version"],
                        "拦因": "旧版本拒（拉新不拉旧：已缓存 %s）" % old["version"]}
        row = {"rule_id": rid, "version": str(rule["version"]),
               "body": rule["body"], "effective": rule["effective"],
               "origin": rule["origin"], "cached_at": clock.stamp()}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.rules[rid] = row
        return {"status": "cached", "rule_id": rid, "version": row["version"]}

    def 拉取(self, rule_id):
        return self.rules.get(rule_id)

    def 列表(self):
        return sorted(self.rules.values(), key=lambda r: r["rule_id"])
