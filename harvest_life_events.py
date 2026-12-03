#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""harvest_life_events.py —— 年谱收割（WO9 Part 1，只读分析）
==============================================================
大赛 dev 四届（2018–2021）的答案键本身就是**年谱真值**：每道题编码一个真实
人生事件（哪年结婚、哪年手术、哪年丧亲……）。本脚本从答案键收割
「盘 × 年份 × 领域 × 吉凶」锚点，供 `timeline_audit.py` 检验逐年评分。

★ 红线（WO9）：
  · 只许读 `references/exams/{2018,2019,2020,2021}/`；2022 及以后是 held-out，
    **一个文件都不许打开**。
  · 收割产物含官方答案信息 → 只写 `.tmp/`，不入库、不 commit。

收两类锚点：
  A 类：题干问「哪一年/何时」，选项给出年份（公历年、干支年、虚岁年龄）；
  B 类：题干点明某年（公历年 / 干支年 / 虚岁年龄），正确选项文本给出该年的事件。

年份规范化：
  · 公历年直接用（约束 出生年 ≤ y ≤ 大赛年+2）；
  · 干支年按 60 甲子换算，约束 出生年+10 ≤ y ≤ 大赛年+2 消歧，失败进 skip 桶；
  · 虚岁/年龄：year = 出生年 + 年龄 − 1，标 age_derived=true；
  · 年份区间：区间内每年各记一条展开行，weight = 1/区间长度。

时间精度契约（2026-10-09 第二轮验收）：
  · 每条锚点行带 time_precision：exact_year（钉死单年）／year_window（区间/年龄段，
    语义＝「事件发生在其中某年」）／unknown（无法从原文确定，不猜年份）；
  · 每个事件带稳定 event_id（届+盘+题+题内序号）：区间展开行共享同一 event_id，
    **行数≠事件数**；同题确有多个事件时分别编号；
  · 严格统计（timeline_audit 主分析/分领域）只纳入 exact_year。

用法：
    .venv/bin/python harvest_life_events.py            # 产出 .tmp/life_events_dev.json
    .venv/bin/python harvest_life_events.py -o 其他路径
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEV_EXAM_YEARS = (2018, 2019, 2020, 2021)   # ★ held-out（2022+）绝不出现于此
OUT_PATH = ".tmp/life_events_dev.json"

# ══════════════════════════════════════════════════════════════════
# 吉凶极性词表（WO9 规格：独立常量；吉凶同现记 mixed，不进统计）
# ★ 小产／流产是凶（2026-10-09 补）：词表遗漏时「结婚但小产」只命中「结婚」被标吉。
# ══════════════════════════════════════════════════════════════════
POLARITY_BAD = ("手术", "病", "癌", "逝", "亡", "丧", "官非", "牢狱", "被骗",
                "破财", "破产", "离婚", "意外", "伤灾", "失业", "小产", "流产")
POLARITY_GOOD = ("结婚", "嫁娶", "生子", "生育", "置业", "买房", "创业", "升职",
                 "获奖", "得奖", "移民", "绿卡", "中标")

POL_GOOD, POL_BAD, POL_MIXED, POL_NEUTRAL = "吉", "凶", "mixed", "neutral"

# 时间精度（2026-10-09 第二轮验收定案）：窗口表示「事件发生在其中某年」，
# **不是**「每年都发生」——展开行只是兼容旧格式的行，不充当多个已知年。
PREC_EXACT, PREC_WINDOW, PREC_UNKNOWN = "exact_year", "year_window", "unknown"

# 再婚语境：「已经离婚，第二婚是哪一年？」——「离婚」是既往背景，问句焦点是
# 下一段婚姻（吉）。判极性前先摘掉「离婚」，防止吉事件被标成凶（实测 2021 届
# chart2 Q7 就被这样标反过）。
RE_REMARRY_CONTEXT = re.compile(r"再婚|第二婚|二婚")


