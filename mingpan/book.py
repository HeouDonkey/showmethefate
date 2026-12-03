# -*- coding: utf-8 -*-
"""
mingpan.book —— v2 实用命书渲染器（单本清爽交付，HTML + PDF）
================================================================
输入 Chart 与已完成四阶递进推演的 `state.json`，渲染单本实用命书：
  · 第一章  本命定盘总纲（含真太阳时与时辰交界核验）
  · 第二章  过往校盘与应事规律（幼童盘自动渲染开局养育基调）
  · 第三章  大运 × 大限十年递进详批（带十年波幅上下限框）
  · 第四章  流年逐年全息精批（区间内每年独立成节，一年不落）
  · 第五章  阶段行动路线与实用趋避
  · 附录    命盘排盘与流年速查底表（单层 <details>，全表正确渲染为 <table>）

内置完整 Markdown → HTML 块级渲染器与 HTML 结构闸（audit_html_structure），
根治旧版附录表格塌成竖线 `<p>` 与漏闭合 `<details>` 的问题。
"""
from __future__ import annotations

import os
import re
from datetime import datetime

from . import export as E
from . import progressive as PG

_CSS = """
:root{
  --ink:#1f2328;--muted:#5c6470;--accent:#8a6d3b;--accent-soft:#faf6ee;
  --line:#dfd6c7;--card:#fffdf9;--warn-bg:#fff5f2;--warn-bd:#c94a38;
}
*{box-sizing:border-box}
body{
  font-family:"Noto Serif CJK SC","PingFang SC","Songti SC","Microsoft YaHei",serif;
  max-width:820px;margin:0 auto;padding:34px 26px 64px;
  color:var(--ink);line-height:1.85;font-size:15px;background:#fff;
}
header.cover{
  border-bottom:2px solid var(--accent);padding-bottom:18px;margin-bottom:28px;
}
h1{font-size:26px;letter-spacing:.14em;margin:0 0 8px;color:#171717}
.subtitle{color:var(--muted);font-size:13.5px;line-height:1.7}
.meta-pills{margin-top:10px;display:flex;flex-wrap:wrap;gap:6px}
.pill{
  display:inline-block;padding:2px 10px;border-radius:14px;font-size:12px;
  background:var(--accent-soft);border:1px solid var(--line);color:#5c4724;
}
h2{
  font-size:19px;border-left:4px solid var(--accent);padding-left:12px;
  margin:36px 0 14px;color:#1b1b1b;break-after:avoid-page;
}
h3{
  font-size:16px;margin:24px 0 10px;color:#4f3d1d;
  border-bottom:1px dashed var(--line);padding-bottom:4px;break-after:avoid-page;
}
h4{font-size:14.5px;margin:14px 0 6px;color:#3d3528}
p{margin:8px 0}
ul,ol{margin:8px 0 12px 20px;padding:0}
li{margin:4px 0}
blockquote{
  margin:10px 0;padding:8px 14px;background:var(--accent-soft);
  border-left:3px solid var(--accent);color:#423724;font-size:14px;
}
.callout{
  background:var(--card);border:1px solid var(--line);border-left:4px solid var(--accent);
  border-radius:6px;padding:12px 16px;margin:12px 0;
}
.callout.warn{background:var(--warn-bg);border-color:#e8c0b8;border-left-color:var(--warn-bd)}
.callout .title{font-weight:700;color:#4f3d1d;margin-bottom:4px;font-size:14px}
.callout.warn .title{color:#8f2415}
.headline-box{
  background:var(--accent-soft);border:1px solid var(--line);border-radius:6px;
  padding:12px 16px;margin:12px 0 16px;font-weight:600;font-size:15.5px;color:#2b2111;
}
.card-grid{display:grid;grid-template-columns:1fr;gap:12px;margin:12px 0}
.sec-card{
  border:1px solid var(--line);border-radius:6px;padding:12px 16px;
  background:var(--card);break-inside:avoid;
}
.sec-card h4{margin:0 0 6px;color:var(--accent);font-size:14.5px}
.decade-card,.year-card{
  border:1px solid var(--line);border-radius:6px;padding:14px 18px;
  margin:14px 0;background:#fff;break-inside:avoid;
}
.decade-head,.year-head{
  display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;
  gap:8px;border-bottom:1px solid #eee6d8;padding-bottom:6px;margin-bottom:10px;
}
.decade-title,.year-title{font-weight:700;font-size:16px;color:#2e2413}
.badge{
  font-size:12px;padding:1px 8px;border-radius:4px;
  background:var(--accent-soft);border:1px solid var(--line);color:#5c4724;
}
.kv-row{margin:6px 0}
.kv-k{font-weight:700;color:#4f3d1d}
.carry{
  margin-top:10px;padding:8px 12px;background:#f7f5f0;border-radius:4px;
  font-size:13.5px;color:#4a4438;
}
.ledger{border-collapse:collapse;width:100%;margin:10px 0 16px;font-size:12.5px}
.ledger th,.ledger td{
  border:1px solid #d5cab8;padding:6px 8px;text-align:left;vertical-align:top;
}
.ledger th{background:#f5efe4;font-weight:700;color:#3d2f18}
.ledger tr:nth-child(even) td{background:#fcfaf6}
details.th{margin:14px 0;border:1px solid var(--line);border-radius:6px}
details.th summary{
  cursor:pointer;padding:9px 14px;background:var(--accent-soft);
  font-weight:700;color:#4f3d1d;
}
details.th .bd{padding:10px 16px;border-top:1px solid var(--line)}
footer.foot{
  margin-top:44px;padding-top:14px;border-top:1px solid var(--line);
  font-size:12px;color:var(--muted);
}
"""


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _inline(text: str) -> str:
    t = _esc(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return t


def _table_html(lines: list[str]) -> str:
    def cells(ln: str) -> list[str]:
        return [c.strip() for c in ln.strip().strip("|").split("|")]

    head = cells(lines[0])
    body = [cells(ln) for ln in lines[2:]]
    parts = ['<table class="ledger"><thead><tr>']
    parts.extend(f"<th>{_inline(c)}</th>" for c in head)
    parts.append("</tr></thead><tbody>")
    for row in body:
        parts.append("<tr>")
        for idx in range(len(head)):
            val = row[idx] if idx < len(row) else ""
            parts.append(f"<td>{_inline(val)}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def _md_to_html(md: str) -> str:
    """完整的块级 Markdown → HTML 渲染器（标题/表格/列表/引用/段落），确保附录表格全成 <table>。"""
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        ln = lines[i]
        s = ln.strip()
        if not s:
            i += 1
            continue

        # 标题
        m_h = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m_h:
            lvl = min(4, len(m_h.group(1)) + 1)
            out.append(f"<h{lvl}>{_inline(m_h.group(2))}</h{lvl}>")
            i += 1
            continue

        # Markdown 表格
        if (s.startswith("|") and i + 1 < n
                and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip())):
            tbl_lines = [lines[i], lines[i + 1]]
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i])
                i += 1
            out.append(_table_html(tbl_lines))
            continue

        # 引用块
        if s.startswith(">"):
            q_lines = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            out.append("<blockquote>" + "<br>".join(_inline(x) for x in q_lines) + "</blockquote>")
            continue

        # 无序列表
        if re.match(r"^[-*]\s+", s):
            items = []
            while i < n and re.match(r"^\s*[-*]\s+", lines[i]):
                item_txt = re.sub(r"^\s*[-*]\s+", "", lines[i])
                items.append(f"<li>{_inline(item_txt)}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue

        # 有序列表
        if re.match(r"^\d+\.\s+", s):
            items = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                item_txt = re.sub(r"^\s*\d+\.\s+", "", lines[i])
                items.append(f"<li>{_inline(item_txt)}</li>")
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue

        # 普通段落
        p_lines = []
        while i < n:
            cur = lines[i].strip()
            if (not cur or cur.startswith("#") or cur.startswith(">")
                    or re.match(r"^[-*]\s+", cur) or re.match(r"^\d+\.\s+", cur)
                    or (cur.startswith("|") and i + 1 < n
                        and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()))):
                break
            p_lines.append(cur)
            i += 1
        if p_lines:
            out.append("<p>" + "<br>".join(_inline(x) for x in p_lines) + "</p>")

    return "\n".join(out)


