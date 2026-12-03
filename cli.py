#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
showmethefate CLI —— 四阶递进推演与实用命书工具（八字 × 紫微斗数）
===================================================================
核心流水线（上一步结论喂给下一步，每一年所有信息出齐再写那一年）：
  init    初始化工作区并生成 Stage 1 本命定盘全息包
  next    获取当前待推演阶段的完整数据包（natal → calibration → decades → 逐年 year → synthesis）
  apply   校验顺序门禁与字段后提交当前阶段结论 JSON，自动推进到下一步
  status  查看工作区推演进度
  render  把完成的四阶 state.json 合成单本实用命书 HTML / PDF

即时看盘（默认打终端，-o / --save 落盘）：
  natal (organize) / decades (dayun) / year [--taiji 宫] / years / career / geju / chart / summary

校准与交付设施：
  places / verify / pdf / audit / outcome / oracle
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
from mingpan import book as BK                 # noqa: E402
from mingpan import careers as CR              # noqa: E402
from mingpan import constants as C             # noqa: E402
from mingpan import export as E                # noqa: E402
from mingpan import geju as GJ                 # noqa: E402
from mingpan import places as PL               # noqa: E402
from mingpan import progressive as PG          # noqa: E402
from mingpan import verify as V                # noqa: E402


def _resolve_geo(a) -> dict:
    if getattr(a, "lon", None) is not None:
        return {"lon": float(a.lon), "place": (getattr(a, "place", "") or ""),
                "meta": {}, "source": "lon"}
    pl = (getattr(a, "place", "") or "").strip()
    if pl:
        r = PL.resolve(pl)
        if not r["ok"]:
            raise SystemExit(
                f"❌ 未能识别出生地「{pl}」。\n"
                f"   用 `cli.py places` 看内置表；或直接给经度：`--lon 106.38`。")
        if r["approximate"]:
            print(f"⚠️ 出生地「{pl}」是省级行政区，按省会 {r['name']} 的经度 "
                  f"{r['lon']:.2f}°E 近似。建议补具体市/县名。", file=sys.stderr)
        return {"lon": r["lon"], "place": r["name"], "meta": r, "source": "place"}
    print("⚠️ 未提供出生地：按 120°E 计算（中国东西跨度可达 ±1.6 时辰），建议补 --place 或 --lon。",
          file=sys.stderr)
    return {"lon": C.STD_MERIDIAN, "place": "", "meta": {}, "source": "default"}


def _chart(a) -> Chart:
    d = datetime.strptime(a.date, "%Y-%m-%d").date()
    hh, mm = (int(x) for x in a.time.split(":"))
    g = _resolve_geo(a)
    return Chart(datetime(d.year, d.month, d.day, hh, mm),
                 gender=a.gender, name=a.name or "",
                 longitude=g["lon"], use_true_solar=not a.no_true_solar,
                 ziwei_time="clock" if getattr(a, "ziwei_clock", False) else "true-solar",
                 place=g["place"], place_meta=g["meta"],
                 longitude_source=g["source"])


def _chart_from_state(outdir: str) -> Chart:
    st = PG.load_state(outdir)
    m = st["meta"]
    dt = datetime.strptime(m["birth_clock"], "%Y-%m-%d %H:%M")
    return Chart(
        dt,
        gender=m["gender"],
        name=m.get("name", ""),
        longitude=float(m["longitude"]),
        use_true_solar=bool(m.get("use_true_solar", True)),
        ziwei_time=m.get("ziwei_time", "true-solar"),
        place=m.get("place", ""),
        longitude_source=m.get("longitude_source", "place" if m.get("place") else "default"),
    )


def _resolve_chart_and_dir(a) -> tuple[Chart, str]:
    d = getattr(a, "dir", None)
    if d and not getattr(a, "date", None):
        return _chart_from_state(d), d
    if not getattr(a, "date", None) or not getattr(a, "time", None):
        raise SystemExit("❌ 请提供 `-d <工作目录>`（含 state.json），或提供 `--date` 与 `--time`")
    c = _chart(a)
    return c, (d or _outdir(a, c))


def _stem(a) -> str:
    if getattr(a, "name", None):
        return re.sub(r"[^\w\u4e00-\u9fff]", "", a.name)
    return f"{a.date}_{a.time.replace(':', '')}"


