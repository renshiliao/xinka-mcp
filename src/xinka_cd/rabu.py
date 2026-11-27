# -*- coding: utf-8 -*-
# 信卡库程序化（拆副本：一波 xinka_core / 二波 xinka_cd）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波开源封装（附 AGPL 头与版权声明；逻辑改动见 CHANGES.md，本件逻辑与二波副本一致）。
"""D1 · 拉布四段（点查 → 扩散 → 合分 → 回写）+ D2 整体件接口（目标进→属性集出）。

出处（设计定案，设计文档 §二 任务 D + 标签学·规则8/14 布面模型）：
  点查：name×5 / cond×3 / 正文×1 —— 名字最重、条件句次之、正文兜底
  扩散：a(k) = a(k-1) × w × 0.6 —— 沿关系边（布面连线）逐圈衰减，受力点最高、附带圈递减
  合分：点查原始分 + 扩散激活分，合分排序取前 K
  回写：入选即引用（引用即投票）——cite 事件回写 events 账，喂给 B3 代谢

布面模型（标签学·规则8/14）：标签=记忆节点、连线=联想、激活=拉布=受力点+附带圈。
D2 整体件：一个函数进（目标）一个属性集出（拉布四段全在内部，外面只见一个口）——
防拆三层的整体件语义（编译件封装留 E1，本波验接口形状）。

纯文本白箱零第三方（Python 标准库）；分词=CJK 双字元 + 拉丁词（保守粗切，未达如实）。
"""
import re

from xinka_core import schema

CJK = r"\u4e00-\u9fff"
DECAY = 0.6          # 设计文档定案：a(k)=a(k-1)×w×0.6
DEFAULT_W = 0.8      # 关系边默认权重（有置信度账时取 验证.置信度）
MIN_ACTIVATION = 0.05
POINT_WEIGHTS = {"name": 5, "cond": 3, "body": 1}   # 点查权重：name×5/cond×3/正文×1
MERGE_SCALE = 5.0    # 合分时激活分的放大系数（口径〔未钉死〕：0-1 激活对齐原始分量纲）
HIT_THRESHOLD = 0.5  # 点查命中线


def _tokens(s):
    """粗切分词：CJK 双字元 + 拉丁/数字词。〔未达〕未接分词器（零第三方红线），粗切如实。"""
    s = s or ""
    out = set(re.findall(r"[A-Za-z][A-Za-z0-9_+#]*|\d+", s))
    cjk_runs = re.findall(rf"[{CJK}]+", s)
    for run in cjk_runs:
        if len(run) == 1:
            out.add(run)
        for i in range(len(run) - 1):
            out.add(run[i:i + 2])
    return out


def _overlap(q, d):
    return len(q & d) / max(1, len(q))


