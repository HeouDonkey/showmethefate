# -*- coding: utf-8 -*-
"""
mingpan.facts —— 三层事实表生成器
==================================
本模块只输出【事实】，不输出【论断】。

设计意图
--------
命书 = 工具出「资料」 ＋ AI 写「论断」。

工具负责把一张命盘拆成层层可核对的事实表，AI 依事实表撰写命书。
工具本身不下吉凶断语——因为断语的口径会随流派、随用户需要而变，
写死在代码里等于把口径焊死。事实层稳定，论断层灵活。

三层（递进，按需下钻）
----------------------
L1 本命整理  natal_facts(chart)            稳定层，出书必做
L2 大运      dayun_facts(chart)            按需，展开八步大运／十二大限
L3 流年      year_facts(chart, year)       按需，单年
             years_facts(chart, y0, y1)    按需，区间

统一返回结构::

    {"layer": "L1", "key": "natal",
     "title": "……", "markdown": "……", "data": {...}}

`markdown` 直接喂给 AI；`data` 供程序二次消费。二者同源，不各算一遍。
"""
from __future__ import annotations

from . import constants as C
from . import relations as R

DISCLAIMER = (
    "本表为排盘工具输出的事实资料，**不含任何吉凶判断**。"
    "所有论断由撰写者依传统命理文化自行推导，仅供研究与娱乐目的使用，"
    "不构成投资、医疗、婚姻或职业决策依据。"
)


