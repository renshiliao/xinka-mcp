#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# xinka-mcp · M 批 1 修刺回归件（M1-M5 五刺）
# Copyright (C) 2026 信卡库程序化贡献者
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-12-03 新增（M 批 1 五刺回归：M1 水位只前进不后退 / M2 标签并发不丢条目 /
#   M3 注入预算按最终渲染文本计 / M4 读卡 not_found 出参合形 / M5 入参类型单义禁静默强转）。
"""M 批 1 修刺回归件（真跑真数）。跑法：

  python3 tests/test_m_thorns.py            # 五刺全跑
  python3 tests/test_m_thorns.py --only M3  # 只跑一刺（变异套件按刺点名用）

五刺各带真锁行为断言（恒真断言不收）：
  M1 水位账单调：旧水位写者落账不回退、同水位重发走水位幂等跳过、随后新更新不被跳过；
  M2 用户标签并发：「忘掉」读-改-写窗口内的并发「贴」条目不被吞（锁+原子替换）；
  M3 注入预算：逐条和不超/渲染超的卡组被裁剪，层 tok=最终渲染文本估算（含换行）；
  M4 读卡出参：not_found 回执与活卡全卡都过 READ_OUT_SCHEMA oneOf 机检；
  M5 类型单义：string 字段收对象/数字/数组/布尔/空值一律 R01 拒（契约/校验器/server 同刀），
     回执写明实收类型，禁静默强转。
"""
import argparse
import json
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))

from xinka_core import validator                      # noqa: E402
from xinka_cd import inject                           # noqa: E402
from xinka_mcp import contract, user_tags             # noqa: E402
from xinka_mcp.tools import 工具箱                      # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--only", default="", help="只跑指定刺（M1|M2|M3|M4|M5）")
args = ap.parse_args()
ONLY = args.only.strip()

results = []


def check(name, cond, detail=""):
    ok = bool(cond)
    results.append((name, ok, detail))
    print(("✅" if ok else "❌"), name, ("— " + detail) if detail else "")
    return ok


SANDBOX = BASE / "out" / "m-thorns-sandbox"
EVID = "samples/凭证-样例.md"
T_OLD = "2026-12-01T00:00:00+08:00"
T_NEW = "2026-12-02T00:00:00+08:00"
T_NEWER = "2026-12-03T00:00:00+08:00"
T_NEWEST = "2026-12-04T00:00:00+08:00"


def base_draft(值="月结 60 天起", name="回款"):
    return {
        "card_type": "对象卡",
        "目标": {"kind": "对象", "name": name, "scope": "生意场回款节奏"},
        "标签集": [
            {"维度": "属性", "key": "账期", "值": 值,
             "验证": {"凭证锚": "file:" + EVID + "#L1", "来源档": "转述"}},
            {"维度": "来源", "key": "来源", "值": "转述",
             "验证": {"凭证锚": "file:" + EVID + "#L1", "来源档": "转述"}},
        ],
    }


