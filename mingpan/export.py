# -*- coding: utf-8 -*-
"""
mingpan.export —— 导出层
=========================
只读 Chart，不重算任何数据。输出 JSON（给程序）、Markdown（给人）与 **PDF（最终交付物）**。

★ 交付物形态（铁律）
  中间产物 = HTML（供浏览器渲染／排版校对，可丢弃）
  最终交付 = **单个 PDF 文件**（给用户的就是它，不再散落 md/html）
"""
from __future__ import annotations
import json
import os
import re
import shutil
import subprocess

from . import constants as C


def _star_str(stars) -> str:
    parts = []
    for s in stars:
        t = s["name"]
        if s.get("brightness"):
            t += f"[{s['brightness']}]"
        if s.get("mutagen"):
            t += f"[化{s['mutagen']}]"
        parts.append(t)
    return "·".join(parts) or "—"


def to_json(chart, path: str, *, with_timeline: bool = False,
            year_from: int | None = None, year_to: int | None = None) -> str:
    d = chart.to_dict(with_timeline=with_timeline,
                      year_from=year_from, year_to=year_to)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return path


def summary_md(chart) -> str:
    """一份紧凑的 Markdown 摘要：八字 + 紫微 + 四化 + 飞宫四化"""
    bz, zw = chart.bazi, chart.ziwei
    L = []
    A = L.append
    A(f"# {chart.name or '命盘'}　排盘摘要")
    A("")
    A(f"- 出生（钟表）：{bz.clock_dt:%Y-%m-%d %H:%M}　性别：{chart.gender}")
    if bz.use_true_solar:
        A(f"- 真太阳时：{bz.true_solar_dt:%Y-%m-%d %H:%M:%S}"
          f"（经度校正 {bz.lon_offset_minutes:+.1f} 分，均时差 {bz.eot_minutes:+.1f} 分）")
    A(f"- 农历：{bz.lunar}　时辰：{C.TIME_INDEX_CN.get(zw.time_index)}")
    A(f"- 四柱：**{' '.join(bz.gz)}**　　日主：{bz.day_master}（{bz.day_master_wx}）")
    A(f"- 五行力量：{bz.wuxing_power}　→ {bz.strength['verdict']}"
      f"（帮身 {bz.strength['help']} : 耗身 {bz.strength['consume']}）")
    A(f"  十神力量：{bz.strength['detail']}")
    ys = bz.yongshen
    A(f"- **用神（{ys['method']}取用）：{'、'.join(ys['candidates'])}**　—　{ys['reason']}")
    if ys["病药"]["disease"]:
        A(f"  病药：{ys['病药']['disease']}　主气 {ys['病药']['dominant']}"
          f"占 {ys['病药']['dominant_share']:.0%}")
    if ys["conflict"]:
        A(f"  ⚠️ 扶抑取用得 {'、'.join(ys['扶抑']['use'])}，与病药取用 "
          f"{'、'.join(ys['病药']['use'])} **相冲**——已采病药（扶抑只看强弱，病药看病在何处）")
    if ys["调候"]["use"]:
        A(f"  调候：{ys['调候']['climate']}，宜 {'、'.join(ys['调候']['use'])}"
          f"（月令 {ys['调候']['month_zhi']}·{ys['调候']['month_wx']}）")
    A(f"- 格局寒暖：{bz.climate}　命宫(八字)：{bz.ming_gong}　身宫(八字)：{bz.shen_gong}")
    A(f"- 日柱旬空：{'、'.join(bz.day_xunkong)}　年柱旬空：{'、'.join(bz.year_xunkong)}")
    A("")
    A("## 八字大运")
    A("")
    A("| 步 | 干支 | 十神 | 虚岁 | 公历 | 旬空 |")
    A("|---|---|---|---|---|---|")
    for d in bz.dayun:
        if d.get("is_pre_yun"):
            continue
        A(f"| {d['index']} | {d['gz']} | {d['gan_shishen']} | {d['start_age']}–{d['end_age']} "
          f"| {d['start_year']}–{d['end_year']} | {d['xunkong']} |")
    A(f"\n起运：{bz.qiyun['note']}（{bz.qiyun['solar']}）　"
      f"方向：{'顺行' if bz.qiyun['forward'] else '逆行'}")
    A("")
    A("## 原局地支关系")
    A("")
    for k, v in bz.relations.items():
        if v:
            A(f"- **{k}**：" + "；".join(
                f"{''.join(x.get('zhi', []))}{x.get('ju', x.get('rel', ''))}"
                f"（{'、'.join(x['who'])}）" for x in v))
    if bz.gan_relations.get("五合"):
        A("- **天干五合**：" + "；".join("、".join(x["who"]) for x in bz.gan_relations["五合"]))
    A("")
    A("## 紫微斗数")
    A("")
    A(f"- 五行局：**{zw.five_elements_class}**　命主：{zw.soul_star}　身主：{zw.body_star}")
    A(f"- 命宫：{zw.soul_palace['gz']}　身宫：{zw.body_palace['gz']}（{zw.body_palace['name']}）")
    A(f"- 来因宫：{'、'.join(p['name'] for p in zw.laiyin_palace)}　"
      f"命身同宫：{'是' if zw.soul_palace['zhi'] == zw.body_palace['zhi'] else '否'}")
    A("")
    A("| 地支 | 宫位 | 宫干支 | 主星 | 辅星 | 大限 | 长生 | 博士 | 岁前 | 将前 |")
    A("|---|---|---|---|---|---|---|---|---|---|")
    for p in zw.palace_list:
        A(f"| {p['zhi']} | {p['name']}{'〔身〕' if p['is_body'] else ''} | {p['gz']} "
          f"| {_star_str(p['majors'])} | {_star_str(p['minors'])} "
          f"| {p['decadal_range'][0]}–{p['decadal_range'][1]} | {p['changsheng12']} "
          f"| {p['boshi12']} | {p['suiqian12']} | {p['jiangqian12']} |")
    A("")
    A("### 生年四化落宫")
    A("")
    A("| 四化 | 星曜 | 落宫 |")
    A("|---|---|---|")
    for tag in C.SIHUA_TAGS:
        v = zw.birth_sihua.get(tag, {})
        A(f"| 化{tag} | {v.get('star', '—')} | {v.get('gong', '—')}（{v.get('zhi', '—')}） |")
    A("")
    A("### 飞宫四化总表（本宫宫干 → 四化落宫）")
    A("")
    A("| 本宫 | 宫干 | 化禄→ | 化权→ | 化科→ | 化忌→ |")
    A("|---|---|---|---|---|---|")
    for p in zw.palace_list:
        fx = zw.feixing.get(p["name"], {})
        A(f"| {p['name']} | {p['gan']} | {fx.get('禄', {}).get('gong', '—')} "
          f"| {fx.get('权', {}).get('gong', '—')} | {fx.get('科', {}).get('gong', '—')} "
          f"| {fx.get('忌', {}).get('gong', '—')} |")
    A("")
    A("### 四化集中度（各宫收到几个禄/权/科/忌）")
    A("")
    tally = {p["name"]: {"禄": 0, "权": 0, "科": 0, "忌": 0} for p in zw.palace_list}
    for src, fx in zw.feixing.items():
        for tag, v in fx.items():
            if v.get("gong"):
                tally[v["gong"]][tag] += 1
    A("| 宫位 | 禄 | 权 | 科 | 忌 | 合计 |")
    A("|---|---|---|---|---|---|")
    for name, t in sorted(tally.items(), key=lambda kv: -sum(kv[1].values())):
        A(f"| {name} | {t['禄']} | {t['权']} | {t['科']} | {t['忌']} | {sum(t.values())} |")
    A("")
    A("---")
    A("")
    A("> 本摘要由 mingpan 工具自动生成；数据源为 lunar-python（八字）与 iztro-py（紫微），"
      "经参考盘回归校验。仅供研究与娱乐用途，不构成任何决策依据。")
    return "\n".join(L)


