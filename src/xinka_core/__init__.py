# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波返工后 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明；逻辑改动见 CHANGES.md，本件逻辑与基线副本一致）。
"""xinka_core —— 信卡库程序化·第一波（A 地基 + B 闸门）
纯文本白箱；零第三方依赖（Python 标准库）。
模块：schema(A1 结构) / clock(机械时间戳) / validator(B1+B2 闸门) /
      metabolism(B3 置信度代谢) / storage(A2+A3 存储·幂等·防尸变)
"""
from . import schema, clock, validator, metabolism
from .storage import Store, ValidationError, ZombieError

__all__ = ["schema", "clock", "validator", "metabolism",
           "Store", "ValidationError", "ZombieError"]