def polarity_of(text: str) -> str:
    """吉凶极性判定：子串命中词表；只有吉→吉，只有凶→凶，两者同现→mixed。"""
    if not text:
        return POL_NEUTRAL
    if RE_REMARRY_CONTEXT.search(text):
        text = text.replace("离婚", "")
    good = any(w in text for w in POLARITY_GOOD)
    bad = any(w in text for w in POLARITY_BAD)
    if good and bad:
        return POL_MIXED
    if good:
        return POL_GOOD
    if bad:
        return POL_BAD
    return POL_NEUTRAL


# ══════════════════════════════════════════════════════════════════
# 领域词表：topic.split('-')[0] 为主键；词表命中更细者以词表为准（WO9）
# 顺序即优先级：婚姻先于感情（结婚题常带「男友」）、六亲先于健康
# （母亲患癌是六亲事件）、财运先于官非（骗案卖楼是破财）。
# ══════════════════════════════════════════════════════════════════
DOMAIN_RULES = (
    ("婚姻", ("结婚", "嫁娶", "离婚", "再婚", "婚姻", "夫妻")),
    ("子女", ("生子", "生育", "怀孕", "怀上", "诞下", "小产", "流产", "子女",
              "儿子", "女儿", "第一胎", "头胎", "麟儿", "得子")),
    ("六亲", ("丧父", "父亡", "父亲", "妈妈", "母亲", "父母", "双亲", "六亲",
              "家人", "家庭", "兄弟", "婆媳", "婆婆", "祖辈")),
    ("迁移", ("迁居", "搬迁", "搬家", "定居", "到香港", "回香港", "去香港")),
    ("财运", ("破财", "破产", "欠债", "负债", "横财", "发财", "财富", "置业",
              "买房", "买楼", "卖楼", "财运", "钱财")),
    ("官非", ("官非", "牢狱", "坐牢", "犯罪", "犯法", "被骗", "扣留")),
    ("健康", ("手术", "开刀", "病", "癌", "中风", "抑郁", "住院", "患病", "伤",
              "折伤", "滥药", "疾", "纤维化", "狼疮", "意外", "车祸", "截肢",
              "瘫痪", "受伤")),
    ("事业", ("创业", "升职", "失业", "辞职", "转职", "事业", "工作", "职业")),
    ("感情", ("恋爱", "交往", "拍拖", "男友", "感情", "分手")),
    ("学业", ("学业", "读书", "学历", "考试")),
)


def domain_of(topic: str, *texts: str) -> str:
    blob = "｜".join(x for x in (topic, *texts) if x)
    for name, words in DOMAIN_RULES:
        if any(w in blob for w in words):
            return name
    return (topic or "").split("-")[0] or "未知"


# ══════════════════════════════════════════════════════════════════
# 年份提取与规范化
# ══════════════════════════════════════════════════════════════════
_STEMS = "甲乙丙丁戊己庚辛壬癸"
_BRANCHES = "子丑寅卯辰巳午未申酉戌亥"

RE_YEAR = re.compile(r"(?:19|20)\d{2}")
RE_YEAR_RANGE = re.compile(r"((?:19|20)\d{2})\s*(?:[至\-–—~～]\s*){1,3}((?:19|20)\d{2})")
RE_GZ_YEAR = re.compile(r"([" + _STEMS + r"][" + _BRANCHES + r"])年")
RE_AGE_VIRT = re.compile(r"虚龄?\s*(\d{1,3})(?:\s*([至\-–—~～]{1,3})\s*(\d{1,3}))?(?:\s*岁)?")
RE_AGE_RANGE = re.compile(r"(\d{1,3})\s*岁?\s*[至\-–—~～]{1,3}\s*(\d{1,3})\s*岁")
RE_AGE_SINGLE = re.compile(r"(\d{1,3})\s*岁")

TIMING_WORDS = ("哪一年", "那一年", "哪年", "那年", "何年", "何时", "哪段",
                "那段时间", "哪个大限", "哪个大运", "哪个年份", "那个年份",
                "何年份", "年份", "哪个月", "何时期")