class 拉布引擎:
    """D1 四段 + D2 整体件。输入库=一波 Store（活卡账），回写走 Store.cite。"""

    def __init__(self, store, decay=DECAY, max_hops=2,
                 min_activation=MIN_ACTIVATION, top_k=5):
        self.store = store
        self.decay = decay
        self.max_hops = max_hops
        self.min_activation = min_activation
        self.top_k = top_k

    # ---------- 底料：活卡 + 关系边（布面连线） ----------
    def _cards(self):
        return list(self.store.state())

    def _edges(self):
        """关系边：标签 key=『关系/…』，值形如 A—B：描述（R-C2-09）。"""
        edges = {}
        name_to_cid = {}
        for c in self._cards():
            name_to_cid[c["目标"]["name"]] = c["card_id"]
        for c in self._cards():
            for t in c["标签集"]:
                if not t["key"].startswith("关系/"):
                    continue
                m = re.match(rf"([{CJK}A-Za-z0-9_]+)—([{CJK}A-Za-z0-9_]+)", t["值"])
                if not m:
                    continue
                a, b = m.group(1), m.group(2)
                if a not in name_to_cid or b not in name_to_cid:
                    continue               # 端点不成卡 = 无布面连线（不造假边）
                w = t["验证"].get("置信度") or DEFAULT_W
                for x, y in ((a, b), (b, a)):
                    edges.setdefault(name_to_cid[x], []).append((name_to_cid[y], w))
        return edges, name_to_cid

    # ---------- ① 点查（name×5 / cond×3 / 正文×1） ----------
    def 点查(self, query):
        """逐卡打分：名字命中×5 + 条件句命中×3 + 正文命中×1。返回 {card_id: 原始分}。"""
        q = _tokens(query)
        scores = {}
        for c in self._cards():
            name_t = _tokens(c["目标"]["name"])
            cond_t = _tokens(c["目标"].get("scope", "")) | set()
            for t in c["标签集"]:
                if t["key"] in ("条件行为", "印象") or t["key"].startswith("关系/"):
                    cond_t |= _tokens(t["key"] + t["值"])
            body_t = set()
            for t in c["标签集"]:
                body_t |= _tokens(t["key"] + t["值"])
            s = (POINT_WEIGHTS["name"] * _overlap(q, name_t)
                 + POINT_WEIGHTS["cond"] * _overlap(q, cond_t)
                 + POINT_WEIGHTS["body"] * _overlap(q, body_t))
            if s >= HIT_THRESHOLD:
                scores[c["card_id"]] = round(s, 4)
        return scores

    # ---------- ② 扩散（a(k)=a(k-1)×w×0.6） ----------
    def 扩散(self, point_scores):
        """受力点=点查命中（a0=点查分归一），沿关系边逐圈衰减扩散。"""
        edges, _ = self._edges()
        total = sum(point_scores.values()) or 1.0
        act = {cid: s / total for cid, s in point_scores.items()}
        diffused_new = {}
        frontier = dict(act)
        for _k in range(self.max_hops):
            nxt = {}
            for cid, a in frontier.items():
                if a < self.min_activation:
                    continue
                for nb, w in edges.get(cid, []):
                    add = a * w * self.decay          # a(k) = a(k-1) × w × 0.6
                    if add < self.min_activation:
                        continue
                    nxt[nb] = nxt.get(nb, 0.0) + add
                    if nb not in act:
                        diffused_new[nb] = diffused_new.get(nb, 0.0) + add
            for cid, v in nxt.items():
                act[cid] = act.get(cid, 0.0) + v
            frontier = nxt
            if not frontier:
                break
        return act, diffused_new

    # ---------- ③ 合分 ----------
    def 合分(self, point_scores, act, top_k=None):
        """合分 = 点查原始分 + 激活×放大系数；降序取前 K。"""
        top_k = top_k or self.top_k
        merged = []
        for cid in set(point_scores) | set(act):
            final = point_scores.get(cid, 0.0) + act.get(cid, 0.0) * MERGE_SCALE
            merged.append({"card_id": cid, "合分": round(final, 4),
                           "点查分": point_scores.get(cid, 0.0),
                           "激活分": round(act.get(cid, 0.0), 4)})
        merged.sort(key=lambda r: (-r["合分"], r["card_id"]))
        return merged[:top_k]

    # ---------- ④ 回写（引用即投票） ----------
    def 回写(self, ranked):
        """入选逐张 cite 回写 events 账（代谢投票），返回回写条数与事件对账键。"""
        n = 0
        for r in ranked:
            self.store.cite(r["card_id"])
            n += 1
        return n

    # ---------- D2 整体件：目标进 → 属性集出 ----------
    def 拉布(self, target, query=None):
        """整体件接口（一个口进一个口出）：
        target 目标名（可选 query=目标名+补充词）→ 属性集 dict。
        四段全在内部跑完；输出只带属性集与对账头，不吐中间态（防拆件语义）。"""
        q = query or target
        point = self.点查(q)
        act, diffused = self.扩散(point)
        ranked = self.合分(point, act)
        cited = self.回写(ranked)

        属性集 = {}
        for r in ranked:
            card = self.store.get(r["card_id"])
            if not card:
                continue
            for t in card["标签集"]:
                if t["维度"] not in ("属性", "置信度"):
                    continue
                属性集.setdefault(t["key"], []).append({
                    "值": t["值"],
                    "置信度": t["验证"]["置信度"],
                    "来源档": t["验证"]["来源档"],
                    "维度": t["维度"],
                    "来源卡": card["目标"]["name"],
                    "锚": t["验证"]["凭证锚"],
                    "合分": r["合分"],
                })
        return {"目标": target, "属性集": 属性集,
                "对账": {"点查命中": len(point),
                          "扩散新增": len(diffused),
                          "合分入选": len(ranked),
                          "回写": cited}}
