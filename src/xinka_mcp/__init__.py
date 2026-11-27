# -*- coding: utf-8 -*-
# 信卡库标准 MCP Server（xinka-mcp）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波新增。
"""xinka-mcp —— 信卡库程序化·第三波（E 程序化+开源 + F 对接）。

模块：contract（F1 四口契约单源）/ tools（四口工具：写卡/读卡/检索/验证）/
server（标准 MCP Server，stdio JSON-RPC 2.0）/ bridge（F2 记忆器官对接：
上行原子卡+凭证锚，下行记忆片+规矩）/ user_tags（E3 数据程序分离）。
"""
from . import contract, bridge, user_tags          # noqa: F401
from .tools import 工具箱, TOOL_IMPLS              # noqa: F401

__all__ = ["contract", "bridge", "user_tags", "工具箱", "TOOL_IMPLS"]