# 题干年份的「非事件年」标记：
#   · 截至型现状题（「截至2017年9月…状况如何」）——年份是取数时点，不是事件年；
#   · 「现在(2019年4月)」同理；
#   · 「XXXX年出生」——那是出生年。
RE_STATUS_NOW = re.compile(r"现在\s*[（(]\s*(?:19|20)\d{2}")
RE_BIRTH_YEAR = re.compile(r"((?:19|20)\d{2})\s*年?出生")
RE_OPEN_RANGE = re.compile(r"((?:19|20)\d{2})\s*年?\s*[至\-–—~～]{1,3}\s*(?:现在|至今|迄今)")
RE_AGE_BEFORE = re.compile(r"(\d{1,3})\s*岁前")


def _timing_asked(stem: str) -> bool:
    return any(w in stem for w in TIMING_WORDS)


def _is_status_question(stem: str) -> bool:
    """截至型现状题：题干年份是「截至时点」而非事件年，收割会错锚。"""
    return "截至" in stem or "截到" in stem or bool(RE_STATUS_NOW.search(stem))


def _stem_event_years(stem: str, lo: int, hi: int) -> tuple:
    """题干里的**事件**年份＋时间精度 `(yrs, precision)`。

    剔除「XXXX年出生」的出生年；「YYYY—现在」「A—B」按区间展开 → year_window
    （＝事件发生在其中某年）；散点公历年 → exact_year（多年份的事件归属由调用方分段细分）。
    """
    yrs = [y for y in find_years(stem, lo, hi)
           if y not in {int(m) for m in RE_BIRTH_YEAR.findall(stem)}]
    if not yrs:
        return [], PREC_UNKNOWN
    m = RE_OPEN_RANGE.search(stem)
    if m:
        return expand_range_years(int(m.group(1)), hi - 2), PREC_WINDOW   # hi = 大赛年+2
    m = RE_YEAR_RANGE.search(stem)
    if m:
        return expand_range_years(int(m.group(1)), int(m.group(2))), PREC_WINDOW
    return yrs, PREC_EXACT


def age_time_precision(text: str) -> str:
    """年龄表述的时间精度：「N岁前」／虚龄或年龄**区间** → year_window；
    单一年龄 → exact_year；多个离散年龄（无法逐岁配事件）→ unknown（不猜）。"""
    text = text or ""
    if RE_AGE_BEFORE.search(text):
        return PREC_WINDOW
    m = RE_AGE_VIRT.search(text)
    if m:
        return PREC_WINDOW if m.group(3) else PREC_EXACT
    if RE_AGE_RANGE.search(text):
        return PREC_WINDOW
    ages = {int(m2.group(1)) for m2 in RE_AGE_SINGLE.finditer(text)
            if 1 <= int(m2.group(1)) <= 120}
    return PREC_EXACT if len(ages) == 1 else PREC_UNKNOWN


def gz_to_year(gz: str, lo: int, hi: int):
    """干支年 → 公历年（60 甲子，约束 [lo, hi] 消歧）。

    已知锚 1984＝甲子 ⇒ 干支序＝(年−4) mod 10（甲=0…癸=9）／mod 12（子=0…亥=11）。
    界内恰一解 → 返回；零解或多解（如「甲午」宽界同时框住 1894/1954）→ None。
    """
    if len(gz) != 2 or gz[0] not in _STEMS or gz[1] not in _BRANCHES:
        return None
    s, b = _STEMS.index(gz[0]), _BRANCHES.index(gz[1])
    hits = [y for y in range(lo, hi + 1)
            if (y - 4) % 10 == s and (y - 4) % 12 == b]
    return hits[0] if len(hits) == 1 else None


def age_to_year(birth_year: int, age: int) -> int:
    """虚岁 → 公历年：year = 出生年 + 年龄 − 1（虚岁 1 岁＝出生当年）。"""
    return birth_year + age - 1


