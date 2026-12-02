# -*- coding: utf-8 -*-
# schema v2.0.0 测试线（真跑真数）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
# 本程序是自由软件，依据 GNU AGPL v3（或更新版）；不带任何担保。
# 改动标注：2026-12-02 新增（AGPL §5(a)(b)）：v2 测试线四段（v1 零改/引用兼容/记录A 全量/记录B 零回归）；
#   同日补 SPDX 标识头（红线自检 2.3 补格）。；2026-12-03 M 批 2 修刺 N2：口径写明——
#   ④ 段双树差分只锁 schema 面（两树共用现行 validator），validator 行为真值由
#   tests/test_validator_corpus.py 语料锁（双树差分遮不住 validator 同步改坏）。
"""schema v2.0.0 测试线（真跑真数）。跑法：
  XINKA_CORPUS_A=<大师卡语料.jsonl> XINKA_CORPUS_B=<词库语料.jsonl> XINKA_CORPUS_C=<卡记录语料.jsonl> \
  python3 tests/test_schema_v2.py
四段：①v1 零改证明（对 tests/data/schema-1.0.0-golden.py 顶层定义 AST 同名同源）
②引用兼容（validator/storage/metabolism/clock/__init__ 的 schema.* 引用全在）
③记录A 全量结构核对（语料① 30 + 语料② 13958，逐行机械比对标准 v2.0.0 口径）
④记录B 零回归（语料③ 10 卡，golden 树 vs v2 树 validate_draft 输出逐案相同）。
语料为万级实卡语料，不随仓——环境变量未设时 ③④ 显式跳过并注明（跳过不计分，不假绿）。
golden = 升级前 schema.py（v1 面），随仓入 tests/data/ 供 ①④ 对照。

验证权责拆面（N2，2026-12-03）：④ 的双树差分**只锁 schema**——两树共用现行
validator，validator 一处判定被改坏时两树同坏、差分仍=0，遮不住 validator 回归；
**validator 行为真值由 tests/test_validator_corpus.py 锁**（固定卡集×期望判定/拦因码
逐条精确断言）。两件合起来才既锁 schema 又锁 validator，勿互相顶替。
"""
import ast
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]                 # 仓根
SRC = ROOT / "src"                                         # v2 树
GOLDEN = ROOT / "tests" / "data" / "schema-1.0.0-golden.py"
CORPUS_A = Path(os.environ["XINKA_CORPUS_A"]) if os.environ.get("XINKA_CORPUS_A") else None
CORPUS_B = Path(os.environ["XINKA_CORPUS_B"]) if os.environ.get("XINKA_CORPUS_B") else None
CORPUS_C = Path(os.environ["XINKA_CORPUS_C"]) if os.environ.get("XINKA_CORPUS_C") else None
ANCHOR_BASE = str(ROOT)                                    # 仓根（file: 锚基）

sys.path.insert(0, str(SRC))
from xinka_core import schema as S2  # noqa: E402

fails = []


def check(name, cond, detail=""):
    ok = bool(cond)
    print(("PASS " if ok else "FAIL "), name, ("— " + detail) if detail else "")
    if not ok:
        fails.append(name)
    return ok


def top_level(src):
    """顶层定义名 → AST dump（同名同源比对口径）。"""
    tree = ast.parse(src)
    out = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = ast.dump(node)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = ast.dump(node.value)
    return out


print("== ① v1 零改证明：golden schema.py 顶层定义 AST 逐名同源 ==")
orig_src = GOLDEN.read_text(encoding="utf-8")
new_src = (SRC / "xinka_core" / "schema.py").read_text(encoding="utf-8")
old_defs, new_defs = top_level(orig_src), top_level(new_src)
missing = [k for k in old_defs if k not in new_defs]
changed = [k for k in old_defs if k in new_defs and new_defs[k] != old_defs[k]]
check("v1 顶层定义全数保留", not missing, "缺: %s" % missing)
check("v1 顶层定义逐名同源（AST 相同）", not changed, "改: %s" % changed)
added = sorted(set(new_defs) - set(old_defs))
print("  v2 新增顶层定义 %d 个:" % len(added), ", ".join(added))