# ---------- 契约机检（支持 oneOf；未知 type 算不合约）----------
def sch_ok(value, sch, path="$"):
    errs = []
    if not isinstance(sch, dict):
        return [path + " 契约非对象"]
    if "oneOf" in sch:
        branches = sch["oneOf"]
        if not isinstance(branches, list) or not branches:
            return [path + " oneOf 无分支"]
        hit = 0
        detail = []
        for i, b in enumerate(branches):
            e = sch_ok(value, b, "%s.oneOf[%d]" % (path, i))
            if e:
                detail += e
            else:
                hit += 1
        if hit != 1:
            errs.append("%s oneOf 未恰合一支（命中 %d）: %s" % (path, hit, detail[:4]))
        return errs
    if "enum" in sch and value not in sch["enum"]:
        return [path + " 越枚举"]
    t = sch.get("type")
    if t is None:
        return errs
    if t == "object":
        if not isinstance(value, dict):
            return [path + " 非对象"]
        for r in sch.get("required", []):
            if r not in value:
                errs.append(path + " 缺 " + r)
        props = sch.get("properties", {})
        if sch.get("additionalProperties") is False:
            errs += [path + " 多余键 " + k for k in value if k not in props]
        for k, sub in props.items():
            if k in value:
                errs += sch_ok(value[k], sub, path + "." + k)
    elif t == "array":
        if not isinstance(value, list):
            return [path + " 非数组"]
        if len(value) < sch.get("minItems", 0):
            errs.append(path + " 条数不足")
        for i, item in enumerate(value):
            if "items" in sch:
                errs += sch_ok(item, sch["items"], "%s[%d]" % (path, i))
    elif t == "string":
        if not isinstance(value, str):
            errs.append(path + " 非字符串")
        elif len(value) < sch.get("minLength", 0) or len(value) > sch.get("maxLength", 10 ** 9):
            errs.append(path + " 长度越界")
    elif t == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            errs.append(path + " 非整数")
    elif t == "boolean":
        if not isinstance(value, bool):
            errs.append(path + " 非布尔")
    else:
        errs.append("%s 契约型未知/不支持: %r" % (path, t))
    return errs


# ==================== M1 · 水位只前进不后退 ====================
def run_m1():
    print("\n========== M1 · F2 水位只前进不后退（force 不走常规写口） ==========")
    lib = SANDBOX / "m1-library"
    box = 工具箱(str(lib), anchor_base=str(BASE))
    d_b, d_c, d_d = base_draft("B 项"), base_draft("C 项"), base_draft("D 项")
    cid = None

    def ledger_last(card_id):
        last = None
        p = box.桥.水位账
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    if row.get("card_id") == card_id:
                        last = row.get("watermark")
        return last

    # 时序窗复现：旧写者过水位闸后、落账前，真实新更新抢跑完成写卡+水位落账
    real_upsert = box.store.upsert
    raced = {"done": False}

    def racing_upsert(draft):
        if not raced["done"]:
            raced["done"] = True
            raced["new"] = box.写卡(dict(d_c, source_updated_at=T_NEWER))
        return real_upsert(draft)

    box.store.upsert = racing_upsert
    r_old = box.写卡(dict(d_b, source_updated_at=T_OLD))
    box.store.upsert = real_upsert
    cid = raced["new"].get("card_id")
    check("M1a 旧水位写者落账后水位不回退（只前进不后退）",
          ledger_last(cid) == T_NEWER,
          "旧写者=%s 新更新=%s 账面末水位=%s" % (
              r_old.get("status"), raced["new"].get("status"), ledger_last(cid)))
    r_replay = box.写卡(dict(d_c, source_updated_at=T_NEWER))
    check("M1b 同水位重发走水位幂等跳过（回执带水位，不放行重提）",
          r_replay.get("status") == "skipped" and "水位" in r_replay,
          "status=%s 回执=%s" % (r_replay.get("status"), json.dumps(r_replay, ensure_ascii=False)))
    r_new = box.写卡(dict(d_d, source_updated_at=T_NEWEST))
    check("M1c 随后新更新不被跳过（水位前进）",
          r_new.get("status") == "admitted" and ledger_last(cid) == T_NEWEST,
          "status=%s 账面末水位=%s" % (r_new.get("status"), ledger_last(cid)))


