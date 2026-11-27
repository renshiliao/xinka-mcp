# -*- coding: utf-8 -*-
# 信卡库程序化（四波：对己卡组转移立卡）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 四波新增（xinka_self 包口：对己立卡机制）；2026-11-27 发版调整
#   （双线分家：叙事对接件移出本包，星轴线兼容口迁 extras/ 可选层）。
"""xinka_self · 对己卡机制包（对己卡组九类 + 立卡机制四式，同 schema 零特权）。

selfcards = A 线贴卡式（对己立卡机制，同 schema 零特权）
星轴线兼容口（可选层）在 extras/star-axis-compat/，主件不引用。
"""
from . import selfcards

__all__ = ["selfcards"]
