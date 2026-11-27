# -*- coding: utf-8 -*-
# 信卡库程序化（四波：对己卡组转移立卡）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 四波新增（自我立卡机制：九类建卡/自下而上/多卡并存/卡冲突/成长增厚改，
#   同 schema 零特权——全部映射既有引擎操作，不新增机管字段、不设旁路闸门）。
"""四波 · 自我立卡机制（设计定案件《最新信卡模式》§2 转移实装）。

核心定案（要点照转，对外用词脱敏）：自我=对己信卡组（九类多张卡）；自我立卡=把自知落成卡；
自下而上；多卡并存（场景切换=哪张卡在前面）；成长=卡在增、在厚、在改。

零特权声明：本模块不改 schema、不改验证器、不改存储——对己卡走与对象卡
完全相同的闸门（R01–R09）、幂等、墓碑、代谢。类别/场景只是普通作者标签
（对己类别/场景），不是机管字段。落盘仍走 Store 单一写口（_append），
本模块不开第二写口。

未达如实：卡冲突只做结构判（同类别+同 key+不同值+场景域重叠），
语义相反判不了——登记留裁，不加规则硬挖（详见 docs/02 §四）。
"""
import json

from xinka_core import clock

SELF_KIND = "我"                       # 目标.kind（schema GOAL_KINDS 新增项）
SELF_TYPE = "对己卡组"                  # 六卡类中的对己卡组
SELF_CATEGORIES = ("做事风格", "说话风格", "自我介绍", "北极星", "常识",
                   "做事底线", "做人底线", "能力", "关系")   # 九类（定案 2.1 表）
STAR_CATEGORY = "北极星"               # 星卡=九类之一，方向动力自卡不外挂
CATEGORY_TAG_KEY = "对己类别"
SCENE_TAG_KEY = "场景"
GENERAL_SCENE = "通用"
# 机制标签不参与卡冲突判定（它们是路由元数据不是主张）
MECHANISM_TAG_KEYS = (CATEGORY_TAG_KEY, SCENE_TAG_KEY, "来源")


def 目标名(类别, 场景=None):
    """九类卡身份（暂钉口径，留待裁）：我·<类别>[·<场景>]——card_id 仍按 kind|name 引擎派生。"""
    if 类别 not in SELF_CATEGORIES:
        raise ValueError("九类之外无对己卡: %s" % 类别)
    if 场景 and 场景 != GENERAL_SCENE:
        return "%s·%s·%s" % (SELF_KIND, 类别, 场景)
    return "%s·%s" % (SELF_KIND, 类别)


def 草稿(类别, 标签集, 场景=GENERAL_SCENE, 范围=None, name=None):
    """产出一张对己卡草稿——就是普通草稿（同 schema），不带任何机管字段。"""
    return {
        "card_type": SELF_TYPE,
        "目标": {"kind": SELF_KIND,
                 "name": name or 目标名(类别, 场景),
                 "scope": 范围 or ("对己卡组·%s（场景=%s）" % (类别, 场景))},
        "标签集": [json.loads(json.dumps(t, ensure_ascii=False)) for t in 标签集],
    }


def 立卡(store, draft):
    """自下而上立卡：一卡一卡过同闸门入库。返回 Store.upsert 结果。"""
    return store.upsert(draft)


def 活对己卡(store):
    """全部活对己卡（目标.kind=我）——一个库两个名字：对己卡=自画像。"""
    out = []
    for card in store.state():
        if card.get("目标", {}).get("kind") == SELF_KIND:
            out.append(card)
    return out


def 卡类别(card):
    """类别读法：优先 对己类别 标签；退化到目标名解析。"""
    for t in card.get("标签集", []):
        if t.get("key") == CATEGORY_TAG_KEY:
            return t.get("值")
    name = card.get("目标", {}).get("name", "")
    for c in SELF_CATEGORIES:
        if name.startswith(SELF_KIND + "·" + c):
            return c
    return None


