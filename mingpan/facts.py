# -*- coding: utf-8 -*-
"""
mingpan.facts —— 三层事实表生成器（**A 流**，双流架构见 docs/双流架构.md）
==================================
本模块只输出【结构事实】，不输出【论断】，也不输出【流派观点】。

设计意图
--------
命书 = 工具出「资料」 ＋ AI 写「论断」。

工具负责把一张命盘拆成层层可核对的事实表，AI 依事实表撰写命书。
工具本身不下吉凶断语——因为断语的口径会随流派、随用户需要而变，
写死在代码里等于把口径焊死。事实层稳定，论断层灵活。

★ 双流纪律（2026-10-19）：本模块是 **A 流**——用神三法、忌神仇神、身强弱
判词、子平格局成败/层次档等**流派观点一律不在这里出现**（已整体移入
B 流 `cli.py views`／`diverge`／`geju`／`career`）。分维导航（`year --aspects`）
只给「位／角色」两栏，无「势」（顺逆）栏。

三层（递进，按需下钻）
----------------------
L1 本命整理  natal_facts(chart)            稳定层，出书必做
L2 大运      dayun_facts(chart)            按需，展开八步大运／十二大限
L3 流年      year_facts(chart, year)       按需，单年（分维导航默认关）
             years_facts(chart, y0, y1)    按需，区间

统一返回结构::

    {"layer": "L1", "key": "natal",
     "title": "……", "markdown": "……", "data": {...}}

`markdown` 直接喂给 AI；`data` 供程序二次消费。二者同源，不各算一遍。
"""
from __future__ import annotations

from . import constants as C
from . import relations as R
from . import events as EVMOD        # 干支关系柱级事件（只 import constants/relations，无循环）
# ★ 双流架构：panju（药/病/忌/仇）与 geju（子平格局）属 B 流观点层，
#   A 流事实表不再引用——判据入口统一收在 `cli.py views`（docs/双流架构.md）。

DISCLAIMER = (
    "本表为排盘工具输出的事实资料，**不含任何吉凶判断**。"
    "所有论断由撰写者依传统命理文化自行推导，仅供研究与娱乐目的使用，"
    "不构成投资、医疗、婚姻或职业决策依据。"
)

# 干系神煞（按干起，与三合局系分开列——起法不同）
_GAN_SS = ("天乙贵人", "禄神", "羊刃", "文昌")