# ═══════════════════════════════════════════════════════════════════
# 公共小工具
# ═══════════════════════════════════════════════════════════════════
def _table(headers, rows) -> str:
    out = ["| " + " | ".join(str(h) for h in headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join("" if c is None else str(c) for c in r) + " |")
    return "\n".join(out)


def _star(stars, *, with_mutagen: bool = True) -> str:
    parts = []
    for s in stars or []:
        t = s["name"]
        if s.get("brightness"):
            t += f"[{s['brightness']}]"
        if with_mutagen and s.get("mutagen"):
            t += f"〔化{s['mutagen']}〕"
        parts.append(t)
    return "·".join(parts) or "—"


def _rel_line(rel: dict) -> str:
    """把一条干支关系渲染成 '子辰水半合（月·辰、日·子）' 的样子"""
    z = "".join(rel.get("zhi", []))
    tag = rel.get("ju") or rel.get("rel") or ""
    who = "、".join(rel.get("who", []))
    return f"{z}{tag}（{who}）" if who else f"{z}{tag}"


def _all_rels(relations: dict, skip_empty: bool = True) -> list:
    rows = []
    for k, v in relations.items():
        if not v:
            if skip_empty:
                continue
            rows.append((k, "—"))
            continue
        rows.append((k, "；".join(_rel_line(x) for x in v)))
    return rows


_MZ_ORDER = "寅卯辰巳午未申酉戌亥子丑"   # 正月起寅
_SZ_ORDER = "子丑寅卯辰巳午未申酉戌亥"   # 子时起


def _ming_shen_gong(b) -> tuple:
    """八字命宫／身宫（《子平》通法，本工具自算）

    法：寅宫起正月顺数至生月，再从生月宫起子时——
        命宫逆数至生时；身宫顺数至生时。
    即：命宫 = 寅 + (生月序 − 时辰序)；身宫 = 寅 + (生月序 + 时辰序 − 2)。

    ⚠️ 不用 lunar-python 的 getMingGong/getShenGong：其实现按 [空白,寅..丑] 索引
       直接相加后对 14 取补，与本通法相差两位，且实现口径不透明，故不采。
    """
    m = _MZ_ORDER.index(b.zhi[1]) + 1              # 生月（节气月支，寅=1）
    t = _SZ_ORDER.index(b.zhi[3]) + 1              # 时辰（子=1）
    return _MZ_ORDER[(m - t) % 12], _MZ_ORDER[(m + t - 2) % 12]


def _sihua_str(sh: dict) -> str:
    if not sh:
        return "—"
    return "　".join(f"{t}·{v.get('star', '?')}→{v.get('gong') or '（不入宫）'}"
                     for t, v in sh.items())


def _gz_segments(chart, y0: int, y1: int) -> list:
    """把 [y0,y1] 按「八字大运 × 紫微大限」的联合边界压成不重复的段"""
    segs = []
    for y in range(y0, y1 + 1):
        rec = chart.year_record(y)
        dy = rec["dayun"]["gz"] if rec["dayun"] else "（未起运）"
        dx = rec["daxian"]
        dxk = (dx["n"], dx["gong"], dx["zhi"], dx["gz"]) if dx else None
        if segs and segs[-1]["dy"] == dy and segs[-1]["dxk"] == dxk:
            segs[-1]["y1"] = y
            segs[-1]["age1"] = rec["age"]
        else:
            segs.append({"y0": y, "y1": y, "age0": rec["age"], "age1": rec["age"],
                         "dy": dy, "dxk": dxk})
    return segs


# ═══════════════════════════════════════════════════════════════════
# L1 本命整理
# ═══════════════════════════════════════════════════════════════════
def natal_facts(chart) -> dict:
    b, z = chart.bazi, chart.ziwei
    L = []
    A = L.append

    A(f"# {chart.name or '命盘'}　本命整理（L1）")
    A("")
    A(f"> 本表为**事实资料**，供撰写命书者使用。表内不含吉凶断语；"
      f"凡断语须由撰写者自行推导并自负其责。")
    A("")

    # ── 出生与历法 ──────────────────────────────────────────────
    A("## 一、出生与历法校正")
    A("")
    corr = b.eot_minutes + b.lon_offset_minutes
    A(f"- 出生（钟表）：{b.clock_dt:%Y-%m-%d %H:%M}　性别：{chart.gender}")
    A(f"- 出生地经度：{chart.longitude:g}°E"
      + (f"　真太阳时：{b.true_solar_dt:%Y-%m-%d %H:%M:%S}"
         f"（经度差 {b.lon_offset_minutes:+.2f} 分，均时差 {b.eot_minutes:+.2f} 分，"
         f"合计 {corr:+.2f} 分）" if b.use_true_solar else "　（未启用真太阳时校正）"))
    A(f"- 农历：{b.lunar}　时辰：{C.TIME_INDEX_CN.get(z.time_index, z.time_index)}")
    A(f"- 节气四柱：**{'　'.join(b.gz)}**　（年干支以立春为界，月干支以节气为界）")
    mg, sg = _ming_shen_gong(b)
    A(f"- 八字命宫：**{mg}**（支）　身宫：**{sg}**（支）　[本工具按《子平》通法自算]")
    A(f"- 胎元：{b.tai_yuan}　年柱纳音：{b.nayin_year}")
    A(f"- 日柱旬空：{'、'.join(b.day_xunkong)}　年柱旬空：{'、'.join(b.year_xunkong)}")
    A("")
    A("> 注：命宫/身宫各流派起法有别，本工具采《子平》通法（寅起正月、顺至生月，"
      "再起子时逆数至生时为命宫、顺数至生时为身宫），已在代码中标注；"
      "若你所用的软件结果不同，属流派口径差异，不是排盘错误。")
    A("")

    # ── 四柱 ────────────────────────────────────────────────────
    A("## 二、四柱")
    A("")
    rows = []
    for p in b.pillars:
        cg = "、".join(f"{h}({s})" for h, s in zip(p["canggan"], p["canggan_shishen"]))
        rows.append([p["pos"] + "柱", f"**{p['gz']}**", p["gan_shishen"], cg,
                     p["nayin"], p["dishi"], "、".join(p["xunkong"]) or "—"])
    A(_table(["柱", "干支", "天干十神", "地支藏干（十神）", "纳音", "星运", "旬空"], rows))
    A("")
    A(f"- 日主：**{b.day_master}（{b.day_master_wx}）**　日支：{b.day_zhi}")
    A("")

    # ── 十神结构 ────────────────────────────────────────────────
    A("## 三、十神与五行力量")
    A("")
    d = b.strength["detail"]
    A(f"- 十神力量（加权）：印 {d['印']}　比劫 {d['比劫']}　"
      f"食伤 {d['食伤']}　财 {d['财']}　官杀 {d['官杀']}")
    wp = b.wuxing_power
    tot = sum(wp.values()) or 1
    A("")
    A(_table(["五行", "力量", "占比"],
             [[k, wp[k], f"{wp[k] / tot:.1%}"] for k in "木火土金水"]))
    A("")
    A(f"- 最旺：**{b.yongshen['strongest']}**　最弱：**{b.yongshen['weakest']}**　"
      f"格局寒暖：{b.climate}")
    A("")
    A("### 身强弱")
    A("")
    st = b.strength
    A(f"- 帮身（印＋比劫）由 {'、'.join(st['help_wx'])} 构成，合计 **{st['help']}**；"
      f"耗身（食伤＋财＋官杀）由 {'、'.join(st['consume_wx'])} 构成，合计 **{st['consume']}**。")
    A(f"- 比值 {st['ratio']}　⟶ 判定：**{st['verdict']}**")
    A("")
    A("### 用神（三法并陈，不做单一断言）")
    A("")
    ys = b.yongshen
    A(f"- **① 扶抑取用：{'、'.join(ys['扶抑']['use']) or '—'}**　—　{ys['扶抑']['reason']}")
    by = ys["病药"]
    if by.get("disease"):
        A(f"- **② 病药取用：{'、'.join(by['use'])}**　—　病在「{by['disease']}」；"
          f"{by['reason']}（主气 {by['dominant']} 占 {by['dominant_share']:.1%}）")
    else:
        A("- ② 病药取用：无独旺之病（各五行均未达独旺阈值）")
    th = ys["调候"]
    A(f"- **③ 调候取用：{'、'.join(th['use']) or '—'}**　—　{th['climate']}；"
      f"月令 {th['month_zhi']}（{th['month_wx']}）")
    A(f"- 本工具取用结论：**{'、'.join(ys['candidates'])}**（方法：{ys['method']}）"
      + ("　⚠️ 扶抑与病药**相冲**，已采病药（扶抑只看强弱，病药看病在何处）"
         if ys["conflict"] else ""))
    A("")

    # ── 原局干支关系 ────────────────────────────────────────────
    A("## 四、原局干支关系")
    A("")
    rows = _all_rels(b.relations)
    A(_table(["关系", "明细"], rows) if rows else "原局四支之间无明显刑冲合会。")
    if b.gan_relations.get("五合"):
        A("")
        A("- 天干五合：" + "；".join("、".join(x.get("who", [])) for x in b.gan_relations["五合"]))
    if b.gan_relations.get("相冲"):
        A("- 天干相冲：" + "；".join("、".join(x.get("who", [])) for x in b.gan_relations["相冲"]))
    A("")

    # ── 神煞 ────────────────────────────────────────────────────
    A("## 五、八字神煞与空亡")
    A("")
    A(f"- 以**年支**起：{_kv(b.shensha_year)}")
    A(f"- 以**日支**起：{_kv(b.shensha_day)}")
    A("")

    # ── 紫微十二宫 ──────────────────────────────────────────────
    A("## 六、紫微斗数本命盘")
    A("")
    A(f"- 五行局：**{z.five_elements_class}**　命主：{z.soul_star}　身主：{z.body_star}")
    A(f"- 命宫：**{z.soul_palace['gz']}**　身宫：**{z.body_palace['gz']}**"
      f"（{z.body_palace['name']}）　命身同宫：{'是' if z.soul_zhi == z.body_zhi else '否'}")
    A(f"- 来因宫：**{'、'.join(p['gz'] + p['name'] for p in z.laiyin_palace) or '—'}**"
      f"（宫干＝生年干 {z.birth_year_gan} 之宫）")
    A("")
    rows = []
    for p in z.palace_list:
        marks = []
        if p["is_body"]:
            marks.append("身宫")
        if p["is_original"]:
            marks.append("来因")
        if p["empty_major"]:
            marks.append("空宫")
        rows.append([
            f"{p['gz']}", f"**{p['name']}**" + (f"〔{'·'.join(marks)}〕" if marks else ""),
            _star(p["majors"]) or "（无主星）",
            _star(p["minors"]),
            _star(p["adjs"], with_mutagen=False)[:40] or "—",
            "–".join(str(x) for x in p["decadal_range"]) or "—",
            p["changsheng12"], p["suiqian12"], p["jiangqian12"],
        ])
    A(_table(["宫干支", "宫位", "主星〔亮度/四化〕", "辅星", "杂曜", "大限(虚岁)",
              "长生", "岁前", "将前"], rows))
    A("")

    # ── 生年四化 ────────────────────────────────────────────────
    A("## 七、生年四化（生年干 " + str(z.birth_year_gan) + "）")
    A("")
    A(_table(["四化", "星曜", "落宫", "宫支"],
             [[f"化{t}", v.get("star", "—"), v.get("gong") or "（该星未上盘）",
               v.get("zhi") or "—"] for t, v in z.birth_sihua.items()]))
    A("")

    # ── 飞宫四化 ────────────────────────────────────────────────
    A("## 八、飞宫四化总表（各宫宫干 → 四化落宫）")
    A("")
    rows = []
    for p in z.palace_list:
        fx = z.feixing.get(p["name"], {})
        rows.append([f"**{p['name']}**", p["gan"]]
                    + [fx.get(t, {}).get("gong") or "—" for t in C.SIHUA_TAGS])
    A(_table(["本宫", "宫干", "化禄→", "化权→", "化科→", "化忌→"], rows))
    A("")

    # ── 四化集中度 ──────────────────────────────────────────────
    A("## 九、四化集中度（各宫收到几个禄/权/科/忌）")
    A("")
    tally = {p["name"]: {"禄": 0, "权": 0, "科": 0, "忌": 0} for p in z.palace_list}
    for src, fx in z.feixing.items():
        for t, v in fx.items():
            if v.get("gong") in tally:
                tally[v["gong"]][t] += 1
    rows = []
    for name, t in sorted(tally.items(), key=lambda kv: -sum(kv[1].values())):
        rows.append([name, t["禄"], t["权"], t["科"], t["忌"], sum(t.values())])
    A(_table(["宫位", "禄", "权", "科", "忌", "合计"], rows))
    A("")
    A("> 说明：本表统计的是**飞宫四化**（十二宫宫干各自飞出）的落宫集中度，"
      "不含生年四化。收忌最多之宫为结构上的「压力集中点」，收禄最多之宫为「资源集中点」。")
    A("")

    # ── 三方四正 ────────────────────────────────────────────────
    A("## 十、三方四正")
    A("")
    rows = []
    for p in z.palace_list:
        sf = z.sanfang.get(p["name"], [])
        names = "、".join(z.by_zhi[x]["name"] for x in sf if x in z.by_zhi)
        rows.append([f"**{p['name']}**（{p['zhi']}）",
                     "、".join(sf), names])
    A(_table(["本宫", "三方四正之支", "对应宫位"], rows))
    A("")

    # ── 空宫索引 ────────────────────────────────────────────────
    A("## 十一、空宫与借星索引")
    A("")
    empties = [p for p in z.palace_list if p["empty_major"]]
    if not empties:
        A("本盘无空宫。")
    else:
        A("**空宫无主星，论断须借对宫（本宫之对宫＝迁移位）之星入用：**")
        A("")
        rows = []
        for p in empties:
            opp_name = C.PALACE_OPPOSITE.get(p["name"])
            opp = z.by_name.get(opp_name)
            rows.append([f"**{p['name']}**（{p['gz']}）", f"{opp_name}（{opp['gz']}）",
                         _star(opp["majors"]), _star(opp["minors"])])
        A(_table(["空宫", "借自对宫", "对宫主星", "对宫辅星"], rows))
    A("")

    # ── 两系统运限对照 ──────────────────────────────────────────
    A("## 十二、两系统运限对照（八字大运 × 紫微大限）")
    A("")
    A("> 口径：八字大运按**公历年**归属（lunar-python 起运时刻）；"
      "紫微大限按**虚岁**归属（火六局虚 6 起限）。二者在首段可能错位一年，"
      "**属真实差异，不做平滑**。下表按「两者联合边界」压缩成段。")
    A("")
    y_start = min([d["start_year"] for d in b.dayun if not d.get("is_pre_yun")] or [chart.birth_year + 5])
    y_end = max([d["end_year"] for d in z.daxian] or [chart.birth_year + 83])
    rows = []
    for s in _gz_segments(chart, y_start, y_end):
        dx = s["dxk"]
        dx_txt = f"第{dx[0]}限·{dx[1]}（{dx[2]}）" if dx else "（未起限）"
        rows.append([f"{s['y0']}–{s['y1']}", f"虚{s['age0']}–{s['age1']}",
                     f"**{s['dy']}**", dx_txt])
    A(_table(["公历", "虚岁", "八字大运", "紫微大限"], rows))
    A("")
    A("### 八步大运（八字）")
    A("")
    A(_table(["步", "干支", "十神", "虚岁", "公历", "旬空", "起运前"],
             [[d["index"], f"**{d['gz'] or '—'}**", d["gan_shishen"] or "—",
               f"{d['start_age']}–{d['end_age']}",
               (f"{d['start_year']}–{d['end_year']}" if not d.get("is_pre_yun") else "—"),
               d["xunkong"] or "—", "是" if d.get("is_pre_yun") else ""]
              for d in b.dayun]))
    A("")
    A(f"起运：{b.qiyun['note']}（{b.qiyun['solar']}）　方向："
      f"{'顺行' if b.qiyun['forward'] else '逆行'}")
    A("")
    A("### 十二大限（紫微）")
    A("")
    A(_table(["限", "宫位", "宫支", "宫干支", "虚岁", "公历", "宫干四化（禄/权/科/忌）"],
             [[d["n"], f"**{d['gong']}**", d["zhi"], d["gz"],
               f"{d['start_age']}–{d['end_age']}", f"{d['start_year']}–{d['end_year']}",
               _sihua_str(d.get("sihua") or {})] for d in z.daxian]))
    A("")

    # ── 卷末 ────────────────────────────────────────────────────
    A("## 十三、数据源")
    A("")
    A(f"- 八字／历法引擎：lunar-python（四柱、十神、藏干、纳音、星运、旬空、起运、大运）")
    A(f"- 紫微引擎：iztro-py（十二宫、主辅星、亮度、生年四化、五行局、命身主、宫干、大限）")
    A(f"- 自研件：流耀起法表、飞宫四化、叠宫、干支关系、五行加权与取用；"
      f"起法表对拍原版 iztro（{C.ORACLE_META.get('source')}）")
    A("- 外部回归基线：由第三方排盘软件导出，属**私有数据**，置于 "
      "`references/baselines/`（`.gitignore` 已排除，不进版本库）。"
      "本盘是否已做外部验证，以 `cli.py verify` 的输出为准——"
      "无对应基线时 A 层自动跳过，并标注「未经外部验证」。")
    A("")
    A("---")
    A("")
    A("> " + DISCLAIMER)

    md = "\n".join(L)

    # ─── 供程序/AI 快速取用的紧凑事实索引 ───
    key = {
        "four_pillars": " ".join(b.gz),
        "day_master": f"{b.day_master}({b.day_master_wx})",
        "strength": st["verdict"],
        "yongshen": {"use": ys["candidates"], "method": ys["method"],
                     "conflict": ys["conflict"]},
        "wuxing_strongest": b.yongshen["strongest"],
        "wuxing_weakest": b.yongshen["weakest"],
        "ziwei": {"ju": z.five_elements_class, "soul_star": z.soul_star,
                  "body_star": z.body_star,
                  "soul_palace": f"{z.soul_palace['gz']}",
                  "body_palace": f"{z.body_palace['gz']}({z.body_palace['name']})",
                  "laiyin": [p["gz"] + p["name"] for p in z.laiyin_palace]},
        "empty_palaces": [p["name"] for p in z.palace_list if p["empty_major"]],
        "sihua_tally": {n: t for n, t in sorted(tally.items(),
                                                key=lambda kv: -sum(kv[1].values()))},
    }

    return {"layer": "L1", "key": "natal",
            "title": f"{chart.name or '命盘'}　本命整理",
            "markdown": md, "data": key}


def _kv(d: dict) -> str:
    return "　".join(f"{k}{v if not isinstance(v, list) else '、'.join(v)}"
                    for k, v in d.items())


# ═══════════════════════════════════════════════════════════════════
# L2 大运
# ═══════════════════════════════════════════════════════════════════
def dayun_facts(chart) -> dict:
    b, z = chart.bazi, chart.ziwei
    L = []
    A = L.append

    A(f"# {chart.name or '命盘'}　大运层（L2）")
    A("")
    A("> 本表逐运给出**事实**：干支、十神、与原局之刑冲合会、对应之紫微大限、"
      "以及该运覆盖的流年索引。不含吉凶断语。")
    A("")
    A(f"- 起运：{b.qiyun['note']}（{b.qiyun['solar']}），"
      f"{'顺行' if b.qiyun['forward'] else '逆行'}")
    A(f"- 原局：**{'　'.join(b.gz)}**　日主 {b.day_master}（{b.day_master_wx}）　"
      f"用神候选 {'、'.join(b.yongshen['candidates'])}（{b.yongshen['method']}）")
    A("")

    rows = []
    for d in b.dayun:
        if d.get("is_pre_yun"):
            continue
        rows.append([d["index"], f"**{d['gz']}**", d["gan_shishen"],
                     f"{d['start_age']}–{d['end_age']}",
                     f"{d['start_year']}–{d['end_year']}", d["xunkong"] or "—"])
    A("## 一、八步总览")
    A("")
    A(_table(["步", "干支", "十神", "虚岁", "公历", "旬空"], rows))
    A("")

    A("## 二、逐运明细")
    A("")
    for d in b.dayun:
        if d.get("is_pre_yun"):
            continue
        gz = d["gz"]
        g, zhi = gz[0], gz[1]
        A(f"### 第 {d['index']} 运　{gz}　（虚岁 {d['start_age']}–{d['end_age']}，"
          f"公历 {d['start_year']}–{d['end_year']}）")
        A("")
        # 十神
        cg = C.CANGAN.get(zhi, [])
        cg_ss = "、".join(f"{h}({C.ten_god(b.day_master, h)})" for h in cg)
        A(f"- 天干十神：**{d['gan_shishen']}**（{g}·{C.WX_GAN[g]}）　"
          f"地支藏干：{cg_ss}　支五行：{C.WX_ZHI[zhi]}　"
          f"旬空：{'、'.join(d['xunkong'] or []) or '—'}")
        # 与原局关系
        rel = R.analyze_branches(list(b.zhi) + [zhi],
                                 label_map=list(b.labels) + ["大运"])
        inv = {k: [x for x in v if any("大运" in w for w in x["who"])]
               for k, v in rel.items()}
        inv = {k: v for k, v in inv.items() if v}
        A(f"- 与原局关系："
          + ("；".join(f"{k}：{'、'.join(_rel_line(x) for x in v)}" for k, v in inv.items())
             or "无直接刑冲合会"))
        # 对应紫微大限（按年段取交叠）
        daxs = [x for x in z.daxian
                if not (x["end_year"] < d["start_year"] or x["start_year"] > d["end_year"])]
        if daxs:
            A("- 对应紫微大限：")
            for x in daxs:
                A(f"    - 第 {x['n']} 限　**{x['gong']}**（{x['gz']}）　"
                  f"虚岁 {x['start_age']}–{x['end_age']}　公历 {x['start_year']}–{x['end_year']}")
                A(f"      · 宫干四化：{_sihua_str(x.get('sihua') or {})}")
                p = z.by_name.get(x["gong"])
                if p:
                    A(f"      · 宫主星：{_star(p['majors'])}　辅星：{_star(p['minors'])}"
                      + ("　（**空宫**，须借对宫 "
                         f"{C.PALACE_OPPOSITE.get(x['gong'])}："
                         f"{_star(z.by_name[C.PALACE_OPPOSITE[x['gong']]]['majors'])}）"
                         if p["empty_major"] else ""))
        else:
            A("- 对应紫微大限：无（紫微尚未起限）")
        # 覆盖流年
        yrs = [y for y in range(d["start_year"], d["end_year"] + 1)]
        A(f"- 覆盖流年（{len(yrs)} 年）："
          + "、".join(f"{y}{C.gz((y - 1984) % 60)}" for y in yrs))
        A("")

    A("---")
    A("")
    A("> " + DISCLAIMER)

    md = "\n".join(L)
    data = {"dayun": [{"index": d["index"], "gz": d["gz"],
                       "start_age": d["start_age"], "end_age": d["end_age"],
                       "start_year": d["start_year"], "end_year": d["end_year"]}
                      for d in b.dayun if not d.get("is_pre_yun")]}
    return {"layer": "L2", "key": "dayun",
            "title": f"{chart.name or '命盘'}　大运层", "markdown": md, "data": data}


# ═══════════════════════════════════════════════════════════════════
# L3 流年
# ═══════════════════════════════════════════════════════════════════
def _year_block(chart, year: int, *, heading: str = "###") -> list:
    """单年事实块（返回 markdown 行列表）"""
    b, z = chart.bazi, chart.ziwei
    r = chart.year_record(year)
    zw = r["ziwei"]
    bz = r["bazi"]
    dy, dx = r["dayun"], r["daxian"]
    L = []
    A = L.append

    A(f"{heading} {year} 年　{r['gz']}　虚岁 {r['age']}")
    A("")
    A(f"- **运限**：八字 {'大运 ' + dy['gz'] + '（' + dy['gan_shishen'] + '）' if dy else '未起运'}"
      f"　｜　紫微 " + (f"第{dx['n']}限·{dx['gong']}（{dx['gz']}）" if dx else "未起限"))
    A(f"- **流年干支**：{r['gz']}（{bz['gan_wuxing']}·{bz['zhi_wuxing']}）　"
      f"天干十神：**{bz['gan_shishen']}**　"
      f"纳音/旬空：{'、'.join(r['xunkong']) or '—'}"
      + ("　（流年干＝生年干，**本命四化整体复现**）" if r["natal_sihua_repeat"] else ""))
    A(f"- **流年命宫**：落本命 **{zw['ming_gong_gong']}**（{zw['ming_gong_zhi']}）　"
      f"流年夫妻宫落 {zw['furen_gong']}　官禄 {zw['guanlu_gong']}　财帛 {zw['cai_gong']}"
      + ("　⟶ **格局复现**（流年命宫回本命命宫，流年十二宫与本命十二宫完全重合）"
         if zw["ming_gong_gong"] == "命宫" else ""))
    A(f"- **岁前**：{zw['suiqian']}　**将前**：{zw['jiangqian']}")
    if bz["relations"]:
        A("- **八字合会刑冲**（对流年）："
          + "；".join(f"{k}：{'、'.join(_rel_line(x) for x in v)}"
                     for k, v in bz["relations"].items()))
    else:
        A("- **八字合会刑冲**：无")
    flags = []
    if bz["is_yima"]:
        flags.append("驿马")
    if bz["is_taohua"]:
        flags.append("桃花")
    if bz["is_huagai"]:
        flags.append("华盖")
    if bz["shensha_day_base"]:
        flags.append("神煞(日支起)：" + "、".join(bz["shensha_day_base"]))
    A("- **标旗**：" + ("、".join(flags) if flags else "—"))
    A("")
    # 叠宫表：本命宫 ← 流年宫名
    inv = {}
    for ly_name, bm_name in zw["overlay"].items():
        inv[bm_name] = ly_name
    rows = []
    for p in z.palace_list:
        rows.append([f"**{p['name']}**", p["gz"], inv.get(p["name"], "—")])
    A(f"{heading}# 叠宫（本命宫位 ← 该位置今年为流年何宫）")
    A("")
    A(_table(["本命宫位", "宫干支", "今年为"], rows))
    A("")
    # 流年四化落本命宫
    A(f"{heading}# 流年四化（流年干 {r['gan']}）落本命宫")
    A("")
    A(_table(["四化", "星曜", "落本命宫", "宫支", "大限四化同宫？"],
             [[f"化{t}", v.get("star", "—"), v.get("gong") or "—", v.get("zhi") or "—",
               (r["daxian_sihua"].get(t, {}).get("gong") or "")]
              for t, v in zw["sihua"].items()]))
    A("")
    A(f"大限四化（大限干 {dx['gz'][0] if dx else '—'}）："
      + (_sihua_str(r["daxian_sihua"]) if r["daxian_sihua"] else "—"))
    A("")
    # 流曜
    ly = zw.get("liuyao") or {}
    if ly:
        rows = []
        for k, v in sorted(ly.items()):
            zz = v.get("zhi")
            tgt = z.by_zhi.get(zz, {}).get("name", "—")
            rows.append([k, v.get("base", "—"), zz or "—", tgt])
        A(f"{heading}# 流曜（{r['gz'][0]}干／{r['gz'][1]}支 起）")
        A("")
        A(_table(["流曜", "本命曜", "落支", "落本命宫"], rows))
        A("")
    return L


def year_facts(chart, year: int) -> dict:
    L = []
    A = L.append
    A(f"# {chart.name or '命盘'}　流年事实表（L3）")
    A("")
    A("> 本表给出该年的**基础信息**（干支、运限、叠宫、四化、流曜、合会刑冲），"
      "不含吉凶断语。")
    A("")
    L += _year_block(chart, year, heading="##")
    A("---")
    A("")
    A("> " + DISCLAIMER)
    md = "\n".join(L)
    r = chart.year_record(year)
    return {"layer": "L3", "key": "year", "year": year,
            "title": f"{chart.name or '命盘'}　{year} 年事实表",
            "markdown": md, "data": r}


def years_facts(chart, y0: int, y1: int, *, per_year_sections: bool = True) -> dict:
    """区间事实表。默认每年一个完整块；若区间过长可关掉明细只留速览表。"""
    L = []
    A = L.append
    A(f"# {chart.name or '命盘'}　流年区间事实表（L3）　{y0}–{y1}")
    A("")
    A("> 本表给出区间内每一年的**基础信息**，不含吉凶断语。"
      "逐年卡片可直接作为撰写逐年批注的底稿。")
    A("")
    # 速览总表
    A("## 速览总表")
    A("")
    rows = []
    for y in range(y0, y1 + 1):
        r = chart.year_record(y)
        bz, zw = r["bazi"], r["ziwei"]
        dy = r["dayun"]
        dx = r["daxian"]
        rels = "、".join(r["bazi"]["relations"].keys())
        rows.append([
            y, r["gz"], r["age"],
            (f"{dy['gz']}({dy['gan_shishen']})" if dy else "—"),
            (f"第{dx['n']}限·{dx['gong']}" if dx else "—"),
            f"{zw['ming_gong_gong']}",
            _sihua_str(zw["sihua"]).replace("　", " "),
            rels or "—",
        ])
    A(_table(["年", "干支", "虚岁", "大运", "大限", "流年命宫落", "流年四化", "合会刑冲"], rows))
    A("")
    if per_year_sections:
        A("## 逐年明细")
        A("")
        for y in range(y0, y1 + 1):
            L += _year_block(chart, y, heading="###")
    A("---")
    A("")
    A("> " + DISCLAIMER)
    md = "\n".join(L)
    return {"layer": "L3", "key": "years", "range": [y0, y1],
            "title": f"{chart.name or '命盘'}　{y0}–{y1} 流年事实表",
            "markdown": md,
            "data": [chart.year_record(y) for y in range(y0, y1 + 1)]}
