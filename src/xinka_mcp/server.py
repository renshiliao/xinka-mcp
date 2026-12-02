#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 信卡库 MCP Server（标准 MCP 插件——一个 Server 谁都能插）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波新增（E1 整体件封装：一波 Store + 二波拉布 →
# 标准 MCP Server 四工具；stdio JSON-RPC 2.0，纯文本零第三方，禁私有接口）；2026-11-27 最终收针（协议三疵：params 非对象/工具名/arguments 回 -32602 Invalid params、通知（无 id）零回执——JSON-RPC §4.1），见 最终收针/01-收针报告.md。
"""xinka-mcp · 信卡库标准 MCP Server（stdio 传输，MCP 规范 2025-06-18）。

用法（任何 MCP 客户端通用，Claude Code / Codex / 任意 agent）：
  command: python3
  args:    [<本目录>/src/xinka_mcp/server.py]
  env:     XINKA_LIBRARY=<库根目录>   （用户标签/卡库数据=本地明文，用户主权）
           XINKA_ANCHOR_BASE=<锚基>   （file: 锚存在性验的基，默认=库根）

协议面只开标准 MCP 方法（initialize / notifications/initialized /
tools/list / tools/call / ping）——禁私有接口（设计定案）。
四工具 = 写卡/读卡/检索/验证，契约见 contract.py（F1 单源）。

守密边界（设计定案）：开源的是结构（schema/算法框架）；匹配/推导扩展引擎=
核心引擎扩展件，卖结论不卖推导——本 Server 不含扩展件。
"""
import json
import os
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1]
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from xinka_mcp import contract                      # noqa: E402
from xinka_mcp.tools import 工具箱, TOOL_IMPLS      # noqa: E402

SERVER_INFO = {"name": "xinka-mcp", "version": "1.0.0"}
PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")


def log(msg):
    """日志只走 stderr（stdout 是协议通道，禁污染）。"""
    sys.stderr.write("[xinka-mcp] %s\n" % msg)
    sys.stderr.flush()


def make_box():
    lib = os.environ.get("XINKA_LIBRARY") or str(Path.cwd() / "xinka-library")
    anchor = os.environ.get("XINKA_ANCHOR_BASE") or lib
    box = 工具箱(lib, anchor_base=anchor)
    log("库根=%s 锚基=%s" % (lib, anchor))
    # 写口信任边界回执（N6）：未配置共享密钥=本地 stdio 信任边界（维持现状，如实报）；
    # 配置了 XINKA_WRITE_TOKEN 则写口收 _auth 校验。
    if box.write_token:
        log("写口信任边界=共享密钥已配置（XINKA_WRITE_TOKEN，写口收 _auth 校验）")
    else:
        log("写口信任边界=本地 stdio（未配置 XINKA_WRITE_TOKEN——维持现状，调用方皆可信）")
    return box


