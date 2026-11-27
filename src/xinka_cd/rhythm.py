# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明；逻辑改动见 CHANGES.md，本件逻辑与二波副本一致）；2026-11-27 最终收针（零宽归一收口：strip/空值判同口径剥零宽——与基线原件同步改、剥头 diff=0 保持），见 最终收针/01-收针报告.md。
"""C3 · 蒸馏节奏（何时蒸/空闲蒸/配额）——参考 Codex stage1 触发制。

出处（实测拆解）：《Codex 记忆流水线（stage1/consolidation/summary/goals 公开形态）》
  §2.1 触发时机 / §2.1 资格门槛 / §2.1 增量性 / §3.2 冷却 / §4 表格。
照抄骨架（参数一一对表）：
  只在根会话启动时触发，后台异步；跳过：ephemeral / 记忆关 / 子代理会话 / 状态库不可用
  顺序：先 prune（清垃圾不耗 token）→ 配额检查 → 蒸馏
  配额下限：min_rate_limit_remaining_percent 默认 25%，不够就整体不跑
  空闲下限：updated_at <= now - 6h（范围 1–48h 可调）——不给还在干活的会话拍快照
  年龄窗：≤30 天；扫描上限 5000；单次认领 ≤16（上限 128）；并发 8；租约 1h；重试 3
  增量：水位线 last_success_watermark >= source_updated_at 即跳过（没更新不重提）
  冷却：成功后 6h（PHASE2_SUCCESS_COOLDOWN_SECONDS=21600）

自家落点：蒸馏（对话→标签，C1）挂在本节奏上跑；空闲蒸不抢交互资源。
纯文本白箱零第三方：状态走 jsonl 账（distill_jobs.jsonl），不引调度框架。
"""
import json
from pathlib import Path

from . import extract
from xinka_core import clock, schema

CONFIG = {
    "触发": "根会话启动",
    "跳过条件": ["ephemeral 会话", "features.memories 关", "子代理会话", "状态库不可用"],
    "min_idle_hours": 6,            # 空闲下限（范围 1–48）
    "min_idle_hours_range": (1, 48),
    "quota_floor_percent": 25,      # 配额下限（rate_limit_remaining ≥ 25% 才跑）
    "max_age_days": 30,             # 年龄窗
    "scan_limit": 5000,             # 扫描上限
    "max_distill_per_trigger": 16,  # 单次认领上限（Codex 16，上限 128）
    "max_distill_hard_cap": 128,
    "concurrency": 8,
    "lease_hours": 1,
    "retry": 3,
    "cooldown_hours": 6,            # 成功后冷却
    "prune": "先清垃圾再干活（不耗 token）",
    "配额语义": "本波取用 Codex 口径：剩余配额<25% 整体不跑（『配额 25%』=门槛不是份额；份额口径未钉死）",
}


def _hours(a, b):
    """两个 ISO 时刻差（小时）。"""
    return (clock.parse(b) - clock.parse(a)).total_seconds() / 3600.0


def evaluate_trigger(ctx, now_iso):
    """单会话资格判定。ctx = 会话档案 dict。返回 {"蒸馏": bool, "因": [...]}。"""
    why = []
    if ctx.get("ephemeral"):
        why.append("跳过：ephemeral 会话")
    if not ctx.get("features_memories", True):
        why.append("跳过：features.memories 关")
    if ctx.get("is_subagent"):
        why.append("跳过：子代理会话")
    if not ctx.get("state_db_ok", True):
        why.append("跳过：状态库不可用")
    if ctx.get("memory_mode") != "enabled":
        why.append("跳过：memory_mode 非 enabled")
    if ctx.get("is_current_thread"):
        why.append("跳过：当前线程不自蒸")

    idle_h = _hours(ctx["updated_at"], now_iso)
    if idle_h < CONFIG["min_idle_hours"]:
        why.append(f"跳过：空闲 {idle_h:.1f}h < {CONFIG['min_idle_hours']}h（还在干活不拍快照）")
    age_h = _hours(ctx["updated_at"], now_iso)
    if age_h > CONFIG["max_age_days"] * 24:
        why.append(f"跳过：超龄 {age_h/24:.1f}d > {CONFIG['max_age_days']}d")
    if ctx.get("last_success_watermark") and \
            ctx["last_success_watermark"] >= ctx["updated_at"]:
        why.append("跳过：水位线未前进（source_updated_at 未更新，不重提）")

    quota = ctx.get("quota_remaining_percent", 100)
    if quota < CONFIG["quota_floor_percent"]:
        why.append(f"跳过：配额余量 {quota}% < {CONFIG['quota_floor_percent']}%（整体不跑）")

    return {"蒸馏": len(why) == 0, "因": why or [f"放行：空闲 {idle_h:.1f}h ≥ 6h，配额 {quota}% ≥ 25%，水位可提"]}