def _plate(c: Chart) -> str:
    gz = c.bazi.pillars[0]["gz"]
    return f"{gz}年{'男命' if c.gender == '男' else '女命'}"


def _outdir(a, c: Chart) -> str:
    s = _stem(a)
    return f"out/{_plate(c)}" + (f"_{s}" if getattr(a, "name", None) else "")


def _outpath(a, c: Chart, layer: str) -> str:
    return f"{_outdir(a, c)}/{_stem(a)}_{layer}.md"


def _write(text: str, path: str) -> str:
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def _emit(a, res: dict, *, default: str) -> None:
    p = None
    if getattr(a, "output", None):
        p = _write(res["markdown"], a.output)
    elif getattr(a, "save", False):
        p = _write(res["markdown"], default)
    else:
        print(res["markdown"])
    if p:
        print(f"✅ 已写入 {p}（{res['markdown'].count(chr(10)) + 1} 行）")
    if getattr(a, "json", None):
        pj = _write(json.dumps(res, ensure_ascii=False, indent=1), a.json)
        print(f"✅ 已写入 {pj}")


# ═══════════════════════════════════════════════════════════════════
# 四阶递进推演状态机命令
# ═══════════════════════════════════════════════════════════════════
def cmd_init(a):
    c = _chart(a)
    outdir = a.output or _outdir(a, c)
    res = PG.init_workspace(
        c, outdir,
        years_from=a.frm, years_to=a.to,
        status=a.status or "",
        known_events=a.event or [],
        focus=a.focus or "",
    )
    nxt = res["next"]
    st = res["state"]
    print(f"✅ 工作区已初始化：{res['state_path']}")
    print(f"   盘：{c.name or '未命名'}｜八字 {' '.join(c.bazi.gz)}｜紫微 {c.ziwei.five_elements_class} 命宫{c.ziwei.soul_palace['gz']}")
    print(f"   流年区间：{st['meta']['years_from']}–{st['meta']['years_to']}｜幼童跳过校盘：{'是' if st['meta']['is_infant'] else '否'}")
    print(f"   当前待推演：{nxt['step']}")
    if nxt["packet_path"]:
        print(f"   数据包：{nxt['packet_path']}")
        print(f"   作答模板：{nxt['template_path']}")


def cmd_next(a):
    c, outdir = _resolve_chart_and_dir(a)
    res = PG.next_step(c, outdir, taiji=getattr(a, "taiji", None))
    if not getattr(a, "quiet", False):
        print(res["markdown"])
    if res["step"] == "done":
        return 0
    print(f"\n📌 当前阶段：{res['step']}｜数据包：{res['packet_path']}｜模板：{res['template_path']}", file=sys.stderr)
    return 0


def cmd_apply(a):
    c, outdir = _resolve_chart_and_dir(a)
    with open(a.file, encoding="utf-8") as f:
        payload = json.load(f)
    try:
        res = PG.apply_step(c, outdir, payload, step=a.step)
    except ValueError as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1
    print(f"✅ 已提交阶段：{res['applied']}")
    print(f"   下一步：{res['next_step']}")
    if res["next_packet"]:
        print(f"   下步数据包：{res['next_packet']}")
        print(f"   下步模板：{res['next_template']}")
    return 0


def cmd_status(a):
    _, outdir = _resolve_chart_and_dir(a)
    st = PG.load_state(outdir)
    prog = PG.progress_summary(st)
    m = st["meta"]
    print(f"工作区：{outdir}（{m['name']}｜{m['birth_clock']}｜{m['years_from']}–{m['years_to']}）")
    print(f"  Stage 1  本命定盘：{'✅' if prog['natal'] else '⏳'}")
    print(f"  Stage 1b 过往校盘：{prog['calibration'] or '⏳'}")
    print(f"  Stage 2  大运大限：{'✅' if prog['decades'] else '⏳'}")
    print(f"  Stage 3  逐年推演：已完 {prog['years_done']} ｜ 待办 {prog['years_todo']}")
    print(f"  Stage 4  收束行动：{'✅' if prog['synthesis'] else '⏳'}")
    print(f"  当前待办：{prog['current']}")