def 卡场景集(card):
    """场景域：场景标签值；通用=全场景。缺场景标签按通用兜底。"""
    scenes = set()
    for t in card.get("标签集", []):
        if t.get("key") == SCENE_TAG_KEY:
            v = (t.get("值") or "").strip()
            if v:
                scenes.add(v)
    return scenes or {GENERAL_SCENE}


def _卡置信度均值(card):
    tags = card.get("标签集") or []
    if not tags:
        return 0.0
    return round(sum(t.get("验证", {}).get("置信度", 0.0) for t in tags) / len(tags), 4)


def 自我剖面(store):
    """自下而上长自我：自我=累计数（九类覆盖/卡数/标签数/置信度账），不是外挂件。
    只报时点无关数（原始置信度账），淡化后置信度随时钟走不入对账。"""
    cards = 活对己卡(store)
    逐类 = {c: {"卡数": 0, "标签数": 0, "平均置信度": 0.0} for c in SELF_CATEGORIES}
    覆盖 = set()
    总标签 = 0
    confs = []
    tier_count = {"亲验": 0, "转述": 0, "待验": 0}
    for card in cards:
        c = 卡类别(card)
        if c in 逐类:
            覆盖.add(c)
            逐类[c]["卡数"] += 1
            逐类[c]["标签数"] += len(card.get("标签集", []))
        总标签 += len(card.get("标签集", []))
        confs.append(_卡置信度均值(card))
        for t in card.get("标签集", []):
            tier = t.get("验证", {}).get("来源档")
            if tier in tier_count:
                tier_count[tier] += 1
    for c in SELF_CATEGORIES:
        n = 逐类[c]["卡数"]
        if n:
            ms = [_卡置信度均值(k) for k in cards if 卡类别(k) == c]
            逐类[c]["平均置信度"] = round(sum(ms) / len(ms), 4)
    return {
        "卡数": len(cards),
        "九类覆盖": len(覆盖),
        "九类齐": len(覆盖) == len(SELF_CATEGORIES),
        "标签总数": 总标签,
        "卡置信度均值": round(sum(confs) / len(confs), 4) if confs else 0.0,
        "来源档标签数": tier_count,
        "星卡在场": any(卡类别(k) == STAR_CATEGORY for k in cards),
        "逐类": 逐类,
    }


def 场景前置(store, 场景):
    """多卡并存·场景切换：哪张卡在前面。
    定序（确定性）：场景标签命中 > 通用兜底；同类多卡按 原始置信度均值降序 →
    引用数降序 → 目标名升序。返回 {类别: 前置卡}。"""
    cards = 活对己卡(store)
    前置 = {}
    for c in SELF_CATEGORIES:
        cands = [k for k in cards if 卡类别(k) == c]
        exact = [k for k in cands if 场景 in 卡场景集(k) and GENERAL_SCENE not in 卡场景集(k)]
        pool = exact or [k for k in cands if GENERAL_SCENE in 卡场景集(k) or 场景 in 卡场景集(k)]
        if not pool:
            continue
        pool.sort(key=lambda k: (-_卡置信度均值(k),
                                 -k.get("账", {}).get("usage_count", 0),
                                 k.get("目标", {}).get("name", "")))
        前置[c] = {"card_id": pool[0]["card_id"],
                  "目标": pool[0]["目标"]["name"],
                  "置信度均值": _卡置信度均值(pool[0]),
                  "并存卡数": len(cands),
                  "命中": "场景专卡" if pool[0] in exact else "通用兜底"}
    return 前置


