# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波返工后 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明；逻辑改动见 CHANGES.md，本件逻辑与基线副本一致）。
"""机械时间戳（时间器官落地件）：
时间只许机械注入（机钟），禁手编——手编时间戳是负例，验证器必拦（R09）。
"""
import datetime


def now_dt():
    """机钟当前时刻（UTC aware）。"""
    return datetime.datetime.now(datetime.timezone.utc)


def stamp(dt=None):
    """机械时间戳：ISO-8601 秒精度。只由引擎调用，草稿私填即拒。"""
    dt = dt or now_dt()
    return dt.astimezone(datetime.timezone.utc).isoformat(timespec="seconds")


def parse(iso):
    """解析 stamp() 产出的 ISO 串。"""
    return datetime.datetime.fromisoformat(iso)
