#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
exam_blind.py —— 大赛真题盲测工具（组卷 ／ 判分 分离）
=====================================================
依据 `references/exams/README.md` 的盲测纪律：
  · **判题者只许接触 questions**；answers 只有判分端读；
  · 组卷端（本脚本 `packet`）**不打开 exam.answers.json**；
  · dev / held-out 切分：2018–2021 为 dev；2022+ 为 held-out，只里程碑跑。

三臂设计（2026-10-20 立，归因用）：
  A0 先验基线   只给生辰＋题目——测 judge 的裸判（含训练数据里的先验）
  A1 纯事实     给 A 流材料（organize/dayun/ziwei-primary/逐年速览）
  A2 全材料     A 流 ＋ B 流（views）——**现行产品形态**
  A2 − A0 ＝ 工具链贡献；A2 − A1 ＝ B 流观点的边际效果。

用法::

  # 组卷（某年某例，产出 A0/A2 两个材料包到 .tmp/exam/<年>/）
  python exam_blind.py packet --year 2018 [--case 3]

  # 登记判题结果（judge 作答后由人工/agent 写入 answers_<arm>.json）
  python exam_blind.py score  --year 2018

判题输入/输出文件（均在 .tmp/exam/<年>/）：
  case_<id>/A0.md          只含生辰＋本题（无任何工具输出）
  case_<id>/A2.md          A 流＋B 流材料＋本题
  answers_A0.json          [{"n": 题号, "choice": "A", "reason": "..."}]
  answers_A2.json          同上，另加 "cite": "引用的宫/星/rule_id"
  report.md                判分端产出（含二项检验）

★ 铁律：判题期间不得读 exam.answers.json 与历史 report；判分前不得回改答案。
"""
from __future__ import annotations
import argparse
import json
import math
import os
import re
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
export_TMPDIR = os.environ.setdefault("TMPDIR", os.path.join(HERE, ".tmp"))

from mingpan import Chart                                    # noqa: E402
from mingpan import places as PL                             # noqa: E402
from mingpan import progressive as PG                        # noqa: E402

EXAMS = os.path.join(HERE, "references", "exams")
DEV_YEARS = (2018, 2019, 2020, 2021)


# ──────────────────────────────────────────────────────────────
# 组卷端（不读 answers）
# ──────────────────────────────────────────────────────────────
def _load_questions(year: int) -> dict:
    with open(os.path.join(EXAMS, str(year), "exam.questions.json"),
              encoding="utf-8") as f:
        return json.load(f)


def _chart_of(entry: dict) -> Chart:
    d = datetime.strptime(entry["date"], "%Y-%m-%d")
    hh, mm = (int(x) for x in entry["time"].split(":"))
    dt = datetime(d.year, d.month, d.day, hh, mm)
    # place_arg 形如 "--place 香港"／"--lon 101.7"（题库汇编期已规范化）
    # ★ 经度必须走 places.resolve（与 cli.py 同路）——直接 Chart(place=...) 不解析经度
    pa = entry.get("place_arg") or ""
    if pa.startswith("--place "):
        place = pa[len("--place "):].strip()
        r = PL.resolve(place)
        if r.get("ok"):
            return Chart(dt, gender=entry["gender"], name=f"例{entry['id']}",
                         longitude=r["lon"], place=r["name"], place_meta=r,
                         longitude_source="place")
        print(f"⚠️ 例{entry['id']}：地名「{place}」解析失败，按 120°E 计")
    elif pa.startswith("--lon "):
        return Chart(dt, gender=entry["gender"], name=f"例{entry['id']}",
                     longitude=float(pa[len("--lon "):]), longitude_source="lon")
    return Chart(dt, gender=entry["gender"], name=f"例{entry['id']}")


def _qblock(qs: list) -> str:
    L = []
    for q in qs:
        L.append(f"**第 {q['n']} 题（{q['topic']}）**")
        L.append(q["stem"])
        for k in "ABCD":
            if k in q["options"]:
                L.append(f"  {k}. {q['options'][k]}")
        L.append("")
    return "\n".join(L)


def _extract_candidate_years(qs: list, birth_year: int) -> list[int]:
    """从题干和选项中抽取待判断的公历流年年份。"""
    years = set()
    for q in qs:
        texts = [q.get("stem", "")] + list((q.get("options") or {}).values())
        for t in texts:
            for m in re.findall(r"\b(19\d{2}|20\d{2})\b", str(t)):
                y = int(m)
                if birth_year <= y <= birth_year + 100:
                    years.add(y)
    return sorted(years)[:15]


def _material(chart: Chart, qs: list) -> str:
    """v2 盲测材料包：本命定盘全息 ＋ 大运大限全息 ＋ 题目所涉具体年份的单年全息包。"""
    parts = [
        PG.build_natal_packet(chart, with_template=False)["markdown"],
        PG.build_decades_packet(chart, with_template=False)["markdown"],
    ]
    cand_years = _extract_candidate_years(qs, chart.birth_year)
    if cand_years:
        for y in cand_years:
            parts.append(PG.build_year_packet(chart, y, with_template=False)["markdown"])
    else:
        by = chart.dt.year
        parts.append(PG.build_years_overview(chart, by, min(by + 70, 2075))["markdown"])
    return "\n\n---\n\n".join(parts)


JUDGE_INSTR = """【判题纪律】
1. 每题四选一，只选一个字母；输出格式：`第N题: X —— 一行理由`。
2. 不许输出多个候选、不许弃权、不许说「信息不足」——必须选一个。
3. 不许联网、不许查资料，只依据给你的材料与自己的命理知识判断。
4. 若给的是工具材料：理由必须指回材料里的**具体宫位／星曜／四化／十神**；
   指不到具体位置的判断不许写。