def check_cooldown(last_success_at, now_iso):
    """全局冷却：成功后 6h 内不再开炉（代谢节流阀）。"""
    if not last_success_at:
        return True, "无蒸馏史，放行"
    h = _hours(last_success_at, now_iso)
    if h < CONFIG["cooldown_hours"]:
        return False, f"冷却中：距上次成功 {h:.1f}h < {CONFIG['cooldown_hours']}h"
    return True, f"冷却过：距上次成功 {h:.1f}h ≥ {CONFIG['cooldown_hours']}h"


def claim_batch(sessions, now_iso, quota_remaining_percent, last_success_at=None):
    """启动批认领：prune（纯记账）→ 全局配额/冷却 → 逐会话资格 → 按 updated_at DESC
    扫描（≤5000）→ 认领 ≤16。返回认领清单与逐会话判词。"""
    report = {"扫描": min(len(sessions), CONFIG["scan_limit"]),
              "认领": [], "跳过": [], "全局拦": []}

    ok, why = check_cooldown(last_success_at, now_iso)
    if not ok:
        report["全局拦"].append(why)
        return report
    if quota_remaining_percent < CONFIG["quota_floor_percent"]:
        report["全局拦"].append(
            f"配额余量 {quota_remaining_percent}% < {CONFIG['quota_floor_percent']}%，整体不跑")
        return report

    ordered = sorted(sessions, key=lambda s: s["updated_at"], reverse=True)
    for s in ordered[:CONFIG["scan_limit"]]:
        if len(report["认领"]) >= CONFIG["max_distill_per_trigger"]:
            break
        v = evaluate_trigger(s, now_iso)
        if v["蒸馏"]:
            report["认领"].append({"thread_id": s["thread_id"], "因": v["因"]})
        else:
            report["跳过"].append({"thread_id": s["thread_id"], "因": v["因"]})
    return report


def run_distill(session, text, dialogue_path, now_iso):
    """真蒸馏一段对话→标签→草稿（C1 总口），落 jobs 账（水位线+幂等语义）。"""
    out = extract.distill(text, dialogue_path)
    job = {"op": "stage1_distill", "thread_id": session["thread_id"],
           "source_updated_at": session["updated_at"],
           "watermark": now_iso,
           "turns": len(out["turns"]), "targets": len(out["targets"]),
           "tags": len(out["tags"]), "drafts": len(out["drafts"])}
    return job, out


class JobLedger:
    """蒸馏作业账（jsonl，单一写口）：水位线记账，防同一会话没更新重提。"""

    def __init__(self, path):
        self.path = Path(path)
        self.rows = []
        if self.path.exists():
            self.rows = [json.loads(x) for x in
                         self.path.read_text(encoding="utf-8").splitlines()
                         if not schema.is_blank(x)]

    def last_success(self):
        done = [r for r in self.rows if r.get("op") == "stage1_distill"]
        return max((r["watermark"] for r in done), default=None)

    def watermarks(self):
        return {r["thread_id"]: r["source_updated_at"]
                for r in self.rows if r.get("op") == "stage1_distill"}

    def append(self, job):
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(job, ensure_ascii=False) + "\n")
        self.rows.append(job)