# ═══════════════════════════════════════════════════════════════════
# 公共小工具
# ═══════════════════════════════════════════════════════════════════
def _cn_num(n: int) -> str:
    """1–19 → 中文数字（仅用于「N步总览」标题，n>19 退回阿拉伯数字）。"""
    d = "零一二三四五六七八九"
    if 0 <= n <= 10:
        return d[n] if n < 10 else "十"
    if 11 <= n <= 19:
        return "十" + d[n - 10]
    return str(n)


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
    """把一条干支关系渲染成 '子辰水半合（月·辰、日·子）' 的样子（支系/干系通吃）"""
    z = "".join(rel.get("zhi") or rel.get("gan") or [])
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
    g = chart.geo()
    corr = b.eot_minutes + b.lon_offset_minutes
    A(f"- 出生（钟表）：{b.clock_dt:%Y-%m-%d %H:%M}　性别：{chart.gender}")
    src_txt = {"place": "由出生地解析", "lon": "由 `--lon` 直接指定",
               "default": "⚠️ **未提供出生地**，按东八区中央经线 120°E"
               }.get(g["source"], g["source"])
    place_txt = f"**{chart.place}**" if chart.place else "—（未提供）"
    A(f"- 出生地：{place_txt}　经度：**{chart.longitude:g}°E**（{src_txt}）")
    if b.use_true_solar:
        A(f"- 真太阳时：**{b.true_solar_dt:%Y-%m-%d %H:%M:%S}**"
          f"（钟表 {b.clock_dt:%H:%M} ＋经度差 {b.lon_offset_minutes:+.2f} 分"
          f"＋均时差 {b.eot_minutes:+.2f} 分 ＝合计 {corr:+.2f} 分）")
    else:
        A("- ⚠️ **未启用真太阳时校正**（`--no-true-solar`）：时柱与命宫按钟表时定，"
          "非本工具推荐口径")
    A(f"- 农历：{b.lunar}　时辰：{C.TIME_INDEX_CN.get(z.time_index, z.time_index)}")
    A(f"- 节气四柱：**{'　'.join(b.gz)}**　（年干支以立春为界，月干支以节气为界）")
    # ★ 年界双口径：八字年柱按立春、紫微生年干支按农历正月初一
    cz = chart.consistency()
    zw_year = cz["ziwei_year"]
    if zw_year:
        warn = (f"　⚠️ 与八字年柱 **{b.gz[0]}** 不同 —— 两系统年界不同，见下"
                if cz["year_epoch_diff"] else "")
        A(f"- 紫微生年干支：**{zw_year}**（按农历年计）{warn}")
    A(f"- 紫微取时辰：**{C.TIME_INDEX_CN.get(z.time_index, z.time_index)}**"
      f"（{chart.ziwei_time} 口径）　与八字时柱**同一时辰**；"
      f"如需按钟表时辰定命宫，加 `--ziwei-clock`（两系统时辰将不一致，慎用）")
    mg, sg = _ming_shen_gong(b)
    A(f"- 八字命宫：**{mg}**（支）　身宫：**{sg}**（支）　[本工具按《子平》通法自算]")
    A(f"- 胎元：{b.tai_yuan}　年柱纳音：{b.nayin_year}")
    A(f"- 日柱旬空：{'、'.join(b.day_xunkong)}　年柱旬空：{'、'.join(b.year_xunkong)}")
    A("")
    if cz["year_epoch_diff"]:
        A("> ★ **两系统年界不同（重要）**：本盘生于「**立春之后、春节之前**」的夹缝内 ——"
          "公历已过立春，农历却仍在上一年腊月。于是：")
        A(f"> - **八字**年柱以 **立春** 为界 ⟶ **{b.gz[0]}**（年干 **{b.gz[0][0]}**）")
        A(f"> - **紫微**生年干支以 **农历正月初一** 为界 ⟶ **{zw_year}**（生年干 **{zw_year[0]}**）")
        A("> 二者各自成理，**不是排盘错误**。撰写命书时：紫微部分（生年四化／宫干／"
          f"来因宫／大限）一律用 **{zw_year[0]}**，八字部分（十神／五行力量／大运）一律用 "
          f"**{b.gz[0]}**，**各说各的、不混用**；正文首次出现处须向读者声明此分歧。"
          "凡「立春后、春节前」出生者皆同此例。")
        A("")
    if g["is_default"]:
        A("> ⚠️ **本盘未提供出生地（重要）**：经度按 120°E 计 ⇒ **经度修正为 0**，"
          "真太阳时仅含均时差。中国经度跨 73°E–135°E，与 120°E 最大差约 ±188 分钟"
          "（≈1.6 个时辰）。**只要出生地经度偏离 120°E 超过 1°（约 15 分钟），"
          "本盘时柱与紫微命宫就可能不同、乃至十二宫整体重排。**"
          "请以 `--place 城市名` 或 `--lon 经度` 重排；撰写命书时须向读者声明本盘的地理基准。")
        A("")
    if g["hour_shifted"]:
        A(f"> ℹ️ **真太阳时改变了时辰**：钟表 {b.clock_dt:%H:%M}"
          f"（{C.TIME_INDEX_CN.get(g['time_index_clock'])}）→ 真太阳时 "
          f"{b.true_solar_dt:%H:%M}（{C.TIME_INDEX_CN.get(g['time_index_true'])}）。"
          "本盘**时柱与命宫一律按真太阳时定**；钟表时只是出生记录，不参与排盘。")
        A("")
    if g["day_shifted"]:
        A(f"> ℹ️ **真太阳时跨日**：真太阳时落在 {b.true_solar_dt:%Y-%m-%d}，与钟表日不同"
          "——**日柱、日干支一律按真太阳时定**。")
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
    A("### 身强弱（只报构成与比值）")
    A("")
    st = b.strength
    A(f"- 帮身（印＋比劫）由 {'、'.join(st['help_wx'])} 构成，合计 **{st['help']}**；"
      f"耗身（食伤＋财＋官杀）由 {'、'.join(st['consume_wx'])} 构成，合计 **{st['consume']}**。")
    A(f"- 比值 {st['ratio']}　（强弱判词属流派观点，见 B 流 `cli.py views` 第一节）")
    A("")
    A("### 取用与格局（流派观点 → B 流）")
    A("")
    A("> ⚠️ 用神三法（扶抑／病药／调候）、忌神仇神、子平格局成败与层次档，"
      "按双流架构（`docs/双流架构.md`）**不在 A 流事实表内出现**——"
      "它们是流派的取用与解释，不是排盘事实。请查 `cli.py views`（一屏汇总）"
      "或 `cli.py diverge`／`geju`／`career`（分项）。")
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

    # ── 神煞（全谱：按起法分组；只报落点不论吉凶） ────────────────
    A("## 五、八字神煞与空亡")
    A("")
    A(f"- **年支起**（三合局系）：{_kv(R.shensha_of(b.zhi[0]))}")
    A(f"- **日支起**（三合局系）：{_kv(R.shensha_of(b.day_zhi))}")
    A(f"- **年干起**：{_kv({k: v for k, v in b.shensha_year.items() if k in _GAN_SS})}")
    A(f"- **日干起**：{_kv({k: v for k, v in b.shensha_day.items() if k in _GAN_SS})}")
    ms = R.shensha_month(b.zhi[1])
    gans = list(b.gan)
    _ms = []
    for _nm, _g in ms.items():
        _hit = "、".join("年月日时"[i] for i, gg in enumerate(gans) if gg == _g)
        _ms.append(f"{_nm}·{_g}" + (f"（命中：{_hit}干）" if _hit else "（四柱天干不见）"))
    A(f"- **月支起**（月令 {b.zhi[1]}；天德/月德，落点在天干）：{'　'.join(_ms)}")
    A(f"- **日柱起**（{b.gz[2]}）：{'、'.join(R.day_pillar_sha(b.gz[2])) or '—'}")
    A("")
    A("> 神煞只报「落在哪、命中没有」——各家用法不同，轻重与应事由判读者定。")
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
      "不含生年四化。下表只报计数——何谓压力、何谓资源，由判读者自己定。")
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
    # ★ 双流纪律：key_facts 是 A 流摘要，只放结构事实；用神／格局／强弱判词
    #   属 B 流观点（`cli.py views`），不进本索引（docs/双流架构.md §7）。
    key = {
        "four_pillars": " ".join(b.gz),
        "day_master": f"{b.day_master}({b.day_master_wx})",
        "strength_ratio": st["ratio"],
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
    A(f"- 原局：**{'　'.join(b.gz)}**　日主 {b.day_master}（{b.day_master_wx}）")
    A("")

    rows = []
    for d in b.dayun:
        if d.get("is_pre_yun"):
            continue
        rows.append([d["index"], f"**{d['gz']}**", d["gan_shishen"],
                     f"{d['start_age']}–{d['end_age']}",
                     f"{d['start_year']}–{d['end_year']}", d["xunkong"] or "—"])
    A(f"## 一、{_cn_num(len(rows))}步总览")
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
def _sihua_here(sihua: dict, palace: str) -> str:
    """某个四化字典里，落在该宫的条目 → '星化X' 串（按 落宫名 匹配）"""
    out = []
    for tag, v in (sihua or {}).items():
        if isinstance(v, dict) and v.get("gong") == palace:
            out.append(f"{v.get('star', '?')}化{tag}")
    return "、".join(out) or "—"


def _liunian_sanfang(chart, r: dict, *, heading: str = "###") -> list[str]:
    """流年命宫的三方四正会照（2026-10-20 补，A 流几何）

    ★ 为什么必须单列：紫微断流年的标准做法是「流年命宫 + 三方四正会照 + 四化落点」，
      而此前 L3 只报「流年命宫落本命某宫」——判读者拿不到会照四宫各有什么星、
      生年/流年/大限三层四化有没有落进这四宫。应期题因此只能靠零散线索硬猜。
    只报位置与落点，不判轻重。
    """
    z = chart.ziwei
    zw = r["ziwei"]
    zi = C.zi(zw["ming_gong_zhi"])
    cells = [("**流年命宫**", zw["ming_gong_zhi"]),
             ("三方", C.ZHI[(zi + 4) % 12]), ("三方", C.ZHI[(zi + 8) % 12]),
             ("四正", C.ZHI[(zi + 6) % 12])]
    L = [f"{heading} 流年命宫三方四正会照（含四化落点）", ""]
    L.append("| 位 | 本命宫位 | 支 | 主星[亮度] | 生年四化 | 流年四化 | 大限四化 |")
    L.append("|---|---|---|---|---|---|---|")
    for tag, zz in cells:
        p = z.by_zhi[zz]
        ms = "、".join(f"{m['name']}[{m.get('brightness') or '—'}]"
                       + (f"〔生年化{m['mutagen']}〕" if m.get("mutagen") else "")
                       for m in p["majors"]) or "无主星（借对宫）"
        L.append(f"| {tag} | **{p['name']}** | {zz} | {ms} | "
                 f"{_sihua_here(z.birth_sihua, p['name'])} | "
                 f"{_sihua_here(zw['sihua'], p['name'])} | "
                 f"{_sihua_here(r.get('daxian_sihua'), p['name'])} |")
    jia = [C.ZHI[(zi + 1) % 12], C.ZHI[(zi + 11) % 12]]
    L.append("")
    L.append(f"- **夹**（流年命宫左右邻宫）："
             + "、".join(f"{z.by_zhi[x]['name']}（{x}｜"
                         + ("、".join(m["name"] + f"[{m.get('brightness') or '—'}]"
                                      for m in z.by_zhi[x]["majors"]) or "无主星") + "）"
                         for x in jia))
    L.append("")
    return L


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
    L += _liunian_sanfang(chart, r, heading=heading + "#")
    if bz["relations"]:
        A("- **八字合会刑冲**（流年支对原局/大运）："
          + "；".join(f"{k}：{'、'.join(_rel_line(x) for x in v)}"
                     for k, v in bz["relations"].items()))
    else:
        A("- **八字合会刑冲**：无")
    if bz.get("gan_relations"):
        A("- **八字天干关系**（流年干对原局/大运）："
          + "；".join(f"{k}：{'、'.join(_rel_line(x) for x in v)}"
                     for k, v in bz["gan_relations"].items()))
    if bz.get("binglin"):
        A("- **岁运并临**：流年与大运同干支（伏吟运干，几何事实；主何应期由判读者定）")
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
    # 干支关系柱级事件（WO4 2026-10-08 定案「暂列旁证」）
    # ★ 双流纪律：A 流只报几何（type＋fact）——哪根柱、什么关系、与谁；
    #   「该柱所主何事」的主题提示标签属 B 流（`cli.py views` 第五节）。
    evs = EVMOD.year_events(chart, year, record=r)
    A(f"{heading}# 干支关系事件（几何事实；主题提示见 B 流 views）")
    A("")
    if evs:
        for e in evs:
            A(f"- **{e['type']}**｜{e['fact']}")
    else:
        A("- 本年无柱级事件命中。")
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
    # 岁前十二神 / 将前十二神 —— 铺全到十二宫（不再只给流年支那一个值）
    sq12 = zw.get("suiqian12") or {}
    jq12 = zw.get("jiangqian12") or {}
    if sq12 or jq12:
        A(f"{heading}# 岁前十二神 · 将前十二神（{r['gz']} 起，铺至十二宫）")
        A("")
        A(_table(["本命宫位", "宫支", "岁前神", "将前神"],
                 [[f"**{p['name']}**", p["zhi"], sq12.get(p["zhi"], "—"), jq12.get(p["zhi"], "—")]
                  for p in z.palace_list]))
        A("")
    ss = r.get("bazi_shensha") or {}
    if ss:
        A(f"{heading}# 八字流年神煞（以流年支 {r['zhi']}／流年干 {r['gan']} 起）")
        A("")
        A("- **命中本命四支**：" + ("、".join(ss.get("命中本命支") or []) or "无"))
        A("- **太岁／岁破**：" + ("、".join(ss.get("太岁岁破") or []) or "本命四支不逢"))
        A("")
    return L


def _year_aspect_rows(chart, year: int) -> list:
    """把该年的信号**按生活领域（维度）归拢**成「位／角色」两栏（★ 2026-10-19 去势栏）。

    ★ 双流架构（docs/双流架构.md）：原第三栏「势」（顺／逆／平）由 `panju`
      的用神／病推出，属**流派观点**——程序预先判顺逆会锚定判读者
      （用户裁定「不要让程序做可能影响 AI 判断的倾向性的事情」），已删除。
      取用与顺逆见 B 流 `cli.py views`／`diverge`。

    本节是**导航分组**（默认不出，`year --aspects` 显式开启）：
      · `_year_block` 按**信号类型**排（叠宫表／四化表／流曜表）——那是「原料」；
      · 本表按传统维度词汇表（`constants.DIM_DEFS`）把原料归拢到各人生方面，
        每维同构两栏：**位**（该维主辅宫今年被什么引动）·**角色**（十神身份）。
      · 分组只是导航，不预设哪方面重要；断语由判读者写。

    返回 `[{name, main, aux, desc, wei[], jiao[]}, …]`，纯事实、无评分、无断语。
    """
    bz, z = chart.bazi, chart.ziwei
    r = chart.year_record(year)
    zw, rb = r["ziwei"], r["bazi"]
    detail = bz.strength["detail"]                    # 十神力量
    dy = r["dayun"]
    inv = {bm: ly for ly, bm in zw["overlay"].items()}     # 本命宫位 → 今年为流年何宫
    ly_rels = (rb.get("relations") or {})
    sq12, jq12 = zw.get("suiqian12") or {}, zw.get("jiangqian12") or {}
    ly_yao, dx_sihua = zw.get("liuyao") or {}, r.get("daxian_sihua") or {}

    def _si_hits(nm):
        out = []
        for tag, v in zw["sihua"].items():
            if v.get("gong") == nm:
                out.append(f"流年化{tag}·{v.get('star')}")
        for tag, v in dx_sihua.items():
            if (v or {}).get("gong") == nm:
                out.append(f"大限化{tag}·{(v or {}).get('star')}")
        return out

    def _yao_hits(nm):
        return [f"{k}（本命{v.get('base')}）" for k, v in ly_yao.items()
                if v.get("zhi") and z.by_zhi.get(v["zhi"], {}).get("name") == nm]

    rows = []
    for d in C.dims_for(bz, chart):
        # ── 位：本维主宫／辅宫在本年被什么引动 ──
        wei = []
        for kind, names in (("主宫", d["ziwei_main"]), ("辅宫", d["ziwei_aux"])):
            for nm in names:
                p = z.by_name[nm]
                stars = _star(p["majors"]) if p["majors"] else "空宫（借对宫）"
                seg = [f"{kind} **{nm}**（{p['gz']}｜{stars}）今年为流年**{inv.get(nm, '—')}**"]
                seg += _si_hits(nm)
                yh = _yao_hits(nm)
                if yh:
                    seg.append("流曜 " + "、".join(yh))
                sha = [x for x in (sq12.get(p["zhi"]), jq12.get(p["zhi"])) if x]
                if sha:
                    seg.append("神 " + "、".join(sha))
                hit = sorted({_rel_line(x) for items in ly_rels.values() for x in items
                              if p["zhi"] in (x.get("zhi") or [])})
                if hit:
                    seg.append("合会刑冲 " + "、".join(hit))
                wei.append("；".join(seg))
        # ── 角色：以什么身份出现 ──
        jiao = [f"**{g}**（{C.TEN_GOD_ROLE.get(g, '—')}）原局 {detail.get(g, '—')}"
                for g in d["ten_gods"]]
        if not jiao:
            jiao.append("本维不以十神为主项（按五行偏枯与宫位论）")
        rows.append({"name": d["name"], "main": d["ziwei_main"], "aux": d["ziwei_aux"],
                     "desc": d["desc"], "wei": wei, "jiao": jiao})
    return rows


def _year_aspect_block(chart, year: int, *, heading: str = "##") -> list:
    """分维导航块（可选，`year --aspects` 开启）：按维度归拢本年的位／角色。

    ★ 2026-10-19：去「势」栏与本命判据块（用神／病／忌仇）——那是 B 流内容。
      分组仅为导航，不预设重要性、不判方向。
    """
    L = []
    A = L.append
    A(f"{heading} 分维导航（按传统维度词汇表归拢本年的位／角色；分组仅为导航，非断语）")
    A("")
    A("> **本节是导航，不是判断。** 按 `constants.DIM_DEFS`（妻财子禄寿一系的固定"
      "词汇表）把本年信号归到各人生方面：每维两栏——**位**（该维主辅宫今年被什么"
      "引动：叠宫／四化／流曜／神／合会刑冲）·**角色**（十神身份）。"
      "**哪方面重要、往哪边判，由判读者定**；顺逆与取用见 B 流 `cli.py views`。")
    A("")
    rows = _year_aspect_rows(chart, year)
    for x in rows:
        A(f"{heading}# {x['name']}　（主宫 {'·'.join(x['main'])}｜辅宫 {'·'.join(x['aux'])}）")
        A("")
        A(_table(["面", "本年事实"],
                 [["**位**", "；".join(x["wei"])],
                  ["**角色**", "；".join(x["jiao"])]]))
        A("")
    A(f"{heading}# 分维速览（本年 · 一屏）")
    A("")
    A(_table(["维度", "位（主宫今年为流年何宫）", "角色"],
             [[x["name"],
               "；".join(w.split("；")[0] for w in x["wei"]),
               "、".join(j.split("（")[0] for j in x["jiao"])] for x in rows]))
    A("")
    return L


def year_facts(chart, year: int, *, aspects: bool = False) -> dict:
    """L3 单年事实表。

    ★ 2026-10-19：`aspects`（分维导航）默认**关闭**——按用户裁定，程序不预设
      「哪条信号归哪个人生方面」；要导航分组显式传 aspects=True（`cli.py year --aspects`）。
    """
    L = []
    A = L.append
    A(f"# {chart.name or '命盘'}　流年事实表（L3）")
    A("")
    A("> 本表给出该年的**基础信息**（干支、运限、叠宫、四化、流曜、合会刑冲），"
      "不含吉凶断语。")
    A("")
    L += _year_block(chart, year, heading="##")
    if aspects:
        A("---")
        A("")
        L += _year_aspect_block(chart, year, heading="##")
    A("---")
    A("")
    A("> " + DISCLAIMER)
    md = "\n".join(L)
    r = chart.year_record(year)
    return {"layer": "L3", "key": "year", "year": year,
            "title": f"{chart.name or '命盘'}　{year} 年事实表",
            "markdown": md, "data": r,
            "aspects": _year_aspect_rows(chart, year) if aspects else []}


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
        ev_cnt = EVMOD.counts(EVMOD.year_events(chart, y, record=r))
        rows.append([
            y, r["gz"], r["age"],
            (f"{dy['gz']}({dy['gan_shishen']})" if dy else "—"),
            (f"第{dx['n']}限·{dx['gong']}" if dx else "—"),
            f"{zw['ming_gong_gong']}",
            _sihua_str(zw["sihua"]).replace("　", " "),
            rels or "—",
            ev_cnt,
        ])
    A(_table(["年", "干支", "虚岁", "大运", "大限", "流年命宫落", "流年四化", "合会刑冲", "事件"], rows))
    A("")

    # ── 八字逐年表（流年 × 原局 × 大运——应期题的主战场） ──────────
    #   支关系：analyze_branches 已把大运支纳入池，流年支触发的六合/六冲/相刑/
    #           六害/相破/半合/拱合/伏吟全在 relations 里（2026-10-20 补干系）。
    #   干关系：2026-10-20 新增——流年干 × 原局四干／大运干的五合/相冲/相克。
    A("## 八字逐年（流年 × 原局 × 大运）")
    A("")
    A("> 支关系＝流年支与原局四支及大运支的六合·六冲·相刑·六害·相破·半合·拱合·伏吟；"
      "干关系＝流年干与原局四干及大运干的五合·相冲·相克。**只报几何，不判轻重**——"
      "合能否解冲、冲是否引库，由判读者依流派自定。")
    A("")
    bz_rows = []
    for y in range(y0, y1 + 1):
        r = chart.year_record(y)
        bzr, dyy = r["bazi"], r["dayun"]
        _ss = r.get("bazi_shensha") or {}
        bz_rows.append([
            y,
            f"**{r['gz']}**（{bzr['gan_shishen']}）",
            (f"{dyy['gz']}（{dyy['gan_shishen']}）" if dyy else "—"),
            "；".join(f"{k}：" + "、".join(_rel_line(x) for x in v)
                     for k, v in (bzr.get("relations") or {}).items()) or "—",
            "；".join(f"{k}：" + "、".join(_rel_line(x) for x in v)
                     for k, v in (bzr.get("gan_relations") or {}).items()) or "—",
            "岁运并临" if bzr.get("binglin") else "—",
            "、".join(_ss.get("命中本命支") or []) or "—",
            "、".join(_ss.get("太岁岁破") or []) or "—",
        ])
    A(_table(["年", "流年（十神）", "大运", "支关系（流年↔原局/大运）",
              "干关系（流年↔原局/大运）", "并临", "神煞命中本命支", "太岁/岁破"], bz_rows))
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