def find_years(text: str, lo: int, hi: int) -> list:
    """文本里的公历年（去重升序，约束 [lo, hi]；纯年份 token，不碰年龄/身高）。"""
    return sorted({int(m) for m in RE_YEAR.findall(text or "") if lo <= int(m) <= hi})


def find_gz_years(text: str, lo: int, hi: int) -> list | None:
    """文本里的干支年 → 换算；任一消歧失败返回 None（调用方进 skip 桶）。"""
    out = []
    for gz in RE_GZ_YEAR.findall(text or ""):
        y = gz_to_year(gz, lo, hi)
        if y is None:
            return None
        out.append(y)
    return sorted(set(out))


def find_age_years(text: str, birth_year: int) -> list:
    """文本里的虚岁/年龄 → 公历年列表（age_derived 由调用方标记）。

    「N岁前」→ 1..N−1 岁（童年时段）；虚龄前缀优先（含区间）；
    其次「N岁—M岁」区间；最后单个「N岁」。区间展开为每年一条。
    """
    text = text or ""
    m = RE_AGE_BEFORE.search(text)
    if m:
        n = int(m.group(1))
        return list(range(1, n)) if n > 1 else [1]
    m = RE_AGE_VIRT.search(text)
    if m:
        a1 = int(m.group(1))
        a2 = int(m.group(3)) if m.group(3) else a1
        return list(range(a1, a2 + 1))
    m = RE_AGE_RANGE.search(text)
    if m:
        return list(range(int(m.group(1)), int(m.group(2)) + 1))
    out = []
    for m in RE_AGE_SINGLE.finditer(text):
        a = int(m.group(1))
        if 1 <= a <= 120:
            out.append(a)
    return sorted(set(out))


def expand_range_years(y1: int, y2: int) -> list:
    """年份区间 → 区间内每年（weight = 1/长度 由调用方算）。"""
    return list(range(min(y1, y2), max(y1, y2) + 1))


def segments_after_years(text: str, years: list) -> dict:
    """把文本按年份 token 切段：{year: 该年份之后的文本段（到下一年份为止）}。

    用于「一年段一事件」的选项（如「2011年交男朋友 2013年结婚」）：
    每年的事件描述取该年份之后的文本段，极性/领域逐段判定。
    """
    hits = []
    for m in RE_YEAR.finditer(text or ""):
        y = int(m.group())
        if y in years and all(y != h[0] for h in hits):
            hits.append((y, m.start(), m.end()))
    hits.sort(key=lambda h: h[1])
    out = {}
    for i, (y, _s, e) in enumerate(hits):
        nxt_start = hits[i + 1][1] if i + 1 < len(hits) else len(text)
        out[y] = text[e:nxt_start]
    return out


# ══════════════════════════════════════════════════════════════════
# 单题收割
# ══════════════════════════════════════════════════════════════════
def _mk_anchor(exam_year, chart_id, qid, year, domain, polarity, age_derived,
               weight, stem, opt_excerpt, cls, time_precision=PREC_UNKNOWN,
               event_id=None):
    """一条锚点行。

    ★ `time_precision`（exact_year/year_window/unknown）与 `event_id`（稳定事件号，
      同题多个事件分别编号；展开行共享同一 event_id）是第二轮验收的契约字段——
      **行数≠事件数**，严格统计只纳入 exact_year。
    """
    return {"exam_year": exam_year, "chart_id": chart_id, "qid": qid,
            "year": year, "domain": domain, "polarity": polarity,
            "age_derived": age_derived, "weight": round(weight, 4),
            "cls": cls, "stem_excerpt": (stem or "")[:40],
            "opt_excerpt": (opt_excerpt or "")[:80],
            "time_precision": time_precision, "event_id": event_id}


def _mk_eid(exam_year, chart_id, qid, k: int) -> str:
    """稳定事件号：届＋盘＋题＋题内事件序号（同题确有多个事件时分别编号）。"""
    return f"E{exam_year}c{chart_id}q{qid}e{k}"


