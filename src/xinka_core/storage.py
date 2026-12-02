# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波残留收口后 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明）；2026-11-27 补拷复验重拷——本件=一波残留收口后原件（F09 锚归一化/R08 补伞/M21 来源交叉校验随件入包），剥头 diff=0 验真拷对，逻辑改动见 CHANGES.md 与 补拷复验/01-补拷复验报告.md；2026-11-27 最终收针（零宽归一收口：strip/空值判同口径剥零宽——与基线原件同步改、剥头 diff=0 保持），见 最终收针/01-收针报告.md。；2026-12-03 M 批 2 修刺 N1：delete_tag 删后重过校验（不变量不保则拒删并回执缺什么——造卡/改卡/删标签同一道闸）；N4：版本头分流真接入（存量卡 xinka_compat 不合互通表=拒修订 R11，引擎盖章不合表=响亮失败，多世界并存无自动转换）。
"""A2 + A3 · 存储引擎：单库分表（jsonl 账本）+ git 可回滚 + 幂等 upsert + 防尸变。

形制〔参数表 B 段〕：账本式 jsonl、git 可回滚、单库分表、**禁双写**（反面教材：
双库双写三代并存空转）。分表 = cards.jsonl（卡修订账）/ tombstones.jsonl（墓碑账）
/ events.jsonl（事件账）——同一库目录，单一写口，不再养第二份库。

幂等（A3）：card_id upsert。同卡同身哈希 → 幂等跳过不烧账；同卡异身 → 修订 +1。
防尸变（A3）：删除 = 墓碑（不物理删、账留可回捞）；被删卡/被删标签（亡标签指纹）
一律拒绝复活——upsert 撞墓碑即拒（ZombieError）。

不变量同闸（N1，2026-12-03）：造卡/改卡（upsert 过 validate_draft）与删标签
（delete_tag 删后重过同一判据）走同一道闸——删标签不得把活卡改成不合法状态
（标签集空/来源标签缺=拒删，回执拦因码写明缺什么）。
"""
import json
import subprocess
from pathlib import Path

from . import clock, metabolism, schema, validator


class ValidationError(Exception):
    """入卡验证不过（B1/B2 拦截）。reasons=拦因码列表；detail=回执缺什么（可选）。"""

    def __init__(self, reasons, detail=""):
        self.reasons = reasons
        self.detail = detail
        super().__init__("入卡被拦: " + ",".join(reasons) + (("；" + detail) if detail else ""))


class ZombieError(Exception):
    """尸变未遂：撞墓碑（卡级/亡标签级）。"""


def author_draft(card):
    """卡记录 → 作者草稿视图（剥机管字段）——删后重过校验的同一判据口径。

    剥除面与 validate_draft 的机管锁同源（账/card_id/版本头 + 目标块机管 +
    标签 tag_id/时间 + 验证层机管），只留作者可写面，供不变量复核用。"""
    draft = {k: v for k, v in card.items()
             if k not in ("账", "card_id", "card_schema_version", "xinka_compat")}
    goal = dict(draft.get("目标") or {})
    for f in schema.MACHINE_GOAL_FIELDS:
        goal.pop(f, None)
    draft["目标"] = goal
    tags = []
    for t in draft.get("标签集") or []:
        t = dict(t)
        for f in schema.MACHINE_TAG_FIELDS:
            t.pop(f, None)
        v = dict(t.get("验证") or {})
        for f in schema.MACHINE_VERIFY_FIELDS:
            v.pop(f, None)
        t["验证"] = v
        tags.append(t)
    draft["标签集"] = tags
    return draft