def verify_md(res: dict) -> str:
    from .verify import print_report
    return "```\n" + print_report(res) + "\n```\n"


# ----------------------------------------------------------------------------
# HTML → PDF（最终交付物）
# ----------------------------------------------------------------------------
# 交付物最终形态＝单份 PDF。HTML 只作中间产物（排版校对／浏览器预览）。
# 转换走无头 Chrome；转换前会把交互式 HTML「打印化」——展开全部 <details>，
# 注入 @page 与打印样式，保证 PDF 里内容是完整的、不是折叠的。

PRINT_CSS = """<style id="mingpan-print">
@page { size: A4; margin: 14mm 12mm 16mm; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
@media print {
  body { background: #fff !important; }
  details { break-inside: avoid; }
  details > summary { cursor: default; }
  h1, h2, h3, h4 { break-after: avoid-page; }
  table, figure, pre, blockquote { break-inside: avoid; }
  tr, img, svg { break-inside: avoid; }
  .no-print, .print-hide { display: none !important; }
  a { color: inherit; text-decoration: none; }
}
</style>
"""


def prepare_print_html(html: str) -> str:
    """把交互式 HTML 变成「可打印」：展开全部 <details>，注入打印样式。"""
    # 1) 所有 <details> 强制展开（PDF 里点不开，必须预先展开）
    html = re.sub(r"<details\b(?![^>]*\bopen\b)([^>]*)>", r"<details\1 open>", html)
    # 2) 去重：移除上一次注入的打印样式，避免重复叠加
    html = re.sub(r'<style id="mingpan-print">.*?</style>', "", html, flags=re.S)
    # 3) 注入 @page / 打印样式
    if "</head>" in html:
        html = html.replace("</head>", PRINT_CSS + "</head>", 1)
    else:
        html = PRINT_CSS + html
    return html