# ==================== M2 · 忘掉不吞并发贴 ====================
def run_m2():
    print("\n========== M2 · 用户标签并发（忘掉读-改-写窗口不吞并发贴） ==========")
    lib = SANDBOX / "m2-library"
    if lib.exists():
        for p in lib.iterdir():
            p.unlink()
    lib.mkdir(parents=True, exist_ok=True)
    ut = user_tags.用户标签库(lib)
    ut.贴("常驻", "keep")
    ut.贴("victim", "v1")

    tl = threading.local()
    in_window = threading.Event()
    orig_load = user_tags.用户标签库._load

    def slow_load(self):
        rows = orig_load(self)
        if getattr(tl, "slow", False) and not getattr(tl, "slept", False):
            tl.slept = True
            in_window.set()
            time.sleep(0.6)   # 测试桩：把「读-改-写」窗口撑开给并发写者（非产品逻辑）
        return rows

    user_tags.用户标签库._load = slow_load
    gone = []
    box_err = []

    def forget():
        try:
            tl.slow = True
            tl.slept = False
            gone.append(ut.忘掉("victim"))
        except Exception as e:  # noqa: BLE001 — 测试桩如实报
            box_err.append("忘掉: %r" % (e,))

    def sticker():
        try:
            if not in_window.wait(5.0):
                box_err.append("贴: 等不到读-改-写窗口")
                return
            ut.贴("race-1", "r1")
        except Exception as e:  # noqa: BLE001
            box_err.append("贴: %r" % (e,))

    t1 = threading.Thread(target=forget)
    t2 = threading.Thread(target=sticker)
    t1.start()
    t2.start()
    t1.join(10)
    t2.join(10)
    user_tags.用户标签库._load = orig_load

    keys = [r["key"] for r in ut.列()]
    check("M2a 并发贴条目不被忘掉读-改-写吞掉",
          "race-1" in keys and not box_err,
          "keys=%s err=%s" % (keys, box_err))
    check("M2b 忘掉真删+常驻条目保留",
          gone == [1] and "victim" not in keys and "常驻" in keys,
          "删=%s keys=%s" % (gone, keys))


# ==================== M3 · 注入预算按最终渲染文本计 ====================
def run_m3():
    print("\n========== M3 · 注入预算（含换行分隔符，计数=渲染同源） ==========")

    # 构造口径：行估算取整后恰为整数（换行差不被逐条 ceil 吃掉）——
    # 找一行形使 est_tokens(行)==其原始小数估算，再按预算装满，制造「逐条和不超、渲染超」。
    def raw_tokens(text):
        cjk = sum(1 for ch in text if "一" <= ch <= "鿿")
        return cjk + (len(text) - cjk) * 0.4

    budget = inject.BUDGETS["常驻"]
    row = None
    for pad in range(0, 25):
        cand = {"key": "k", "值": "值" + "x" * pad,
                "置信度": 0.0, "来源档": "待验", "锚": "doc:x"}
        line = inject._render([cand])
        if inject.est_tokens(line) == raw_tokens(line):
            row = cand
            break
    check("M3a0 找到整数行形（换行差可见）", row is not None,
          "row=%s" % json.dumps(row, ensure_ascii=False) if row else "无整数行形")

    tok = inject.est_tokens(inject._render([row]))
    n = budget // tok
    rows = [dict(row) for _ in range(n)]
    naive = sum(inject.est_tokens(inject._render([r])) for r in rows)
    joined = inject.est_tokens("\n".join(inject._render([r]) for r in rows))
    check("M3a 构造「逐条和不超、渲染超」卡组",
          bool(rows) and naive <= budget and joined > budget,
          "n=%d 逐条和=%d 渲染估算=%d 预算=%d" % (len(rows), naive, joined, budget))

    out = inject.pack(rows, [], [])
    lays = out["层"]
    same_source = all(l["tok"] == inject.est_tokens(l["文本"]) for l in lays.values())
    check("M3b 层 tok=最终渲染文本估算（含换行，计数与出货同源）",
          same_source,
          "；".join("%s tok=%d 渲染估算=%d" % (k, v["tok"], inject.est_tokens(v["文本"]))
                    for k, v in lays.items()))
    fits = all(inject.est_tokens(l["文本"]) <= l["预算"] for l in lays.values())
    check("M3c 渲染全层不越预算且过预算判定正确",
          fits and out["过预算"] is False,
          "过预算=%s " % out["过预算"] + "；".join(
              "%s 渲染估算=%d/预算=%d" % (k, inject.est_tokens(v["文本"]), v["预算"])
              for k, v in lays.items()))
    check("M3d 裁剪生效（装不下整条不装，淘汰账如实）",
          lays["常驻"]["条数"] < len(rows)
          and out["淘汰账"]["常驻"]["淘汰条数"] == len(rows) - lays["常驻"]["条数"],
          "装=%d 总=%d 淘汰=%s" % (lays["常驻"]["条数"], len(rows), out["淘汰账"]["常驻"]))


