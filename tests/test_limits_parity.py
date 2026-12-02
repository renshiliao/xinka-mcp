#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# xinka-mcp · 口径值跨仓对账（①N-10 跨仓锁·本仓半）
# Copyright (C) 2026 信卡库贡献者
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-12-03 新增（X 批 3 修刺 X2：口径值跨仓钉死——同口径在两仓多处手抄，
#   本件逐项断言各散点常量==tests/data/limits-canonical.json（与 xinka 仓
#   tools/limits_canonical.json 逐字节同源、sha256 同值），改一处不回写即红）。
"""口径值跨仓 parity 锁（真跑真数）。跑法：

  python3 tests/test_limits_parity.py     # 全跑（红绿机器判）

对账面（散点常量==canonical 逐项断言）：
  标签值上限 400 ← xinka_core.validator.MAX_VALUE_CHARS / xinka_cd.extract.MAX_VALUE_CHARS
                  / contract.DRAFT_SCHEMA 标签值.maxLength / bridge 上行长度闸（行为边界：400 过 401 拒）
  卡类六枚举     ← contract.DRAFT_SCHEMA card_type.enum（bridge.TYPE_MAP 映射目标⊆六枚举）
  来源三档       ← contract.DRAFT_SCHEMA 来源档.enum / schema.SOURCE_TIERS（bridge conf 闸同源）
  维度五枚举     ← contract.DRAFT_SCHEMA 维度.enum
  规则码 v1      ← 实现树在场 R01–R09/ZOMBIE（行为真值另由 test_validator_corpus.py 语料锁）
  canonical 文本 sha256 钉死（与 xinka 仓 tests/test_limits_equivalence.py 同钉同值）

如实边界：本锁钉形制口径（长度/枚举/码在场）；语义判不在本锁内。语法兼容 Python 3.8。
"""
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))

from xinka_cd import extract                      # noqa: E402
from xinka_core import schema, validator          # noqa: E402
from xinka_mcp import bridge, contract            # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "limits-canonical.json"
SIBLING = BASE.parent / "xinka" / "tools" / "limits_canonical.json"
# 钉值=口径单源文本实测 sha256（xinka 仓同钉同值，两仓同哈希）。
CANON_PINNED = "03fc18eac46ee833a41e14f1d3f276c5389efce6f20ba950b8a75403792cb7bd"


def load_canon():
    return json.loads(DATA.read_text(encoding="utf-8"))


def draft_path(*keys):
    node = contract.DRAFT_SCHEMA
    for k in keys:
        node = node[k]
    return node


class LimitsParityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = load_canon()

    def test_canonical_pinned_sha256(self):
        got = hashlib.sha256(DATA.read_bytes()).hexdigest()
        self.assertEqual(got, CANON_PINNED, "canonical sha256≠钉值（两仓同哈希破）: %s" % got)

    def test_value_cap_everywhere(self):
        cap = self.c["limits"]["标签值"]["max"]
        contract_cap = draft_path("properties", "标签集", "items", "properties", "值", "maxLength")
        self.assertEqual(validator.MAX_VALUE_CHARS, cap,
                         "validator.MAX_VALUE_CHARS=%s≠单源 %s" % (validator.MAX_VALUE_CHARS, cap))
        self.assertEqual(extract.MAX_VALUE_CHARS, cap,
                         "extract.MAX_VALUE_CHARS=%s≠单源 %s" % (extract.MAX_VALUE_CHARS, cap))
        self.assertEqual(contract_cap, cap,
                         "contract 标签值.maxLength=%s≠单源 %s" % (contract_cap, cap))

    def test_bridge_value_boundary(self):
        """bridge 上行长度闸行为边界：401 拒且报 400 口径；400 不被长度闸拒（后续闸另判）。"""
        base = {"name": "k", "cond": "c"}
        with self.assertRaises(bridge.上行被拒) as cm:
            bridge.原子卡转草稿(dict(base, value="x" * 401))
        self.assertIn("400", str(cm.exception), "401 字符应被长度闸拒（口径含 400）: %s" % cm.exception)
        try:
            bridge.原子卡转草稿(dict(base, value="x" * 400))
        except bridge.上行被拒 as e:
            self.assertNotIn("value 超", str(e),
                             "400 字符不该被长度闸拒（后续闸另判）: %s" % e)

    def test_card_type_enum(self):
        want = self.c["enums"]["card_type_v1"]
        got = draft_path("properties", "card_type", "enum")
        self.assertEqual(list(got), list(want), "六卡类枚举 contract=%s 单源=%s" % (got, want))
        self.assertTrue(set(bridge.TYPE_MAP.values()) <= set(want),
                        "bridge.TYPE_MAP 映射目标越出六卡类: %s" % bridge.TYPE_MAP)

    def test_source_tier_enum(self):
        want = self.c["enums"]["来源档_v1"]
        got = draft_path("properties", "标签集", "items", "properties", "验证",
                         "properties", "来源档", "enum")
        self.assertEqual(list(got), list(want), "来源三档 contract=%s 单源=%s" % (got, want))
        self.assertEqual(list(schema.SOURCE_TIERS), list(want),
                         "schema.SOURCE_TIERS=%s≠单源 %s（bridge conf 闸读此）"
                         % (schema.SOURCE_TIERS, want))

    def test_dimension_enum(self):
        want = self.c["enums"]["维度_v1"]
        got = draft_path("properties", "标签集", "items", "properties", "维度", "enum")
        self.assertEqual(list(got), list(want), "维度枚举 contract=%s 单源=%s" % (got, want))

    def test_r_codes_present_in_src(self):
        """规则码在场锁：R01–R09/ZOMBIE 逐码须在实现树在场（ZOMBIE 在写口/契约面，
        不独在 validator——按实现实况扫 src/ 全树；行为真值由语料锁）。"""
        src = "\n".join(p.read_text(encoding="utf-8")
                        for p in sorted((BASE / "src").rglob("*.py")))
        miss = [c for c in self.c["r_codes"]["v1"] if c not in src]
        self.assertEqual(miss, [], "规则码未在实现树在场: %s" % miss)

    def test_sibling_canonical_same_bytes(self):
        if not SIBLING.exists():
            self.skipTest("同级 xinka 仓不在场——两仓同哈希旁证跳过（钉值锁不受影响）")
        self.assertEqual(SIBLING.read_bytes(), DATA.read_bytes(),
                         "两仓 canonical 不是逐字节同源（跨仓钉死破）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
