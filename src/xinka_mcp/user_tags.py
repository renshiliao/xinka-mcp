# -*- coding: utf-8 -*-
# 信卡库 MCP Server · 数据程序分离（E3）
# Copyright (C) 2026 任世燎
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# 本程序是自由软件：可再分发/修改，依据 GNU AGPL v3（或更新版）。
# 本程序不带任何担保；详见 LICENSE。
# 改动标注：2026-11-27 三波新增（E3：用户标签本地明文 / 算法不落盘——
# 记录员在本地，算命先生在云端）；2026-11-27 最终收针（零宽归一收口：键名空值判同口径剥零宽），见 最终收针/01-收针报告.md。
#   2026-12-03 M 批 1 修刺 M2：贴/忘掉 两口上文件锁（零依赖 O_CREAT|O_EXCL）+
#   忘掉落盘走原子替换（临时件+os.replace）——读-改-写窗口内并发贴不再被吞。
"""E3 · 数据程序分离。

定案口径（设计文档 E3）：**用户标签本地明文 / 算法不落盘**——
「记录员在本地，算命先生在云端」。

- 数据侧（本地/明文/用户主权）：用户标签库 = 库目录内纯文本 jsonl，
  一行一标签，白箱可读、可整拷走、绝不暗取（不上传、无遥测）。
- 程序侧（云端/不落盘）：匹配打分权重、代谢参数等算法件只活在代码与
  进程内存——任何算法态（权重表/模型/评分缓存）不写进用户数据目录。
  本文件的算法常量是源码（白箱可读），但运行产生的算法态不落盘。

分离可机械验（tests/run_acceptance.py E3 段）：
  1. 用户标签文件是明文 JSON，逐行可读；
  2. 操作跑完后扫库目录：不得出现任何算法态指纹文件（权重/评分/模型）；
  3. 用户标签可整拷/删除（用户主权），删除即真删（用户"忘掉"=删条目）。
"""
import json
import os
import re
import time
from pathlib import Path

from xinka_core import clock, schema

# ---- 算法件（只活在代码/内存——运行态不落盘）----
# 匹配权重：〔未钉死·待实测〕亲验词加权；用于云端匹配的打分函数。
_MATCH_WEIGHTS = {"精确": 1.0, "包含": 0.6, "词面": 0.3}
_TAG_RE = re.compile(r"^[^\s]{1,40}$")

# 算法态指纹（禁落盘自检用）：这些字符串/形态出现在库目录=算法落盘=违 E3。
ALGO_MARKERS = ("_MATCH_WEIGHTS", "MATCH_WEIGHTS", "权重表落盘", "algo_state", "model_weights")


class _文件锁:
    """零依赖文件锁（O_CREAT|O_EXCL 抢占 + 超时轮询）——多写者串行化。

    并发口径（2026-12-03 M 批 1）：贴/忘掉 两口同一锁，读-改-写互斥。
    零第三方红线内不引锁库；进程崩溃可能留 .lock 件——超时 5s 报 TimeoutError，
    可手删 <数据件>.lock 后重试（未达如实：无租约/无自动清陈锁）。"""

    def __init__(self, path, timeout=5.0, poll=0.01):
        self.path = Path(str(path) + ".lock")
        self.timeout = timeout
        self.poll = poll
        self.fd = None

    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                self.fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, ("%d" % os.getpid()).encode("utf-8"))
                return self
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("用户标签库文件锁超时（可手删 %s）" % self.path.name)
                time.sleep(self.poll)

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        try:
            os.unlink(str(self.path))
        except OSError:
            pass
        return False


class 用户标签库:
    """用户标签本地明文库（一行一标签 jsonl）。数据件，无算法态。

    并发口径（2026-12-03 M 批 1）：贴/忘掉 串行化（文件锁）——
    「忘掉」读-改-写窗口内落下的「贴」条目不被吞；忘掉落盘走原子替换
    （临时件+os.replace），任何时刻读到的都是完整一版，无半截行。"""

    def __init__(self, library_root):
        self.path = Path(library_root) / "用户标签.jsonl"

    def _lock(self):
        return _文件锁(self.path)

    def _load(self):
        rows = []
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not schema.is_blank(line):
                    rows.append(json.loads(line))
        return rows

    def _rewrite(self, rows):
        """原子替换落盘：临时件+os.replace——写到一半读到半截的事不发生。"""
        tmp = Path(str(self.path) + ".tmp-%d" % os.getpid())
        try:
            with tmp.open("w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            os.replace(str(tmp), str(self.path))
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass

    def 贴(self, key, 值, 来源="用户口授"):
        """贴一条用户标签（明文落盘）。返回贴入行。
        并发口径：与「忘掉」同锁串行（见类注）。"""
        # 2026-11-27 最终收针①：纯零宽键=空键（schema.is_blank 同口径）——拒
        if schema.is_blank(key) or not _TAG_RE.match(str(key or "")):
            raise ValueError("标签名不合（1-40 字符、非空白）")
        with self._lock():
            row = {"tag_id": "ut-%d" % (len(self._load()) + 1),
                   "key": str(key), "值": str(值), "来源": 来源,
                   "updated_at": clock.stamp()}
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    def 列(self):
        return self._load()

    def 忘掉(self, key):
        """用户"忘掉"=删条目（真删不留影，隐私红线）。返回删除条数。
        并发口径：读-改-写全程持锁，落盘原子替换——并发「贴」不被吞。"""
        with self._lock():
            rows = self._load()
            keep = [r for r in rows if r["key"] != key]
            gone = len(rows) - len(keep)
            if gone:
                self._rewrite(keep)
        return gone


def 匹配(query, 标签行):
    """匹配打分（算法件——纯内存计算，不落任何中间态）。"""
    q = str(query or "")
    key, val = 标签行.get("key", ""), 标签行.get("值", "")
    if q == key or q == val:
        return _MATCH_WEIGHTS["精确"]
    if q in key or q in val or key in q or val in q:
        return _MATCH_WEIGHTS["包含"]
    if any(ch in key + val for ch in q if not ch.isspace()):
        return _MATCH_WEIGHTS["词面"]
    return 0.0


def 扫算法态(library_root):
    """E3 机械自检：扫库目录，返回算法态指纹命中清单（应为空）。"""
    hits = []
    root = Path(library_root)
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for marker in ALGO_MARKERS:
            if marker in text:
                hits.append("%s: %s" % (p.relative_to(root), marker))
    return hits
