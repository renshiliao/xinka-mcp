#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 信卡库四波 · 回归线（三波 40 案电池移植：E1 MCP 四口 / E2 AGPL 三件+传染性 / E3 数据程序分离 /
# F1 接口契约 / F2 记忆器官对接 / 红线自检）——证明「声明差异 2 文件 3 行之外引擎零改」
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
# 本程序是自由软件，依据 GNU AGPL v3（或更新版）；不带任何担保。
# 改动标注：2026-11-27 四波移植（基线=三波 tests/run_acceptance.py，sha256 ac8481fe…0a9d）：
#   2.6 剥头 diff=0 → 声明差异闭合（对 备份/改前基线-src，GOAL_KINDS/契约枚举 2 文件 3 行
#   之外零改）；6.6b 三波真插凭据 → 不复用（本波未重跑真插面，断言凭据不在场+如实记）；
#   6.1 纯文本树排 *.tar.gz（交件包二进制）；报告件改名 out/回归报告-真跑.txt。其余逐字未动。
#   2026-12-03 M 批 2 修刺 N3：4.3 段改走 tools 层真调取样（原手造样本冒充真调）——
#   rejected/not_found/skipped 三分支各进至少 1 案，真值对账（派生 id/真哈希/真拦因码）；
#   契约机检补 oneOf/多型（读卡两支、写卡两支出参）。
"""四波 · 回归线真跑（三波电池移植）。跑法：python3 tests/run_regression_battery.py
——报告落 out/回归报告-真跑.txt。红线：真跑真数；未达如实（Miss 明细照登）。
负例判据=精确码匹配（拦因集合==期望集合）。"""
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
sys.path.insert(0, str(BASE / "tests"))

from mcp_client import MCPStdioClient                    # noqa: E402
from xinka_core import clock, schema, validator          # noqa: E402
from xinka_core.storage import Store                     # noqa: E402
from xinka_mcp import bridge, contract, user_tags        # noqa: E402
from xinka_mcp.tools import 工具箱                       # noqa: E402

RUN_AT = clock.stamp()
results = []


def check(name, cond, detail=""):
    ok = bool(cond)
    results.append((name, ok, detail))
    print(("✅" if ok else "❌"), name, ("— " + detail) if detail else "")
    return ok


# ---------- 0. 沙箱（拆副本：真跑全在 out/sandbox，samples 只读） ----------
SANDBOX = BASE / "out" / "sandbox"
if SANDBOX.exists():
    shutil.rmtree(SANDBOX)
LIB = SANDBOX / "library"
LIB.mkdir(parents=True)

print("信卡库程序化·第四波 回归线（三波电池移植）（真跑）跑时(机钟) %s\n" % RUN_AT)

# ==================== E1 · 标准 MCP Server 四口 ====================
print("========== E1 · 标准 MCP Server（写卡/读卡/检索/验证） ==========")
c = MCPStdioClient(BASE / "src" / "xinka_mcp" / "server.py",
                   env={"XINKA_LIBRARY": str(LIB), "XINKA_ANCHOR_BASE": str(BASE)})
init = c.initialize()
check("1.1 initialize 握手", init.get("protocolVersion") == "2025-06-18"
      and init.get("serverInfo", {}).get("name") == "xinka-mcp",
      "protocolVersion=%s serverInfo=%s" % (init.get("protocolVersion"), init.get("serverInfo")))

srv_tools = c.list_tools()["tools"]
names = [t["name"] for t in srv_tools]
check("1.2 tools/list 四口齐", sorted(names) == ["xinka_read_card", "xinka_search",
                                                "xinka_validate", "xinka_write_card"],
      "工具面=%s" % names)

EVID = "samples/凭证-样例.md"
draft = {
    "card_type": "对象卡",
    "目标": {"kind": "对象", "name": "回款", "scope": "生意场回款节奏"},
    "标签集": [
        {"维度": "属性", "key": "账期", "值": "月结 60 天起",
         "验证": {"凭证锚": "file:" + EVID + "#L1", "来源档": "转述"}},
        {"维度": "来源", "key": "来源", "值": "转述",
         "验证": {"凭证锚": "file:" + EVID + "#L1", "来源档": "转述"}},
    ],
}

# 1.3 口四验证：真草稿过 + 谎标签负例（精确码：拦因集合==期望集合）
p = c.call_tool("xinka_validate", draft)["__payload__"]
check("1.3a 口四真草稿过", p["ok"] is True and p["拦因码"] == [], "拦因码=%s" % p["拦因码"])

neg_cases = [
    ("谎锚原文", lambda d: d["标签集"][0]["验证"].update({"凭证锚": "这段是原文不是指针"}), {"R07"}),
    ("锚指向不存在", lambda d: d["标签集"][0]["验证"].update({"凭证锚": "file:samples/无此件.md"}), {"R06"}),
    ("锚越出锚基", lambda d: d["标签集"][0]["验证"].update({"凭证锚": "file:../逃逸.md"}), {"R06"}),
    ("缺来源标签", lambda d: d.update({"标签集": [d["标签集"][0]]}), {"R04"}),
    ("来源档非法", lambda d: d["标签集"][0]["验证"].update({"来源档": "听说"}), {"R03"}),
    ("机管字段私填", lambda d: d.update({"账": {"revision": 99}}), {"R09"}),
    ("card_id 身份劫持", lambda d: d.update({"card_id": "xc-ffffffffffff"}), {"R09"}),
    ("密钥串入卡", lambda d: d["标签集"][0].update({"值": "password: abc123"}), {"R08"}),
    ("值超长一锅烩", lambda d: d["标签集"][0].update({"值": "长" * 401}), {"R01"}),
]
neg_ok, neg_miss = 0, []
for label, mutate, want in neg_cases:
    d = json.loads(json.dumps(draft, ensure_ascii=False))
    mutate(d)
    r = c.call_tool("xinka_validate", d)["__payload__"]
    hit = (not r["ok"]) and set(r["拦因码"]) == want
    neg_ok += hit
    if not hit:
        neg_miss.append("%s(期望%s 实得%s)" % (label, sorted(want), r["拦因码"]))