def audit_html_structure(html: str) -> list[str]:
    """
    粗粒度结构自检：结构性容器的**开闭标签数量是否平衡**。返回问题列表（空＝通过）。

    为什么需要这道闸（2026-10-05 实例，脱敏）：手写命书 HTML 时 25 个「理论分析框」
    全漏写 `</details>`，于是 25 层 `<details>` 层层嵌套、把 `<footer>` 挤进第 26 层。
    后果不是报错而是**静默走形**——页数从 81 被撑到 132，末几页脚注被挤成逐字竖排，
    而转换过程一切「成功」。故在转 PDF 前先查一遍，不平衡就中止。

    **它在纸上长什么样**（2026-10-05 第二次实测，可复现）：每多嵌一层 `details.th`
    就多画一道 `border-left:4px 金` ＋ `padding-left:22px`（右侧是 `border-right:1px`
    ＋ `padding-right:22px`），层层内缩 ⇒ 页面上左右两侧出现**一束竖向条纹**，
    内容被挤成窄栏。左右条纹间距实测 26px／23px，正好等于上面两个和——所以「条纹」
    就是嵌套层数，不是背景纹理。复现法：把一份正常命书的末尾 N 个 `</details>`
    删掉再打印（删 8 个：81 页→87 页，第 54 页起出现条纹）。

    只查下列容器（含命书里嵌套最深、最容易漏的 details/div）；只报计数不平衡，
    不做修复、不判断语义。注释、style/script 内容先行剥离，避免误计。
    """
    s = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    s = re.sub(r"<(style|script)\b.*?</\1>", "", s, flags=re.S)
    watched = ("div", "details", "section", "article", "figure",
               "table", "thead", "tbody", "tfoot", "tr", "td", "th",
               "ul", "ol", "li", "blockquote")
    problems: list[str] = []
    for tag in watched:
        opens = re.findall(rf"<{tag}\b[^>]*>", s, flags=re.I)
        n_open = sum(1 for t in opens if not t.rstrip().endswith("/>"))
        n_close = len(re.findall(rf"</{tag}\s*>", s, flags=re.I))
        if n_open != n_close:
            problems.append(f"<{tag}> 开 {n_open} / 闭 {n_close}（差 {n_open - n_close:+d}）")
    # 计数平衡 ≠ 结构正确：把 `</details>` 挪错位置时开闭数仍可能相等，但已经是嵌套。
    # 命书体例规定「理论分析框」只允许一层，故单独卡一道深度。
    dep = max_depth(s, "details")
    if dep > 1:
        problems.append(f"<details> 最大嵌套深度 {dep}（命书允许 1 层）")
    return problems


def max_depth(html: str, tag: str) -> int:
    """扫描 html，返回 <tag> 的最大嵌套深度（开闭配对计数，不做语义判断）。"""
    depth = deepest = 0
    for m in re.finditer(rf"<{tag}\b|</{tag}\s*>", html, flags=re.I):
        if m.group(0).lower().startswith(f"<{tag}"):
            depth += 1
            deepest = max(deepest, depth)
        else:
            depth -= 1
    return deepest


