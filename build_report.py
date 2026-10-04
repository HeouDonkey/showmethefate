#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_report.py —— 生成「工具说明与校验报告」HTML（浅色主题）
================================================================
把三样东西合成一页：引擎选型、校验结果、两盘排盘摘要。
数据全部来自 mingpan 包与 out/ 下的产物，不另算。
"""
from __future__ import annotations
import html
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mingpan import Chart, verify as V, export as E, constants as C   # noqa: E402

OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)

def _discover_cases():
    """校验对象从本地私有基线自动发现 —— **源码里不硬编码任何真实生辰**。

    基线放 references/baselines/*.json（.gitignore 已排除，不进版本库）：
    排盘参数取自 `input` 段，出处取自 `_meta.source`。
    没有基线时退回虚构示例盘（该盘 A 层会跳过，报告里会标注「未经外部验证」）。
    """
    found = []
    d = getattr(V, "_BASELINE_DIR", None)
    if d and os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".json"):
                continue
            try:
                with open(os.path.join(d, fn), encoding="utf-8") as fh:
                    raw = json.load(fh) or {}
            except (OSError, ValueError):
                continue
            inp = raw.get("input") or {}
            clock = (inp.get("clock") or "")[:16]
            if len(clock) < 16:
                continue
            try:
                y, mo, dd = (int(x) for x in clock[:10].split("-"))
                hh, mi = (int(x) for x in clock[11:16].split(":"))
            except ValueError:
                continue
            kind = ((raw.get("meta") or {}).get("kind")
                    or (raw.get("_meta") or {}).get("kind") or "?")
            src = (raw.get("_meta") or {}).get("source") or "本地基线"
            found.append((f"{y}-{mo:02d}-{dd:02d}", datetime(y, mo, dd, hh, mi),
                          inp.get("gender") or "男", inp.get("longitude"),
                          f"{src}（{kind}）"))
    if not found:
        found = [("示例盘", datetime(1992, 3, 3, 12, 0), "男", 120.0,
                  "无本地基线：示例盘，A 层跳过（未经外部验证）")]
    return found


CASES = _discover_cases()

CSS = """
:root{--bg:#ffffff;--panel:#f6f7f9;--panel2:#eef1f5;--line:#d8dee6;--ink:#1c2530;
--dim:#5b6878;--accent:#1f6feb;--ok:#1a7f4b;--bad:#c0392b;--warn:#a16207;--hi:#fdf6e3;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font-family:-apple-system,"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;
font-size:14px;line-height:1.7}
.wrap{max-width:1080px;margin:0 auto;padding:36px 28px 80px}
h1{font-size:26px;margin:0 0 6px;letter-spacing:.5px}
h2{font-size:18px;margin:40px 0 12px;padding-bottom:8px;border-bottom:2px solid var(--line)}
h3{font-size:15px;margin:24px 0 8px;color:var(--dim)}
.sub{color:var(--dim);font-size:13px;margin-bottom:24px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:14px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}
table{width:100%;border-collapse:collapse;margin:12px 0;font-size:13px}
th,td{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}
th{background:var(--panel2);font-weight:600}
td.num{text-align:right;font-variant-numeric:tabular-nums}
code,pre{font-family:"SF Mono",Menlo,Consolas,monospace}
code{background:var(--panel2);padding:1px 5px;border-radius:4px;font-size:12.5px}
pre{background:var(--panel);border:1px solid var(--line);border-radius:8px;
padding:14px;overflow-x:auto;font-size:12px;line-height:1.55;white-space:pre}
.ok{color:var(--ok);font-weight:600}.bad{color:var(--bad);font-weight:600}.warn{color:var(--warn);font-weight:600}
.pill{display:inline-block;padding:2px 9px;border-radius:20px;font-size:12px;
border:1px solid var(--line);background:#fff;margin:0 4px 4px 0}
.pill.ok{background:#e8f6ee;border-color:#b7e0c8;color:var(--ok)}
.pill.bad{background:#fdecea;border-color:#f0c2bc;color:var(--bad)}
.big{font-size:34px;font-weight:700;letter-spacing:-1px}
.note{background:#fffdf2;border-left:3px solid #d9b949;padding:10px 14px;border-radius:0 8px 8px 0;margin:12px 0;font-size:13px}
.hero{background:linear-gradient(135deg,#f6f9ff,#f2f5fa);border:1px solid var(--line);border-radius:12px;padding:20px 22px;margin-bottom:6px}
.kv{display:flex;flex-wrap:wrap;gap:6px 22px;font-size:13px}
.kv b{color:var(--dim);font-weight:500}
footer{margin-top:56px;padding-top:16px;border-top:1px solid var(--line);color:var(--dim);font-size:12px}
"""


def esc(s):
    return html.escape(str(s))


def table(headers, rows, cls=None):
    th = "".join(f"<th>{esc(h)}</th>" for h in headers)
    tr = "".join("<tr>" + "".join(
        f"<td class='{cls[i] if cls else ''}'>{c}</td>" for i, c in enumerate(r)) + "</tr>"
        for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


def main():
    results = {}
    charts = {}
    for name, dt, gender, lon, refdesc in CASES:
        kw = dict(dt=dt, gender=gender, name=name)
        if lon is not None:
            kw["longitude"] = lon
        c = Chart(**kw)
        charts[name] = (c, refdesc)
        results[name] = V.run_all(c)
        # 时间轴范围按该盘**实际起运年**推，不在源码里硬编码任何盘的年份
        qy = int(c.bazi.qiyun["solar"][:4])
        E.to_json(c, os.path.join(OUT, f"mingju_{'male' if gender=='男' else 'female'}.json"),
                  with_timeline=True, year_from=qy, year_to=qy + 79)
        open(os.path.join(OUT, f"summary_{'male' if gender=='男' else 'female'}.md"),
             "w", encoding="utf-8").write(E.summary_md(c))
        json.dump(results[name], open(os.path.join(OUT, f"verify_{'male' if gender=='男' else 'female'}.json"),
                                      "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    P = []
    A = P.append
    A("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>")
    A("<title>mingpan 工具说明与校验报告</title><style>" + CSS + "</style></head><body><div class='wrap'>")
    A("<h1>mingpan · 命局排盘与交叉验证工具</h1>")
    A(f"<div class='sub'>八字 × 紫微斗数　统一数据源　三层校验　"
      f"生成于 {datetime.now():%Y-%m-%d %H:%M}</div>")

    # 概览
    allpass = all(r["passed"] for r in results.values())
    tot = sum(r["n_checks"] for r in results.values())
    A("<div class='hero'><div class='grid'>")
    A(f"<div><div class='big {'ok' if allpass else 'bad'}'>"
      f"{'全部通过' if allpass else '存在失败'}</div>"
      f"<div class='sub' style='margin:0'>校验总项数 {tot}</div></div>")
    for name, r in results.items():
        A(f"<div><div class='big' style='font-size:22px'>{r['n_checks']}</div>"
          f"<div class='sub' style='margin:0'>{esc(name)}"
          f"　{'✅' if r['passed'] else '❌'}</div></div>")
    A("</div></div>")

    # 引擎选型
    A("<h2>一、引擎选型</h2>")
    A(table(["领域", "采用", "许可", "理由"], [
        ["八字 / 历法", "<b>lunar-python</b> 1.4.8", "MIT",
         "纯 Python 无依赖；四柱/十神/藏干/纳音/旬空/起运/大运/流年一次给全"],
        ["紫微斗数", "<b>iztro-py</b> 0.5.0", "MIT",
         "iztro 的 Python 移植；本命盘与文墨天机逐宫逐星一致"],
        ["流耀（运禄/流昌…）", "本工具自研", "—",
         "iztro-py 的 <code>stars</code> 恒为 None；起法表由原版 iztro 2.6.1 抽出作神谕"],
        ["干支关系 / 神煞 / 飞宫四化 / 叠宫", "本工具自研", "—", "各库口径不一，必须自持一份"],
    ]))
    A("<div class='note'><b>⚠️ 关键坑：iztro 的月柱按「农历月」，不是节气月。</b><br>"
      "两月重合时恰好掩盖差异（示例盘 1992-03-03）；错位即暴露"
      "（示例盘 1988-08-08：iztro 给 <code>己未</code>，节气月应为 <code>庚申</code>）。<br>"
      "→ 八字一律走 lunar-python，iztro 只用于紫微。"
      "紫微定命宫用「农历月+时辰」而非节气，两者并不矛盾。</div>")

    # 校验
    A("<h2>二、校验结果</h2>")
    A("<p class='sub'>三层校验：<b>A</b> 外部真值回归（唯一能证明排盘没错）· "
      "<b>B</b> 双引擎一致性（暴露口径差异）· <b>C</b> 自研件对拍原版 iztro（自研件不能自证）</p>")
    for name, r in results.items():
        c, refdesc = charts[name]
        A(f"<h3>{esc(name)}　<span class='pill {'ok' if r['passed'] else 'bad'}'>"
          f"{'✅ 通过' if r['passed'] else '❌ 失败'}　{r['n_checks']} 项</span>"
          f"<span class='pill'>参考盘：{esc(refdesc)}</span></h3>")
        A(table(["校验组", "项数", "结果", "备注"], [
            [esc(t["name"]), f"<span class='num'>{t['n_checks']}</span>",
             f"<span class='{'ok' if t['passed'] else 'bad'}'>{'✅' if t['passed'] else '❌'}</span>",
             esc(t.get("warn") or t.get("note") or "")]
            for t in r["tests"]]))
        if r["failures"]:
            A("<div class='note'><b>失败项：</b><br>" +
              "<br>".join(esc(f) for f in r["failures"]) + "</div>")

    # 摘要
    A("<h2>三、排盘摘要</h2>")
    for name, (c, _) in charts.items():
        bz, zw = c.bazi, c.ziwei
        A(f"<h3>{esc(name)}</h3>")
        cz = c.consistency()
        A("<div class='card'><div class='kv'>")
        A(f"<span><b>四柱</b> {' '.join(bz.gz)}</span>")
        A(f"<span><b>日主</b> {esc(bz.day_master)}（{esc(bz.day_master_wx)}）</span>")
        A(f"<span><b>真太阳时</b> {bz.true_solar_dt:%H:%M:%S}</span>")
        A(f"<span><b>五行局</b> {esc(zw.five_elements_class)}</span>")
        A(f"<span><b>命宫</b> {esc(zw.soul_palace['gz'])}·{esc(zw.soul_palace['name'])}</span>")
        A(f"<span><b>身宫</b> {esc(zw.body_palace['gz'])}·{esc(zw.body_palace['name'])}</span>")
        A(f"<span><b>命主/身主</b> {esc(zw.soul_star)}/{esc(zw.body_star)}</span>")
        A(f"<span><b>来因宫</b> {esc('、'.join(p['name'] for p in zw.laiyin_palace))}</span>")
        A("</div></div>")
        ys = bz.yongshen
        A(f"<p><b>身强弱</b> {esc(bz.strength['verdict'])}"
          f"（帮身 {bz.strength['help']} : 耗身 {bz.strength['consume']}）　"
          f"<b>用神（{esc(ys['method'])}取用）</b> {'、'.join(ys['candidates'])}</p>")
        if ys["conflict"]:
            A(f"<div class='note'>⚠️ 扶抑取用得 <b>{'、'.join(ys['扶抑']['use'])}</b>，"
              f"与病药取用 <b>{'、'.join(ys['病药']['use'])}</b> 相冲 —— 已采病药。<br>"
              f"病：{esc(ys['病药']['disease'])}；主气 {esc(ys['病药']['dominant'])}"
              f"占 {ys['病药']['dominant_share']:.0%}。</div>")
        if cz["diffs"]:
            A("<div class='note'>双引擎四柱差异：" +
              "；".join(f"{esc(d['pos'])}柱 八字 <code>{esc(d['bazi'])}</code> / "
                        f"iztro <code>{esc(d['ziwei'])}</code>" for d in cz["diffs"]) +
              f"<br>{esc(cz['note'])}</div>")
        # 紫微十二宫表
        rows = []
        for p in zw.palace_list:
            ms = "·".join(
                (s["name"] + (f"[{s['brightness']}]" if s["brightness"] else "")
                 + (f"<span class='bad'>[化{s['mutagen']}]</span>" if s["mutagen"] else ""))
                for s in p["majors"]) or "—"
            mn = "·".join(
                (s["name"] + (f"[{s['brightness']}]" if s["brightness"] else "")
                 + (f"<span class='bad'>[化{s['mutagen']}]</span>" if s["mutagen"] else ""))
                for s in p["minors"]) or "—"
            rows.append([esc(p["zhi"]),
                         esc(p["name"]) + ("〔身〕" if p["is_body"] else ""),
                         esc(p["gz"]), ms, mn,
                         f"{p['decadal_range'][0]}–{p['decadal_range'][1]}",
                         esc(p["suiqian12"]), esc(p["jiangqian12"])])
        A(table(["支", "宫位", "宫干支", "主星", "辅星", "大限", "岁前", "将前"], rows))
        A("<div class='grid'>")
        # 飞宫四化
        rows = []
        for p in zw.palace_list:
            fx = zw.feixing.get(p["name"], {})
            rows.append([esc(p["name"]), esc(p["gan"])] +
                        [esc(fx.get(t, {}).get("gong") or "—") for t in C.SIHUA_TAGS])
        A("<div>" + table(["本宫", "宫干", "禄→", "权→", "科→", "忌→"], rows) + "</div>")
        # 四化集中度
        tally = {p["name"]: {t: 0 for t in C.SIHUA_TAGS} for p in zw.palace_list}
        for src, fx in zw.feixing.items():
            for t, v in fx.items():
                if v.get("gong"):
                    tally[v["gong"]][t] += 1
        rows = []
        for nm, t in sorted(tally.items(), key=lambda kv: -sum(kv[1].values())):
            tot2 = sum(t.values())
            rows.append([esc(nm)] + [f"<span class='num'>{t[k]}</span>" for k in C.SIHUA_TAGS] +
                        [f"<b><span class='num'>{tot2}</span></b>"])
        A("<div>" + table(["宫位", "禄", "权", "科", "忌", "合计"], rows) + "</div>")
        A("</div>")

    # 口径
    A("<h2>四、口径（写死在这，报告层不得另立）</h2>")
    A(table(["项", "口径"], [
        ["虚岁", "公历年 − 出生公历年 + 1"],
        ["八字大运", "lunar-python 起运时刻，按公历年归属"],
        ["紫微大限", "火六局虚 6 岁起限，按虚岁归属"],
        ["起运错位", "二者首年可差 1 年 —— 真实差异，不平滑"],
        ["真太阳时", "钟表时 + (经度−120°)×4分 + 均时差（近似式，误差 &lt;0.5 分）"],
        ["五行力量", "天干 1.0；藏干 本气1.0/中气0.5/余气0.3；月令 ×1.5"],
        ["身强弱", "帮身(印+比劫) : 耗身(食伤+财+官杀)；&gt;1.1 强 / &lt;0.9 弱"],
        ["用神", "三法并陈（扶抑·病药·调候）；<b>病药优先于扶抑</b>，冲突显式标注"],
        ["岁前十二神", "岁建恒在流年支，顺行"],
        ["将前十二神", "将星在三合旺位，顺行"],
        ["流年命宫", "＝流年地支所在之本命宫（非流年斗君）"],
        ["运限十二宫", "自运限命宫起，逆时针（地支递减）"],
    ]))

    A("<h2>五、局限</h2>")
    A("<div class='card'><ol>"
      "<li>紫微只有一张第三方参考盘（文墨天机男命）。其余生辰的紫微<b>未经外部验证</b>。</li>"
      "<li>流耀起法表来自 iztro；iztro 与文墨天机在小星收录上有出入，本工具只保证"
      "「吉煞 + 流耀」一致，<b>杂曜不参与回归</b>。</li>"
      "<li>不含流月/流日/流时的逐年展开，只到流年一层 + 运限宫名/四化/流曜。</li>"
      "<li><b>用神是启发式</b>，不是定论；三法并陈的意义是把分歧摆出来。</li>"
      "<li>排盘正确 ≠ 论断正确。<b>术数推断仅供研究与娱乐，不构成任何投资、医疗、婚姻或职业决策依据。</b></li>"
      "</ol></div>")

    A("<footer>mingpan 1.0.0　底座 lunar-python 1.4.8 / iztro-py 0.5.0　"
      "神谕 iztro (JS) 2.6.1　本页由 build_report.py 自动生成</footer>")
    A("</div></body></html>")

    path = os.path.join(OUT, "工具说明与校验报告.html")
    open(path, "w", encoding="utf-8").write("\n".join(P))
    print("✅", path)

    # 顺带产出测试报告
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(HERE, "tests", "test_mingpan.py")],
                       capture_output=True, text=True)
    open(os.path.join(OUT, "test_report.txt"), "w", encoding="utf-8").write(r.stdout + r.stderr)
    print("✅", os.path.join(OUT, "test_report.txt"), "| 退出码", r.returncode)
    return 0


if __name__ == "__main__":
    sys.exit(main())