print("== ② 引用兼容：xinka_core 其余件的 schema.* 引用全数在场 ==")
refs = set()
for f in ("validator.py", "storage.py", "metabolism.py", "clock.py", "__init__.py"):
    txt = (SRC / "xinka_core" / f).read_text(encoding="utf-8")
    refs |= set(re.findall(r"\bschema\.([A-Za-z_]\w*)", txt))
check("schema.* 引用 %d 个全部存在于 v2 件" % len(refs),
      all(hasattr(S2, r) for r in refs),
      "缺: %s" % [r for r in sorted(refs) if not hasattr(S2, r)])


def rows(p):
    return [json.loads(l) for l in open(p, encoding="utf-8")]


if not (CORPUS_A and CORPUS_B and CORPUS_C):
    print("== ③④ 记录A 核对 / 记录B 零回归：语料环境变量未设（XINKA_CORPUS_A/B/C）——显式跳过，不计分不假绿 ==")
else:
    print("== ③ 记录A 全量结构核对（语料①+② = 13988 行）==")
    A, B, C = rows(CORPUS_A), rows(CORPUS_B), rows(CORPUS_C)
    recs = A + B
    form_bad = [r.get("id") for r in recs if S2.record_form(r) != S2.FORM_ENTITY]
    check("record_form 全判记录A（op=upsert_entity）", not form_bad, str(form_bad[:5]))
    check("op 全在操作词表", all(r.get("op") in S2.OPS for r in recs))
    check("record_kind 全在词表", all(r.get("record_kind") in S2.RECORD_KINDS for r in recs))
    check("card_schema_version 全合记录A 版本头 2.0.0",
          all(r.get("card_schema_version") == S2.version_for(S2.FORM_ENTITY) for r in recs))
    check("xinka_compat 全 = 0.3", all(r.get("xinka_compat") == S2.XINKA_COMPAT for r in recs))
    hdr_bad = [r.get("id") for r in recs if S2.entity_header_missing(r)]
    check("信头八件全带（提案 P1 判据）", not hdr_bad, str(hdr_bad[:5]))
    id_bad = [r.get("id") for r in recs if not all(S2.id_form_ok(r))]
    check("entity_id/card_id 形制全合（双长并存期两式都收）", not id_bad, str(id_bad[:5]))
    check("id 13988/13988 记录内唯一", len({r["id"] for r in recs}) == 13988)
    check("entity_id 13988/13988 记录内唯一", len({r["entity_id"] for r in recs}) == 13988)
    check("卡型全在开放词表（提案 P2 判据）", all(S2.card_form_ok(r) for r in recs))
    cnt = collections.Counter(r["卡型"] for r in recs)
    check("卡型实测分布 = CARD_FORM_COUNTS", dict(cnt) == S2.CARD_FORM_COUNTS, str(dict(cnt)))
    check("大师卡业务块 12 件全带",
          all(all(f in r for f in S2.MASTER_BLOCK_FIELDS) for r in A))
    check("词库业务块 12 件全带",
          all(all(f in r for f in S2.LEXICON_BLOCK_FIELDS) for r in B))
    check("读法 8 件全带", all(all(f in r["读法"] for f in S2.LEXICON_READ_FIELDS) for r in B))
    check("正身层 12 字段全带",
          all(all(f in r["正身层"] for f in S2.ENTITY_LAYER_FIELDS) for r in recs))
    check("证据块 6 字段全带（每记录 ≥1 项）",
          all(r["证据"] and all(all(f in e for f in S2.EVIDENCE_FIELDS) for e in r["证据"]) for r in recs))
    check("消歧键 6 字段全带",
          all(all(f in r["正身层"]["消歧键"] for f in S2.DISAMBIG_KEY_FIELDS) for r in recs))
    check("时态 3 字段全带",
          all(all(f in r["正身层"]["时态"] for f in S2.ENTITY_TENSE_FIELDS) for r in recs))
    check("正身关系元素 6 字段全带",
          all(all(all(f in rel for f in S2.ENTITY_REL_FIELDS) for rel in r["正身层"]["正身关系"]) for r in recs))
    check("事件链指针元素 4 字段全带",
          all(all(all(f in ev for f in S2.EVENT_CHAIN_FIELDS) for ev in r["正身层"]["事件链指针"]) for r in recs))
    check("账块 7 字段全带（记录A/B 同构）",
          all(set(r["账"]) == set(S2.LEDGER_FIELDS) for r in recs))
    check("生卒 3 字段全带（大师卡）",
          all(all(f in r["生卒"] for f in S2.BIRTH_DEATH_FIELDS) for r in A))
    check("对治的坑元素 4 字段全带",
          all(all(all(f in p for f in S2.PIT_FIELDS) for p in r["对治的坑"]) for r in A))
    check("成分标签元素 5 字段全带（繁形可缺）",
          all(all(all(f in c for f in ("成分", "字位", "词性", "六镜簇签")) for c in r["成分标签"]) for r in B))
    case_forms = collections.Counter(("null" if r["案例格"] is None else "obj") for r in B)
    check("案例格：obj 12758 / null 1200（外语卡全缺省）",
          case_forms == {"obj": 12758, "null": 1200}, str(dict(case_forms)))
    check("案例格五格定式（词库；obj 面）",
          all(set(r["案例格"]) == set(S2.LEXICON_CASE_CELLS) for r in B if r["案例格"] is not None))
    check("案例格 null 全为外语卡",
          all(r["卡型"] == "外语卡" for r in B if r["案例格"] is None))
    check("引申义照录 值/来源 全带",
          all({"值", "来源"} <= set(r["读法"]["引申义照录"]) for r in B))
    q_kj = sum(1 for r in B if "口径" in r["读法"]["引申义照录"])
    check("引申义照录.口径 12758/13958，缺=外语卡 1200 全缺（〔候核〕必填性）",
          q_kj == 12758 and all(r["卡型"] == "外语卡" for r in B if "口径" not in r["读法"]["引申义照录"]),
          "带口径 %d" % q_kj)

    print("== ④ 记录B 零回归（语料③ 10 卡 × golden 树/v2 树 validate_draft 对照）==")
    check("记录B 全判 op=upsert、信封 {op,card,seq}",
          all(S2.record_form(r) == S2.FORM_CARD and set(r) == {"op", "card", "seq"} for r in C))
    check("记录B 卡版本头 = 1.0.0（SCHEMA_VERSION 保留）",
          all(r["card"]["card_schema_version"] == S2.SCHEMA_VERSION == S2.version_for(S2.FORM_CARD) for r in C))
    worker = ROOT / "tests" / "_validate_worker.py"

    def run_tree(pkg_parent):
        env = {"PYTHONPATH": str(pkg_parent), "PATH": "/usr/bin:/bin"}
        r = subprocess.run([sys.executable, str(worker), str(CORPUS_C), ANCHOR_BASE],
                           capture_output=True, text=True, env=env)
        if r.returncode != 0:
            return ("ERROR", r.stderr[-400:])
        return json.loads(r.stdout)

    tmp = Path(tempfile.mkdtemp(prefix="xinka-golden-tree-"))
    try:
        shutil.copytree(SRC / "xinka_core", tmp / "xinka_core")
        shutil.copyfile(GOLDEN, tmp / "xinka_core" / "schema.py")   # golden 树 = v1 schema + 同套件
        out_old = run_tree(tmp)
        out_new = run_tree(SRC)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check("双树 worker 均正常返回", not (isinstance(out_old, tuple) or isinstance(out_new, tuple)),
          str(out_old)[:200] if isinstance(out_old, tuple) else str(out_new)[:200])
    if not (isinstance(out_old, tuple) or isinstance(out_new, tuple)):
        check("20 案（10 卡×原卡/去机管草稿）输出逐案相同 = v1 判定零回归", out_old == out_new,
              "golden=%d 案, v2=%d 案" % (len(out_old), len(out_new)))
        n_ok = sum(1 for c in out_new if c["ok"])
        print("  （参考：20 案中通过 %d 案，拦因照录不修饰）" % n_ok)

print()
if fails:
    print("结果：%d 项 FAIL：%s" % (len(fails), fails))
else:
    print("结果：全部检查通过")
sys.exit(1 if fails else 0)
