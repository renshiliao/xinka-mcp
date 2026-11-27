# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明；逻辑改动见 CHANGES.md，本件逻辑与二波副本一致）。
"""xinka_cd —— 信卡库程序化·第二波（C 蒸馏 + D 检索）
模块：extract(C1+C2 对话提取/规则) / rhythm(C3 蒸馏节奏) /
      rabu(D1 拉布四段 + D2 整体件) / inject(D3 三层注入预算)
依赖：仅一波 xinka_core（拆副本）+ Python 标准库。纯文本白箱零第三方。
"""
from . import extract, rhythm, rabu, inject

__all__ = ["extract", "rhythm", "rabu", "inject"]