# ══════════════════════════════════════════════════════════════════
# 统一账本（2026-10-09 第三轮验收）：全量／诊断／严格候选三层
# ══════════════════════════════════════════════════════════════════
def anchor_ledger(anchors: list) -> dict:
    """锚点数据的**唯一账本口径**，收割输出、评测报告、交付摘要均消费此函数。

    ★ 全量层**不先过滤 neutral**——时间精度×极性交叉表给出全量分布。
      （早先评测报告先滤 neutral 再数精度，把「带吉凶标签的子集」写成了全量：
       全量窗口事件 12 被写成 6、全量 unknown 7 行被写成 0。）
    ★ 本函数只做**计数**；覆盖／年份范围／冲突等需要盘面的过滤由消费方
      （timeline_audit.audit_one）执行并在其结果中留痕，排除原因多项并存。

    三层：
      全量   rows／events／by_precision_*／by_polarity_*／cross_rows／cross_events
      诊断   windows_labeled——**有吉凶标签的**窗口事件（neutral 窗口不入诊断，
             但仍计入全量窗口）
      严格   strict_rows／strict_events——exact_year × (吉|凶) 的候选
             （覆盖/年龄口径/年份范围/冲突由消费方再筛）
    """
    def _eid(a):
        return a.get("event_id") or f"q{a.get('qid')}#y{a['year']}"

    cross_rows = Counter()
    ev_prec, ev_pol = {}, {}
    for a in anchors:
        prec = a.get("time_precision", PREC_UNKNOWN)
        cross_rows[(prec, a["polarity"])] += 1
        ev_prec.setdefault(_eid(a), prec)
        ev_pol.setdefault(_eid(a), a["polarity"])
    cross_events = Counter((ev_prec[e], ev_pol[e]) for e in ev_prec)

    win = {}
    for a in anchors:
        if (a.get("time_precision") == PREC_WINDOW
                and a["polarity"] in (POL_GOOD, POL_BAD)):
            w = win.setdefault(_eid(a), {"event_id": _eid(a), "qid": a.get("qid"),
                                         "polarity": a["polarity"], "rows": 0,
                                         "years": set()})
            w["rows"] += 1
            w["years"].add(a["year"])
    windows_labeled = sorted(
        ({"event_id": w["event_id"], "qid": w["qid"], "polarity": w["polarity"],
          "rows": w["rows"], "years": sorted(w["years"])} for w in win.values()),
        key=lambda w: (str(w["qid"]), w["event_id"]))

    strict = [a for a in anchors
              if a.get("time_precision") == PREC_EXACT
              and a["polarity"] in (POL_GOOD, POL_BAD)]
    return {
        "rows": len(anchors),
        "events": len(ev_prec),
        "by_precision_rows": dict(Counter(a.get("time_precision", PREC_UNKNOWN)
                                          for a in anchors)),
        "by_precision_events": dict(Counter(ev_prec.values())),
        "by_polarity_rows": dict(Counter(a["polarity"] for a in anchors)),
        "by_polarity_events": dict(Counter(ev_pol.values())),
        "cross_rows": {f"{prec}|{pol}": n for (prec, pol), n in sorted(cross_rows.items())},
        "cross_events": {f"{prec}|{pol}": n for (prec, pol), n in sorted(cross_events.items())},
        "windows_labeled": windows_labeled,
        "n_windows_labeled": len(windows_labeled),
        "strict_rows": len(strict),
        "strict_rows_nonage": sum(1 for a in strict if not a.get("age_derived")),
        "strict_events": len({_eid(a) for a in strict}),
    }