# ==================== M4 · 读卡 not_found 出参合形 ====================
def run_m4():
    print("\n========== M4 · 读卡出参 oneOf（全卡 | not_found） ==========")
    lib = SANDBOX / "m4-library"
    box = 工具箱(str(lib), anchor_base=str(BASE))
    sch = contract.READ_OUT_SCHEMA
    branches = sch.get("oneOf") if isinstance(sch, dict) else None
    check("M4c 出参契约 oneOf 两支齐（活卡全卡 | not_found 规范形态）",
          isinstance(branches, list) and len(branches) == 2
          and any("not_found" in json.dumps(b, ensure_ascii=False) for b in branches),
          "READ_OUT_SCHEMA keys=%s" % (sorted(sch.keys()) if isinstance(sch, dict) else type(sch).__name__))

    receipt = box.读卡({"card_id": "xc-000000000000"})
    e1 = sch_ok(receipt, sch)
    check("M4a 读不存在卡回执过出参机检（not_found 支）",
          receipt == {"status": "not_found", "card_id": "xc-000000000000"} and not e1,
          "回执=%s 机检=%s" % (json.dumps(receipt, ensure_ascii=False), e1))

    rw = box.写卡(base_draft())
    card = box.读卡({"card_id": rw.get("card_id")})
    e2 = sch_ok(card, sch)
    check("M4b 读活卡全卡过出参机检（全卡支）",
          card.get("card_id") == rw.get("card_id") and not e2,
          "机检=%s" % e2[:4])


# ==================== M5 · 入参类型单义 ====================
M5_BAD = (("对象", {"x": 1}), ("数字", 123), ("数组", [1, 2]), ("布尔", True), ("空值", None))

M5_FIELDS = (
    ("card_type", lambda d, v: d.update({"card_type": v}), ("properties", "card_type")),
    ("目标.kind", lambda d, v: d["目标"].update({"kind": v}), ("properties", "目标", "properties", "kind")),
    ("目标.name", lambda d, v: d["目标"].update({"name": v}), ("properties", "目标", "properties", "name")),
    ("目标.scope", lambda d, v: d["目标"].update({"scope": v}), ("properties", "目标", "properties", "scope")),
    ("标签集[1].维度", lambda d, v: d["标签集"][0].update({"维度": v}),
     ("properties", "标签集", "items", "properties", "维度")),
    ("标签集[1].key", lambda d, v: d["标签集"][0].update({"key": v}),
     ("properties", "标签集", "items", "properties", "key")),
    ("标签集[1].值", lambda d, v: d["标签集"][0].update({"值": v}),
     ("properties", "标签集", "items", "properties", "值")),
    ("标签集[1].验证.凭证锚", lambda d, v: d["标签集"][0]["验证"].update({"凭证锚": v}),
     ("properties", "标签集", "items", "properties", "验证", "properties", "凭证锚")),
    ("标签集[1].验证.来源档", lambda d, v: d["标签集"][0]["验证"].update({"来源档": v}),
     ("properties", "标签集", "items", "properties", "验证", "properties", "来源档")),
)


def _schema_type(path):
    node = contract.DRAFT_SCHEMA
    for k in path:
        node = node[k]
    return node.get("type")


