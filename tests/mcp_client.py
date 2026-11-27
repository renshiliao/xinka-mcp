#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 信卡库三波 · MCP stdio 协议客户端（测试件，标准库自实现）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
# 本程序是自由软件，依据 GNU AGPL v3（或更新版）；不带任何担保。
# 改动标注：2026-11-27 三波新增（MCP stdio 客户端——newline-delimited JSON-RPC 2.0）。
"""最小 MCP stdio 客户端（真协议面：initialize/tools/list/tools/call/ping）。

零第三方（Python 标准库）——与 server 面对面走真 JSON-RPC，
不是 import 内部函数的假测。真 agent 端（Claude Code/Codex）另有真插实测。
"""
import json
import os
import subprocess
import sys
from pathlib import Path


class MCPStdioClient:
    def __init__(self, server_script, env=None):
        e = dict(os.environ)
        e.update(env or {})
        self.proc = subprocess.Popen(
            [sys.executable, str(server_script)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=e, text=True, bufsize=1)
        self._id = 0
        self.transcript = []

    def _send(self, obj):
        line = json.dumps(obj, ensure_ascii=False)
        self.transcript.append("→ " + line)
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def _recv(self):
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("server 断流；stderr=%s" % self.proc.stderr.read())
        self.transcript.append("← " + line.strip())
        return json.loads(line)

    def request(self, method, params=None):
        self._id += 1
        self._send({"jsonrpc": "2.0", "id": self._id,
                    "method": method, "params": params or {}})
        msg = self._recv()
        if "error" in msg:
            return {"__error__": msg["error"]}
        return msg.get("result")

    def notify(self, method, params=None):
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def initialize(self):
        r = self.request("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "xinka-mcp-selftest-client", "version": "1.0.0"},
        })
        self.notify("notifications/initialized")
        return r

    def list_tools(self):
        return self.request("tools/list")

    def call_tool(self, name, arguments):
        r = self.request("tools/call", {"name": name, "arguments": arguments})
        if isinstance(r, dict) and r.get("content"):
            try:
                r["__payload__"] = json.loads(r["content"][0]["text"])
            except (ValueError, KeyError, IndexError):
                r["__payload__"] = None
        return r

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()
        return self.proc.returncode