GOLD = (138, 109, 47)          # 命书章节框的「金」= #8A6D2F
GOLD_TOL = (18, 18, 22)        # 渲染抗锯齿会偏色，给一点容差


def _vertical_bars(txt: str, rows: int, *, cover: float = 0.25) -> int:
    """
    从 `magick … txt:-` 的输出里，数**竖向金条**的道数。返回道数。

    判据（关键，别用「行内金段数」代替）：一条竖线的定义是**某一列在足够多的行上
    都是金色**。故按列统计金色覆盖率，把覆盖率 ≥ `cover` 的连续列算作一条。
    ——改用行内统计会误判：正文里只要有金色/棕色文字、表格横线，一行内就能凑出
    十几个金段，把干净页也算成伪影（本函数的前身就这么错过，实测干净页误报 5 页）。

    `cover=0.25` 是实测定的：干净命书在 0.5／0.4／0.3／0.25／0.2／0.15 **六个阈值下
    最坏都只有 1 道**（唯一那道是章节框左边框，几乎贯穿整页）；而嵌套故障件在同样
    六个阈值下稳定报 8 道／25 道。也就是说阈值高低对区分度没影响，取低值只是为了让
    「嵌套块只占半页」的浅层故障也能算进去。
    """
    counts: dict[int, int] = {}
    for line in txt.splitlines():
        if ":" not in line or "#" not in line:
            continue
        head, _, tail = line.partition(":")
        x_str, _, y_str = head.partition(",")
        try:
            x = int(x_str)
            hexv = tail.rsplit("#", 1)[-1][:6]
            r, g, b = int(hexv[0:2], 16), int(hexv[2:4], 16), int(hexv[4:6], 16)
        except ValueError:
            continue                        # 表头等非像素行
        if (abs(r - GOLD[0]) <= GOLD_TOL[0]
                and abs(g - GOLD[1]) <= GOLD_TOL[1]
                and abs(b - GOLD[2]) <= GOLD_TOL[2]):
            counts[x] = counts.get(x, 0) + 1
    need = max(1, int(rows * cover))
    bars = 0
    prev = False
    for x in range(max(counts) + 2 if counts else 0):
        hit = counts.get(x, 0) >= need
        if hit and not prev:
            bars += 1
        prev = hit
    return bars


def audit_pdf_pages(pdf_path: str, *, dpi: int = 25, band: int = 150,
                    rows: int = 160, min_bars: int = 3) -> dict:
    """
    PDF 成品自检：页数 + **逐页扫「嵌套条纹」**（一束竖向金边）。

    为什么要在 PDF 上再查一遍：结构自检只在**走 cli 时**生效，一旦有人绕过
    `cli.py pdf` 直接拿 Chrome 打印，闸门就失效了。这一道查的是成品本身，
    不看来源，故无法绕过——代价是要渲染页面，所以只在 `cli.py audit --pdf` 时跑。

    扫法：整页渲染 → 裁左侧 `band` 宽的一条竖带 → **纵向降采样**到 `rows` 行
    （竖线在纵向降采样下不会消失，横向不动）→ 按列统计金色覆盖率、数竖向金条道数。
    竖条数 ≥ `min_bars` 即判该页有伪影。早期版本只取版面正中一行（y=130@25dpi），
    遇到「嵌套块只占页面上半」会漏；改为整页按列判定后不再有盲区。

    返回 {"pages": n, "stripe_pages": [页号…], "max_bars": k}。
    """
    import shutil as _sh
    if not _sh.which("pdftoppm") or not _sh.which("magick"):
        raise RuntimeError("需要 pdftoppm（poppler）与 magick（ImageMagick）才能扫 PDF。")
    work = os.path.join(_pdf_workdir(), "audit")
    os.makedirs(work, exist_ok=True)
    for f in os.listdir(work):
        if f.endswith(".png"):
            os.remove(os.path.join(work, f))
    subprocess.run(["pdftoppm", "-png", "-r", str(dpi), pdf_path,
                    os.path.join(work, "p")], check=True, capture_output=True)
    pages, stripe, max_bars = 0, [], 0
    for f in sorted(os.listdir(work)):
        if not f.endswith(".png"):
            continue
        pages += 1
        out = subprocess.run(
            ["magick", os.path.join(work, f),
             "-crop", f"{band}x+0+0", "+repage",
             "-sample", f"{band}x{rows}!", "-depth", "8", "txt:-"],
            check=True, capture_output=True, text=True).stdout
        bars = _vertical_bars(out, rows)
        max_bars = max(max_bars, bars)
        if bars >= min_bars:
            stripe.append(pages)
    return {"pages": pages, "stripe_pages": stripe, "max_bars": max_bars}


