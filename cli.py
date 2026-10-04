#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mingpan CLI —— 命局排盘 · 三层事实表 · 交叉验证
================================================
定位：**工具出「资料」，AI 写「论断」**。本 CLI 输出的是分层事实表（markdown），
      不含吉凶断语；命书由撰写者依事实表撰写。

三层递进（按需下钻）：
  L1 本命整理   organize        出书必做，稳定层
  L2 大运       dayun           按需，展开八步大运 × 十二大限
  L3 流年       year / years    按需，单年 / 区间

用法示例（生辰为虚构示例，换成自己的即可）：

  G="--date 1992-03-03 --time 12:00 --gender 男 --lon 120"

  # L1 本命整理（默认输出 out/<名>_L1本命整理.md）
  python cli.py organize $G

  # L2 大运层
  python cli.py dayun $G

  # L3 单年 / 区间
  python cli.py year  $G --year 2026
  python cli.py years $G --from 1996 --to 2075

  # 原始数据源（统一 JSON，供程序消费）
  python cli.py chart $G --timeline --from 1996 --to 2075 -o out/mingju.json

  # 校验（A 外部基线回归 + B 双引擎一致性 + C 对拍神谕）
  #   A 层基线属**私有数据**（含真实生辰），放 references/baselines/，不进版本库；
  #   无对应基线时 A 层自动跳过，并把该盘标为「未经外部验证」。
  python cli.py verify $G

  # Markdown 紧凑摘要（旧接口，保留）
  python cli.py summary $G

  # 重新从原版 iztro 抽取星曜起法表（需 node + iztro）
  python cli.py oracle --refresh