def 查卡冲突(store):
    """卡冲突（结构判）：同类别 + 同 key + 不同值 + 场景域重叠 → 冲突登记项。
    不是虚伪是卡多——只登记不自动改卡；处置四式=划场景/增厚改/褪（作者裁）。
    未达如实：值语义相反机械判不了，只判值不等；机制标签（对己类别/场景/来源）不入判。"""
    cards = 活对己卡(store)
    组 = {}
    for card in cards:
        c = 卡类别(card)
        if c is None:
            continue
        组.setdefault(c, []).append(card)
    conflicts = []
    for c, ks in sorted(组.items()):
        按key = {}
        for card in ks:
            for t in card.get("标签集", []):
                if t.get("key") in MECHANISM_TAG_KEYS:
                    continue
                按key.setdefault(t.get("key"), []).append((card, t))
        for key, pairs in sorted(按key.items()):
            值组 = {}
            for card, t in pairs:
                值组.setdefault(t.get("值"), []).append(card)
            if len(值组) < 2:
                continue
            names = sorted(值组)
            # 场景域重叠判：任两值的卡场景集相交（通用=全场景，通配重叠）
            重叠 = False
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    a = set()
                    b = set()
                    for card in 值组[names[i]]:
                        a |= 卡场景集(card)
                    for card in 值组[names[j]]:
                        b |= 卡场景集(card)
                    if (GENERAL_SCENE in a or GENERAL_SCENE in b) or (a & b):
                        重叠 = True
            if 重叠:
                conflicts.append({
                    "类别": c, "key": key,
                    "值组": [{"值": v,
                              "卡": sorted(x["目标"]["name"] for x in 值组[v])}
                             for v in names],
                    "重叠场景": sorted({s for v in names for card in 值组[v]
                                    for s in 卡场景集(card)}),
                })
    return conflicts


def 登记冲突(store, conflicts):
    """冲突登记入事件账（走 Store 单一写口 _append，不开第二写口）。返回登记行数。"""
    n = 0
    for cf in conflicts:
        store._append("events.jsonl", {
            "op": "conflict",
            "类别": cf["类别"], "key": cf["key"],
            "值组": cf["值组"], "重叠场景": cf["重叠场景"],
            "at": clock.stamp(),
        })
        n += 1
    if n:
        store._commit("conflict register x%d" % n)
    return n


def 长卡(store, 式, draft=None, card_id=None, tag_id=None, 模式="标签"):
    """成长=卡在增、在厚、在改（四式映射既有操作，零特权）。

    增：新卡长出来——upsert 新草稿（新名=新卡）。
    厚：旧卡增厚——draft 同名多标签（upsert rev+1）；或 card_id+tag_id 加证据（apply_evidence）。
    改：旧卡改值——upsert 同名异身（rev+1，幂等哈希变）。
    褪：旧卡褪下去——模式=标签（delete_tag 亡标签）/沉底（refresh_tier）/整卡（delete 墓碑）。
    返回四式结果账（真跑数，不是手写数）。"""
    if 式 == "增":
        if draft is None:
            raise ValueError("增需要 draft")
        return {"式": "增", "结果": 立卡(store, draft)}
    if 式 == "厚":
        if draft is not None:
            return {"式": "厚", "结果": 立卡(store, draft)}
        if card_id is None or tag_id is None:
            raise ValueError("厚需要 draft 或 card_id+tag_id")
        conf = store.apply_evidence(card_id, tag_id)
        card = store.get(card_id)
        return {"式": "厚", "结果": {"置信度": conf, "revision": card["账"]["revision"]}}
    if 式 == "改":
        if draft is None:
            raise ValueError("改需要 draft")
        return {"式": "改", "结果": 立卡(store, draft)}
    if 式 == "褪":
        if 模式 == "标签":
            return {"式": "褪", "结果": store.delete_tag(card_id, tag_id, reason="成长·褪标签")}
        if 模式 == "沉底":
            return {"式": "褪", "结果": {"tier": store.refresh_tier(card_id)}}
        if 模式 == "整卡":
            return {"式": "褪", "结果": store.delete(card_id, reason="成长·褪整卡")}
        raise ValueError("褪模式只认 标签/沉底/整卡: %s" % 模式)
    raise ValueError("四式只认 增/厚/改/褪: %s" % 式)