def harvest_question(birth_year: int, exam_year: int, q: dict, ans_letter: str):
    """收割一道题 → (锚点列表, None) 或 (None, skip 原因)。纯函数，可单测。"""
    stem = q.get("stem") or ""
    topic = q.get("topic") or ""
    opts = q.get("options") or {}
    opt_text = opts.get(ans_letter)
    qid = q.get("n")
    if not opt_text:
        return None, "答案字母无对应选项"
    if "不是发生" in stem:
        return None, "反向题（问哪项「不是」发生）"
    if _is_status_question(stem):
        return None, "截至型现状题（题干年份是取数时点，非事件年）"

    # 极性判定文本：A 类（选项是纯年份，事件描述在题干）用 topic＋题干；
    # B 类（事件在选项文本里）只用题干——topic 是分类标签（如「置业」下答案
    # 可能是「租地方」），对 B 类只会添错极性。
    pol_a = f"{topic}｜{stem}"
    pol_b = stem

    lo, hi = birth_year, exam_year + 2          # 公历/年龄约束窗
    gz_lo = birth_year + 10                     # 干支消歧约束下界（WO9）

    # ── A 类：题干问应期，选项给年份 ─────────────────────────────
    if _timing_asked(stem):
        yrs = find_years(opt_text, lo, hi)
        if yrs:
            m = RE_YEAR_RANGE.search(opt_text)
            if m and len(yrs) == 2:
                span = expand_range_years(int(m.group(1)), int(m.group(2)))
                dom = domain_of(q.get("topic"), stem, opt_text)
                pol = polarity_of(pol_a + opt_text)
                w = 1.0 / len(span)
                eid = _mk_eid(exam_year, q["chart"], qid, 0)
                # 窗口语义：事件发生在其中某年 —— 展开行共享同一 event_id
                return [_mk_anchor(exam_year, q["chart"], qid, y, dom, pol,
                                   False, w, stem, opt_text, "A",
                                   PREC_WINDOW, eid) for y in span], None
            if len(yrs) == 1:
                dom = domain_of(q.get("topic"), stem, opt_text)
                pol = polarity_of(pol_a + opt_text)
                return [_mk_anchor(exam_year, q["chart"], qid, yrs[0], dom, pol,
                                   False, 1.0, stem, opt_text, "A",
                                   PREC_EXACT, _mk_eid(exam_year, q["chart"], qid, 0))], None
            # 多个离散年份：一年段一事件，逐年取段判极性；各年各自成事件、分别编号
            segs = segments_after_years(opt_text, yrs)
            out = []
            for k, y in enumerate(yrs):
                seg = segs.get(y, "")
                out.append(_mk_anchor(exam_year, q["chart"], qid, y,
                                      domain_of(q.get("topic"), stem, seg),
                                      polarity_of(pol_a + seg),
                                      False, 1.0, stem, seg or opt_text, "A",
                                      PREC_EXACT, _mk_eid(exam_year, q["chart"], qid, k)))
            return out, None
        gz = find_gz_years(opt_text, gz_lo, hi)
        if gz is not None and gz:
            dom = domain_of(q.get("topic"), stem, opt_text)
            pol = polarity_of(pol_a + opt_text)
            if len(gz) == 1:
                return [_mk_anchor(exam_year, q["chart"], qid, gz[0], dom, pol,
                                   False, 1.0, stem, opt_text, "A",
                                   PREC_EXACT, _mk_eid(exam_year, q["chart"], qid, 0))], None
            # 多干支年且无逐岁分段 → 事件-年份归属不可判 → unknown（不猜）
            eid = _mk_eid(exam_year, q["chart"], qid, 0)
            w = 1.0 / len(gz)
            return [_mk_anchor(exam_year, q["chart"], qid, y, dom, pol,
                               False, w, stem, opt_text, "A",
                               PREC_UNKNOWN, eid) for y in gz], None
        if gz is None:
            return None, "干支年消歧失败"
        ages = find_age_years(opt_text, birth_year)
        if ages:
            dom = domain_of(q.get("topic"), stem, opt_text)
            pol = polarity_of(pol_a + opt_text)
            prec = age_time_precision(opt_text)
            eid = _mk_eid(exam_year, q["chart"], qid, 0)
            w = 1.0 / len(ages)
            return [_mk_anchor(exam_year, q["chart"], qid, age_to_year(birth_year, a),
                               dom, pol, True, w, stem, opt_text, "A",
                               prec, eid) for a in ages], None

    # ── B 类：题干点明年份（公历 / 干支 / 虚岁），选项给事件 ────
    yrs, prec = _stem_event_years(stem, lo, hi)
    age_derived = False
    if not yrs:
        ages = find_age_years(stem, birth_year)
        if ages:
            yrs = [age_to_year(birth_year, a) for a in ages]
            age_derived = True
            prec = age_time_precision(stem)
    if not yrs:
        gz = find_gz_years(stem, gz_lo, hi)
        if gz is None:
            return None, "干支年消歧失败"
        yrs = gz
        prec = PREC_EXACT if len(gz) == 1 else PREC_UNKNOWN
    if not yrs:
        return None, "无年份信息"
    if len(yrs) == 1:
        dom = domain_of(q.get("topic"), stem, opt_text)
        pol = polarity_of(pol_b + opt_text)
        return [_mk_anchor(exam_year, q["chart"], qid, yrs[0], dom, pol,
                           age_derived, 1.0, stem, opt_text, "B",
                           prec, _mk_eid(exam_year, q["chart"], qid, 0))], None
    # 题干多年份：窗口（区间/开区间）是**一个**事件，展开行共享 event_id，不进分段细分；
    # 离散多年份才优先按选项文本切段——有段的年份各自成 exact 事件，
    # 无段的年份归属不可判 → unknown（不猜）。
    if prec != PREC_EXACT:
        pol = polarity_of(pol_b + opt_text)
        dom = domain_of(q.get("topic"), stem, opt_text)
        w = 1.0 / len(yrs)
        eid = _mk_eid(exam_year, q["chart"], qid, 0)
        return [_mk_anchor(exam_year, q["chart"], qid, y, dom, pol,
                           age_derived, w, stem, opt_text, "B",
                           prec, eid) for y in yrs], None
    segs = segments_after_years(opt_text, yrs)
    out = []
    missing = [y for y in yrs if y not in segs]
    k = 0
    for y in yrs:
        if y in segs:
            seg = segs[y]
            out.append(_mk_anchor(exam_year, q["chart"], qid, y,
                                  domain_of(q.get("topic"), stem, seg),
                                  polarity_of(pol_b + seg), age_derived, 1.0,
                                  stem, seg or opt_text, "B",
                                  PREC_EXACT, _mk_eid(exam_year, q["chart"], qid, k)))
            k += 1
    if missing:
        pol = polarity_of(pol_b + opt_text)
        dom = domain_of(q.get("topic"), stem, opt_text)
        w = 1.0 / len(yrs)
        eid = _mk_eid(exam_year, q["chart"], qid, k)
        for y in missing:
            out.append(_mk_anchor(exam_year, q["chart"], qid, y, dom, pol,
                                  age_derived, w, stem, opt_text, "B",
                                  PREC_UNKNOWN, eid))
    return out, None