def find_chrome() -> str | None:
    """找一个可用的 Chrome/Chromium 可执行文件。"""
    for c in ("google-chrome-stable", "google-chrome", "chromium",
              "chromium-browser", "microsoft-edge", "msedge"):
        p = shutil.which(c)
        if p:
            return p
    return None


def _pdf_workdir() -> str:
    """
    PDF 转换的临时工作区。Chrome 需要可写的 TMPDIR／user-data-dir，而本机
    /tmp 与 /dev/shm 只有 10M，所以固定在磁盘上：
      优先 $MINGPAN_TMP，否则 <仓库根>/.tmp/pdf（草稿区，已 gitignore）。
    刻意**不复用即删**：留着可复用，避免每次重建 profile，也避免批量删除。
    """
    root = os.environ.get("MINGPAN_TMP")
    if not root:
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        root = os.path.join(repo, ".tmp", "pdf")
    os.makedirs(root, exist_ok=True)
    return root


def html_to_pdf(html_path: str, pdf_path: str | None = None, *,
                chrome: str | None = None, keep_html: bool = False,
                timeout: int = 180) -> str:
    """
    HTML → PDF（无头 Chrome 打印）。**最终交付物走这里。**

    自动展开 <details> 并注入 @page/打印样式，保证 PDF 内容是「全展开」的。
    临时文件落在磁盘工作区（见 `_pdf_workdir`），不写 /tmp。
    返回生成的 PDF 路径。
    """
    html_path = os.path.abspath(html_path)
    if not os.path.isfile(html_path):
        raise FileNotFoundError(f"找不到 HTML：{html_path}")
    pdf_path = os.path.abspath(pdf_path or os.path.splitext(html_path)[0] + ".pdf")
    chrome = chrome or find_chrome()
    if not chrome:
        raise RuntimeError(
            "未找到 Chrome/Chromium。请安装 google-chrome-stable / chromium，"
            "或用 chrome= 指定可执行文件路径。")

    with open(html_path, encoding="utf-8") as f:
        src = prepare_print_html(f.read())

    problems = audit_html_structure(src)
    if problems:
        raise ValueError(
            "HTML 结构自检未通过（容器标签开闭不平衡，转 PDF 会静默走形）：\n  - "
            + "\n  - ".join(problems)
            + "\n\n请先修好 HTML 再转 PDF。最常见成因是漏写 `</details>`（或把闭合挪错位）——"
              "它不会报错，只会把后续内容层层嵌进去：版式一栏栏内缩，"
              "PDF 左右两侧出现一束束竖向条纹，页数暴涨。"
              "查法：`python cli.py audit <html>`；成品复查：`python cli.py audit --pdf <pdf>`。")

    work = _pdf_workdir()
    tmp_dir = os.path.join(work, "tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_html = os.path.join(work, "print.html")
    profile = os.path.join(work, "chrome-profile")
    with open(tmp_html, "w", encoding="utf-8") as f:
        f.write(src)

    cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
           "--disable-dev-shm-usage", "--no-pdf-header-footer",
           "--run-all-compositor-stages-before-draw", "--virtual-time-budget=8000",
           f"--user-data-dir={profile}",
           f"--print-to-pdf={pdf_path}",
           "file://" + tmp_html]
    env = dict(os.environ, TMPDIR=tmp_dir)
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout, env=env)
    if not os.path.isfile(pdf_path):
        raise RuntimeError("Chrome 打印失败：\n" + (proc.stderr or "")[-1500:])
    if not keep_html:
        try:
            os.remove(tmp_html)
        except OSError:
            pass
    return pdf_path
