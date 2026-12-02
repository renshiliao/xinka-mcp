#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 信卡库 MCP Server · 契约 schema 机械导出件（单源渲染，禁手抄）
# Copyright (C) 2026 信卡库程序化贡献者
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-12-03 新增（M 批 2 修刺 N4：契约「唯一真相」落地为机械关系——
#   从 contract.DRAFT_SCHEMA 确定性渲染 schema JSON，仓内规范副本逐字节等价由
#   tests/test_n_thorns.py N4 段锁定；手抄漂移=等价测试红）。
"""契约 schema 机械导出（单源=src/xinka_mcp/contract.py 的 DRAFT_SCHEMA）。

用法（跑法一步产出，产物可复跑）：
  python3 src/xinka_mcp/export_schema.py                     # 渲染到 stdout
  python3 src/xinka_mcp/export_schema.py --write <路径>       # 写出（确定性字节）
  python3 src/xinka_mcp/export_schema.py --check <路径>       # 与仓内规范副本逐字节核

产物去向：
  - 仓内规范副本（随仓、受等价测试与 sha256 锁）：tests/data/xinka-1.0.0-schema-canonical.json
  - 临时/发行产物（不随仓，.gitignore 的 out/ 下）：out/xinka-1.0.0.schema.json 等
    ——out/ 整目录不随仓，仓内证据不指 out/；要证据就复跑本脚本（见 --check）。

确定性口径：json.dumps(sort_keys=True, indent=2, ensure_ascii=False) + 末尾换行——
同输入必同字节（与 dict 构造顺序无关）。等价=逐字节相等，不是「大致一样」。
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1]
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from xinka_mcp import contract                      # noqa: E402

# 导出件信封（注解面）——根 schema 面（type/required/additionalProperties/properties）
# 由 contract.DRAFT_SCHEMA 原样并入，禁改写。
ENVELOPE = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "$id": "xinka-1.0.0.schema.json",
    "title": "信卡草稿契约（xinka 1.0.0）",
    "description": ("由 src/xinka_mcp/contract.py 的 contract.DRAFT_SCHEMA 机械导出"
                    "（禁手抄）——导出脚本 src/xinka_mcp/export_schema.py 一步复跑；"
                    "与仓内规范副本逐字节等价由 tests/test_n_thorns.py N4 段锁定。"),
    "xinka_contract_version": contract.CONTRACT_VERSION,
}


def render_canonical():
    """确定性渲染规范文本（str，含末尾换行）。"""
    doc = dict(ENVELOPE)
    doc.update(contract.DRAFT_SCHEMA)
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description="契约 schema 机械导出（单源渲染）")
    ap.add_argument("--write", metavar="路径", help="渲染结果写出到该路径")
    ap.add_argument("--check", metavar="路径", help="与该路径逐字节核（不同即 exit=1）")
    ap.add_argument("--sha256", action="store_true", help="stdout 只打规范文本 sha256")
    args = ap.parse_args(argv)
    text = render_canonical()
    if args.sha256:
        print(sha256_text(text))
        return 0
    if args.check:
        p = Path(args.check)
        have = p.read_text(encoding="utf-8") if p.exists() else None
        if have == text:
            print("等价 ✅ %s（sha256=%s）" % (p, sha256_text(text)))
            return 0
        print("不等价 ❌ %s（期望 sha256=%s 实得 %s）" % (
            p, sha256_text(text),
            sha256_text(have) if have is not None else "（缺件）"))
        return 1
    if args.write:
        p = Path(args.write)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print("已写出 %s（sha256=%s）" % (p, sha256_text(text)))
        return 0
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