def cmd_render(a):
    c, outdir = _resolve_chart_and_dir(a)
    st = PG.load_state(outdir)
    try:
        res = BK.render_book(c, st)
    except ValueError as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1
    out = BK.write_outputs(res, outdir, pdf=a.pdf)
    print(f"✅ 已合成实用命书 HTML：{out['html']}")
    if "pdf" in out:
        sz = os.path.getsize(out["pdf"]) / 1024
        print(f"✅ 已导出最终 PDF：{out['pdf']}（{sz:.0f} KB）")
    return 0


# ═══════════════════════════════════════════════════════════════════
# 即时看盘命令
# ═══════════════════════════════════════════════════════════════════
def cmd_natal(a):
    c = _chart(a)
    res = PG.build_natal_packet(c, with_template=False)
    _emit(a, res, default=_outpath(a, c, "本命定盘"))


def cmd_decades(a):
    c = _chart(a)
    res = PG.build_decades_packet(c, with_template=False)
    _emit(a, res, default=_outpath(a, c, "大运大限"))


def cmd_year(a):
    c = _chart(a)
    res = PG.build_year_packet(c, a.year, taiji=getattr(a, "taiji", None), with_template=False)
    _emit(a, res, default=_outpath(a, c, f"流年_{a.year}"))


def cmd_years(a):
    if a.to < a.frm:
        print("❌ --to 不能小于 --from", file=sys.stderr)
        return 1
    if a.to - a.frm > 120:
        print("❌ 区间过长（>120 年）", file=sys.stderr)
        return 1
    c = _chart(a)
    res = PG.build_years_overview(c, a.frm, a.to)
    _emit(a, res, default=_outpath(a, c, f"流年速览_{a.frm}-{a.to}"))


def cmd_career(a):
    c = _chart(a)
    adv = CR.career_advice(c)
    md = CR.render_markdown(adv)
    _emit(a, {"markdown": md, "data": adv}, default=_outpath(a, c, "择业落点"))


def cmd_geju(a):
    c = _chart(a)
    res = GJ.analyze(c)
    md = GJ.render_markdown(res)
    _emit(a, {"markdown": md, "data": res}, default=_outpath(a, c, "子平格局"))


def cmd_chart(a):
    c = _chart(a)
    p = a.output or f"{_outdir(a, c)}/{_stem(a)}_排盘.json"
    path = E.to_json(c, p, with_timeline=a.timeline, year_from=a.frm, year_to=a.to)
    print(f"✅ 已写入 {path}")
    print(f"   八字 {' '.join(c.bazi.gz)}　紫微 {c.ziwei.five_elements_class} 命宫{c.ziwei.soul_palace['gz']} 身宫{c.ziwei.body_palace['name']}")


def cmd_summary(a):
    c = _chart(a)
    md = E.summary_md(c)
    if a.output:
        print(f"✅ 已写入 {_write(md, a.output)}")
    else:
        print(md)


# ═══════════════════════════════════════════════════════════════════
# 校准、台账与交付工具命令
# ═══════════════════════════════════════════════════════════════════
OUTCOMES_VERDICTS = ("准", "不准", "两解", "未到应期")
OUTCOMES_LAYERS = ("盲验铁断", "流年逐年", "大运", "评分")


def _outcomes_dir(a) -> str:
    d = getattr(a, "dir", None) or os.path.join(HERE, "references", "outcomes")
    os.makedirs(d, exist_ok=True)
    return d


def _load_outcomes(d: str) -> list:
    out = []
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json"):
            with open(os.path.join(d, fn), encoding="utf-8") as fh:
                out.append(json.load(fh))
    return out


def _outcome_stats(d: str) -> None:
    recs = _load_outcomes(d)
    if not recs:
        print(f"（{d} 下暂无记录；用 --add 入册，格式见 references/outcomes/README.md）")
        return
    from collections import Counter
    cv = Counter(r["verdict"] for r in recs)
    print(f"准头台账：共 {len(recs)} 条（{d}）")
    print("  verdict：" + "　".join(f"{v} {cv.get(v, 0)}" for v in OUTCOMES_VERDICTS))
    den = cv.get("准", 0) + cv.get("不准", 0) + cv.get("两解", 0)
    if den:
        print(f"  总准头率（准 ÷［准＋不准＋两解］；未到应期不计入分母）：{cv.get('准', 0)}/{den} ＝ {cv.get('准', 0) / den:.0%}")
    print("  按 layer：")
    for layer in OUTCOMES_LAYERS:
        rs = [r for r in recs if r["layer"] == layer]
        if not rs:
            continue
        c2 = Counter(r["verdict"] for r in rs)
        d2 = c2.get("准", 0) + c2.get("不准", 0) + c2.get("两解", 0)
        rate = f"{c2.get('准', 0)}/{d2} ＝ {c2.get('准', 0) / d2:.0%}" if d2 else "—（全为未到应期）"
        print(f"    {layer}：{len(rs)} 条｜准头率 {rate}")