def _text_block(text: str) -> str:
    """将纯文本/简单分段转成 HTML 段落或列表。"""
    if not text:
        return ""
    return _md_to_html(str(text).strip())


def render_book(chart, state: dict) -> dict:
    """校验 state 四阶完整性，渲染单本实用命书 HTML 并自动过结构闸。"""
    cur = PG.current_step(state)
    if cur != "done":
        raise ValueError(f"推演尚未完成（当前待办：{cur}），必须全部完成四阶推演后才能合成命书")

    meta = state["meta"]
    name = meta.get("name") or chart.name or "命主"
    y0, y1 = meta["years_from"], meta["years_to"]
    s1 = state["stage1_natal"]
    s1b = state["stage1b_calibration"]
    s2 = state["stage2_decades"]
    s3 = state["stage3_years"]
    s4 = state["stage4_synthesis"]

    tb = PG._time_boundary_check(chart)
    geo = tb["geo"]
    bz, zw = chart.bazi, chart.ziwei

    parts: list[str] = [
        f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">',
        f"<title>命书 · {_esc(name)}</title><style>{_CSS}</style></head><body>",
        '<header class="cover">',
        f"<h1>命书 · {_esc(name)}</h1>",
        f'<div class="subtitle">出生（钟表）：{_esc(geo["clock"])}　·　'
        f'出生地：{_esc(geo["place"] or "默认120°E")}（{geo["longitude"]:.2f}°E）　·　'
        f'真太阳时：{_esc(geo["true_solar"])}<br>'
        f'批注年份：{y0}–{y1}　·　生成日期：{datetime.now():%Y-%m-%d}</div>',
        '<div class="meta-pills">',
        f'<span class="pill">八字：{" ".join(bz.gz)}（日主 {bz.day_master}）</span>',
        f'<span class="pill">紫微：{zw.five_elements_class} · 命宫 {zw.soul_palace["gz"]} · 身宫 {zw.body_palace["name"]}</span>',
        f'<span class="pill">主取：{bz.yongshen["method"]}（{"、".join(bz.yongshen["candidates"])}）</span>',
        "</div></header>",
    ]

    # ── 第一章：本命定盘总纲 ──
    parts.append("<h2>第一章 · 本命定盘总纲</h2>")
    if tb["near_boundary"]:
        parts.append(
            f'<div class="callout warn"><div class="title">⚠️ 时辰贴界复核提醒</div>'
            f'真太阳时落在时辰边界（{tb["boundary_str"]}）{tb["direction"]}仅 {tb["dist_min"]:.1f} 分钟'
            f'（临界钟表时刻约为 <strong>{tb["critical_clock_str"]}</strong>）。若出生记忆有数分钟偏差，'
            f'八字时柱与紫微十二宫将整体移动，请先核实时间。</div>'
        )
    parts.append(f'<div class="headline-box">{_inline(s1["headline"])}</div>')
    parts.append('<div class="card-grid">')
    for title, key in (
        ("性格底色与处事方式", "personality"),
        ("事业赛道与财富量级", "career_wealth"),
        ("六亲缘分与婚姻感情", "family_marriage"),
        ("体质底子与健康重点", "health"),
        ("全盘喜忌准星", "yongshen_anchor"),
        ("人生天花板与风控底线", "ceiling_note"),
    ):
        parts.append(f'<div class="sec-card"><h4>{title}</h4>{_text_block(s1[key])}</div>')
    parts.append("</div>")

    # ── 第二章：过往校盘与应事规律 ──
    parts.append("<h2>第二章 · 过往校盘与应事规律</h2>")
    if s1b.get("mode") == "infant_skip":
        parts.append(f'<div class="callout"><div class="title">开局养育基调</div>{_text_block(s1b["summary"])}'
                     f'<p><strong>推演准星：</strong>{_inline(s1b["calibrated_rule"])}</p></div>')
    else:
        parts.append(f'<div class="callout"><div class="title">校盘综述</div>{_text_block(s1b["summary"])}'
                     f'<p><strong>锁定应事准星：</strong>{_inline(s1b["calibrated_rule"])}</p></div>')
        ve = s1b.get("verified_events") or []
        if ve:
            parts.append('<table class="ledger"><thead><tr><th>年份</th><th>盘面印证 / 盲断项</th><th>核对状态</th></tr></thead><tbody>')
            for item in ve:
                parts.append(
                    f"<tr><td>{_esc(str(item.get('year', '—')))}</td>"
                    f"<td>{_inline(str(item.get('prediction_or_match', '')))}</td>"
                    f"<td>{_inline(str(item.get('verdict', '待核')))}</td></tr>"
                )
            parts.append("</tbody></table>")

    # ── 第三章：大运 × 大限十年递进详批 ──
    parts.append("<h2>第三章 · 大运 × 大限十年递进详批</h2>")
    parts.append(f'<div class="headline-box">{_inline(s2["summary"])}</div>')
    for dec in s2.get("decades") or []:
        parts.append('<div class="decade-card">')
        parts.append(
            f'<div class="decade-head"><span class="decade-title">{_esc(dec["label"])}</span>'
            f'<span class="badge">定调：{_esc(dec["direction"])}</span></div>'
        )
        parts.append(f'<div class="kv-row"><span class="kv-k">十年主轴：</span>{_inline(dec["theme"])}</div>')
        parts.append(f'<div class="kv-row"><span class="kv-k">波幅上下限：</span>{_inline(dec["ceiling_and_floor"])}</div>')
        parts.append(f'<div class="kv-row"><span class="kv-k">阶段方略：</span>{_inline(dec["advice"])}</div>')
        parts.append(f'<div class="carry"><strong>状态结转：</strong>{_inline(dec["carry_over"])}</div>')
        parts.append("</div>")

    # ── 第四章：流年逐年全息精批 ──
    parts.append(f"<h2>第四章 · 流年逐年全息精批（{y0}–{y1}）</h2>")
    for y in range(y0, y1 + 1):
        yd = s3[str(y)]
        rec = chart.year_record(y)
        zw_r = rec["ziwei"]
        dx_r = rec["daxian"]
        dy_r = rec["dayun"]
        dx_lbl = f"第{dx_r['n']}限{dx_r['gong']}" if dx_r else (f"童限·{rec['tongxian']['gong']}" if rec.get("tongxian") else "未起限")
        dy_lbl = f"{dy_r['gz']}运" if dy_r else "未起运"
        hl_tags = " · ".join(h["category"] for h in rec["highlights"][:3]) or "常规年份"

        parts.append('<div class="year-card">')
        parts.append(
            f'<div class="year-head"><span class="year-title">{_inline(yd["headline"])}</span>'
            f'<span class="badge">{dy_lbl} ｜ {dx_lbl} ｜ 流命落{zw_r["ming_gong_gong"]} ｜ {_esc(hl_tags)}</span></div>'
        )
        for lbl, key in (
            ("全年总势", "overall"),
            ("事业 / 学业", "career_study"),
            ("财运资源", "wealth"),
            ("感情 / 家庭", "love_family"),
            ("健康提醒", "health"),
            ("今年怎么干", "action"),
            ("年底对账锚点", "check_anchor"),
        ):
            parts.append(f'<div class="kv-row"><span class="kv-k">{lbl}：</span>{_inline(yd[key])}</div>')
        parts.append(f'<div class="carry"><strong>结转 {y + 1} 年：</strong>{_inline(yd["carry_over"])}</div>')
        parts.append("</div>")

    # ── 第五章：阶段行动路线与实用趋避 ──
    parts.append("<h2>第五章 · 阶段行动路线与实用趋避</h2>")
    parts.append(f'<div class="callout"><div class="title">节奏总纲</div>{_text_block(s4["rhythm_overview"])}</div>')
    parts.append(f'<div class="sec-card"><h4>分维实操方案</h4>{_text_block(s4["action_plan"])}</div>')
    parts.append(f'<div class="headline-box">{_inline(s4["closing"])}</div>')

    # ── 附录：命盘与流年速查底表（完整 <table> 渲染，单层 <details>） ──
    parts.append("<h2>附录 · 命盘排盘与流年速查底表</h2>")
    natal_md = PG.build_natal_packet(chart, state.get("profile"), with_template=False)["markdown"]
    dec_md = PG.build_decades_packet(chart, None, with_template=False)["markdown"]
    ov_md = PG.build_years_overview(chart, y0, y1)["markdown"]

    parts.append(
        '<details class="th" open><summary>附一 · 本命排盘与八字紫微原局全表</summary>'
        f'<div class="bd">{_md_to_html(natal_md)}</div></details>'
    )
    parts.append(
        '<details class="th" open><summary>附二 · 大运干支与紫微十二大限轨道表</summary>'
        f'<div class="bd">{_md_to_html(dec_md)}</div></details>'
    )
    parts.append(
        f'<details class="th" open><summary>附三 · {y0}–{y1} 流年双轨共振速览表</summary>'
        f'<div class="bd">{_md_to_html(ov_md)}</div></details>'
    )

    parts.append(
        '<footer class="foot">本命书由 showmethefate v2 四阶状态递进引擎合成：排盘、三代叠宫与八字生克由程序精确计算，'
        '逐阶判读由 AI 依全息数据推演并受顺序门禁锁定。仅供个人研究、复盘与娱乐参考，不替代医疗、法律或投资专业意见。</footer>'
        "</body></html>"
    )
    html = "\n".join(parts)
    probs = E.audit_html_structure(html)
    if probs:
        raise ValueError(f"HTML 结构闸未通过：{probs}")
    return {"html": html, "name": name, "years_from": y0, "years_to": y1}


def write_outputs(res: dict, outdir: str, *, pdf: bool = False) -> dict:
    os.makedirs(outdir, exist_ok=True)
    name = res["name"]
    html_path = os.path.join(outdir, f"命书_{name}.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(res["html"])
    out = {"html": html_path}
    if pdf:
        out["pdf"] = E.html_to_pdf(html_path)
    return out