5. 命理无真值，选**最可能**的那个，不是选「一定对」的那个。
"""


def cmd_packet(a):
    q = _load_questions(a.year)
    outroot = os.path.join(HERE, ".tmp", "exam", str(a.year))
    cases = [c for c in q["charts"] if a.case is None or c["id"] == a.case]
    for c in cases:
        cid = c["id"]
        cdir = os.path.join(outroot, f"case_{cid}")
        os.makedirs(cdir, exist_ok=True)
        qs = [x for x in q["questions"] if x["chart"] == cid]
        # A0：只有生辰＋题目
        a0 = [f"# 例 {cid}（A0 臂：无工具材料，只凭生辰与题目判断）", "",
              f"- 生辰：{c['date']} {c['time']}　性别：{c['gender']}",
              f"- 出生地：{c.get('place_arg') or '（未给，按 120°E）'}",
              f"- 原文：{c.get('birth_text', '')}", "",
              JUDGE_INSTR, "", _qblock(qs)]
        with open(os.path.join(cdir, "A0.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(a0))
        # A2：v2 递进全息材料 ＋ 题目
        chart = _chart_of(c)
        a2 = [f"# 例 {cid}（A2 臂：v2 递进全息材料 ＋ 题目）", "",
              f"- 生辰：{c['date']} {c['time']}　性别：{c['gender']}",
              f"- 出生地：{c.get('place_arg') or '（未给，按 120°E）'}",
              f"- 原文：{c.get('birth_text', '')}", "",
              JUDGE_INSTR, "",
              "以下为排盘工具输出的 v2 全息推演材料：", "",
              _material(chart, qs), "", "---", "", _qblock(qs)]
        with open(os.path.join(cdir, "A2.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(a2))
        print(f"✅ case_{cid}：{len(qs)} 题 → {cdir}/A0.md · A2.md")


# ──────────────────────────────────────────────────────────────
# 判分端（唯一允许读 answers 的地方）
# ──────────────────────────────────────────────────────────────
def _binom_p(k: int, n: int, p0: float = 0.25) -> float:
    """单尾二项检验 P(X ≥ k)，原假设 p0（纯蒙）。"""
    if n == 0:
        return 1.0
    return sum(math.comb(n, i) * p0 ** i * (1 - p0) ** (n - i)
               for i in range(k, n + 1))


def _load_json(p: str):
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def cmd_score(a):
    year = a.year
    q = _load_questions(year)
    key = _load_json(os.path.join(EXAMS, str(year), "exam.answers.json"))
    if not key:
        print(f"❌ 缺 answers：references/exams/{year}/exam.answers.json")
        return 1
    keymap = {int(k): v for k, v in (key.get("key") or {}).items()}
    outroot = os.path.join(HERE, ".tmp", "exam", str(year))
    topic = {x["n"]: x["topic"] for x in q["questions"]}

    lines = [f"# {year} 盲测判分（exam_blind.py）", "",
             f"- 判分时间：{datetime.now():%Y-%m-%d %H:%M}",
             f"- 纯蒙期望 25%；单尾二项检验 p<0.05 为显著", ""]
    for arm in ("A0", "A2"):
        ans = _load_json(os.path.join(outroot, f"answers_{arm}.json"))
        if not ans:
            lines.append(f"## {arm}：无作答文件（answers_{arm}.json）")
            lines.append("")
            continue
        amap = {x["n"]: x for x in ans}
        hit = [n for n in amap if keymap.get(n) == amap[n].get("choice")]
        n_all = len(amap)
        acc = len(hit) / n_all if n_all else 0
        p = _binom_p(len(hit), n_all)
        lines.append(f"## {arm}：{len(hit)}/{n_all} ＝ {acc:.1%}　二项尾 p={p:.4f}"
                     f"（{'显著高于纯蒙' if p < 0.05 else '不显著'}）")
        lines.append("")
        # 分主题
        by_topic: dict = {}
        for n in amap:
            t = topic.get(n, "?")
            by_topic.setdefault(t, [0, 0])
            by_topic[t][1] += 1
            if keymap.get(n) == amap[n].get("choice"):
                by_topic[t][0] += 1
        lines.append("| 主题 | 对/总 | 正确率 |")
        lines.append("|---|---|---|")
        for t, (h, n_) in sorted(by_topic.items(), key=lambda kv: -kv[1][1]):
            lines.append(f"| {t} | {h}/{n_} | {h / n_:.0%} |")
        lines.append("")
        # 逐题对账
        lines.append("<details><summary>逐题对账</summary>")
        lines.append("")
        lines.append("| 题 | 主题 | 正解 | 所选 | 结果 | 理由 |")
        lines.append("|---|---|---|---|---|---|")
        for n in sorted(amap):
            x = amap[n]
            ok = "✅" if keymap.get(n) == x.get("choice") else "❌"
            cite = f"　⟶依据：{x['cite']}" if x.get("cite") else ""
            lines.append(f"| {n} | {topic.get(n, '?')} | {keymap.get(n)} | "
                         f"{x.get('choice')} | {ok} | {x.get('reason', '')}{cite} |")
        lines.append("")
        lines.append("</details>")
        lines.append("")
    md = "\n".join(lines)
    rp = os.path.join(outroot, "report.md")
    with open(rp, "w", encoding="utf-8") as f:
        f.write(md)
    print(md[:2000])
    print(f"\n✅ 报告已写入 {rp}")
    return 0


def main():
    ap = argparse.ArgumentParser(description="大赛真题盲测（组卷/判分分离）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("packet", help="组卷（不读 answers）")
    p1.add_argument("--year", type=int, required=True)
    p1.add_argument("--case", type=int, default=None, help="只组某例（默认全部）")
    p1.set_defaults(func=cmd_packet)
    p2 = sub.add_parser("score", help="判分（读 answers，出报告）")
    p2.add_argument("--year", type=int, required=True)
    p2.set_defaults(func=cmd_score)
    a = ap.parse_args()
    sys.exit(a.func(a) or 0)


if __name__ == "__main__":
    main()