"""
from __future__ import annotations
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from mingpan import Chart                      # noqa: E402
from mingpan import verify as V                # noqa: E402
from mingpan import export as E                # noqa: E402
from mingpan import facts as F                 # noqa: E402
from mingpan import constants as C             # noqa: E402


def _chart(a) -> Chart:
    d = datetime.strptime(a.date, "%Y-%m-%d").date()
    hh, mm = (int(x) for x in a.time.split(":"))
    return Chart(datetime(d.year, d.month, d.day, hh, mm),
                 gender=a.gender, name=a.name or "",
                 longitude=a.lon, use_true_solar=not a.no_true_solar)


def _stem(a) -> str:
    """文件主干名：优先 --name，否则用生日时辰"""
    if a.name:
        return re.sub(r"[^\w\u4e00-\u9fff]", "", a.name)
    return f"{a.date}_{a.time.replace(':', '')}"


def _write(text: str, path: str) -> str:
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def _emit(a, res: dict, *, default: str) -> None:
    """统一输出：markdown 到文件（或 stdout），可选附带 JSON"""
    p = None
    if a.output:
        p = _write(res["markdown"], a.output)
    elif getattr(a, "stdout", False):
        print(res["markdown"])
    else:
        p = _write(res["markdown"], default)
    if p:
        print(f"✅ 已写入 {p}　（{res['markdown'].count(chr(10)) + 1} 行）")
    if getattr(a, "json", None):
        pj = _write(json.dumps(res, ensure_ascii=False, indent=1), a.json)
        print(f"✅ 已写入 {pj}")


def cmd_chart(a):
    c = _chart(a)
    path = E.to_json(c, a.output, with_timeline=a.timeline,
                     year_from=a.frm, year_to=a.to)
    n = len(c.timeline(a.frm, a.to)) if a.timeline else 0
    print(f"✅ 已写入 {path}")
    print(f"   八字 {c.bazi.gz}　紫微 {c.ziwei.five_elements_class} "
          f"命宫{c.ziwei.soul_palace['gz']} 身宫{c.ziwei.body_palace['name']}")
    if a.timeline:
        print(f"   时间轴 {a.frm}–{a.to} 共 {n} 年")
    cz = c.consistency()
    if cz["diffs"]:
        print("   ⚠️ 双引擎四柱口径差异：" +
              "；".join(f"{d['pos']}柱 八字{d['bazi']}/iztro{d['ziwei']}" for d in cz["diffs"]))


def cmd_organize(a):
    """L1 本命整理"""
    c = _chart(a)
    res = F.natal_facts(c)
    _emit(a, res, default=f"out/{_stem(a)}_L1本命整理.md")
    d = res["data"]
    print(f"   四柱 {d['four_pillars']}｜日主 {d['day_master']}｜{d['strength']}"
          f"｜用神 {'、'.join(d['yongshen']['use'])}（{d['yongshen']['method']}）")
    print(f"   紫微 {d['ziwei']['ju']}｜命宫 {d['ziwei']['soul_palace']}"
          f"｜身宫 {d['ziwei']['body_palace']}"
          f"｜来因 {'、'.join(d['ziwei']['laiyin']) or '—'}")
    if d["empty_palaces"]:
        print(f"   空宫（须借对宫）：{'、'.join(d['empty_palaces'])}")


def cmd_dayun(a):
    """L2 大运层"""
    c = _chart(a)
    res = F.dayun_facts(c)
    _emit(a, res, default=f"out/{_stem(a)}_L2大运.md")
    for d in res["data"]["dayun"]:
        print(f"   第{d['index']}运 {d['gz']}　虚{d['start_age']}–{d['end_age']}"
              f"　{d['start_year']}–{d['end_year']}")


def cmd_year(a):
    """L3 单年事实表"""
    c = _chart(a)
    res = F.year_facts(c, a.year)
    _emit(a, res, default=f"out/{_stem(a)}_L3流年_{a.year}.md")


def cmd_years(a):
    """L3 区间事实表"""
    if a.to < a.frm:
        print("❌ --to 不能小于 --from")
        return 1
    if a.to - a.frm > 120:
        print("❌ 区间过长（>120 年），请缩小范围")
        return 1
    c = _chart(a)
    res = F.years_facts(c, a.frm, a.to, per_year_sections=not a.no_sections)
    _emit(a, res, default=f"out/{_stem(a)}_L3流年_{a.frm}-{a.to}.md")


def cmd_summary(a):
    c = _chart(a)
    md = E.summary_md(c)
    if a.output:
        print(f"✅ 已写入 {_write(md, a.output)}")
    else:
        print(md)


def cmd_verify(a):
    c = _chart(a)
    res = V.run_all(c)
    print(V.print_report(res))
    if a.output:
        _write(json.dumps(res, ensure_ascii=False, indent=1), a.output)
        print(f"\n✅ 明细已写入 {a.output}")
    return 0 if res["passed"] else 1


def cmd_oracle(a):
    node = subprocess.run(["node", os.path.join(HERE, "engines", "oracle_dump.js")],
                          capture_output=True, text=True)
    if node.returncode != 0:
        print("❌ 抽取失败（需要 node 与原版 iztro）：\n" + node.stderr[:800])
        return 1
    p = os.path.join(HERE, "references", "oracle_tables.json")
    _write(node.stdout, p)
    print(f"✅ 已刷新 {p}")
    C._load_oracle()
    print(f"   来源：{C.ORACLE_META.get('source')}　加载：{C.ORACLE_META.get('loaded')}")


def main():
    ap = argparse.ArgumentParser(
        description="命局排盘与三层事实表工具（八字 × 紫微斗数）——工具出资料，AI 写论断")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--date", required=True, help="阳历出生日 YYYY-MM-DD")
        p.add_argument("--time", required=True, help="出生钟表时间 HH:MM")
        p.add_argument("--gender", default="男", choices=["男", "女"])
        p.add_argument("--name", default="")
        p.add_argument("--lon", type=float, default=C.STD_MERIDIAN,
                       help=f"出生地经度（东经正），默认 {C.STD_MERIDIAN}")
        p.add_argument("--no-true-solar", action="store_true", help="关闭真太阳时校正")

    def out(p):
        p.add_argument("-o", "--output", default=None, help="输出 .md 路径")
        p.add_argument("--json", default=None, help="附带输出该层 JSON")
        p.add_argument("--stdout", action="store_true", help="直接打印到终端，不写文件")

    # L1
    p1 = sub.add_parser("organize", help="L1 本命整理（出书必做）")
    common(p1); out(p1); p1.set_defaults(func=cmd_organize)
    # L2
    p2 = sub.add_parser("dayun", help="L2 大运层（八步大运 × 十二大限）")
    common(p2); out(p2); p2.set_defaults(func=cmd_dayun)
    # L3 单年
    p3 = sub.add_parser("year", help="L3 流年事实表（单年）")
    common(p3); out(p3)
    p3.add_argument("--year", type=int, required=True)
    p3.set_defaults(func=cmd_year)
    # L3 区间
    p4 = sub.add_parser("years", help="L3 流年事实表（区间）")
    common(p4); out(p4)
    p4.add_argument("--from", dest="frm", type=int, required=True)
    p4.add_argument("--to", type=int, required=True)
    p4.add_argument("--no-sections", action="store_true",
                    help="只出速览总表，不出逐年明细")
    p4.set_defaults(func=cmd_years)

    # 原始数据源
    p5 = sub.add_parser("chart", help="排盘并输出统一 JSON（数据源）")
    common(p5)
    p5.add_argument("-o", "--output", default="out/mingju.json")
    p5.add_argument("--timeline", action="store_true", help="附逐年时间轴")
    p5.add_argument("--from", dest="frm", type=int, default=None)
    p5.add_argument("--to", type=int, default=None)
    p5.set_defaults(func=cmd_chart)

    p6 = sub.add_parser("verify", help="跑全部校验")
    common(p6)
    p6.add_argument("-o", "--output", default=None, help="校验明细 JSON")
    p6.set_defaults(func=cmd_verify)

    p7 = sub.add_parser("summary", help="输出 Markdown 紧凑摘要（旧接口）")
    common(p7)
    p7.add_argument("-o", "--output", default=None)
    p7.set_defaults(func=cmd_summary)

    p8 = sub.add_parser("oracle", help="刷新星曜起法表（对拍原版 iztro）")
    p8.add_argument("--refresh", action="store_true")
    p8.set_defaults(func=cmd_oracle)

    a = ap.parse_args()
    sys.exit(a.func(a) or 0)


if __name__ == "__main__":
    main()