def run_m5():
    print("\n========== M5 · 入参类型单义（非 string 直接拒，禁静默强转） ==========")
    # ① 契约面：同名字段在 DRAFT_SCHEMA 全钉 string
    bad_decl = [(f, p, _schema_type(p)) for f, _m, p in M5_FIELDS if _schema_type(p) != "string"]
    check("M5a 契约面 string 字段全钉 string（无分叉）",
          not bad_decl, "分叉=%s" % bad_decl)

    # ② 校验器面：对象/数字/数组/布尔/空值 逐字段逐型 → 唯一定案 R01（不静默强转）
    miss = []
    for field, mutate, _p in M5_FIELDS:
        for tname, val in M5_BAD:
            d = base_draft()
            mutate(d, val)
            ok, reasons, _per = validator.validate_draft(d, str(BASE))
            hit = (not ok) and set(reasons) == {"R01"}
            if not hit:
                miss.append("%s×%s→%s" % (field, tname, sorted(set(reasons))))
    check("M5b 校验器面 %d 案全拒且唯一定案 R01（%d 字段×%d 型）"
          % (len(M5_FIELDS) * len(M5_BAD), len(M5_FIELDS), len(M5_BAD)),
          not miss, "；".join(miss[:6]))

    # ③ server 面（真插 stdio）：与契约/校验器同刀 + 回执写明实收类型
    sys.path.insert(0, str(BASE / "tests"))
    from mcp_client import MCPStdioClient                   # noqa: E402
    c = MCPStdioClient(BASE / "src" / "xinka_mcp" / "server.py",
                       env={"XINKA_LIBRARY": str(SANDBOX / "m5-library"),
                            "XINKA_ANCHOR_BASE": str(BASE)})
    try:
        c.initialize()
        smiss = []
        for field, mutate, _p in (("目标.name", M5_FIELDS[2][1], None),
                                  ("标签集[1].值", M5_FIELDS[6][1], None)):
            for tname, val in M5_BAD:
                d = base_draft()
                mutate(d, val)
                pv = c.call_tool("xinka_validate", d)["__payload__"]
                pw = c.call_tool("xinka_write_card", d)["__payload__"]
                errs_v = pv.get("拦因码") or []
                errs_w = pw.get("拦因码") or []
                noted = (pv.get("类型误") or []) + (pw.get("类型误") or [])
                hit = (pv.get("ok") is False and errs_v == ["R01"]
                       and pw.get("status") == "rejected" and errs_w == ["R01"]
                       and any(n.get("字段") == field for n in noted))
                if not hit:
                    smiss.append("%s×%s v=%s w=%s 注=%s" % (
                        field, tname, errs_v, errs_w, noted))
        check("M5c server 面与契约/校验器同刀（拒+R01+回执写明类型）",
              not smiss, "；".join(smiss[:6]))
    finally:
        c.close()

    # ④ 一致性总断言：三层对同一坏值同一答案
    d = base_draft()
    d["目标"].update({"name": {"x": 1}})
    layer_contract = _schema_type(("properties", "目标", "properties", "name")) == "string"
    ok_v, reasons_v, _ = validator.validate_draft(d, str(BASE))
    check("M5d 三层一致性（契约=string/校验器=R01 拒/server 同判）",
          layer_contract and (not ok_v) and set(reasons_v) == {"R01"},
          "契约type=%s 校验器=%s" % (_schema_type(("properties", "目标", "properties", "name")),
                                     sorted(set(reasons_v))))


RUNNERS = {"M1": run_m1, "M2": run_m2, "M3": run_m3, "M4": run_m4, "M5": run_m5}

print("xinka-mcp · M 批 1 修刺回归件（真跑）%s" % (("(只跑 %s)" % ONLY) if ONLY else ""))
if SANDBOX.exists():
    import shutil
    shutil.rmtree(SANDBOX)
SANDBOX.mkdir(parents=True)

for key in ("M1", "M2", "M3", "M4", "M5"):
    if ONLY and key != ONLY:
        continue
    RUNNERS[key]()

total = len(results)
ok_n = sum(1 for _, ok, _ in results if ok)
print("\n========== 汇总 ==========")
print("M 批 1 回归件： %d/%d %s" % (ok_n, total, "全过" if ok_n == total else "有红"))
if ok_n < total:
    print("Miss 明细：")
    for name, ok, detail in results:
        if not ok:
            print("  ❌", name, "—", detail)
sys.exit(0 if ok_n == total else 1)
