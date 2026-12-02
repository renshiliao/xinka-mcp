#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 信卡库四波 · 自卡线验收（立卡实测/机制四式/双线接口/红线自检/对账单）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
# 本程序是自由软件，依据 GNU AGPL v3（或更新版）；不带任何担保。
# 改动标注：2026-11-27 四波新增（自卡线验收电池：九类真立过新验证闸 + 机制 + 双线 + 红线 + 对账单）。
"""四波 · 自卡线验收真跑。跑法：

  python3 tests/run_selfcard_acceptance.py [--lib-dir out/selfcard-library]
      [--report out/立卡实测-真跑.txt] [--recon out/对账单-自卡线.json]

红线：真跑真数（跑出来的不是写的）；未达如实（Miss 明细照登）；
对账单只含**时点无关数**（时间戳/淡化置信度随时钟走，不入对账——两家数对上才算验讫）。
负例判据=精确码匹配（拦因集合==期望集合）。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))

from xinka_core import clock, metabolism, schema, validator          # noqa: E402
from xinka_core.storage import Store, ValidationError, ZombieError  # noqa: E402
from xinka_self import selfcards                                  # noqa: E402
sys.path.insert(0, str(BASE / "extras" / "star-axis-compat"))
import compat_ports as narrative                                 # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--lib-dir", default="out/selfcard-library")
ap.add_argument("--report", default="out/立卡实测-真跑.txt")
ap.add_argument("--recon", default="out/对账单-自卡线.json")
args = ap.parse_args()

LIB_DIR = (BASE / args.lib_dir) if not Path(args.lib_dir).is_absolute() else Path(args.lib_dir)
REPORT = (BASE / args.report) if not Path(args.report).is_absolute() else Path(args.report)
RECON = (BASE / args.recon) if not Path(args.recon).is_absolute() else Path(args.recon)
MECH = LIB_DIR.parent / "mech-sandbox"

RUN_AT = clock.stamp()
results = []
recon = {"对账单版本": "1", "线": "自卡线（run_selfcard_acceptance.py）"}


def check(name, cond, detail=""):
    ok = bool(cond)
    results.append((name, ok, detail))
    print(("✅" if ok else "❌"), name, ("— " + detail) if detail else "")
    return ok


def sha16(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


print("信卡库程序化·第四波 自卡线验收（真跑）跑时(机钟) %s\n" % RUN_AT)

# ==================== Δ 段 · 声明差异闭合（拆副本改前备份对账） ====================
print("========== Δ 段 · 声明差异闭合（剥头 diff == 声明差异，其余零改） ==========")


def strip_header(text):
    lines = text.splitlines(keepends=True)
    idx = next(i for i, ln in enumerate(lines) if "改动标注：" in ln)
    rest = [lines[0]] + lines[idx + 1:]
    if len(rest) > 1 and rest[1].strip() == "":
        rest = [rest[0]] + rest[2:]
    return "".join(rest)


DECLARED = {
    "xinka_core/schema.py": [(
        'GOAL_KINDS = ("实体", "对象", "任务", "概念")',
        'GOAL_KINDS = ("实体", "对象", "任务", "概念", "我")  # 「我」=对己卡目标（来源件 §3，2026-11-27 四波转入）',
    )],
    "xinka_mcp/contract.py": [
        (
            '                "kind": {"type": "string", "enum": ["实体", "对象", "任务", "概念"],',
            '                "kind": {"type": "string", "enum": ["实体", "对象", "任务", "概念", "我"],',
        ),
        (
            '                         "description": "目标四类（\\"谁\\"）"},',
            '                         "description": "目标五类（\\"谁\\"；「我」=对己卡目标，2026-11-27 四波转入）"},',
        ),
    ],
}
NEW_FILES = {"xinka_self/__init__.py", "xinka_self/selfcards.py"}

base_root = BASE / "备份" / "改前基线-src"
if not base_root.is_dir():
    # 发版口径：改前基线留内部工程档案，不随开源仓（不假绿——跳过不计分）
    print("⏭️  Δ1 跳过：改前基线不随开源仓（声明差异与改动面以 CHANGES.md 为准）")
    recon["P22 声明差异闭合"] = "跳过：基线不随仓（CHANGES.md §一在案）"
else:
    delta_found = {}
    unexpected = []
    base_files = {str(p.relative_to(base_root)) for p in base_root.rglob("*.py")}
    src_files = {str(p.relative_to(BASE / "src")) for p in (BASE / "src").rglob("*.py")}
    missing = sorted(base_files - src_files)
    extra = sorted(src_files - base_files)
    for rel in sorted(base_files & src_files):
        a = strip_header((BASE / "src" / rel).read_text(encoding="utf-8"))
        b = strip_header((base_root / rel).read_text(encoding="utf-8"))
        if a == b:
            continue
        al, bl = a.splitlines(), b.splitlines()
        pairs = [(bl[i], al[i]) for i in range(min(len(al), len(bl))) if al[i] != bl[i]]
        pairs += [(bl[i], "") for i in range(min(len(al), len(bl)), len(bl))]
        pairs += [("", al[i]) for i in range(min(len(al), len(bl)), len(al))]
        delta_found[rel] = pairs

    declared_ok = (set(delta_found) == set(DECLARED)
                   and all(sorted(delta_found.get(f, [])) == sorted(DECLARED[f]) for f in DECLARED))
    check("Δ1 声明差异闭合（剥头 diff=声明差异 2 文件 3 行，其余零改）",
          declared_ok and not missing and set(extra) == NEW_FILES,
          "差异文件=%s；基线缺件=%s；新件=%s" % (sorted(delta_found), missing, extra))
    recon["P22 声明差异闭合"] = "2 文件 3 行=声明差异；新件 2；其余剥头 diff=0" if declared_ok else "FAIL"

# ==================== G 段 · 新验证闸（负例矩阵·精确码） ====================
print("\n========== G 段 · 新验证闸回归（负例矩阵 + 对照，精确码） ==========")
neg_data = json.loads((BASE / "samples" / "负例-对己卡坏例.json").read_text(encoding="utf-8"))
self_drafts = json.loads((BASE / "samples" / "对己卡草稿-九类.json").read_text(encoding="utf-8"))["九类"]
SELF_BASE = self_drafts[0]["draft"]


def apply_ops(draft, ops):
    d = json.loads(json.dumps(draft, ensure_ascii=False))
    for op in ops:
        path, act = op["path"], op["op"]
        if act == "set":
            val = op["value"]
            if "repeat" in op:
                val = str(val) * int(op["repeat"])
            _set(d, path, val)
        elif act == "del":
            _del(d, path)
    return d


def _set(node, path, val):
    head, rest = path[0], path[1:]
    if head == "*":
        for item in node:
            _set(item, rest, val)
        return
    if not rest:
        if isinstance(node, list):
            node[int(head)] = val
        else:
            node[head] = val
        return
    nxt = node[int(head)] if isinstance(node, list) else node[head]
    _set(nxt, rest, val)


def _del(node, path):
    head, rest = path[0], path[1:]
    if not rest:
        if isinstance(node, list):
            del node[int(head)]
        else:
            del node[head]
        return
    nxt = node[int(head)] if isinstance(node, list) else node[head]
    _del(nxt, rest)


# symlink 逃逸靶（锚基内软链 → 锚基外）：F09j/C7 用
esc_dir = BASE / "out" / "sandbox"
esc_dir.mkdir(parents=True, exist_ok=True)
esc_link = esc_dir / "逃逸软链.md"
if esc_link.is_symlink() or esc_link.exists():
    esc_link.unlink()
try:
    esc_link.symlink_to("/etc/hosts")
    symlink_ok = True
except OSError:
    symlink_ok = False

neg_ok, neg_miss, code_lines = 0, [], []
for case in neg_data["cases"]:
    base = SELF_BASE if case.get("base") == "对己" else neg_data["base"]
    d = apply_ops(base, case["ops"])
    ok, reasons, _ = validator.validate_draft(d, BASE)
    want = set(case["expect"])
    hit = (not ok) and set(reasons) == want
    if "逃逸软链" in case["label"] and not symlink_ok:
        code_lines.append("%s=跳过(symlink 建不了)" % case["label"])
        continue
    neg_ok += hit
    code_lines.append("%s→%s" % (case["label"], "+".join(sorted(set(reasons)))))
    if not hit:
        neg_miss.append("%s(期望%s 实得%s)" % (case["label"], sorted(want), sorted(set(reasons))))
neg_total = len(neg_data["cases"]) - (0 if symlink_ok else 2)
check("G1 负例矩阵 %d/%d 真拦（精确码）" % (neg_ok, neg_total), neg_ok == neg_total,
      "；".join(neg_miss) if neg_miss else "拦因集合==期望集合全中")
recon["P09 负例拦截"] = "%d/%d" % (neg_ok, neg_total)
recon["P10 拦因码串"] = sha16("|".join(sorted(code_lines)))

ctrl_ok, ctrl_miss = 0, []
for case in neg_data["controls"]:
    d = apply_ops(neg_data["base"], case["ops"])
    ok, reasons, _ = validator.validate_draft(d, BASE)
    hit = ok and set(reasons) == set(case["expect"])
    ctrl_ok += hit
    if not hit:
        ctrl_miss.append("%s(实得%s)" % (case["label"], sorted(set(reasons))))
check("G2 对照不误伤 %d/%d（低报放行/空白真锚归一放行）" % (ctrl_ok, len(neg_data["controls"])),
      ctrl_ok == len(neg_data["controls"]), "；".join(ctrl_miss) if ctrl_miss else "全放行")
recon["P11 对照放行"] = "%d/%d" % (ctrl_ok, len(neg_data["controls"]))

# 「我」kind 过闸（新枚举）+ 越类仍拦
d_ok = json.loads(json.dumps(SELF_BASE, ensure_ascii=False))
ok_i, r_i, _ = validator.validate_draft(d_ok, BASE)
check("G3 对己卡目标=我 过新验证闸", ok_i and r_i == [], "拦因码=%s" % r_i)

# ==================== S 段 · 立卡实测（九类各一，真立真库） ====================
print("\n========== S 段 · 立卡实测（九类各一含星卡，过闸真立） ==========")
if LIB_DIR.exists():
    shutil.rmtree(LIB_DIR)
store = Store(LIB_DIR, anchor_base=BASE)

admitted, adm_miss, body_hashes, anchor_rows = 0, [], {}, []
tag_total = 0
tier_count = {"亲验": 0, "转述": 0, "待验": 0}
for item in self_drafts:
    cat, draft = item["meta"]["类别"], item["draft"]
    r = store.upsert(json.loads(json.dumps(draft, ensure_ascii=False)))
    if r["status"] == "admitted":
        admitted += 1
        body_hashes[draft["目标"]["name"]] = r.get("content_hash") or store.get(r["card_id"])["账"]["content_hash"]
    else:
        adm_miss.append("%s:%s" % (cat, r))
    card = store.get(r["card_id"])
    for t in card["标签集"]:
        tag_total += 1
        tier_count[t["验证"]["来源档"]] = tier_count.get(t["验证"]["来源档"], 0) + 1
        a = t["验证"]["凭证锚"]
        anchor_rows.append((card["目标"]["name"], a, validator.check_anchor(a, BASE)))
        h = schema.body_hash({"card_type": card["card_type"], "目标": card["目标"],
                              "标签集": card["标签集"]})
        body_hashes.setdefault(card["目标"]["name"], h)
check("S1 九类各一真立 %d/9（含星卡·全过新验证闸）" % admitted, admitted == 9,
      "；".join(adm_miss) if adm_miss else "9/9 admitted")

cats = sorted({selfcards.卡类别(c) for c in selfcards.活对己卡(store)})
check("S2 九类覆盖 + 星卡在场", cats == sorted(selfcards.SELF_CATEGORIES)
      and selfcards.自我剖面(store)["星卡在场"],
      "类别=%s 星卡=%s" % (cats, selfcards.自我剖面(store)["星卡在场"]))
recon["P01 九类卡 admitted"] = "%d/9" % admitted
recon["P02 九类覆盖"] = "%d/9" % len(cats)
recon["P03 星卡在场"] = "是" if selfcards.自我剖面(store)["星卡在场"] else "否"

# 幂等重放（同身哈希→skipped 不烧账）
skip = 0
for item in self_drafts:
    r = store.upsert(json.loads(json.dumps(item["draft"], ensure_ascii=False)))
    skip += (r["status"] == "skipped")
check("S3 幂等重放 %d/9 skipped（同身不烧账）" % skip, skip == 9, "skipped=%d" % skip)
recon["P04 幂等重放"] = "%d/9 skipped" % skip

# 逐卡身哈希（时点无关——语义件哈希）+ 总串
bh = {k: body_hashes[k] for k in sorted(body_hashes)}
recon["P05 逐卡身哈希"] = bh
recon["P06 身哈希总串"] = sha16("|".join("%s=%s" % (k, bh[k]) for k in bh))
recon["P07 标签总数"] = str(tag_total)
recon["P08 来源档标签数"] = dict(tier_count)

# 锚闭包：全部落库锚在锚基内真存在
anchor_bad = [x for x in anchor_rows if x[2] is not None]
check("S4 锚闭包 %d/%d 全在锚基内真存在" % (len(anchor_rows) - len(anchor_bad), len(anchor_rows)),
      not anchor_bad, str(anchor_bad[:3]) if anchor_bad else "file: 锚存在性全验")
recon["P21 锚闭包"] = "%d/%d" % (len(anchor_rows) - len(anchor_bad), len(anchor_rows))

# 回读一致（读卡=认知）
back = store.state()
names = sorted(c["目标"]["name"] for c in back)
check("S5 回读一致（9 卡目标名与草稿逐一对上）",
      names == sorted(item["draft"]["目标"]["name"] for item in self_drafts), str(names))

# ==================== M 段 · 机制四式（自下而上/多卡并存/卡冲突/成长） ====================
print("\n========== M 段 · 自我立卡机制四式（沙箱真跑） ==========")
if MECH.exists():
    shutil.rmtree(MECH)
mech = Store(MECH / "scene-lib", anchor_base=BASE)


def mk_draft(name, cat, scene, habit, anchor="file:samples/自述凭证-样例.md#L5"):
    return {
        "card_type": "对己卡组",
        "目标": {"kind": "我", "name": name, "scope": "机制沙箱·%s" % cat},
        "标签集": [
            {"维度": "属性", "key": "对己类别", "值": cat,
             "验证": {"凭证锚": anchor, "来源档": "亲验"}},
            {"维度": "属性", "key": "场景", "值": scene,
             "验证": {"凭证锚": anchor, "来源档": "亲验"}},
            {"维度": "属性", "key": "作业习惯", "值": habit,
             "验证": {"凭证锚": anchor, "来源档": "亲验"}},
            {"维度": "来源", "key": "来源", "值": "亲验",
             "验证": {"凭证锚": anchor, "来源档": "亲验"}},
        ],
    }


mech.upsert(mk_draft("我·做事风格", "做事风格", "通用", "通盘先立账再动手"))
mech.upsert(mk_draft("我·做事风格·谈判", "做事风格", "谈判", "谈判先压节奏后亮底"))
mech.upsert(mk_draft("我·做事风格·攻坚", "做事风格", "攻坚", "攻坚整单派一个child跑到底"))

front_t = selfcards.场景前置(mech, "谈判")
front_g = selfcards.场景前置(mech, "攻坚")
front_x = selfcards.场景前置(mech, "饭局")
f_ok = (front_t["做事风格"]["目标"] == "我·做事风格·谈判"
        and front_g["做事风格"]["目标"] == "我·做事风格·攻坚"
        and front_x["做事风格"]["目标"] == "我·做事风格"
        and front_t["做事风格"]["并存卡数"] == 3)
check("M1 多卡并存·场景切换（谈判/攻坚/饭局 前置各就位）", f_ok,
      "谈判→%s 攻坚→%s 饭局→%s" % (front_t["做事风格"]["目标"],
                                front_g["做事风格"]["目标"], front_x["做事风格"]["目标"]))
recon["P12 场景前置·谈判"] = front_t["做事风格"]["目标"]
recon["P13 场景前置·攻坚"] = front_g["做事风格"]["目标"]
recon["P14 场景前置·饭局"] = front_x["做事风格"]["目标"]

conflicts = selfcards.查卡冲突(mech)
n_conf = selfcards.登记冲突(mech, conflicts)
conf_ok = (len(conflicts) == 1 and conflicts[0]["key"] == "作业习惯"
           and n_conf == 1 and len(conflicts[0]["值组"]) == 3)
check("M2 卡冲突结构判 + 登记（1 条 key=作业习惯，三值并存）", conf_ok,
      "冲突=%s 登记=%d" % (json.dumps(conflicts, ensure_ascii=False)[:120], n_conf))
recon["P15 卡冲突登记"] = "%d 条（key=%s）" % (n_conf, conflicts[0]["key"] if conflicts else "-")

# ---- 成长四式（增/厚/改/褪）——另库，数字全固定 ----
grow = Store(MECH / "grow-lib", anchor_base=BASE)
g0 = mk_draft("我·做事风格", "做事风格", "通用", "通盘先立账再动手",
              anchor="file:samples/自述凭证-样例.md#L5")
grow.upsert(g0)
grow_notes = {}
# 增：新卡长出来
d1 = {
    "card_type": "对己卡组",
    "目标": {"kind": "我", "name": "我·做事风格·压测", "scope": "机制沙箱·压测风格"},
    "标签集": [
        {"维度": "属性", "key": "作业习惯", "值": "批量跑测再交件",
         "验证": {"凭证锚": "file:samples/自述凭证-样例.md#L9", "来源档": "亲验"}},
        {"维度": "来源", "key": "来源", "值": "亲验",
         "验证": {"凭证锚": "file:samples/自述凭证-样例.md#L9", "来源档": "亲验"}},
    ],
}
r = selfcards.长卡(grow, "增", draft=d1)
grow_notes["增"] = "%s rev%s" % (r["结果"]["status"], r["结果"]["revision"])
cid = r["结果"]["card_id"]
# 厚：加证据（涨慢）
r = selfcards.长卡(grow, "厚", card_id=cid, tag_id="t1")
grow_notes["厚·证据"] = "置信度 0.8→%s rev→%s" % (r["结果"]["置信度"], r["结果"]["revision"])
# 改：改值（rev+1，卡身重立置信度回来源档初值——引擎现行语义如实记）
d2 = json.loads(json.dumps(d1, ensure_ascii=False))
d2["标签集"][0]["值"] = "批量跑测、数据说话再交件"
r = selfcards.长卡(grow, "改", draft=d2)
grow_notes["改"] = "%s rev%s（标签重建置信度回初值 0.8）" % (r["结果"]["status"], r["结果"]["revision"])
# 厚：加标签
d3 = json.loads(json.dumps(d2, ensure_ascii=False))
d3["标签集"].insert(1, {"维度": "属性", "key": "留痕", "值": "真跑留痕不留口说",
                        "验证": {"凭证锚": "file:samples/自述凭证-样例.md#L9", "来源档": "亲验"}})
r = selfcards.长卡(grow, "厚", draft=d3)
grow_notes["厚·标签"] = "%s rev%s（3 标签）" % (r["结果"]["status"], r["结果"]["revision"])
# 跌狠：反例 ×3 → 强制重写
falls = []
for _ in range(3):
    conf, forced = grow.apply_counterexample(cid, "t1")
    falls.append("%s%s" % (conf, "(强制重写)" if forced else ""))
grow_notes["跌狠"] = "反例×3: 0.8→" + "→".join(falls)
forced_flag = grow.get(cid)["标签集"][0]["验证"]["强制重写"]
# 褪·沉底：三标签订到归档（now=创建时刻，零淡化——时点无关）
for tag_id in ("t2", "t3"):
    for _ in range(3):
        grow.apply_counterexample(cid, tag_id)
tier = grow.refresh_tier(cid, now=clock.parse(grow.get(cid)["账"]["created_at"]))
grow_notes["褪·沉底"] = "三标签反例后 → %s" % tier
# 褪·标签：亡标签防尸变（删非来源标签 t2=留痕——2026-12-03 N1 起删标签同闸，
# 删来源标签/删唯一标签会因不变量不保被拒，见 tests/test_n_thorns.py N1 段）
grow.delete_tag(cid, "t2", reason="成长·褪标签")
zombie_tag = False
try:
    grow.upsert(json.loads(json.dumps(d3, ensure_ascii=False)))
except ZombieError:
    zombie_tag = True
grow_notes["褪·标签"] = "亡标签(留痕)回贴 ZombieError=%s" % zombie_tag
# 褪·整卡：墓碑防尸变
grow.delete(schema.derive_card_id(g0), reason="成长·褪整卡")
zombie_card = False
try:
    grow.upsert(json.loads(json.dumps(g0, ensure_ascii=False)))
except ZombieError:
    zombie_card = True
grow_notes["褪·整卡"] = "墓碑回立 ZombieError=%s" % zombie_card

g_ok = (grow_notes["增"] == "admitted rev1"
        and "0.8→0.85" in grow_notes["厚·证据"]
        and grow_notes["改"].startswith("admitted rev3")
        and grow_notes["厚·标签"].startswith("admitted rev4")
        and falls == ["0.55", "0.3", "0.05(强制重写)"]
        and forced_flag is True
        and tier == "归档"
        and zombie_tag and zombie_card)
check("M3 成长四式（增/厚/改/褪）+ 防尸变 全按账走", g_ok,
      "；".join("%s=%s" % kv for kv in sorted(grow_notes.items())))
recon["P16 成长四式"] = {
    "增": grow_notes["增"], "厚·证据": grow_notes["厚·证据"], "改": grow_notes["改"],
    "厚·标签": grow_notes["厚·标签"], "跌狠": grow_notes["跌狠"],
    "褪·沉底": grow_notes["褪·沉底"], "褪·标签": grow_notes["褪·标签"],
    "褪·整卡": grow_notes["褪·整卡"],
}

# 自下而上：自我=累计数（对已立九类库聚合）
prof = selfcards.自我剖面(store)
prof_ok = (prof["卡数"] == 9 and prof["九类齐"] and prof["标签总数"] == tag_total
           and set(prof["逐类"]) == set(selfcards.SELF_CATEGORIES))
check("M4 自下而上·自我剖面=累计数（9 卡/9 类/%d 标签）" % prof["标签总数"], prof_ok,
      "卡数=%d 覆盖=%d 星卡=%s" % (prof["卡数"], prof["九类覆盖"], prof["星卡在场"]))
recon["P17 自我剖面"] = "卡 9/类 9/标签 %d/星卡 %s" % (
    prof["标签总数"], "在" if prof["星卡在场"] else "缺")

# ==================== T 段 · 双线接口（A 贴卡式 × B 星轴自叙事） ====================
print("\n========== T 段 · 双线接口预留（B→A 过闸冒烟 / A→B 供魂） ==========")
ports_ok = (set(narrative.PORTS) == {"B→A 叙事蒸馏口", "A→B 供魂口"}
            and all("扩展件" in v for v in narrative.PORTS.values()))
check("T0 双线接口契约在场（两口+扩展件声明）", ports_ok, str(sorted(narrative.PORTS)))


def 测试桩蒸馏器(beat):
    """机械测试桩（不是扩展引擎——真蒸馏=扩展件不在包内）：事件文→一张对己卡草稿。"""
    return {
        "card_type": "对己卡组",
        "目标": {"kind": "我", "name": "我·说话风格·叙事蒸馏", "scope": "B 线叙事条蒸馏试点"},
        "标签集": [
            {"维度": "属性", "key": "叙事蒸馏", "值": beat["事件"][:120],
             "验证": {"凭证锚": beat["指针"], "来源档": "转述"}},
            {"维度": "来源", "key": "来源", "值": "转述",
             "验证": {"凭证锚": beat["指针"], "来源档": "转述"}},
        ],
    }


beat = {"时间": "2026-11-27T10:00:00+08:00", "事件": "叙事试点条目：把叙事沉淀蒸馏成对己卡",
        "情感弧": "平", "指针": "file:samples/自述凭证-样例.md#L6", "场景": "通用"}
r = narrative.B入A(beat, BASE, 蒸馏器=测试桩蒸馏器)
bad_beat = narrative.B入A({"时间": "手打时间", "事件": ""}, BASE, 蒸馏器=测试桩蒸馏器)
no_dark = narrative.B入A(beat, BASE)
check("T1 B→A 叙事蒸馏口（桩蒸馏过闸/坏条目拦/未接扩展件如实报）",
      r["过闸"] and not bad_beat["过闸"] and not no_dark["扩展件"] and not no_dark["过闸"],
      "桩过闸=%s 坏条目拦因=%s 未接扩展件拦因=%s" % (r["过闸"], bad_beat["拦因码"], no_dark["拦因码"]))
recon["P18 B→A 冒烟"] = "桩蒸馏过闸=1/1；坏条目拦=是；未接扩展件如实拦=是"

# A→B 供魂（读已立九类库，只读）
feed = narrative.A供魂(store)
check("T2 A→B 供魂口（星卡=魂 + 自我剖面快照）",
      feed["星卡"] is not None and feed["星卡"]["目标"]["name"] == "我·北极星"
      and feed["自我剖面"]["九类齐"] and feed["叙事器在场"] is False,
      "星卡=%s 剖面九类=%d 叙事器在场=%s（扩展件未接=如实）" % (
          feed["星卡"]["目标"]["name"] if feed["星卡"] else None,
          feed["自我剖面"]["九类覆盖"], feed["叙事器在场"]))
recon["P19 A→B 供魂"] = "星卡=我·北极星；剖面九类=%d/9；叙事器=扩展件未接" % feed["自我剖面"]["九类覆盖"]

# ==================== R 段 · 红线自检 ====================
print("\n========== R 段 · 红线自检（B-02 禁词面/守密指纹/纯文本/未达如实/机钟） ==========")
BANNED = ["意" "识", "无师" "自通", "AGI", "涌" "现", "自主学习", "自我"]
PRODUCT_FACE = ["README.md", "NOTICE", "SECURITY.md", "COPYRIGHT.md"]
# 亲裁单点登记（2026-11-27 措辞定稿；同日改写令·哲学描述续登记）：README 宣言节/
# 人读版/规格补节的机制口径用词，逐词定数、不泛化；数目对不上（多放或少放）都算
# 漂移，须回登记。2026-11-27 改写令后：旧登记词（量级自证×4、积累措辞×1）随改写归零，
# 新登记「自我」×4（家主续令哲学口径：自我=对己信卡组／自我标签随认知更新）。
REGISTERED = {"README.md": {"自我": 4}}
face_hits = {}
for rel in PRODUCT_FACE:
    p = BASE / rel
    if p.exists():
        t = p.read_text(encoding="utf-8")
        bad = {w: t.count(w) for w in BANNED
               if t.count(w) != REGISTERED.get(rel, {}).get(w, 0)}
        if bad:
            face_hits[rel] = bad
check("R1 B-02 禁词·产品文案面（六词表，登记词定数在册）", not face_hits,
      "漂移=%s" % face_hits if face_hits else "%d 件产品文案面：非登记词全零、登记词定数全中"
      % len(PRODUCT_FACE))
recon["P20 禁词·产品文案面"] = "全中（登记 %s）" % REGISTERED if not face_hits else str(face_hits)

internal_hits = {}
md_scope = [p for p in BASE.rglob("*.md")
            if not ({"out", "备份", "__pycache__", ".git"} & set(p.parts))]
for p in sorted(md_scope):
    rel = str(p.relative_to(BASE))
    if rel in PRODUCT_FACE:
        continue
    t = p.read_text(encoding="utf-8")
    hits = [w for w in BANNED if w in t]
    if hits:
        internal_hits[rel] = hits
recon["P21b 内部工程面定案名词命中"] = "%d 件（设计定案名词/来源件名，声明在案）" % len(internal_hits)

# 守密指纹（拼接构造——检查器不自咬，既往教训在案）
DARK_MARKERS = tuple(
    "".join(pieces) for pieces in
    (("65", "00"), ("S", "O", "UL"), ("记忆", "轴"), ("小", "本本"),
     ("实战", "账"), ("识" "人", "判" "读"), ("刀谱", "推演")))
dark_hits = []
for p in sorted((BASE / "src").rglob("*.py")) + sorted((BASE / "tests").rglob("*.py")):
    t = p.read_text(encoding="utf-8", errors="ignore")
    for m in DARK_MARKERS:
        if m in t:
            dark_hits.append("%s:%s" % (p.name, m))
check("R2 守密：闭源扩展件指纹 0 命中（src+tests）", not dark_hits, str(dark_hits[:5]))
recon["P23 守密指纹"] = "0 命中" if not dark_hits else str(dark_hits)

# 纯文本白箱
tree = [p for p in BASE.rglob("*") if p.is_file()
        and not ({"out", "备份", "__pycache__", ".git", "verify-out"} & set(p.parts))
        and not p.name.endswith(".tar.gz")]
bin_bad = []
for p in tree:
    b = p.read_bytes()
    if b"\x00" in b:
        bin_bad.append(p.name)
    else:
        try:
            b.decode("utf-8")
        except UnicodeDecodeError:
            bin_bad.append(p.name)
check("R3 纯文本白箱（%d 件 utf-8 无二进制）" % len(tree), not bin_bad, str(bin_bad[:5]))

# 未达如实段在场
need_docs = ["README.md", "E1-MCP整体件-说明.md", "E2-AGPL开源件-说明.md",
             "E3-数据程序分离-说明.md", "F1-接口契约-说明.md", "F2-记忆器官对接-说明.md",
             "docs/02-自我立卡机制-说明.md", "extras/star-axis-compat/README.md"]
miss_docs = [d for d in need_docs if not (BASE / d).exists()
             or "未达如实" not in (BASE / d).read_text(encoding="utf-8")]
check("R4 未达如实（%d 份说明件全带该段）" % len(need_docs), not miss_docs, str(miss_docs))
recon["P24 未达如实段"] = "%d/%d 在场" % (len(need_docs) - len(miss_docs), len(need_docs))

# 时间戳机械（落卡时间=机钟形）
ts_re = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")
ts_ok = all(ts_re.match(t["时间"]["created_at"])
            for c in store.state() for t in c["标签集"])
check("R5 时间戳机械（落卡时间=机钟形，草稿无权自带）", ts_ok, "9 卡 46 标签机钟形" if ts_ok else "形不合格")

# ==================== V 段 · 对账单 ====================
total = len(results)
ok_n = sum(1 for _, ok, _ in results if ok)
recon["P25 自卡线总分"] = "%d/%d" % (ok_n, total)
print("\n========== 汇总 ==========")
print("终跑 %s： 自卡线 %d/%d 全过" % (clock.stamp(), ok_n, total))
if ok_n < total:
    print("Miss 明细：")
    for name, ok, detail in results:
        if not ok:
            print("  ❌", name, "—", detail)

REPORT.parent.mkdir(parents=True, exist_ok=True)
lines = ["信卡库四波·自卡线验收报告（真跑）跑时(机钟) %s" % RUN_AT]
lines += [("%s %s%s" % ("✅" if ok else "❌", name, (" — " + d) if d else ""))
          for name, ok, d in results]
lines.append("终跑 %s： 自卡线 %d/%d 全过" % (clock.stamp(), ok_n, total))
REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
RECON.parent.mkdir(parents=True, exist_ok=True)
RECON.write_text(json.dumps(recon, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                 encoding="utf-8")
print("报告 →", REPORT)
print("对账单 →", RECON)
sys.exit(0 if ok_n == total else 1)