def cmd_outcome(a):
    d = _outcomes_dir(a)
    if a.stats:
        _outcome_stats(d)
        return 0
    if not a.add:
        print("❌ 指定 --add（追加记录）或 --stats（统计）")
        return 1
    if a.layer not in OUTCOMES_LAYERS:
        print(f"❌ --layer 必须是 {' / '.join(OUTCOMES_LAYERS)}（得 {a.layer}）")
        return 1
    if a.verdict not in OUTCOMES_VERDICTS:
        print(f"❌ --verdict 必须是 {' / '.join(OUTCOMES_VERDICTS)}（得 {a.verdict}）")
        return 1
    if not a.item:
        print("❌ --item（断语原文摘要，一句话）必给")
        return 1
    if a.chart_ref:
        code = a.code or (a.chart_ref.split("_", 1)[1] if "_" in a.chart_ref else a.chart_ref)
        chart = {"chart_ref": a.chart_ref}
    elif a.date and a.time:
        code = a.code or a.name or "unknown"
        chart = {"date": a.date, "time": a.time, "gender": a.gender, "place": a.place or ""}
    else:
        print("❌ 盘身份必须给 --date/--time 或 --chart-ref 盘目录名")
        return 1
    verified_at = a.verified_at or datetime.now().strftime("%Y-%m-%d")
    ymd = verified_at.replace("-", "")
    seq = 1
    while os.path.exists(os.path.join(d, f"{ymd}_{code}_{seq:02d}.json")):
        seq += 1
    rec = {"chart": chart, "book": a.book or "", "layer": a.layer, "item": a.item,
           "predicted_year": a.predicted_year, "verdict": a.verdict,
           "verified_at": verified_at, "note": a.note or ""}
    path = os.path.join(d, f"{ymd}_{code}_{seq:02d}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, ensure_ascii=False, indent=1)
    print(f"✅ 已入册 {path}")
    return 0


def cmd_pdf(a):
    try:
        p = E.html_to_pdf(a.html, a.output, chrome=a.chrome, keep_html=a.keep_html)
    except Exception as e:
        print(f"❌ {e}")
        return 1
    size = os.path.getsize(p) / 1024
    print(f"✅ 已生成 PDF：{p}（{size:.0f} KB）")
    return 0


def cmd_places(a):
    if getattr(a, "json", None):
        print(f"✅ 已写入 {_write(json.dumps(PL.PLACES, ensure_ascii=False, indent=1), a.json)}")
    print(PL.list_markdown())
    return 0


def cmd_audit(a):
    rc = 0
    if not a.html and not a.pdf:
        print("❌ 至少给一个待检对象：`audit <html>` 或 `audit --pdf <pdf>`")
        return 1
    if a.html:
        if not os.path.isfile(a.html):
            print(f"❌ 找不到 HTML：{a.html}")
            return 1
        with open(a.html, encoding="utf-8") as f:
            html = f.read()
        probs = E.audit_html_structure(html)
        n_details = len(re.findall(r"<details\b", html, flags=re.I))
        print(f"📄 {a.html}")
        print(f"   <details> {n_details} 个，最大嵌套深度 {E.max_depth(html, 'details')}（允许 1）")
        if probs:
            rc = 1
            for p in probs:
                print(f"   ❌ {p}")
        else:
            print("   ✅ HTML 结构自检通过")
    if a.pdf:
        if not os.path.isfile(a.pdf):
            print(f"❌ 找不到 PDF：{a.pdf}")
            return 1
        try:
            r = E.audit_pdf_pages(a.pdf)
        except Exception as e:
            print(f"❌ PDF 扫描失败：{e}")
            return 1
        print(f"📕 {a.pdf}")
        print(f"   共 {r['pages']} 页；单页最多金色竖线 {r['max_bars']} 道")
        if r["stripe_pages"]:
            rc = 1
            print(f"   ❌ 检出嵌套条纹：第 {r['stripe_pages'][:12]} 页")
        else:
            print("   ✅ 无嵌套条纹")
    return rc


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
    return 0


def main():
    ap = argparse.ArgumentParser(
        description="showmethefate v2 —— 四阶递进推演与实用命书工具（八字 × 紫微）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, required_birth: bool = True):
        p.add_argument("--date", required=required_birth, help="阳历出生日 YYYY-MM-DD")
        p.add_argument("--time", required=required_birth, help="出生钟表时间 HH:MM（北京时间）")
        p.add_argument("--gender", default="男", choices=["男", "女"])
        p.add_argument("--name", default="")
        p.add_argument("--place", default="", metavar="地名", help="出生地（如 银川 / 石嘴山）")
        p.add_argument("--lon", type=float, default=None, help="出生地经度（东经正）")
        p.add_argument("--no-true-solar", action="store_true", help="关闭真太阳时校正")
        p.add_argument("--ziwei-clock", action="store_true", help="紫微改按钟表时辰定命宫")

    def out(p):
        p.add_argument("-o", "--output", default=None, help="写到指定路径（默认只打印到终端）")
        p.add_argument("--json", default=None, help="附带输出 JSON")
        p.add_argument("--save", action="store_true", help="按默认路径落盘")

    # ── 四阶状态递进命令 ──
    p_init = sub.add_parser("init", help="初始化四阶推演工作区并生成 Stage 1 本命包")
    common(p_init, True)
    p_init.add_argument("--from", dest="frm", type=int, default=None, help="逐年推演起始年（默认今年）")
    p_init.add_argument("--to", type=int, default=None, help="逐年推演结束年（默认起始年+4）")
    p_init.add_argument("--status", default="", help="命主当前现实处境（如：34岁，技术骨干，已婚）")
    p_init.add_argument("--event", action="append", default=[], help="过往大事校盘锚点（YYYY:事件描述，可多次传入）")
    p_init.add_argument("--focus", default="", help="最想聚焦的问题")
    p_init.add_argument("-o", "--output", default=None, metavar="目录", help="工作区目录")
    p_init.set_defaults(func=cmd_init)

    p_next = sub.add_parser("next", help="查看并导出当前待推演阶段的完整全息数据包")
    common(p_next, False)
    p_next.add_argument("-d", "--dir", default=None, metavar="目录", help="工作区目录")
    p_next.add_argument("--taiji", default=None, help="若当前为流年阶段，展开指定宫位换太极全表")
    p_next.add_argument("--quiet", action="store_true", help="仅生成文件，不在终端打印正文")
    p_next.set_defaults(func=cmd_next)

    p_app = sub.add_parser("apply", help="提交当前阶段推演 JSON（过顺序门禁）并推进状态机")
    common(p_app, False)
    p_app.add_argument("-d", "--dir", default=None, metavar="目录", help="工作区目录")
    p_app.add_argument("-f", "--file", required=True, metavar="JSON", help="当前阶段填写完成的 JSON 文件")
    p_app.add_argument("--step", default=None, help="可选：显式声明阶段名（用于校验顺序）")
    p_app.set_defaults(func=cmd_apply)

    p_st = sub.add_parser("status", help="查看工作区四阶推演进度")
    common(p_st, False)
    p_st.add_argument("-d", "--dir", default=None, metavar="目录", help="工作区目录")
    p_st.set_defaults(func=cmd_status)

    p_ren = sub.add_parser("render", help="把已完成的 state.json 合成单本实用命书 HTML/PDF")
    common(p_ren, False)
    p_ren.add_argument("-d", "--dir", default=None, metavar="目录", help="工作区目录")
    p_ren.add_argument("--pdf", action="store_true", help="同转最终 PDF（过结构闸）")
    p_ren.set_defaults(func=cmd_render)

    # ── 即时看盘命令 ──
    for nm, hlp in (("natal", "即时输出 Stage 1 本命定盘全息包"),
                    ("organize", "同 natal（兼容别名）")):
        p = sub.add_parser(nm, help=hlp)
        common(p, True); out(p); p.set_defaults(func=cmd_natal)

    for nm, hlp in (("decades", "即时输出 Stage 2 大运×大限合并递进盘"),
                    ("dayun", "同 decades（兼容别名）")):
        p = sub.add_parser(nm, help=hlp)
        common(p, True); out(p); p.set_defaults(func=cmd_decades)

    p_yr = sub.add_parser("year", help="即时输出单年全息盘（三代叠宫+四化冲照+高敏雷达+六柱）")
    common(p_yr, True); out(p_yr)
    p_yr.add_argument("--year", type=int, required=True)
    p_yr.add_argument("--taiji", default=None, help="附加指定宫位完整换太极三代矩阵（如 官禄宫）")
    p_yr.set_defaults(func=cmd_year)

    p_yrs = sub.add_parser("years", help="区间流年双轨共振速览表")
    common(p_yrs, True); out(p_yrs)
    p_yrs.add_argument("--from", dest="frm", type=int, required=True)
    p_yrs.add_argument("--to", type=int, required=True)
    p_yrs.set_defaults(func=cmd_years)

    p_cr = sub.add_parser("career", help="择业落点三链取证")
    common(p_cr, True); out(p_cr); p_cr.set_defaults(func=cmd_career)

    p_gj = sub.add_parser("geju", help="子平月令格局分析")
    common(p_gj, True); out(p_gj); p_gj.set_defaults(func=cmd_geju)

    p_ch = sub.add_parser("chart", help="排盘并导出统一 JSON 数据源")
    common(p_ch, True)
    p_ch.add_argument("-o", "--output", default=None)
    p_ch.add_argument("--timeline", action="store_true")
    p_ch.add_argument("--from", dest="frm", type=int, default=None)
    p_ch.add_argument("--to", type=int, default=None)
    p_ch.set_defaults(func=cmd_chart)

    p_sm = sub.add_parser("summary", help="输出紧凑排盘摘要")
    common(p_sm, True)
    p_sm.add_argument("-o", "--output", default=None)
    p_sm.set_defaults(func=cmd_summary)

    # ── 校验与交付工具 ──
    p_vf = sub.add_parser("verify", help="跑全部排盘校验（第三方基线 + 双引擎 + 神谕）")
    common(p_vf, True)
    p_vf.add_argument("-o", "--output", default=None)
    p_vf.set_defaults(func=cmd_verify)

    p_pl = sub.add_parser("places", help="列出内置出生地经度表（331 市县）")
    p_pl.add_argument("--json", default=None)
    p_pl.set_defaults(func=cmd_places)

    p_pdf = sub.add_parser("pdf", help="HTML → PDF（自动展开 <details> 并过结构闸）")
    p_pdf.add_argument("html")
    p_pdf.add_argument("-o", "--output", default=None)
    p_pdf.add_argument("--chrome", default=None)
    p_pdf.add_argument("--keep-html", action="store_true")
    p_pdf.set_defaults(func=cmd_pdf)

    p_au = sub.add_parser("audit", help="HTML 结构与 PDF 条纹自检")
    p_au.add_argument("html", nargs="?", default=None)
    p_au.add_argument("--pdf", default=None)
    p_au.set_defaults(func=cmd_audit)

    p_oc = sub.add_parser("outcome", help="准头台账（入册/统计）")
    p_oc.add_argument("--add", action="store_true")
    p_oc.add_argument("--stats", action="store_true")
    p_oc.add_argument("--date", default=None)
    p_oc.add_argument("--time", default=None)
    p_oc.add_argument("--gender", default="男", choices=["男", "女"])
    p_oc.add_argument("--place", default="")
    p_oc.add_argument("--chart-ref", dest="chart_ref", default=None)
    p_oc.add_argument("--code", default=None)
    p_oc.add_argument("--name", default="")
    p_oc.add_argument("--book", default="")
    p_oc.add_argument("--layer", default="")
    p_oc.add_argument("--item", default="")
    p_oc.add_argument("--verdict", default="")
    p_oc.add_argument("--predicted-year", dest="predicted_year", type=int, default=None)
    p_oc.add_argument("--note", default="")
    p_oc.add_argument("--verified-at", dest="verified_at", default=None)
    p_oc.add_argument("--dir", dest="dir", default=None)
    p_oc.set_defaults(func=cmd_outcome)

    p_or = sub.add_parser("oracle", help="从原版 iztro 刷新星曜起法表")
    p_or.add_argument("--refresh", action="store_true")
    p_or.set_defaults(func=cmd_oracle)

    a = ap.parse_args()
    sys.exit(a.func(a) or 0)


if __name__ == "__main__":
    main()
