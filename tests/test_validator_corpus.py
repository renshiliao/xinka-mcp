#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# xinka-mcp · validator 回归语料（N2：固定卡集×期望判定/拦因码逐条断言）
# Copyright (C) 2026 信卡库程序化贡献者
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-12-03 新增（M 批 2 修刺 N2：双树差分只锁 schema 面——validator 同步
#   改坏两树差分仍=0；本语料锁 validator 行为真值：固定卡集×期望 ok/拦因码逐条精确断言）。
"""validator 回归语料（真跑真数）。跑法：

  python3 tests/test_validator_corpus.py          # 语料逐案断言
  python3 tests/test_validator_corpus.py --list   # 只列语料（不判）

口径（N2 规则面）：
  tests/test_schema_v2.py 的 golden 双树差分**只锁 schema**（两树共用现行 validator，
  validator 同步改坏差分仍=0）；**validator 行为真值由本语料锁**——每案给定期望
  ok 与拦因码集合（精确匹配，不「含」不「大致」），改坏任一判定即红。

语料覆盖：正例（最小合法/多标签/低报不拦/对己卡）+ 负例 R01-R09 逐码（结构/目标/
来源/缺来源/锚形/锚存在/守密/合规/机管）+ 类型单义 R01。锚基=仓根（file: 锚指 samples/
实件）。期望值=引擎真值（2026-12-03 实测锁定）；语义级「该不该拦」另账，本表只锁行为真值。
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))

from xinka_core import validator                      # noqa: E402

EVID = "samples/凭证-样例.md"
ANCHOR = "file:" + EVID + "#L1"
A1 = {"凭证锚": ANCHOR, "来源档": "转述"}


def _tag(key, 值, 维度="属性", 锚=None, 档="转述"):
    return {"维度": 维度, "key": key, "值": 值,
            "验证": {"凭证锚": ANCHOR if 锚 is None else 锚, "来源档": 档}}


def _src(值="转述", 锚=None, 档=None):
    return {"维度": "来源", "key": "来源", "值": 值,
            "验证": {"凭证锚": ANCHOR if 锚 is None else 锚, "来源档": 值 if 档 is None else 档}}


def _draft(name="回款", tags=None, card_type="对象卡", kind="对象", scope="生意场回款节奏"):
    return {
        "card_type": card_type,
        "目标": {"kind": kind, "name": name, "scope": scope},
        "标签集": tags if tags is not None else [
            _tag("账期", "月结 60 天起"), _src(),
        ],
    }


def _with_goal_extra(extra):
    d = _draft()
    d["目标"] = dict(d["目标"], **extra)
    return d


def _with_tag0(mut):
    d = _draft(tags=[_tag("账期", "月结 60 天起"), _src()])
    mut(d["标签集"][0])
    return d


CORPUS = [
    # ---- 正例（正例也要真过——恒真断言不收） ----
    ("P01 最小合法两标签", _draft(), True, set()),
    ("P02 多标签合法（全亲验+来源亲验）", _draft(tags=[
        _tag("账期", "月结 60 天起", 档="亲验"),
        _tag("定金", "30%", 档="亲验"),
        {"维度": "凭证", "key": "合同", "值": "见凭证件第 1 行",
         "验证": {"凭证锚": ANCHOR, "来源档": "亲验"}},
        _src("亲验", 档="亲验"),
    ]), True, set()),
    ("P03 低报不拦（来源标签弱于他标签档）", _draft(tags=[
        _tag("账期", "月结 60 天起", 档="亲验"), _src("待验", 档="待验"),
    ]), True, set()),
    ("P04 对己卡合法（kind=我）", _draft(
        name="我·做事风格", kind="我", scope="通用",
        tags=[_tag("作业习惯", "批量跑测再交件", 档="亲验"), _src("亲验", 档="亲验")]), True, set()),

    # ---- R01 结构不合 ----
    ("R01a 草稿非对象", "not-a-draft", False, {"R01"}),
    ("R01b 顶层未知键", dict(_draft(), 备注="私货"), False, {"R01"}),
    ("R01c card_type 越类", _draft(card_type="怪卡"), False, {"R01"}),
    ("R01d 标签集空", _draft(tags=[]), False, {"R01", "R04"}),
    ("R01e 标签集非数组", _draft(tags="两标签"), False, {"R01", "R04"}),
    ("R01f 值空", _draft(tags=[_tag("账期", "  "), _src()]), False, {"R01"}),
    ("R01g 值超长一锅烩", _draft(tags=[_tag("账期", "长" * 401), _src()]), False, {"R01"}),
    ("R01h 维度越界", _draft(tags=[_tag("账期", "月结", 维度="杂"), _src()]), False, {"R01"}),
    ("R01i key 空", _draft(tags=[_tag("", "月结"), _src()]), False, {"R01"}),
    ("R01j 标签层未知键", _with_tag0(lambda t: t.update({"私货": "x"})), False, {"R01"}),
    ("R01k 验证层未知键", _with_tag0(
        lambda t: t["验证"].update({"私货": "x"})), False, {"R01"}),
    ("R01l 标签非对象", _draft(tags=["字符串标签", _src()]), False, {"R01"}),
    ("R01m 目标未知键", _with_goal_extra({"私货": "x"}), False, {"R01"}),

    # ---- R02 目标缺名/越类 ----
    ("R02a 目标缺名", _draft(name=""), False, {"R02"}),
    ("R02b kind 越界", _draft(kind="外星"), False, {"R02"}),
    ("R02c scope 空", _draft(scope=""), False, {"R02"}),
    ("R02d 目标非对象", dict(_draft(), 目标="目标非对象"), False, {"R02"}),

    # ---- R03 来源档非法/自相矛盾/超售 ----
    ("R03a 来源档非法", _draft(tags=[
        _tag("账期", "月结", 档="听说"), _src()]), False, {"R03"}),
    ("R03b 自证矛盾（来源标签值≠自身档）", _draft(tags=[
        _tag("账期", "月结"), _src("亲验", 档="转述")]), False, {"R03"}),
    ("R03c 超售高报（来源值强于最弱标签档）", _draft(tags=[
        _tag("账期", "月结", 档="待验"), _src("亲验", 档="亲验")]), False, {"R03"}),

    # ---- R04 来源标签缺失/不合要件 ----
    ("R04a 缺来源标签", _draft(tags=[_tag("账期", "月结")]), False, {"R04"}),
    ("R04b 来源标签值越三档（不构成来源标签）", _draft(tags=[
        _tag("账期", "月结"),
        {"维度": "来源", "key": "来源", "值": "听说",
         "验证": {"凭证锚": ANCHOR, "来源档": "转述"}}]), False, {"R04"}),

    # ---- R05 锚缺失/不合指针语法 ----
    ("R05a 锚缺字段", _draft(tags=[
        {"维度": "属性", "key": "账期", "值": "月结", "验证": {"来源档": "转述"}}, _src()]),
     False, {"R05"}),
    ("R05b 锚非指针形（无空白单串）", _draft(tags=[
        _tag("账期", "月结", 锚="notafilepointer"), _src()]), False, {"R05"}),
    ("R05c 验证块非对象（锚随之缺+来源档缺）", _draft(tags=[
        {"维度": "属性", "key": "账期", "值": "月结", "验证": "锚呢"}, _src()]),
     False, {"R03", "R05"}),

    # ---- R06 锚不存在/越出锚基 ----
    ("R06a 锚指向不存在", _draft(tags=[
        _tag("账期", "月结", 锚="file:samples/无此件.md"), _src()]), False, {"R06"}),
    ("R06b 锚越出锚基", _draft(tags=[
        _tag("账期", "月结", 锚="file:../逃逸.md"), _src()]), False, {"R06"}),

    # ---- R07 守密（锚塞原文） ----
    ("R07a 锚是原文（中文夹空格）", _draft(tags=[
        _tag("账期", "月结", 锚="这段是原文不是指针"), _src()]), False, {"R07"}),

    # ---- R08 合规（密钥/敏感数据）----
    # 测试假件非真凭据：R08 形制指纹须喂形制相符的假串才测得到检测器——照仓内既有
    # 口径拼接构造（同 run_regression_battery 验官C2），全 A 尾段假件、非真凭据形值。
    ("R08a 密钥串入值", _draft(tags=[
        _tag("账期", "password: abc123"), _src()]), False, {"R08"}),
    ("R08b 裸密钥形制入值", _draft(tags=[
        _tag("账期", "AK" "IA" + "A" * 16), _src()]), False, {"R08"}),

    # ---- R09 机管字段私填 ----
    ("R09a 顶层账块私填", dict(_draft(), 账={"revision": 99}), False, {"R09"}),
    ("R09b card_id 身份劫持", dict(_draft(), card_id="xc-ffffffffffff"), False, {"R09"}),
    ("R09c 标签时间私填", _with_tag0(
        lambda t: t.update({"时间": {"created_at": "2020-01-01T00:00:00+08:00"}})), False, {"R09"}),
    ("R09d 验证置信度私填", _with_tag0(
        lambda t: t["验证"].update({"置信度": 0.99})), False, {"R09"}),
    ("R09e 目标块机管私填", _with_goal_extra(
        {"时间": {"created_at": "2020-01-01T00:00:00+08:00"}}), False, {"R09"}),

    # ---- 类型单义（M5 同刀，R01） ----
    ("T01 目标.name 收对象", _with_goal_extra({"name": {"x": 1}}), False, {"R01"}),
    ("T02 标签值收数组", _with_tag0(lambda t: t.update({"值": ["月结"]})), False, {"R01"}),
    ("T03 card_type 收数字", dict(_draft(), card_type=123), False, {"R01"}),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="只列语料不判")
    args = ap.parse_args()
    if args.list:
        for name, _d, want_ok, want in CORPUS:
            print("%s\tok=%s\t%s" % (name, want_ok, sorted(want)))
        return 0
    misses = []
    for name, draft, want_ok, want_reasons in CORPUS:
        ok, reasons, _per = validator.validate_draft(
            json.loads(json.dumps(draft, ensure_ascii=False)), str(BASE))
        hit = (ok == want_ok) and set(reasons) == set(want_reasons)
        mark = "✅" if hit else "❌"
        print("%s %s — 期望 ok=%s %s / 实得 ok=%s %s" % (
            mark, name, want_ok, sorted(want_reasons), ok, sorted(set(reasons))))
        if not hit:
            misses.append(name)
    print("\n========== 汇总 ==========")
    print("validator 回归语料： %d/%d %s" % (
        len(CORPUS) - len(misses), len(CORPUS), "全过" if not misses else "有红"))
    if misses:
        print("Miss 明细：", misses)
    return 1 if misses else 0


if __name__ == "__main__":
    sys.exit(main())
