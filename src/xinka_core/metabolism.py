# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波返工后 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明；逻辑改动见 CHANGES.md，本件逻辑与基线副本一致）。
"""B3 · 置信度代谢（涨慢跌狠 + 半衰期 90/180/365 + 三档沉底）。

定稿方向〔设计定案〕：证据+1 涨一点，反例+1 跌一截；反例满 3 条强制重写；
半衰期 90/180/365 天按维到期自动淡化；三档沉底（活/休眠/归档）只沉底不删档。
〔未钉死·待实测〕：涨跌步长具体数值、维度↔半衰映射——参数表 G 节明示未钉，
此处取暂定值先行（方向合规：涨 0.05 < 跌 0.25），联调实测后改数走改前备份共契。
"""
import datetime

from . import clock

# 涨慢跌狠步长〔未钉死·暂定〕
RISE_STEP = 0.05      # 证据 +1 → 涨一点
FALL_STEP = 0.25      # 反例 +1 → 跌一截
FORCE_REWRITE_AT = 3  # 反例满 3 条强制重写〔定稿值〕

# 半衰期（天）按标签维度〔值 90/180/365 定稿；维度映射未钉死·暂定〕
HALF_LIFE = {"时间": 90, "属性": 180, "置信度": 180, "来源": 365, "凭证": 365}

# 三档沉底阈值（淡化后置信度）〔未钉死·暂定〕
TIER_HI = 0.6   # ≥0.6 活（热）
TIER_MID = 0.3  # ≥0.3 休眠（温）；<0.3 归档（冷）


def half_life_for(dim):
    return HALF_LIFE.get(dim, 180)


def effective_confidence(conf, last_evidence_at_iso, half_life_days, now=None):
    """淡化后置信度 = 原置信度 × 0.5^(年龄/半衰期)。到期自动淡化，不改原账。"""
    now = now or clock.now_dt()
    if isinstance(last_evidence_at_iso, str):
        last = clock.parse(last_evidence_at_iso)
    else:
        last = last_evidence_at_iso
    age_days = max(0.0, (now - last).total_seconds() / 86400.0)
    return conf * (0.5 ** (age_days / float(half_life_days)))


def add_evidence(tag, now_iso=None):
    """证据 +1：小涨（涨慢）。刷新 last_evidence_at（保鲜起点）。"""
    v = tag.setdefault("验证", {})
    v["置信度"] = round(min(1.0, v.get("置信度", 0.0) + RISE_STEP), 4)
    v["证据数"] = v.get("证据数", 0) + 1
    t = tag.setdefault("时间", {})
    t["last_evidence_at"] = now_iso or clock.stamp()
    return v["置信度"]


def add_counterexample(tag, now_iso=None):
    """反例 +1：大跌（跌狠）。反例满 3 条置强制重写旗（不许原样赖着）。"""
    v = tag.setdefault("验证", {})
    v["置信度"] = round(max(0.0, v.get("置信度", 0.0) - FALL_STEP), 4)
    v["反例数"] = v.get("反例数", 0) + 1
    v["强制重写"] = v["反例数"] >= FORCE_REWRITE_AT
    return v["置信度"], v["强制重写"]


def tier_of(effective_conf):
    """三档沉底：活 / 休眠 / 归档。只改档不删档。"""
    if effective_conf >= TIER_HI:
        return "活"
    if effective_conf >= TIER_MID:
        return "休眠"
    return "归档"


def card_tier(card, now=None):
    """卡档 = 全标签淡化置信度均值过档位阈值。"""
    tags = card.get("标签集") or []
    if not tags:
        return "归档"
    now = now or clock.now_dt()
    effs = []
    for t in tags:
        v = t.get("验证", {})
        tm = t.get("时间", {})
        effs.append(effective_confidence(
            v.get("置信度", 0.0),
            tm.get("last_evidence_at", tm.get("created_at")),
            tm.get("half_life_days", half_life_for(t.get("维度"))),
            now))
    return tier_of(sum(effs) / len(effs))


def tag_effectives(card, now=None):
    """逐标签淡化置信度账（数据说话用）。"""
    now = now or clock.now_dt()
    out = []
    for t in card.get("标签集") or []:
        v = t.get("验证", {})
        tm = t.get("时间", {})
        eff = effective_confidence(
            v.get("置信度", 0.0),
            tm.get("last_evidence_at", tm.get("created_at")),
            tm.get("half_life_days", half_life_for(t.get("维度"))),
            now)
        out.append({"tag_id": t.get("tag_id"), "维度": t.get("维度"),
                    "key": t.get("key"), "置信度": v.get("置信度"),
                    "淡化后": round(eff, 4), "档": tier_of(eff)})
    return out
