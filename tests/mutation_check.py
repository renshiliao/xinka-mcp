#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# xinka-mcp · M 批 1/2 变异套件（M1-M5 + N1-N7 逐刺：变异必红→复原必绿）
# Copyright (C) 2026 信卡库程序化贡献者
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-12-03 新增（M 批 1 变异套件：每刺把修复点机械删掉/回退，
#   对应回归必须红；复原必须绿。输出全文留档）；2026-12-03 M 批 2 扩 N1-N7
#   （N3 按真调案拆 N3a-N3f 各配一变异）。
"""M 批 1/2 变异套件。跑法：

  python3 tests/mutation_check.py            # 全刺全跑
  python3 tests/mutation_check.py --only N1  # 只跑一刺

每刺两步（都是机械执行，不靠口头假设）：
  ① 变异：按「旧串→新串」精确替换（替换前断言旧串在场、个数对）→ 跑对应回归 → 期望红（exit≠0）；
  ② 复原：还原文件 → 再跑对应回归 → 期望绿（exit=0）。
任一步不合预期即本套件红。全程不 git、不联网、不动避让件。
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parents[1]

# 每刺：替换清单 = (仓内相对路径, 旧串, 新串, 期望出现次数)
# 新串=把修复点删掉/回退（回到病状形态或更糟），对应回归必须红。
MUTATIONS = [
    {
        "id": "M1",
        "what": "常规写口落账加回 force=True（水位单调闸被绕回）",
        "test": ["tests/test_m_thorns.py", "--only", "M1"],
        "edits": [(
            "src/xinka_mcp/tools.py",
            "self.桥.水位前进(r[\"card_id\"], water)",
            "self.桥.水位前进(r[\"card_id\"], water, force=True)",
            1,
        )],
    },
    {
        "id": "M2",
        "what": "删掉贴/忘掉文件锁（读-改-写窗口重开）",
        "test": ["tests/test_m_thorns.py", "--only", "M2"],
        "edits": [(
            "src/xinka_mcp/user_tags.py",
            "with self._lock():",
            "if True:",
            2,
        )],
    },
    {
        "id": "M3",
        "what": "预算判据删换行计数（退回逐条 tok 相加）",
        "test": ["tests/test_m_thorns.py", "--only", "M3"],
        "edits": [(
            "src/xinka_cd/inject.py",
            "if est_tokens(candidate) > budget:",
            "if (sum(est_tokens(x) for x in kept) + tok) > budget:",
            1,
        )],
    },
    {
        "id": "M4",
        "what": "读卡 not_found 回执退化为缺 card_id（出参不合形）",
        "test": ["tests/test_m_thorns.py", "--only", "M4"],
        "edits": [(
            "src/xinka_mcp/tools.py",
            "return {\"status\": \"not_found\", \"card_id\": card_id}",
            "return {\"status\": \"not_found\"}",
            1,
        )],
    },
    {
        "id": "M5",
        "what": "删类型闸（validator+写卡/验证口同删）",
        "test": ["tests/test_m_thorns.py", "--only", "M5"],
        "edits": [
            ("src/xinka_core/validator.py",
             "type_errs = find_type_errors(draft)",
             "type_errs = []",
             1),
            ("src/xinka_mcp/tools.py",
             "type_errs = validator.find_type_errors(args)",
             "type_errs = []",
             2),
        ],
    },
    # ---- M 批 2（N1-N7）----
    {
        "id": "N1",
        "what": "删掉 delete_tag 删后重校验（不变量闸被绕回）",
        "test": ["tests/test_n_thorns.py", "--only", "N1"],
        "edits": [(
            "src/xinka_core/storage.py",
            "        ok, reasons, _per_tag = validator.validate_draft(\n"
            "            author_draft(revised), self.anchor_base)",
            "        ok, reasons, _per_tag = True, [], None",
            1,
        )],
    },
    {
        "id": "N2",
        "what": "validator 放行缺要素（R04 缺来源标签不拦——语料必须红）",
        "test": ["tests/test_validator_corpus.py"],
        "edits": [(
            "src/xinka_core/validator.py",
            "    if not source_tag_ok:\n        reasons.append(\"R04\")",
            "    if not source_tag_ok:\n        pass",
            1,
        )],
    },
    {
        "id": "N3a",
        "what": "写卡出参改回手造常量（admitted 真值对账红）",
        "test": ["tests/test_n_thorns.py", "--only", "N3"],
        "edits": [(
            "src/xinka_mcp/tools.py",
            "        out = {\"status\": r[\"status\"], \"card_id\": r[\"card_id\"],\n"
            "               \"revision\": r[\"revision\"]}\n"
            "        card = r.get(\"card\") or self.store.get(r[\"card_id\"])\n"
            "        if card:\n"
            "            out[\"content_hash\"] = card[\"账\"][\"content_hash\"]\n"
            "        return out",
            "        return {\"status\": \"admitted\", \"card_id\": \"xc-000000000000\",\n"
            "                \"revision\": 9, \"content_hash\": \"h-\" + \"0\" * 24}",
            1,
        )],
    },
    {
        "id": "N3b",
        "what": "删 skipped 分支（幂等跳过改口 admitted）",
        "test": ["tests/test_n_thorns.py", "--only", "N3"],
        "edits": [(
            "src/xinka_core/storage.py",
            "return {\"status\": \"skipped\", \"card_id\": card_id,",
            "return {\"status\": \"admitted\", \"card_id\": card_id,",
            1,
        )],
    },
    {
        "id": "N3c",
        "what": "rejected 拦因码改回手造 [R01]（与验证口同源锁红）",
        "test": ["tests/test_n_thorns.py", "--only", "N3"],
        "edits": [(
            "src/xinka_mcp/tools.py",
            "            out = {\"status\": \"rejected\", \"card_id\": None,\n"
            "                   \"拦因码\": sorted(set(e.reasons))}",
            "            out = {\"status\": \"rejected\", \"card_id\": None,\n"
            "                   \"拦因码\": [\"R01\"]}",
            1,
        )],
    },
    {
        "id": "N3d",
        "what": "删 not_found 分支回执的 card_id 回显",
        "test": ["tests/test_n_thorns.py", "--only", "N3"],
        "edits": [(
            "src/xinka_mcp/tools.py",
            "return {\"status\": \"not_found\", \"card_id\": card_id}",
            "return {\"status\": \"not_found\"}",
            1,
        )],
    },
    {
        "id": "N3e",
        "what": "读卡出参改回手造（不再与账本同源）",
        "test": ["tests/test_n_thorns.py", "--only", "N3"],
        "edits": [(
            "src/xinka_mcp/tools.py",
            "        return json.loads(json.dumps(card, ensure_ascii=False))",
            "        return {\"status\": \"hand-made\", \"card_id\": card_id}",
            1,
        )],
    },
    {
        "id": "N3f",
        "what": "检索对账改空账（对账四数锁红）",
        "test": ["tests/test_n_thorns.py", "--only", "N3"],
        "edits": [(
            "src/xinka_mcp/tools.py",
            "        return {\"目标\": target, \"模式\": \"属性集\",\n"
            "                \"属性集\": r[\"属性集\"], \"对账\": r[\"对账\"]}",
            "        return {\"目标\": target, \"模式\": \"属性集\",\n"
            "                \"属性集\": r[\"属性集\"], \"对账\": {}}",
            1,
        )],
    },
    {
        "id": "N4a",
        "what": "手改规范副本 1 字节（等价测试红）",
        "test": ["tests/test_n_thorns.py", "--only", "N4"],
        "edits": [(
            "tests/data/xinka-1.0.0-schema-canonical.json",
            "\"xinka_contract_version\": \"1.0.0\"",
            "\"xinka_contract_version\": \"1.0.1\"",
            1,
        )],
    },
    {
        "id": "N4b",
        "what": "删 xinka_compat 分流（未知版本头一律放行）",
        "test": ["tests/test_n_thorns.py", "--only", "N4"],
        "edits": [(
            "src/xinka_core/schema.py",
            "    entry = COMPAT_TABLE.get(key)",
            "    entry = COMPAT_TABLE.get(key) or {\"form\": FORM_CARD,"
            " \"card_schema_version\": SCHEMA_VERSION}",
            1,
        )],
    },
    {
        "id": "N5",
        "what": "E1 指针句回退成「见 out/」（悬空证据指重现）",
        "test": ["tests/test_n_thorns.py", "--only", "N5"],
        "edits": [(
            "E1-MCP整体件-说明.md",
            "（报告由该件落本地 out/ 目录，产物不随仓）",
            "（见 out/真插实测-协议客户端.txt）",
            1,
        )],
    },
    {
        "id": "N6a",
        "what": "删注入中性化（值可换行/逃引号开指令框架）",
        "test": ["tests/test_n_thorns.py", "--only", "N6"],
        "edits": [(
            "src/xinka_cd/inject.py",
            "            lines.append('- %s=\"%s\"（数据｜%.2f｜%s｜%s）' % (\n"
            "                _neutralize(r.get(\"key\")), _neutralize(r.get(\"值\")),\n"
            "                float(r.get(\"置信度\") or 0.0), _neutralize(r.get(\"来源档\")),\n"
            "                _neutralize(r.get(\"锚\"))))",
            "            lines.append('- %s=\"%s\"（数据｜%.2f｜%s｜%s）' % (\n"
            "                r.get(\"key\"), r.get(\"值\"),\n"
            "                float(r.get(\"置信度\") or 0.0), r.get(\"来源档\"),\n"
            "                r.get(\"锚\")))",
            1,
        )],
    },
    {
        "id": "N6b",
        "what": "删指令形检疫闸（R10 不拦）",
        "test": ["tests/test_n_thorns.py", "--only", "N6"],
        "edits": [(
            "src/xinka_core/validator.py",
            "    if any(scan_instructions(t) for t in texts):\n        reasons.append(\"R10\")",
            "    if False:\n        reasons.append(\"R10\")",
            1,
        )],
    },
    {
        "id": "N7",
        "what": "回退规矩写口默认放行（未配置令牌也收）",
        "test": ["tests/test_n_thorns.py", "--only", "N7"],
        "edits": [(
            "src/xinka_mcp/bridge.py",
            "        if not self.coach_token:\n"
            "            return {\"status\": \"rejected\", \"rule_id\": rule.get(\"rule_id\"),\n"
            "                    \"拦因\": \"规矩写口未开（未配置 XINKA_COACH_TOKEN——默认拒）\"}",
            "        if False:\n"
            "            return {\"status\": \"rejected\", \"rule_id\": rule.get(\"rule_id\"),\n"
            "                    \"拦因\": \"规矩写口未开（未配置 XINKA_COACH_TOKEN——默认拒）\"}",
            1,
        )],
    },
]


def run_test(test_cmd):
    # 稳健化（2026-12-03 修工复核）：.pyc 缓存可能配在仓外（sys.pycache_prefix），
    # 同尺寸变异＋同秒复原会让陈旧字节码蒙过复原核——子进程用一次性
    # PYTHONPYCACHEPREFIX，保证只按当前源码编译。
    cache = tempfile.mkdtemp(prefix="mut-pyc-")
    env = dict(os.environ, PYTHONPYCACHEPREFIX=cache)
    try:
        r = subprocess.run([sys.executable] + test_cmd, cwd=str(BASE),
                           capture_output=True, text=True, env=env)
        return r.returncode, (r.stdout + r.stderr)
    finally:
        shutil.rmtree(cache, ignore_errors=True)


def apply_edits(edits, direction):
    """direction=变异 返回 原文备份 {path: text}；direction=复原 用备份写回。
    先全量核对替换面（个数对不上=替换面漂了，一个字都不动再停）。"""
    texts, plans = {}, []
    for rel, old, new, want_n in edits:
        p = BASE / rel
        text = texts.get(rel)
        if text is None:
            text = p.read_text(encoding="utf-8")
            texts[rel] = text
        src, dst = (old, new) if direction == "变异" else (new, old)
        n = text.count(src)
        if n != want_n:
            raise SystemExit("变异套件中途停：%s 期望 %d 处 %r，实见 %d 处——替换面漂了，勿盲替"
                             % (rel, want_n, src[:60], n))
        plans.append((rel, src, dst))
    backups = dict(texts)
    for rel, src, dst in plans:
        (BASE / rel).write_text(texts[rel].replace(src, dst), encoding="utf-8")
    return backups


def restore(backups):
    for rel, text in backups.items():
        (BASE / rel).write_text(text, encoding="utf-8")


ap = argparse.ArgumentParser()
ap.add_argument("--only", default="")
args = ap.parse_args()
ONLY = args.only.strip()

print("xinka-mcp · M 批 1 变异套件（变异必红→复原必绿）%s"
      % (("(只跑 %s)" % ONLY) if ONLY else ""))
print("回归件：python3 %s\n" % " ".join(MUTATIONS[0]["test"][:1]))

results = []
for m in MUTATIONS:
    if ONLY and m["id"] != ONLY:
        continue
    print("========== %s 变异：%s ==========" % (m["id"], m["what"]))
    for rel, old, new, n in m["edits"]:
        print("  变异命令（机械替换）: %s  ×%d" % (rel, n))
        print("    旧: %s" % old)
        print("    新: %s" % new)

    # ① 变异 → 期望红
    backups = apply_edits(m["edits"], "变异")
    try:
        code_mut, out_mut = run_test(m["test"])
    finally:
        restore(backups)
    red = code_mut != 0
    print("  变异后回归 exit=%d（期望≠0 红）→ %s" % (code_mut, "红 ✅" if red else "不红 ❌"))
    for line in out_mut.splitlines():
        if "❌" in line or "汇总" in line or "全过" in line or "有红" in line:
            print("    | " + line)

    # ② 复原 → 期望绿
    code_fix, out_fix = run_test(m["test"])
    green = code_fix == 0
    print("  复原后回归 exit=%d（期望=0 绿）→ %s" % (code_fix, "绿 ✅" if green else "不绿 ❌"))
    for line in out_fix.splitlines():
        if "汇总" in line or "全过" in line or "有红" in line:
            print("    | " + line)

    results.append((m["id"], red, green))
    print("  行：%s | python3 %s | python3 tests/mutation_check.py --only %s | %s | %s"
          % (m["id"], " ".join(m["test"]), m["id"],
             "红(exit=%d)" % code_mut if red else "不红(exit=%d)" % code_mut,
             "绿(exit=%d)" % code_fix if green else "不绿(exit=%d)" % code_fix))
    print()

ok = sum(1 for _i, r, g in results if r and g)
print("========== 汇总 ==========")
print("变异套件：%d/%d 刺（变异红→复原绿）" % (ok, len(results)))
for i, r, g in results:
    print("  %s 变异后=%s 复原后=%s" % (i, "红" if r else "不红", "绿" if g else "不绿"))
sys.exit(0 if ok == len(results) else 1)
