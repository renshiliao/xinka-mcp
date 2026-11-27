#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 信卡库程序化（开源发版：星轴线兼容口可选层电池）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
# 本程序是自由软件，依据 GNU AGPL v3（或更新版）；不带任何担保。
# 改动标注：2026-11-27 新增（AGPL §5(a)(b)）：可选层电池——两口冒烟 + 「删可选层主件不受影响」机械验。
"""可选层电池。跑法：python3 tests/test_compat_ports.py

两件事：
1. 兼容口两口冒烟（桩蒸馏过闸/坏条目拦/未接插件如实报/供魂口只读）；
2. 可选层机械验：src/ 主件不引用 extras/；只拷 src/ 到干净目录主件照常可用
   （= 删掉可选层主件不受影响）。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
sys.path.insert(0, str(BASE / "extras" / "star-axis-compat"))

import compat_ports                                    # noqa: E402
from xinka_core.storage import Store                   # noqa: E402

results = []


def check(name, cond, detail=""):
    ok = bool(cond)
    results.append((name, ok))
    print(("✅" if ok else "❌"), name, ("— " + detail) if detail else "")
    return ok


print("信卡库·可选层电池（真跑）\n")

# ---------- 1. 两口冒烟 ----------
check("C1 双线接口契约在场（两口+扩展件声明）",
      set(compat_ports.PORTS) == {"B→A 叙事蒸馏口", "A→B 供魂口"}
      and all("扩展件" in v for v in compat_ports.PORTS.values()),
      str(sorted(compat_ports.PORTS)))


def 测试桩蒸馏器(beat):
    """机械测试桩（不是真实现——星轴线侧插件不在本仓）：事件文→一张对己卡草稿。"""
    return {
        "card_type": "对己卡组",
        "目标": {"kind": "我", "name": "我·说话风格·叙事蒸馏", "scope": "叙事条蒸馏试点"},
        "标签集": [
            {"维度": "属性", "key": "叙事蒸馏", "值": beat["事件"][:120],
             "验证": {"凭证锚": beat["指针"], "来源档": "转述"}},
            {"维度": "来源", "key": "来源", "值": "转述",
             "验证": {"凭证锚": beat["指针"], "来源档": "转述"}},
        ],
    }


beat = {"时间": "2026-11-27T10:00:00+08:00", "事件": "叙事试点条目：把叙事沉淀蒸馏成对己卡",
        "情感弧": "平", "指针": "file:samples/自述凭证-样例.md#L6", "场景": "通用"}
r = compat_ports.B入A(beat, BASE, 蒸馏器=测试桩蒸馏器)
bad = compat_ports.B入A({"时间": "手打时间", "事件": ""}, BASE, 蒸馏器=测试桩蒸馏器)
no_plugin = compat_ports.B入A(beat, BASE)
check("C2 B→A 叙事蒸馏口（桩蒸馏过闸/坏条目拦/未接插件如实报）",
      r["过闸"] and not bad["过闸"] and not no_plugin["扩展件"] and not no_plugin["过闸"],
      "桩过闸=%s 坏条目拦因=%s 未接拦因=%s" % (r["过闸"], bad["拦因码"], no_plugin["拦因码"]))

with tempfile.TemporaryDirectory() as td:
    store = Store(Path(td) / "lib", anchor_base=BASE)
    feed = compat_ports.A供魂(store)
check("C3 A→B 供魂口（只读；空库星卡=None；叙事器未接如实报）",
      feed["星卡"] is None and feed["叙事器在场"] is False
      and feed["自我剖面"]["卡数"] == 0,
      "星卡=%s 剖面卡数=%d 叙事器在场=%s" % (feed["星卡"],
                                        feed["自我剖面"]["卡数"], feed["叙事器在场"]))

# ---------- 2. 可选层机械验 ----------
ref_bad = []
for p in (BASE / "src").rglob("*.py"):
    for i, ln in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        s = ln.strip()
        if s.startswith(("import ", "from ")) and ("compat" in s or "extras" in s):
            ref_bad.append("%s:%d" % (p.name, i))
check("C4 主件零引用可选层（src/ 无任何 import 指向 compat/extras）", not ref_bad, str(ref_bad))

SMOKE = (
    "import sys; sys.path.insert(0, 'src'); sys.dont_write_bytecode = True\n"
    "from xinka_self import selfcards\n"
    "from xinka_core.storage import Store\n"
    "from pathlib import Path\n"
    "import tempfile\n"
    "with tempfile.TemporaryDirectory() as td:\n"
    "    s = Store(Path(td) / 'lib', anchor_base=Path.cwd())\n"
    "    d = selfcards.草稿('做事风格', [{'维度': '属性', 'key': '对己类别', '值': '做事风格',\n"
    "        '验证': {'凭证锚': 'file:samples/自述凭证-样例.md#L6', '来源档': '亲验'}},\n"
    "        {'维度': '来源', 'key': '来源', '值': '亲验',\n"
    "        '验证': {'凭证锚': 'file:samples/自述凭证-样例.md#L6', '来源档': '亲验'}}])\n"
    "    r = s.upsert(d)\n"
    "    assert r['status'] == 'admitted', r\n"
    "print('MAIN-OK')\n"
)
with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    shutil.copytree(BASE / "src", tmp / "src")
    shutil.copytree(BASE / "samples", tmp / "samples")
    # 故意不拷 extras/ —— 模拟用户删掉可选层
    out = subprocess.run([sys.executable, "-c", SMOKE], cwd=tmp,
                         capture_output=True, text=True)
check("C5 删可选层主件不受影响（干净目录只拷 src/ 真跑立卡）",
      out.returncode == 0 and "MAIN-OK" in out.stdout,
      "rc=%d %s" % (out.returncode, (out.stderr or out.stdout).strip()[-120:]))

total, ok_n = len(results), sum(1 for _, ok in results if ok)
print("\n========== 汇总 ==========")
print("可选层电池 %d/%d 全过" % (ok_n, total))
sys.exit(0 if ok_n == total else 1)
