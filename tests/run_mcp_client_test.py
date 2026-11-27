#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 信卡库三波 · ⑥ 真插实测（A：MCP 协议客户端真插四口）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
# 本程序是自由软件，依据 GNU AGPL v3（或更新版）；不带任何担保。
# 改动标注：2026-11-27 三波新增。
"""⑥ 真插实测 A 段：真 MCP 客户端（协议面 stdio JSON-RPC）接入真 Server 跑四口全通。

真客户端=独立进程 spawn server.py，走 initialize→tools/list→tools/call 真协议，
不是 import 内部函数。B 段（Codex agent 真插真调）见 out/真插实测-codex.txt。
跑法：python3 tests/run_mcp_client_test.py   —— 报告落 out/真插实测-协议客户端.txt
"""
import json
import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "tests"))
from mcp_client import MCPStdioClient            # noqa: E402

SANDBOX = BASE / "out" / "mcp-client-sandbox"
if SANDBOX.exists():
    shutil.rmtree(SANDBOX)
LIB = SANDBOX / "library"
LIB.mkdir(parents=True)

SERVER = BASE / "src" / "xinka_mcp" / "server.py"
ATOMS = json.loads((BASE / "samples" / "原子卡-样例.json").read_text(encoding="utf-8"))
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
bad_draft = json.loads(json.dumps(draft))
bad_draft["标签集"][0]["验证"]["凭证锚"] = "这个锚是一段原文不是指针"

lines = []


def say(s):
    lines.append(s)
    print(s)


c = MCPStdioClient(SERVER, env={"XINKA_LIBRARY": str(LIB), "XINKA_ANCHOR_BASE": str(BASE)})
try:
    init = c.initialize()
    say("1. initialize → protocolVersion=%s serverInfo=%s"
        % (init.get("protocolVersion"), init.get("serverInfo")))
    tools = [t["name"] for t in c.list_tools()["tools"]]
    say("2. tools/list → %s" % tools)

    r = c.call_tool("xinka_validate", bad_draft)
    p = r["__payload__"]
    say("3. xinka_validate（谎锚负例）→ ok=%s 拦因码=%s" % (p["ok"], p["拦因码"]))
    assert not p["ok"] and "R07" in p["拦因码"]

    r = c.call_tool("xinka_validate", draft)
    p = r["__payload__"]
    say("4. xinka_validate（真草稿）→ ok=%s 拦因码=%s" % (p["ok"], p["拦因码"]))
    assert p["ok"]

    r = c.call_tool("xinka_write_card", draft)
    p = r["__payload__"]
    say("5. xinka_write_card → %s" % json.dumps(p, ensure_ascii=False))
    assert p["status"] == "admitted"
    cid = p["card_id"]

    r = c.call_tool("xinka_read_card", {"card_id": cid})
    p = r["__payload__"]
    say("6. xinka_read_card → 目标=%s 标签=%d 条" % (p["目标"]["name"], len(p["标签集"])))

    r = c.call_tool("xinka_search", {"target": "回款", "query": "回款 账期"})
    p = r["__payload__"]
    say("7. xinka_search → 对账=%s 属性集键=%s" % (json.dumps(p["对账"], ensure_ascii=False),
                                                  list(p["属性集"].keys())))

    r = c.call_tool("xinka_search", {"target": "回款", "mode": "记忆片"})
    p = r["__payload__"]
    say("8. xinka_search(mode=记忆片) → %d 片，首片键=%s"
        % (len(p["记忆片"]), sorted(p["记忆片"][0].keys()) if p["记忆片"] else []))

    # 上行原子卡一张（F2）——经工具口入
    sys.path.insert(0, str(BASE / "src"))
    from xinka_mcp import bridge                     # noqa: E402
    draft2, meta = bridge.原子卡转草稿(ATOMS[1])
    r = c.call_tool("xinka_write_card", draft2)
    p = r["__payload__"]
    say("9. 上行原子卡→写卡 → status=%s card_id=%s" % (p["status"], p["card_id"]))

    say("真插实测 A 段：四口 + F2 上行 全通 ✅")
finally:
    rc = c.close()
    say("server 退出码=%s" % rc)

out = BASE / "out" / "真插实测-协议客户端.txt"
out.write_text("\n".join(lines) + "\n\n===== 协议逐行转录（前后各 40 行节选）=====\n"
               + "\n".join(c.transcript[:40] + ["..."] + c.transcript[-20:]) + "\n",
               encoding="utf-8")
print("报告 →", out)