# ══════════════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════════════
def main():
    ap = argparse.ArgumentParser(description="年谱收割（WO9 Part 1，只读）")
    ap.add_argument("-o", "--output", default=OUT_PATH, help="输出 JSON（默认 .tmp/）")
    ap.add_argument("--seed", type=int, default=42, help="抽样随机种子（默认 42）")
    a = ap.parse_args()

    anchors, skips = [], []
    for ey in DEV_EXAM_YEARS:
        qpath = f"references/exams/{ey}/exam.questions.json"
        apath = f"references/exams/{ey}/exam.answers.json"
        with open(qpath, encoding="utf-8") as f:
            qd = json.load(f)
        with open(apath, encoding="utf-8") as f:
            key = json.load(f)["key"]
        charts = {c["id"]: c for c in qd["charts"]}
        for q in qd["questions"]:
            c = charts[q["chart"]]
            birth_year = int(c["date"][:4])
            ans = key.get(str(q["n"]))
            if not ans:
                skips.append({"exam_year": ey, "chart_id": q["chart"], "qid": q["n"],
                              "reason": "答案键缺此题", "stem_excerpt": q["stem"][:40]})
                continue
            got, why = harvest_question(birth_year, ey, q, ans)
            if got is None:
                skips.append({"exam_year": ey, "chart_id": q["chart"], "qid": q["n"],
                              "reason": why, "stem_excerpt": q["stem"][:40]})
            else:
                anchors.extend(got)

    # ── 统计（★ 一律走统一账本 anchor_ledger，不在这里手算）──────
    led = anchor_ledger(anchors)
    by_dom = Counter(x["domain"] for x in anchors)
    by_year = Counter(x["year"] for x in anchors)
    by_ey = Counter(x["exam_year"] for x in anchors)
    by_skip = Counter(s["reason"] for s in skips)

    print("=" * 70)
    print(f"年谱收割（dev 四届 {DEV_EXAM_YEARS[0]}–{DEV_EXAM_YEARS[-1]}，只读）")
    print("=" * 70)
    print(f"锚点行总数 {led['rows']}（A 类 {sum(1 for x in anchors if x['cls']=='A')}／"
          f"B 类 {sum(1 for x in anchors if x['cls']=='B')}），skip {len(skips)} 题")
    print(f"  事件数（去重 event_id）＝{led['events']}——**行数≠事件数**："
          f"区间/多义展开行共享同一 event_id")
    print(f"  按时间精度（全量，不先滤极性）："
          + "　".join(f"{k} {v}" for k, v in sorted(led["by_precision_rows"].items()))
          + "　（严格统计只纳入 exact_year）")
    print(f"  按极性（全量行）："
          + "　".join(f"{k} {v}" for k, v in sorted(led["by_polarity_rows"].items()))
          + f"；带吉凶标签的窗口事件 {led['n_windows_labeled']} 个（诊断层）")
    print(f"  严格候选（exact×吉凶）：{led['strict_rows']} 行／{led['strict_events']} 事件"
          f"（其中非年龄推算 {led['strict_rows_nonage']} 行）")
    print(f"  按届： " + "　".join(f"{y}:{n}" for y, n in sorted(by_ey.items())))
    print("  按领域：" + "　".join(f"{d}:{n}" for d, n in by_dom.most_common()))
    print("  按年份（锚点年，每 10 年一行）：")
    ys = sorted(by_year)
    for i in range(0, len(ys), 10):
        chunk = ys[i:i + 10]
        print("    " + "　".join(f"{y}:{by_year[y]}" for y in chunk))
    print("  skip 桶：" + "　".join(f"{r}:{n}" for r, n in by_skip.most_common()))

    print("\n── 随机抽样 10 条原文（复核收割质量）" + "─" * 30)
    rng = random.Random(a.seed)
    for x in rng.sample(anchors, min(10, len(anchors))):
        print(f"[{x['exam_year']}届 chart{x['chart_id']} Q{x['qid']}] {x['cls']}类 "
              f"→ {x['year']}年 {x['domain']}／{x['polarity']} "
              f"weight={x['weight']}{ '（虚岁推算）' if x['age_derived'] else ''}")
        print(f"    题干：{x['stem_excerpt']}")
        print(f"    选项：{x['opt_excerpt']}")

    os.makedirs(os.path.dirname(a.output) or ".", exist_ok=True)
    with open(a.output, "w", encoding="utf-8") as f:
        json.dump({"dev_exam_years": list(DEV_EXAM_YEARS), "seed": a.seed,
                   "n_anchor_rows": led["rows"], "n_events": led["events"],
                   "by_precision": led["by_precision_rows"],
                   "ledger": led,
                   "n_skips": len(skips),
                   "anchors": anchors, "skips": skips},
                  f, ensure_ascii=False, indent=1)
    print(f"\n✅ 已写入 {a.output}（含官方答案信息，只留 .tmp/，不入库）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