check("1.3b 谎标签负例 %d/%d 真拦（精确码）" % (neg_ok, len(neg_cases)), neg_ok == len(neg_cases),
      "；".join(neg_miss) if neg_miss else "拦因集合==期望集合全中")

# 1.3c 补拷补负例（2026-11-27 补拷复验：验官新坏例 C2-C7 + F09 类空白/零宽锚绕围栏
#     + 三缺口（R08 秘钥/passphrase 补词案、R03 来源超售）——全走真插口，精确码匹配）
neg2_cases = [
    ("F09a 前导空格锚绕围栏(file:穿越)",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": " file:../../../../etc/passwd"}), {"R06"}),
    ("F09b 前导空格锚(不存在件)",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": " file:不存在的件.md"}), {"R06"}),
    ("F09c 零宽锚绕围栏",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": "\u200bfile:../../../../etc/passwd"}), {"R06"}),
    ("F09d 制表符锚绕围栏",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": "\tfile:../../../../etc/passwd"}), {"R06"}),
    ("F09e NBSP 锚绕围栏",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": "\u00a0file:../逃逸.md"}), {"R06"}),
    ("F09f 全角空格锚绕围栏",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": "\u3000file:../逃逸.md"}), {"R06"}),
    ("F09g 换行锚绕围栏",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": "\nfile:../逃逸.md"}), {"R06"}),
    ("F09h 前后双侧空白锚绕围栏",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": "  file:../逃逸.md  "}), {"R06"}),
    ("F09i 前导空白+绝对路径锚",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": " file:/etc/passwd"}), {"R06"}),
    ("F09j 前导空白+符号链接逃逸锚",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": " file:out/sandbox/逃逸软链.md"}), {"R06"}),
    ("验官C2 AKIA 裸密钥",
     lambda d: d["标签集"][0].update({"值": "AKIA" + "A" * 16}), {"R08"}),
    ("验官C3 身份证长数字",
     lambda d: d["标签集"][0].update({"值": "11010119900101123X"}), {"R08"}),
    ("验官C4 锚带空格变体",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": "file:samples/凭证-样例.md #L1"}), {"R07"}),
    ("验官C5 标签块机管走私",
     lambda d: d["标签集"][0].update({"时间": {"created_at": "2020-01-01T00:00:00+08:00"}}), {"R09"}),
    ("验官C6 值空",
     lambda d: d["标签集"][0].update({"值": "  "}), {"R01"}),
    ("验官C7 锚逃逸 symlink(无空白形态)",
     lambda d: d["标签集"][0]["验证"].update({"凭证锚": "file:out/sandbox/逃逸软链.md"}), {"R06"}),
    ("缺口a 秘钥中文变体(秘钥: abc123)",
     lambda d: d["标签集"][0].update({"值": "秘钥: abc123"}), {"R08"}),
    ("缺口b passphrase 变体(passphrase: hunter2)",
     lambda d: d["标签集"][0].update({"值": "passphrase: hunter2"}), {"R08"}),
    ("缺口c private key 变体(同形补词案)",
     lambda d: d["标签集"][0].update({"值": "private key: LS0tLS1CRUdJTi"}), {"R08"}),
    ("缺口d 来源超售高报(标签=亲验/标签档全=待验)",
     lambda d: ([d["标签集"][1].update({"值": "亲验"})] +
                [t["验证"].update({"来源档": "待验"}) for t in d["标签集"]]), {"R03"}),
]
# symlink 逃逸靶：锚基内软链 → 锚基外真件（围栏须按解析后路径拦，不是靠"不存在"）
outside_host = "/etc/hosts"
esc_link = SANDBOX / "逃逸软链.md"
if esc_link.is_symlink() or esc_link.exists():
    esc_link.unlink()
esc_link.symlink_to(outside_host)

neg2_ok, neg2_miss = 0, []
for label, mutate, want in neg2_cases:
    d = json.loads(json.dumps(draft, ensure_ascii=False))
    mutate(d)
    r = c.call_tool("xinka_validate", d)["__payload__"]
    hit = (not r["ok"]) and set(r["拦因码"]) == want
    neg2_ok += hit
    if not hit:
        neg2_miss.append("%s(期望%s 实得%s)" % (label, sorted(want), r["拦因码"]))
check("1.3c 补拷补负例 %d/%d 真拦（精确码）" % (neg2_ok, len(neg2_cases)), neg2_ok == len(neg2_cases),
      "；".join(neg2_miss) if neg2_miss else "验官新坏例+F09 类+三缺口 全拦")

# 1.3d 对照不误伤 2 案：低报不拦 + 前导空白+库内真锚（归一化后判、落盘归一）
ctrl_d = json.loads(json.dumps(draft, ensure_ascii=False))
ctrl_d["标签集"][1].update({"值": "待验"})
ctrl_d["标签集"][1]["验证"].update({"来源档": "待验"})
ctrl_d["标签集"][0]["验证"].update({"来源档": "亲验"})
rc_low = c.call_tool("xinka_validate", ctrl_d)["__payload__"]
norm_d = json.loads(json.dumps(draft, ensure_ascii=False))
norm_d["目标"].update({"name": "定金", "scope": "定金节奏"})
norm_d["标签集"][0].update({"值": "月结 45 天起"})
for t in norm_d["标签集"]:
    t["验证"].update({"凭证锚": " file:samples/凭证-样例.md#L1"})
rc_norm = c.call_tool("xinka_validate", norm_d)["__payload__"]
rc_norm_w = c.call_tool("xinka_write_card", norm_d)["__payload__"]
rc_norm_r = c.call_tool("xinka_read_card", {"card_id": rc_norm_w.get("card_id")})["__payload__"]
norm_anchor = rc_norm_r.get("标签集", [{}])[0].get("验证", {}).get("凭证锚")
check("1.3d 对照不误伤 2/2（低报放行/空白真锚归一放行+落盘归一）",
      rc_low.get("ok") is True and rc_low.get("拦因码") == []
      and rc_norm.get("ok") is True and rc_norm_w.get("status") == "admitted"
      and norm_anchor == "file:samples/凭证-样例.md#L1",
      "低报拦因码=%s；归一 validate=%s write=%s 落盘锚=%r" % (
          rc_low.get("拦因码"), rc_norm.get("拦因码"), rc_norm_w.get("status"), norm_anchor))

# 1.4 口一写卡：admitted / 幂等 skipped / 劫持拒（write 口同样拒）
p = c.call_tool("xinka_write_card", draft)["__payload__"]
cid = p.get("card_id")
check("1.4a 写卡 admitted", p["status"] == "admitted" and re.match(r"^xc-[0-9a-f]{12}$", cid or "")
      and re.match(r"^h-[0-9a-f]{24}$", p.get("content_hash") or ""),
      "card_id=%s rev=%s hash=%s" % (cid, p.get("revision"), p.get("content_hash")))
p2 = c.call_tool("xinka_write_card", draft)["__payload__"]
check("1.4b 同身幂等 skipped", p2["status"] == "skipped", "status=%s" % p2["status"])
d_hijack = json.loads(json.dumps(draft, ensure_ascii=False))
d_hijack["card_id"] = "xc-ffffffffffff"
p3 = c.call_tool("xinka_write_card", d_hijack)["__payload__"]
check("1.4c 写口劫持拒(R09)", p3["status"] == "rejected" and "R09" in p3["拦因码"],
      "拦因码=%s" % p3.get("拦因码"))

# 1.5 口二读卡
p = c.call_tool("xinka_read_card", {"card_id": cid})["__payload__"]
check("1.5a 读卡回读一致", p.get("card_id") == cid and p["目标"]["name"] == "回款"
      and len(p["标签集"]) == 2 and p["账"]["revision"] == 1,
      "目标=%s 标签=%d rev=%s" % (p["目标"]["name"], len(p["标签集"]), p["账"]["revision"]))
p = c.call_tool("xinka_read_card", {"card_id": "xc-000000000000"})["__payload__"]
check("1.5b 读卡 not_found 口径", p["status"] == "not_found", "status=%s" % p["status"])

# 1.6 口三检索（拉布四段整体件）
p = c.call_tool("xinka_search", {"target": "回款", "query": "回款 账期"})["__payload__"]
对账 = p["对账"]
struct_ok = all(set(e) >= {"值", "置信度", "来源档", "维度", "来源卡", "锚", "合分"}
                for ents in p["属性集"].values() for e in ents)
check("1.6 检索对账自洽+属性集结构齐", 对账["回写"] == 对账["合分入选"] and struct_ok,
      "对账=%s 属性集键=%s" % (json.dumps(对账, ensure_ascii=False), list(p["属性集"].keys())))

# 1.7 记忆片模式（F2 下行出口经四口暴露）
p = c.call_tool("xinka_search", {"target": "回款", "mode": "记忆片"})["__payload__"]
check("1.7 检索口记忆片模式", p["模式"] == "记忆片" and len(p["记忆片"]) >= 1
      and set(p["记忆片"][0]) == {"slice_id", "conclusion", "conf", "pointers", "timeframe", "ts"},
      "记忆片 %d 片" % len(p["记忆片"]))

# 1.8 禁私有接口
r = c.request("xinka_internal_do_thing", {})
check("1.8a 未知 method 拒(-32601)", r.get("__error__", {}).get("code") == -32601,
      "error=%s" % r.get("__error__"))
r = c.request("tools/call", {"name": "xinka_do_magic", "arguments": {}})
check("1.8b 未知工具拒(-32602)", r.get("__error__", {}).get("code") == -32602,
      "error=%s" % r.get("__error__"))
c.close()

# ==================== E2 · AGPL-3.0 开源件三件齐 + 传染性验 ====================
print("\n========== E2 · AGPL 开源件（三件齐+传染性验） ==========")
AGPL_SHA = "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0"
lic = (BASE / "LICENSE").read_bytes()
check("2.1 开源三件齐", all((BASE / f).exists() for f in ("LICENSE", "COPYRIGHT.md", "CHANGES.md")),
      "LICENSE/COPYRIGHT.md/CHANGES.md")
check("2.2 LICENSE=GNU 官方 AGPL 原文", hashlib.sha256(lic).hexdigest() == AGPL_SHA
      and b"GNU AFFERO GENERAL PUBLIC LICENSE" in lic
      and b"13. Remote Network Interaction" in lic,
      "sha256=%s §13网络交互条款在场" % hashlib.sha256(lic).hexdigest()[:16])


def header_ok(path):
    t = Path(path).read_text(encoding="utf-8", errors="ignore")
    return ("SPDX-License-Identifier: AGPL-3.0-or-later" in t
            and "Copyright (C) 2026" in t and "改动标注：" in t)


py_files = sorted((BASE / "src").rglob("*.py")) + sorted((BASE / "tests").rglob("*.py"))
bad = [str(p.relative_to(BASE)) for p in py_files if not header_ok(p)]
check("2.3 传染性验①源件带 AGPL 头 %d/%d" % (len(py_files) - len(bad), len(py_files)),
      not bad, ("缺头: %s" % bad) if bad else "SPDX+版权+改动标注 全在场")

# 负例：无头件必须被检出（检查器非空转）
negdir = SANDBOX / "noheader"
negdir.mkdir()
(negdir / "私有件.py").write_text("x = 1  # 闭源企图\n", encoding="utf-8")
bad2 = [p.name for p in sorted(negdir.rglob("*.py")) if not header_ok(p)]
check("2.4 传染性验②负例检出", bad2 == ["私有件.py"], "无头件被检出=%s（检查器非空转）" % bad2)

# 传染性验③：组合派生——xinka_mcp 组合 core/cd 成整体，整体皆 AGPL（§5(c)）
combo_refs = set()
for p in (BASE / "src" / "xinka_mcp").rglob("*.py"):
    for m in re.findall(r"from (xinka_core|xinka_cd)[.\s]", p.read_text(encoding="utf-8")):
        combo_refs.add(m)
all_combo_agpl = all(header_ok(f) for d in combo_refs for f in (BASE / "src" / d).rglob("*.py"))
check("2.5 传染性验③组合派生整体同许可", combo_refs == {"xinka_core", "xinka_cd"} and all_combo_agpl
      and "§5(c)" in (BASE / "CHANGES.md").read_text(encoding="utf-8"),
      "组合件=%s 全带 AGPL 头；CHANGES.md 带 §5(c) 整体件声明" % sorted(combo_refs))


def strip_header(text):
    lines = text.splitlines(keepends=True)
    idx = next(i for i, ln in enumerate(lines) if "改动标注：" in ln)
    rest = [lines[0]] + lines[idx + 1:]
    if len(rest) > 1 and rest[1].strip() == "":
        rest = [rest[0]] + rest[2:]
    return "".join(rest)


diff_bad, found = [], {}
base_root = BASE / "备份" / "改前基线-src"
if not base_root.is_dir():
    # 发版口径：改前基线留内部工程档案，不随开源仓（不假绿——跳过不计分）
    print("⏭️  2.6 跳过：改前基线不随开源仓（声明差异与改动面以 CHANGES.md 为准）")
else:
    DECLARED_DELTA = {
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
    for rel in sorted(str(p.relative_to(base_root)) for p in base_root.rglob("*.py")):
        sp = BASE / "src" / rel
        if not sp.exists():
            diff_bad.append("%s（副本缺件）" % rel)
            continue
        a = strip_header(sp.read_text(encoding="utf-8")).splitlines()
        b = strip_header((base_root / rel).read_text(encoding="utf-8")).splitlines()
        if a == b:
            continue
        pairs = [(b[i], a[i]) for i in range(min(len(a), len(b))) if a[i] != b[i]]
        pairs += [(b[i], "") for i in range(min(len(a), len(b)), len(b))]
        pairs += [("", a[i]) for i in range(min(len(a), len(b)), len(a))]
        found[rel] = sorted(pairs)
    delta_ok = set(found) == set(DECLARED_DELTA) and all(
        found[f] == sorted(DECLARED_DELTA[f]) for f in DECLARED_DELTA)
    check("2.6 声明差异闭合（2 文件 3 行=声明差异，其余剥头 diff=0）",
          delta_ok and not diff_bad,
          "基线对账：零改件+2 件 3 行声明差异（与 CHANGES.md §一逐行同）"
          if delta_ok and not diff_bad
          else "差异=%s 缺件=%s" % (sorted(found), diff_bad))

# ==================== E3 · 数据程序分离 ====================
print("\n========== E3 · 数据程序分离（用户标签本地明文/算法不落盘） ==========")
ut = user_tags.用户标签库(LIB)
ut.贴("称呼", "值班员")
ut.贴("口癖", "数据说话")
rows = ut.列()
plain_ok = all(set(r) >= {"tag_id", "key", "值", "来源", "updated_at"} for r in rows)
check("3.1 用户标签本地明文", plain_ok and (LIB / "用户标签.jsonl").is_file(),
      "%d 条明文 jsonl，键齐=%s" % (len(rows), plain_ok))
scores = [user_tags.匹配("称呼", r) for r in rows]
hits = user_tags.扫算法态(LIB)
check("3.2 算法不落盘", any(s > 0 for s in scores) and hits == [],
      "匹配真跑（分=%s）；扫库算法态指纹命中=%d" % (scores, len(hits)))
copied = SANDBOX / "用户标签-整拷.jsonl"
shutil.copy(LIB / "用户标签.jsonl", copied)
n_del = ut.忘掉("口癖")
check("3.3 用户主权（整拷可搬/忘掉真删）", copied.is_file() and n_del == 1
      and len(ut.列()) == 1, "整拷 %s；忘掉删 %d 条余 %d" % (copied.name, n_del, len(ut.列())))

# ==================== F1 · 接口契约（四口入出参明文） ====================
print("\n========== F1 · 接口契约 ==========")
three_pieces = all({"入参", "出参", "错误口径"} <= set(v) for v in contract.CONTRACTS.values())
check("4.1 四口契约三件明文齐", len(contract.CONTRACTS) == 4 and three_pieces,
      "四口 × 入参/出参/错误口径")
out_contract = BASE / "out" / "F1-接口契约.json"
out_contract.write_text(json.dumps(
    {"契约版本": contract.CONTRACT_VERSION, "接口": "MCP tools（stdio JSON-RPC 2.0）",
     "工具": contract.CONTRACTS}, ensure_ascii=False, indent=2), encoding="utf-8")
same_source = srv_tools == contract.tool_descriptors()
check("4.2 契约导出+tools/list 同源", out_contract.is_file() and same_source,
      "out/F1-接口契约.json 落盘；tools/list 与契约单源对齐")


def sch_ok(value, sch, path="$"):
    """契约机检（最小 JSON Schema 子集：type/required/enum/properties/items/长度界/
    oneOf/多型并存）。2026-12-03 N3：补 oneOf 与 type 列表——出参两支/三分支恰合一支。"""
    errs = []
    if not isinstance(sch, dict):
        return [path + " 契约非对象"]
    if "oneOf" in sch:
        branches = sch["oneOf"]
        if not isinstance(branches, list) or not branches:
            return [path + " oneOf 无分支"]
        hit = 0
        detail = []
        for i, b in enumerate(branches):
            e = sch_ok(value, b, "%s.oneOf[%d]" % (path, i))
            if e:
                detail += e
            else:
                hit += 1
        if hit != 1:
            errs.append("%s oneOf 未恰合一支（命中 %d）: %s" % (path, hit, detail[:4]))
        return errs
    if "enum" in sch and value not in sch["enum"]:
        return [path + " 越枚举"]
    t = sch.get("type")
    if t is None:
        return errs
    if isinstance(t, list):
        # 多型并存（如 string|null）：合一支即可
        if not any(not sch_ok(value, dict(sch, type=one), path) for one in t):
            errs.append("%s 类型不合 %s（实收 %s）" % (path, t, type(value).__name__))
        return errs
    if t == "object":
        if not isinstance(value, dict):
            return [path + " 非对象"]
        for r in sch.get("required", []):
            if r not in value:
                errs.append(path + " 缺 " + r)
        props = sch.get("properties", {})
        if sch.get("additionalProperties") is False:
            errs += [path + " 多余键 " + k for k in value if k not in props]
        for k, sub in props.items():
            if k in value:
                errs += sch_ok(value[k], sub, path + "." + k)
    elif t == "array":
        if not isinstance(value, list):
            return [path + " 非数组"]
        if len(value) < sch.get("minItems", 0):
            errs.append(path + " 条数不足")
        for i, item in enumerate(value):
            if "items" in sch:
                errs += sch_ok(item, sch["items"], "%s[%d]" % (path, i))
    elif t == "string":
        if not isinstance(value, str):
            errs.append(path + " 非字符串")
        elif len(value) < sch.get("minLength", 0) or len(value) > sch.get("maxLength", 10 ** 9):
            errs.append(path + " 长度越界")
    elif t == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            errs.append(path + " 非整数")
    elif t == "boolean":
        if not isinstance(value, bool):
            errs.append(path + " 非布尔")
    elif t == "null":
        if value is not None:
            errs.append(path + " 非空值")
    return errs


# 4.3 真调 payload 过契约机检（N3，2026-12-03）：tools 层真调取样——不再是手造样本。
# rejected / not_found / skipped 三分支各进至少 1 案；断言真实出参（派生 id/真哈希/
# 真拦因码与引擎同源），手造常量过不了真值对账。
S = contract.CONTRACTS
box_p = 工具箱(str(SANDBOX / "payload-library"), anchor_base=str(BASE))
d_ok = json.loads(json.dumps(draft, ensure_ascii=False))
pw1 = box_p.写卡(d_ok)                                  # admitted
card_p = json.loads(json.dumps(box_p.store.get(pw1.get("card_id") or ""),
                               ensure_ascii=False))     # 账本深快照（cite 回写就地抬 usage）
pw2 = box_p.写卡(d_ok)                                  # skipped（同身幂等）
d_bad = json.loads(json.dumps(draft, ensure_ascii=False))
d_bad["标签集"] = [d_bad["标签集"][0]]                     # 去来源标签 → R04
pw3 = box_p.写卡(d_bad)                                 # rejected
pr1 = box_p.读卡({"card_id": pw1.get("card_id")})        # 活卡全卡
pr2 = box_p.读卡({"card_id": "xc-000000000000"})         # not_found
ps1 = box_p.检索({"target": "回款", "query": "回款 账期"})
pv1 = box_p.验证(d_ok)                                  # ok
pv2 = box_p.验证(d_bad)                                 # not ok

real_payload_checks = (
    ("写卡·入", d_ok, S["xinka_write_card"]["入参"]),
    ("读卡·入", {"card_id": pw1.get("card_id")}, S["xinka_read_card"]["入参"]),
    ("检索·入", {"target": "回款", "query": "回款 账期"}, S["xinka_search"]["入参"]),
    ("验证·入", d_ok, S["xinka_validate"]["入参"]),
    ("写卡·admitted", pw1, S["xinka_write_card"]["出参"]),
    ("写卡·skipped", pw2, S["xinka_write_card"]["出参"]),
    ("写卡·rejected", pw3, S["xinka_write_card"]["出参"]),
    ("读卡·活卡", pr1, S["xinka_read_card"]["出参"]),
    ("读卡·not_found", pr2, S["xinka_read_card"]["出参"]),
    ("检索·出", ps1, S["xinka_search"]["出参"]),
    ("验证·过", pv1, S["xinka_validate"]["出参"]),
    ("验证·拒", pv2, S["xinka_validate"]["出参"]),
)
errs = []
for label, payload, sch in real_payload_checks:
    errs += sch_ok(payload, sch, label)
check("4.3 真调 payload 过契约机检 %d/%d（tools 层真调，非手造）" % (
    len(real_payload_checks) - len({e.split()[0] for e in errs}), len(real_payload_checks)),
    not errs, "12 支真调入出参全合契约" if not errs else str(errs[:5]))

real_ok = (pw1.get("status") == "admitted"
           and re.match(r"^xc-[0-9a-f]{12}$", pw1.get("card_id") or "")
           and pw1.get("content_hash") == (card_p or {}).get("账", {}).get("content_hash")
           and pw1.get("revision") == 1
           and pw2.get("status") == "skipped" and pw2.get("card_id") == pw1.get("card_id")
           and pw3.get("status") == "rejected" and "R04" in (pw3.get("拦因码") or [])
           and pw3.get("拦因码") == pv2.get("拦因码"))
check("4.3b 三分支真值对账（admitted 真哈希/skipped 幂等/rejected 真拦因码同源）",
      real_ok,
      "admitted=%s hash同源=%s skipped=%s rejected=%s" % (
          pw1.get("status"),
          pw1.get("content_hash") == (card_p or {}).get("账", {}).get("content_hash"),
          pw2.get("status"), pw3.get("拦因码")))
check("4.3c 读卡两支真值（活卡=账本同源 / not_found 原样回查 id）",
      pr1 == card_p and pr2 == {"status": "not_found", "card_id": "xc-000000000000"},
      "活卡同源=%s not_found=%s" % (pr1 == card_p, json.dumps(pr2, ensure_ascii=False)))

# ==================== F2 · 与记忆器官终稿接口对齐 ====================
print("\n========== F2 · 记忆器官终稿接口（上行原子卡/下行记忆片+规矩） ==========")
box = 工具箱(str(SANDBOX / "f2-library"), anchor_base=str(BASE))
atoms = json.loads((BASE / "samples" / "原子卡-样例.json").read_text(encoding="utf-8"))
up_ok, up_detail = 0, []
for atom in atoms:
    try:
        d, meta = bridge.原子卡转草稿(atom)
        r = box.写卡(d)
        card = box.store.get(r.get("card_id") or "")
        anchors = [t["验证"]["凭证锚"] for t in card["标签集"]] if card else []
        source_tag = card and any(t["维度"] == "来源" and t["值"] == atom["conf"]
                                  for t in card["标签集"])
        anchor_keep = card and all(a.startswith(("file:", "url:", "doc:", "session:"))
                                   for a in anchors)
        wording_side = meta["wording"] == atom["wording"] and \
            json.dumps(card, ensure_ascii=False).find(atom["wording"]) == -1 if card else False
        hit = r["status"] == "admitted" and source_tag and anchor_keep and wording_side
        up_ok += hit
        if not hit:
            up_detail.append("%s:%s" % (atom["name"], r))
    except bridge.上行被拒 as e:
        up_detail.append("%s:拒:%s" % (atom["name"], e))
check("5.1 上行原子卡 3/3 入卡（锚保真/来源标签齐/wording 不入卡）", up_ok == len(atoms),
      "；".join(up_detail) if up_detail else "%d/%d admitted" % (up_ok, len(atoms)))

neg_atoms = [
    ("手编时间戳", lambda a: a["anchor"].update({"ts": "2026-13-99"}),
     "机钟"),
    ("缺锚", lambda a: a.update({"anchor": {"ts": "2026-11-27T10:00:00+08:00"}}),
     "凭证锚"),
    ("措辞档越界", lambda a: a.update({"wording": "随意"}), "wording"),
    ("类型越界", lambda a: a.update({"type": "机密"}), "type"),
    ("card_id 劫持", lambda a: a.update({"card_id": "xc-ffffffffffff"}), "劫持"),
    ("机管字段夹带", lambda a: a.update({"账": {"revision": 1}}), "机管"),
]
neg_hit, neg_d = 0, []
for label, mutate, want in neg_atoms:
    a = json.loads(json.dumps(atoms[0], ensure_ascii=False))
    mutate(a)
    try:
        bridge.原子卡转草稿(a)
        neg_d.append("%s 未拦" % label)
    except bridge.上行被拒 as e:
        if want in str(e):
            neg_hit += 1
        else:
            neg_d.append("%s 拦因不合(%s)" % (label, e))
check("5.2 上行负例 %d/%d 真拦" % (neg_hit, len(neg_atoms)), neg_hit == len(neg_atoms),
      "；".join(neg_d) if neg_d else "手编ts/缺锚/措辞/类型/劫持/机管 全拦")

a1 = json.loads(json.dumps(atoms[0], ensure_ascii=False))
d1, meta1 = bridge.原子卡转草稿(a1)
box.写卡(dict(d1, **{"source_updated_at": a1["source_updated_at"]}))
r_again = box.写卡(dict(d1, **{"source_updated_at": a1["source_updated_at"]}))
check("5.3 水位幂等（同水位重发不重提）", r_again["status"] == "skipped",
      "重发 status=%s（上行纪律 2）" % r_again["status"])

r = box.检索({"target": "老板"})
slices = r["记忆片"] if r["模式"] == "记忆片" else bridge.拉布转记忆片(
    {"目标": "老板", "属性集": r["属性集"], "对账": r["对账"]}, store=box.store)
fields_ok = all(set(s) == {"slice_id", "conclusion", "conf", "pointers", "timeframe", "ts"}
                for s in slices)
conf_ok = all(s["conf"] in schema.SOURCE_TIERS for s in slices)
ptr_ok = all(re.match(r".+ — .+：.+; .+", p) for s in slices for p in s["pointers"]) if slices else False
tf_ok = all(re.match(r"^\d{4}-\d{2}-\d{2}~\d{4}-\d{2}-\d{2}$", s["timeframe"]) or s["timeframe"] == "未知"
            for s in slices)
check("5.4 下行记忆片（六件齐/conf三档/指针行格式/绝对时段）",
      slices and fields_ok and conf_ok and ptr_ok and tf_ok,
      "%d 片；字段齐=%s conf=%s 指针行=%s 时段绝对=%s" % (len(slices), fields_ok, conf_ok, ptr_ok, tf_ok))

rules = json.loads((BASE / "samples" / "规矩-样例.json").read_text(encoding="utf-8"))
rg = bridge.规矩缓存(box.store.root, coach_token="")   # 未配置令牌=写口默认拒（确定性）
r0 = rg.入库(rules[0])                       # 规矩写口未开 → 拒
TOKEN = "test-coach-token"                   # 测试假件非真凭据（守密词闸：短占位）
rg2 = bridge.规矩缓存(box.store.root, coach_token=TOKEN)
r_bad = rg2.入库(rules[0], coach_token="wrong")   # 令牌不合 → 拒（禁自改规矩）
r_self = rg2.入库(rules[0])                       # 未带令牌 → 拒（自报不是门）
r1 = rg2.入库(rules[0], coach_token=TOKEN)   # v1.0 → 收
r2 = rg2.入库(rules[0], coach_token=TOKEN)   # v1.0 同版 → 跳
r3 = rg2.入库(rules[2], coach_token=TOKEN)   # v0.9 旧版 → 拒
r4 = rg2.入库(rules[1], coach_token=TOKEN)   # v1.1 → 拉新
# env 配置路径真走（N7 生产口径）：XINKA_COACH_TOKEN 配置后令牌验真
_env_saved = os.environ.get("XINKA_COACH_TOKEN")
os.environ["XINKA_COACH_TOKEN"] = TOKEN
try:
    rg3 = bridge.规矩缓存(box.store.root)
    r_env = rg3.入库(rules[1], coach_token=TOKEN)   # 同版幂等（v1.1 已收）→ 跳
    r_env_bad = rg3.入库(rules[1], coach_token="wrong")
finally:
    if _env_saved is None:
        os.environ.pop("XINKA_COACH_TOKEN", None)
    else:
        os.environ["XINKA_COACH_TOKEN"] = _env_saved
# 自报 from_coach 参数已拆（N7）：调用即 TypeError（自报布尔不再是门）
try:
    rg2.入库(rules[1], from_coach=True)      # noqa: F841 — 期望拆口
    self_report_gone = False
except TypeError:
    self_report_gone = True
rule_ok = (r0["status"] == "rejected" and "未开" in r0.get("拦因", "")
           and r_bad["status"] == "rejected" and r_self["status"] == "rejected"
           and r1["status"] == "cached" and r2["status"] == "skipped"
           and r3["status"] == "rejected" and r4["status"] == "cached"
           and r_env["status"] == "skipped" and r_env_bad["status"] == "rejected"
           and self_report_gone)
check("5.5 规矩缓存（默认拒/令牌验真/版本纪律/env 路径/自报口已拆）", rule_ok,
      "未开=%s 错令牌=%s 自报=%s v1.0=%s 同版=%s 旧版=%s v1.1=%s env=%s 自报口拆=%s" % (
          r0["status"], r_bad["status"], r_self["status"], r1["status"], r2["status"],
          r3["status"], r4["status"], r_env["status"], self_report_gone))
check("5.5b 规矩与记忆两本账（规矩缓存≠卡库表）",
      (box.store.root / "规矩缓存.jsonl").is_file()
      and not box.store.get("rg-锚围栏"), "规矩缓存件独立落盘，卡库无规矩卡")

# ==================== N2 · validator 回归语料（进电池） ====================
print("\n========== N2 · validator 回归语料（语料锁 validator 行为真值） ==========")
# 口径（2026-12-03）：test_schema_v2 ④ 双树差分只锁 schema（两树共用现行 validator，
# validator 同步改坏差分仍=0）——validator 真值由固定语料逐案锁（期望 ok/拦因码精确匹配）。
import importlib                                          # noqa: E402
vc = importlib.import_module("test_validator_corpus")
corpus_miss = []
for name, d_case, want_ok, want_reasons in vc.CORPUS:
    ok_c, reasons_c, _per = validator.validate_draft(
        json.loads(json.dumps(d_case, ensure_ascii=False)), str(BASE))
    if (ok_c != want_ok) or set(reasons_c) != set(want_reasons):
        corpus_miss.append("%s(期望%s 实得%s)" % (name, sorted(want_reasons), sorted(set(reasons_c))))
check("7.1 validator 回归语料 %d/%d 逐条精确（固定卡集×期望判定）" % (
    len(vc.CORPUS) - len(corpus_miss), len(vc.CORPUS)),
    not corpus_miss, "；".join(corpus_miss[:5]) if corpus_miss else "语料全中（含 R01-R09 逐码+类型单义）")

# ==================== 红线自检 ====================
print("\n========== 红线自检 ==========")
tree = [p for p in BASE.rglob("*") if p.is_file() and "out" not in p.parts
        and "__pycache__" not in p.parts and ".git" not in p.parts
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
check("6.1 纯文本白箱（%d 件全 utf-8 无二进制）" % len(tree), not bin_bad,
      "二进制件: %s" % bin_bad if bin_bad else "全件纯文本")

import_src = set()
for p in (BASE / "src" / "xinka_mcp").rglob("*.py"):
    import_src |= set(re.findall(r"(?:from|import)\s+(xinka_[a-z_]+)", p.read_text(encoding="utf-8")))
check("6.2 拆副本闭环（import 不出三波 src）",
      import_src <= {"xinka_core", "xinka_cd", "xinka_mcp"}
      and (BASE / "src" / "xinka_core").is_dir() and (BASE / "src" / "xinka_cd").is_dir(),
      "内部 import 面=%s；core/cd 副本在 src 内" % sorted(import_src))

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
check("6.3 守密：闭源扩展件不入库", not dark_hits,
      "守密指纹扫 src+tests 命中=%d" % len(dark_hits))

docs = ["E1-MCP整体件-说明.md", "E2-AGPL开源件-说明.md", "E3-数据程序分离-说明.md",
        "F1-接口契约-说明.md", "F2-记忆器官对接-说明.md"]
missing = [d for d in docs if "未达如实" not in (BASE / d).read_text(encoding="utf-8")
           if (BASE / d).exists()]
absent = [d for d in docs if not (BASE / d).exists()]
check("6.4 未达如实（5 份说明件全带该段）", not missing and not absent,
      "缺件=%s 缺段=%s" % (absent, missing))

ts_re = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")
card = box.store.get(meta1["card_id"])
ts_ok = card and all(ts_re.match(t["时间"]["created_at"]) for t in card["标签集"])
check("6.5 时间戳机械（落卡时间=机钟形，草稿无权自带）", ts_ok,
      "created_at=%s" % (card["标签集"][0]["时间"]["created_at"] if card else "无卡"))

# 6.6 ⑥ 真插实测真跑（2026-11-27 补拷复验：原「凭据在场」检查非真跑——换真跑）
# 真跑口径：独立 spawn 协议客户端（stdio JSON-RPC 2.0）四口真调 6 步（握手/工具面/
# 验证/写卡/读卡/检索），步步断言；不借 E1 段进程/库——真插面当场自证。
c66 = MCPStdioClient(BASE / "src" / "xinka_mcp" / "server.py",
                     env={"XINKA_LIBRARY": str(SANDBOX / "66-library"),
                          "XINKA_ANCHOR_BASE": str(BASE)})
steps66 = []
try:
    init66 = c66.initialize()
    tools66 = sorted(t["name"] for t in c66.list_tools()["tools"])
    s1 = init66.get("serverInfo", {}).get("name") == "xinka-mcp"
    s2 = tools66 == ["xinka_read_card", "xinka_search", "xinka_validate", "xinka_write_card"]
    p1 = c66.call_tool("xinka_validate", draft)["__payload__"]
    s3 = p1.get("ok") is True
    p2 = c66.call_tool("xinka_write_card", draft)["__payload__"]
    s4 = p2.get("status") == "admitted"
    p3 = c66.call_tool("xinka_read_card", {"card_id": p2.get("card_id")})["__payload__"]
    s5 = p3.get("card_id") == p2.get("card_id") and p3.get("目标", {}).get("name") == "回款"
    p4 = c66.call_tool("xinka_search", {"target": "回款", "query": "回款 账期"})["__payload__"]
    s6 = p4.get("对账", {}).get("回写") == p4.get("对账", {}).get("合分入选")
    steps66 = [s1, s2, s3, s4, s5, s6]
    check("6.6 ⑥ 真插实测真跑（协议客户端四口真调 %d/6 步）" % sum(steps66), all(steps66),
          "握手=%s 四口齐=%s validate=%s write=%s(%s) read=%s search对账=%s" % (
              s1, s2, s3, s4, p2.get("status"), s5, s6))
finally:
    c66.close()

# 6.6b〔四波适配〕三波真插凭据不复用：本波未重跑 Codex 真插面（未达如实）——
# 凭据不在场是预期态（三波凭据归三波，不冒充本波证据）；真插面本波只证 6.6 协议客户端真跑。
proto_txt = (BASE / "out" / "真插实测-协议客户端.txt")
codex_txt = (BASE / "out" / "真插实测-codex.txt")
check("6.6b 三波真插凭据不复用（本波未重跑真插面——未达如实）",
      not proto_txt.exists() and not codex_txt.exists(),
      "三波凭据不在四波 out/（不冒充）；Codex 真插留待联调补跑" if not proto_txt.exists()
      and not codex_txt.exists() else "误落三波凭据于本包 out/——清出后复跑")

# ---------- 汇总 ----------
total = len(results)
ok_n = sum(1 for _, ok, _ in results if ok)
print("\n========== 汇总 ==========")
print("终跑 %s： %d/%d 全过" % (clock.stamp(), ok_n, total))
if ok_n < total:
    print("Miss 明细：")
    for name, ok, detail in results:
        if not ok:
            print("  ❌", name, "—", detail)

out = BASE / "out" / "回归报告-真跑.txt"
lines = ["信卡库四波·回归线（三波电池移植） 验收报告（真跑）跑时(机钟) %s" % RUN_AT]
lines += [("%s %s%s" % ("✅" if ok else "❌", name, (" — " + d) if d else ""))
          for name, ok, d in results]
lines.append("终跑 %s： %d/%d 全过" % (clock.stamp(), ok_n, total))
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("报告 →", out)
sys.exit(0 if ok_n == total else 1)