class Server:
    def __init__(self, box):
        self.box = box
        self.initialized = False
        self._silent = False      # 通知（无 id）零回执闸（2026-11-27 最终收针②）

    # ---------- JSON-RPC 底座 ----------
    def reply(self, msg_id, result):
        self.send({"jsonrpc": "2.0", "id": msg_id, "result": result})

    def reply_error(self, msg_id, code, message):
        self.send({"jsonrpc": "2.0", "id": msg_id,
                   "error": {"code": code, "message": message}})

    def send(self, obj):
        if self._silent:
            # 2026-11-27 最终收针②（协议三疵·通知回执）：JSON-RPC 2.0 §4.1——
            # Server MUST NOT reply to a Notification。回执吞掉、副作用照常执行入账。
            log("通知零回执（吞回执）: %s"
                % json.dumps(obj, ensure_ascii=False)[:160])
            return
        sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    # ---------- 方法分派（标准面，禁私有接口） ----------
    def dispatch(self, msg):
        method = msg.get("method")
        msg_id = msg.get("id")
        is_notification = "id" not in msg
        self._silent = is_notification   # 通知零回执（回执闸在 send）
        params = msg.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            # 2026-11-27 最终收针②（协议三疵·错码）：params 非对象（数组/标量）——
            # JSON-RPC 2.0 规范码 -32602 Invalid params（原 -32603 internal 口径小疵已对齐）
            self.reply_error(msg_id, -32602,
                             "Invalid params: params 须为对象（本 Server 全部方法=具名参数）")
            return
        if is_notification and method == "tools/call":
            log("通知式 tools/call（无 id）：零回执，副作用照常执行入账（JSON-RPC 通知语义）")

        if method == "initialize":
            want = params.get("protocolVersion")
            ver = want if want in SUPPORTED_PROTOCOLS else PROTOCOL_VERSION
            self.initialized = True
            self.reply(msg_id, {
                "protocolVersion": ver,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": "信卡库四口：xinka_write_card（写卡）/"
                                "xinka_read_card（读卡）/xinka_search（检索）/"
                                "xinka_validate（验证）。契约见 tools/list；"
                                "机管字段私填即拦（R09），凭证锚只存指针。",
            })
        elif method == "notifications/initialized":
            self.initialized = True          # 通知，无回执
        elif method == "ping":
            self.reply(msg_id, {})
        elif method == "tools/list":
            self.reply(msg_id, {"tools": contract.tool_descriptors()})
        elif method == "tools/call":
            self.handle_tool_call(msg_id, params)
        elif is_notification:
            pass                             # 未知通知：静默忽略（协议允许）
        else:
            self.reply_error(msg_id, -32601, "Method not found: %r（本 Server 只开标准 MCP 面）" % method)

    def handle_tool_call(self, msg_id, params):
        name = params.get("name")
        if not isinstance(name, str):
            self.reply_error(msg_id, -32602, "Invalid params: 工具名缺/非字符串")
            return
        args = params.get("arguments")
        if args is None:
            args = {}
        if not isinstance(args, dict):
            self.reply_error(msg_id, -32602, "Invalid params: arguments 须为对象")
            return
        impl = TOOL_IMPLS.get(name)
        if not impl:
            self.reply_error(msg_id, -32602, "未知工具: %r（四口=%s）"
                             % (name, "/".join(TOOL_IMPLS)))
            return
        try:
            result = impl[1](self.box, args)
            payload = json.dumps(result, ensure_ascii=False)
            self.reply(msg_id, {"content": [{"type": "text", "text": payload}],
                                "structuredContent": result,
                                "isError": False})
        except Exception as e:               # 未预期内错：如实报，不吞
            self.reply(msg_id, {"content": [{"type": "text",
                                             "text": json.dumps(
                                                 {"error": type(e).__name__, "detail": str(e)},
                                                 ensure_ascii=False)}],
                                "isError": True})

    # ---------- 主循环（newline-delimited JSON-RPC，stdio） ----------
    def serve_forever(self):
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                # ①N-03（2026-12-02 修件三批）：坏行回执不受上一条通知的零回执闸影响——
                # 坏行无 id 无通知语义，-32700 必达（旧码 _silent 残留吞回执，客户端无从对轴）
                self._silent = False
                self.reply_error(None, -32700, "Parse error")
                continue
            try:
                self.dispatch(msg)
            except Exception as e:
                msg_id = msg.get("id") if isinstance(msg, dict) else None
                log("dispatch 异常: %r" % e)
                if msg_id is not None:
                    self.reply_error(msg_id, -32603, "Internal error: %s" % e)
            finally:
                # ①N-03：通知态只作用于本条报文——出 dispatch 即复位，防状态泄漏进错误回执路径
                self._silent = False


def main():
    box = make_box()
    log("serverInfo=%s protocol=%s tools=%s"
        % (SERVER_INFO["name"], PROTOCOL_VERSION, "/".join(TOOL_IMPLS)))
    Server(box).serve_forever()


if __name__ == "__main__":
    main()
