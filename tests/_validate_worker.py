# -*- coding: utf-8 -*-
# validate_draft 双树对照 worker（输出 JSON 供对照）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
# 本程序是自由软件，依据 GNU AGPL v3（或更新版）；不带任何担保。
# 改动标注：2026-12-02 新增（AGPL §5(a)(b)）：v2 双树对照 worker；同日补 SPDX 标识头（红线自检 2.3 补格）。
"""validate_draft 双树对照 worker：按 PYTHONPATH 里的 xinka_core 跑验证，输出 JSON 供对照。
用法: PYTHONPATH=<包父目录> python3 _validate_worker.py <cards.jsonl> <anchor_base>
"""
import json
import sys

from xinka_core import schema
from xinka_core.validator import validate_draft


def strip_machine(card):
    """卡记录 → 作者草稿（剥机管字段）——同一输入双树必得同输出。"""
    draft = {k: v for k, v in card.items() if k not in ("账", "card_id")}
    goal = dict(draft.get("目标") or {})
    for f in schema.MACHINE_GOAL_FIELDS:
        goal.pop(f, None)
    draft["目标"] = goal
    tags = []
    for t in draft.get("标签集") or []:
        t = dict(t)
        for f in schema.MACHINE_TAG_FIELDS:
            t.pop(f, None)
        v = dict(t.get("验证") or {})
        for f in schema.MACHINE_VERIFY_FIELDS:
            v.pop(f, None)
        t["验证"] = v
        tags.append(t)
    draft["标签集"] = tags
    return draft


def main():
    cards_path, anchor_base = sys.argv[1], sys.argv[2]
    out = []
    for line in open(cards_path, encoding="utf-8"):
        rec = json.loads(line)
        card = rec.get("card", rec)
        for draft in (card, strip_machine(card)):
            ok, reasons, per_tag = validate_draft(draft, anchor_base)
            out.append({"ok": ok, "reasons": reasons, "per_tag": per_tag})
    print(json.dumps(out, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