class Store:
    TABLES = ("cards.jsonl", "tombstones.jsonl", "events.jsonl")

    def __init__(self, root, anchor_base=None):
        self.root = Path(root).resolve()
        self.anchor_base = Path(anchor_base).resolve() if anchor_base else self.root
        self.root.mkdir(parents=True, exist_ok=True)
        self._git_init()
        self._load()

    # ---------- 底座 ----------
    def _git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=xinka-engine",
             "-c", "user.email=xinka@local", *args],
            capture_output=True, text=True, check=False)

    def _git_init(self):
        if not (self.root / ".git").exists():
            self._git("init", "-q")
            self._git("commit", "--allow-empty", "-q", "-m", "xinka-store init")

    def _commit(self, msg):
        self._git("add", "-A")
        r = self._git("commit", "-q", "-m", msg)
        return r.returncode == 0

    def _append(self, table, record):
        """单一写口（禁双写）：所有账目都从这里落盘。"""
        record["seq"] = self.seq
        self.seq += 1
        path = self.root / table
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def _write_card(self, card):
        """卡修订落账。usage 账是事件派生数（引用即投票在 events 账），
        落盘归零防回放双计。"""
        c = json.loads(json.dumps(card, ensure_ascii=False))
        c["账"]["usage_count"] = 0
        c["账"]["last_usage"] = None
        self._append("cards.jsonl", {"op": "upsert", "card": c})

    def _read_table(self, table):
        path = self.root / table
        rows = []
        if path.exists():
            with path.open(encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not schema.is_blank(line):
                        rows.append(json.loads(line))
        return rows

    def _load(self):
        """账本回放（唯一事实源=三本 jsonl，不养影子库）。"""
        self.seq = 1
        self.cards = {}       # card_id -> 卡（最新修订，活卡）
        self.created = {}     # card_id -> 首次 created_at
        self.tombstones = {}  # card_id -> 卡级墓碑
        self.claim_tombs = []  # 亡标签墓碑（claim 级）
        self.dead_claims = set()  # 亡标签指纹（防尸变）
        self.usage = {}       # card_id -> [usage_count, last_usage]
        for row in self._read_table("cards.jsonl"):
            self.seq = max(self.seq, row.get("seq", 0) + 1)
            card = row["card"]
            cid = card["card_id"]
            self.cards[cid] = card
            self.created.setdefault(cid, card["账"]["created_at"])
        for row in self._read_table("tombstones.jsonl"):
            self.seq = max(self.seq, row.get("seq", 0) + 1)
            if row.get("op") == "delete_claim":
                self.claim_tombs.append(row)      # 亡标签：只销 claim，不销整卡
            else:
                self.tombstones[row["card_id"]] = row
            self.dead_claims.update(row.get("claim_keys") or [])
        for row in self._read_table("events.jsonl"):
            self.seq = max(self.seq, row.get("seq", 0) + 1)
            if row.get("op") == "cite":
                u = self.usage.setdefault(row["card_id"], [0, None])
                u[0] += 1
                u[1] = row.get("at")
        for cid in list(self.cards):
            if cid in self.tombstones:
                del self.cards[cid]
        for cid, (n, last) in self.usage.items():
            if cid in self.cards:
                self.cards[cid]["账"]["usage_count"] = \
                    self.cards[cid]["账"].get("usage_count", 0) + n
                if last:
                    self.cards[cid]["账"]["last_usage"] = last

    # ---------- A3 幂等 upsert + B1/B2 闸门 ----------
    def upsert(self, draft):
        ok, reasons, _per_tag = validator.validate_draft(draft, self.anchor_base)
        if not ok:
            raise ValidationError(reasons)          # B2 记忆自锁：不过就是进不去

        # 2026-11-27 返工②：card_id 只认引擎派生（草稿自带已在校验层 R09 拒——防身份劫持）
        card_id = schema.derive_card_id(draft)
        if card_id in self.tombstones:
            raise ZombieError(f"卡已删除（墓碑 {self.tombstones[card_id]['deleted_at']}），禁复活: {card_id}")

        goal_name = (draft.get("目标") or {}).get("name", "")
        for t in draft.get("标签集") or []:
            ck = schema.claim_key(goal_name, t.get("key"), t.get("值"))
            if ck in self.dead_claims:
                raise ZombieError(f"亡标签禁复活: {t.get('key')}（ck={ck}）")

        h = schema.body_hash(draft)
        prev = self.cards.get(card_id)
        if prev is not None:
            # N4 版本头分流（真选行为）：存量卡版本头不在互通表=拒修订/拒重放——
            # 多世界并存、无自动转换（改 xinka_compat 值→行为真的不同）。
            _entry, why = schema.route_compat(prev.get("xinka_compat"))
            if _entry is None:
                raise ValidationError(["R11"], detail=why)
        if prev and prev["账"]["content_hash"] == h:
            self._append("events.jsonl", {"op": "idempotent_skip", "card_id": card_id,
                                          "at": clock.stamp()})
            self._commit(f"idempotent skip {card_id}")
            return {"status": "skipped", "card_id": card_id,
                    "revision": prev["账"]["revision"]}

        card = self._admit(card_id, draft, h, prev)
        self._write_card(card)
        self.cards[card_id] = card
        self.created.setdefault(card_id, card["账"]["created_at"])
        self._append("events.jsonl", {"op": "admit", "card_id": card_id,
                                      "revision": card["账"]["revision"],
                                      "content_hash": h, "at": card["账"]["updated_at"]})
        self._commit(f"upsert {card_id} rev{card['账']['revision']}")
        return {"status": "admitted", "card_id": card_id,
                "revision": card["账"]["revision"], "card": card}

    def _admit(self, card_id, draft, h, prev):
        # N4 版本头分流：引擎盖章头必过互通表——禁静默盖章（改 XINKA_COMPAT 不同步表=响亮失败）
        _entry, why = schema.route_compat(schema.XINKA_COMPAT)
        if _entry is None:
            raise RuntimeError("引擎版本头不合互通表（禁静默盖章）: %s" % why)
        now = clock.stamp()   # 时间戳机械注入，草稿无权自带
        tags_out = []
        for i, t in enumerate(draft["标签集"], 1):
            tier = t["验证"]["来源档"]
            tags_out.append({
                "tag_id": f"t{i}",
                "维度": t["维度"], "key": t["key"], "值": t["值"],
                "验证": {"过规则": True,
                        # 2026-11-27 残留收口①：锚落盘存归一化指针（schema.norm_anchor），
                        # 不落含前导空白的原串——判定与落盘同一口径
                        "凭证锚": schema.norm_anchor(t["验证"]["凭证锚"]),
                        "置信度": schema.INIT_CONF[tier],
                        "来源档": tier, "证据数": 1, "反例数": 0, "强制重写": False},
                "时间": {"created_at": now, "last_evidence_at": now,
                        "half_life_days": metabolism.half_life_for(t["维度"])},
            })
        return {
            "card_schema_version": schema.SCHEMA_VERSION,
            "xinka_compat": schema.XINKA_COMPAT,
            "card_id": card_id,
            "card_type": draft["card_type"],
            "目标": dict(draft["目标"]),
            "标签集": tags_out,
            "账": {"revision": (prev["账"]["revision"] + 1) if prev else 1,
                  "content_hash": h,
                  "created_at": self.created.get(card_id) or now,
                  "updated_at": now,
                  "usage_count": 0, "last_usage": None,
                  "tier": "活"},
        }

    # ---------- A3 防尸变：删除=墓碑，不物理删 ----------
    def delete(self, card_id, reason=""):
        card = self.cards.get(card_id)
        if not card:
            raise KeyError(f"无此活卡: {card_id}")
        goal_name = card["目标"].get("name", "")
        cks = [schema.claim_key(goal_name, t["key"], t["值"]) for t in card["标签集"]]
        tomb = {"op": "delete", "card_id": card_id, "deleted_at": clock.stamp(),
                "reason": reason, "claim_keys": cks}
        self._append("tombstones.jsonl", tomb)
        self.tombstones[card_id] = tomb
        self.dead_claims.update(cks)
        del self.cards[card_id]
        self._append("events.jsonl", {"op": "delete", "card_id": card_id,
                                      "at": tomb["deleted_at"], "reason": reason})
        self._commit(f"delete {card_id}")
        return tomb

    def delete_tag(self, card_id, tag_id, reason=""):
        """亡标签：删标签=进墓碑指纹，此 claim 任何卡上禁复活。

        不变量同闸（N1）：删后重过 validate_draft——标签集空/来源标签缺等
        不变量不保即拒删（ValidationError，拦因码回执缺什么），墓碑/账本不动；
        删后仍合法才落墓碑+修订（与造卡/改卡同一道闸，不许删出非法活卡）。"""
        card = self.cards.get(card_id)
        if not card:
            raise KeyError(f"无此活卡: {card_id}")
        keep, gone = [], []
        for t in card["标签集"]:
            (gone if t["tag_id"] == tag_id else keep).append(t)
        if not gone:
            raise KeyError(f"无此标签: {tag_id}")
        revised = json.loads(json.dumps(card, ensure_ascii=False))
        revised["标签集"] = keep
        ok, reasons, _per_tag = validator.validate_draft(
            author_draft(revised), self.anchor_base)
        if not ok:
            # 拒删：不落墓碑不落账——回执拦因码写明缺什么（R01 标签集空 / R04 来源标签缺 …）
            raise ValidationError(reasons)
        t = gone[0]
        ck = schema.claim_key(card["目标"].get("name", ""), t["key"], t["值"])
        tomb = {"op": "delete_claim", "card_id": card_id, "deleted_at": clock.stamp(),
                "reason": reason, "claim_keys": [ck]}
        self._append("tombstones.jsonl", tomb)
        self.claim_tombs.append(tomb)
        self.dead_claims.add(ck)
        revised["账"]["revision"] += 1
        revised["账"]["updated_at"] = clock.stamp()
        self._write_card(revised)
        self.cards[card_id] = revised
        self._commit(f"delete_tag {card_id}/{tag_id}")
        return tomb

    # ---------- 用段：引用即投票（喂回选段/删段）----------
    def cite(self, card_id):
        if card_id not in self.cards:
            raise KeyError(f"无此活卡: {card_id}")
        at = clock.stamp()
        self._append("events.jsonl", {"op": "cite", "card_id": card_id, "at": at})
        self._commit(f"cite {card_id}")
        u = self.usage.setdefault(card_id, [0, None])
        u[0] += 1
        u[1] = at
        self.cards[card_id]["账"]["usage_count"] += 1
        self.cards[card_id]["账"]["last_usage"] = at
        return self.cards[card_id]["账"]["usage_count"]

    # ---------- B3 代谢落账 ----------
    def apply_evidence(self, card_id, tag_id, now_iso=None):
        card = self.cards.get(card_id)
        if not card:
            raise KeyError(f"无此活卡: {card_id}")
        for t in card["标签集"]:
            if t["tag_id"] == tag_id:
                conf = metabolism.add_evidence(t, now_iso)
                card["账"]["revision"] += 1
                card["账"]["updated_at"] = clock.stamp()
                self._write_card(card)
                self._append("events.jsonl", {"op": "evidence", "card_id": card_id,
                                              "tag_id": tag_id, "at": clock.stamp()})
                self._commit(f"evidence {card_id}/{tag_id}")
                return conf
        raise KeyError(f"无此标签: {tag_id}")

    def apply_counterexample(self, card_id, tag_id, now_iso=None):
        card = self.cards.get(card_id)
        if not card:
            raise KeyError(f"无此活卡: {card_id}")
        for t in card["标签集"]:
            if t["tag_id"] == tag_id:
                conf, forced = metabolism.add_counterexample(t, now_iso)
                card["账"]["revision"] += 1
                card["账"]["updated_at"] = clock.stamp()
                self._write_card(card)
                self._append("events.jsonl", {"op": "counterexample", "card_id": card_id,
                                              "tag_id": tag_id, "force_rewrite": forced,
                                              "at": clock.stamp()})
                self._commit(f"counterexample {card_id}/{tag_id}")
                return conf, forced
        raise KeyError(f"无此标签: {tag_id}")

    def refresh_tier(self, card_id, now=None):
        """三档沉底：只改档，不删档（归档卡仍在账，可回捞）。"""
        card = self.cards.get(card_id)
        if not card:
            raise KeyError(f"无此活卡: {card_id}")
        tier = metabolism.card_tier(card, now)
        if tier != card["账"]["tier"]:
            card["账"]["tier"] = tier
            card["账"]["revision"] += 1
            card["账"]["updated_at"] = clock.stamp()
            self._write_card(card)
            self._append("events.jsonl", {"op": "sink", "card_id": card_id,
                                          "tier": tier, "at": clock.stamp()})
            self._commit(f"sink {card_id} -> {tier}")
        return tier

    # ---------- 读口 ----------
    def get(self, card_id):
        return self.cards.get(card_id)

    def state(self):
        return json.loads(json.dumps(list(self.cards.values()), ensure_ascii=False))

    def tombstone_list(self):
        return list(self.tombstones.values()) + list(self.claim_tombs)

    # ---------- git 可回滚 ----------
    def head(self):
        return self._git("rev-parse", "HEAD").stdout.strip()

    def history(self, n=20):
        r = self._git("log", f"-{n}", "--oneline")
        return r.stdout.strip().splitlines()

    def rollback(self, commit):
        """回滚到指定提交并回放账本（账本=唯一事实源，回滚即回到当时账面）。"""
        r = self._git("reset", "--hard", commit)
        if r.returncode != 0:
            raise RuntimeError(f"git 回滚失败: {r.stderr.strip()}")
        self._load()
        return self.head()
