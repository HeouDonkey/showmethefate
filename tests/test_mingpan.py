# -*- coding: utf-8 -*-
"""
tests/test_mingpan.py —— 冒烟测试
==================================
不依赖 pytest，直接 `python tests/test_mingpan.py` 即可跑。

★ 关于断言的性质（别误读）
  本文件的期望值分三类：

    1) 机制断言 —— 真太阳时开关、经度跨时辰、虚岁公式、流曜白名单键集、
       时间轴长度等。不依赖任何具体命盘，换盘照样成立。

    2) 行为快照 —— 示例盘的四柱 / 命宫 / 大运序列等。它锁定的是
       **行为不漂移**，**不构成「排盘正确」的证据**。

    3) 交叉验证 —— B 层双引擎一致性、C 层对拍原版 iztro 神谕（独立实现）。

  「排盘正确」这一层证据只有外部真值回归（对第三方软件导出逐宫比对），
  在 `mingpan/verify` 的 A 层。其基线属私有数据、不进版本库，
  故本文件**不声称**任何盘已被外部证实。

★ 示例盘全部为**虚构脱敏生辰**，与任何真实人物无关。
"""
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from mingpan import Chart, verify as V, constants as C     # noqa: E402

# ── 虚构示例盘（脱敏）────────────────────────────────────────────────
# 男：两引擎四柱一致（农历月恰为节气月）
MALE = dict(dt=datetime(1992, 3, 3, 12, 0), gender="男",
            name="示例男命", longitude=120.0)
# 女：真太阳时跨时辰（03:00 经校正回落至丑时）→ 时柱差异
FEMALE = dict(dt=datetime(1991, 7, 20, 3, 0), gender="女", name="示例女命")
# 男：专测「iztro 月柱按农历月、不是节气月」这个坑
MONTH_DIFF = dict(dt=datetime(1988, 8, 8, 8, 8), gender="男",
                  name="示例男命·月柱差异", longitude=120.0)

_n = {"pass": 0, "fail": 0}
_fails = []


def check(cond, label):
    if cond:
        _n["pass"] += 1
    else:
        _n["fail"] += 1
        _fails.append(label)
        print("  ✗ " + label)


# ══════════════════════════════════════════════════════════════════
# A 层：外部真值回归
# ══════════════════════════════════════════════════════════════════
def _kw_from_baseline(spec):
    """从基线索引条目重建 Chart 参数（靠基线自带的 input 段）"""
    inp = spec.get("input") or {}
    clock = (inp.get("clock") or "")[:16]
    if len(clock) < 16:
        return None
    try:
        y, mo, dd = (int(x) for x in clock[:10].split("-"))
        hh, mi = (int(x) for x in clock[11:16].split(":"))
    except ValueError:
        return None
    kw = dict(dt=datetime(y, mo, dd, hh, mi), gender=inp.get("gender") or "男")
    if inp.get("longitude") is not None:
        kw["longitude"] = inp["longitude"]
    return kw


def test_reference_regression():
    print("\n[1] A 层：外部真值回归")
    idx = V.load_baseline_index()

    # (a) 示例盘：**无基线时必须被如实标注为「未经外部验证」**，
    #     有基线则必须真的比对且通过。这条保证"跳过 ≠ 静默通过"。
    for tag, kw in [("示例男命", MALE), ("示例女命", FEMALE), ("月柱差异盘", MONTH_DIFF)]:
        key = kw["dt"].strftime("%Y-%m-%d")
        res = V.run_all(Chart(**kw))
        if key in idx:
            check(res["verified_externally"] and res["passed"],
                  f"{tag} 已被本地基线覆盖 → 必须实际比对且通过（{res['n_checks']} 项）")
        else:
            check(not res["verified_externally"],
                  f"{tag} 无基线 → 必须标注「未经外部验证」，不得含糊成已校验")

    # (b) 本地基线里的盘：逐个重放，必须全过
    if not idx:
        print("      · references/baselines/ 无基线：仅验证了上面的标注机制")
        return
    ran = 0
    for date in sorted(idx):
        kw = _kw_from_baseline(idx[date])
        if kw is None:
            print(f"      · {date} 基线缺 input.clock，跳过重放")
            continue
        res = V.run_all(Chart(**kw))
        ran += 1
        check(res["passed"],
              f"基线盘 {date}（{idx[date].get('source')}）全量校验通过（{res['n_checks']} 项）")
        if not res["passed"]:
            for f in res["failures"]:
                print("      !", f)
    print(f"      · 本地基线 {len(idx)} 盘，已重放 {ran} 盘")


# ══════════════════════════════════════════════════════════════════
def test_bazi_invariants():
    print("\n[2] 八字：机制 + 快照")
    c = Chart(**MALE)
    b = c.bazi

    # ── 机制 ──
    check(abs(sum(b.wuxing_power.values()) - 11.8) < 0.05,
          f"五行力量总量 = 11.80（得 {sum(b.wuxing_power.values()):.2f}）")
    c2 = Chart(dt=MALE["dt"], gender="男", longitude=120.0, use_true_solar=False)
    check(abs(sum(c2.bazi.wuxing_power.values()) - sum(b.wuxing_power.values())) < 1e-9,
          "五行力量总量与真太阳时开关无关")
    check(any(set(x["zhi"]) == {"寅", "午"} for x in b.relations["半合"]), "应检出 寅午半合")
    check(any(set(x["zhi"]) == {"申", "寅"} for x in b.relations["六冲"]), "应检出 申寅六冲")
    check(any(set(x["zhi"]) == {"申", "寅"} for x in b.relations["相刑"]), "应检出 申寅相刑")

    # ── 快照（脱敏示例盘）──
    check(b.gz == ["壬申", "壬寅", "戊寅", "戊午"], "快照：四柱 壬申 壬寅 戊寅 戊午")
    check(abs(b.eot_minutes + 12.46) < 0.05,
          f"快照：均时差 ≈ -12.46 分（得 {b.eot_minutes:.2f}）")
    check(b.true_solar_dt.strftime("%H:%M") == "11:47",
          f"快照：真太阳时 11:47（得 {b.true_solar_dt:%H:%M}）")
    check([d["gz"] for d in b.dayun if not d.get("is_pre_yun")][:4] ==
          ["癸卯", "甲辰", "乙巳", "丙午"], "快照：大运前四步 癸卯 甲辰 乙巳 丙午")
    check(b.dayun_of_year(2026)["gz"] == "丙午", "快照：2026 在丙午运")
    check(set(b.yongshen["candidates"]) == {"木", "水", "金"},
          f"快照：用神候选 木水金（得 {b.yongshen['candidates']}）")
    check(b.yongshen["method"] == "扶抑", "快照：取用走扶抑")
    check(not b.yongshen["conflict"], "中和盘：扶抑与病药不相冲")


def test_ziwei_invariants():
    print("\n[3] 紫微：机制 + 快照")
    c = Chart(**MALE)
    z = c.ziwei

    # ── 机制 ──
    check(len(z.palace_list) == 12, "十二宫齐备")
    check([d["n"] for d in z.daxian[:4]] == [1, 2, 3, 4], "大限编号按时间序")
    ly = z.liuyao("庚", "申", "decadal")
    want_keys = {"运" + k[1:] for k in C.LIUYAO_KEYS}
    check(set(ly) == want_keys, f"运曜键集仅为白名单 10 颗（得 {sorted(ly)}）")
    check(ly["运禄"]["zhi"] == "申" and ly["运羊"]["zhi"] == "酉", "庚干禄存申 / 擎羊酉")

    # ── 快照 ──
    check(z.five_elements_class == "土五局", "快照：五行局 土五局")
    check(z.soul_palace["zhi"] == "申", "快照：命宫在申")
    check(z.body_palace["zhi"] == "申" and z.body_palace["name"] == "命宫",
          "快照：身宫在申·命宫（身命同宫）")
    check(z.by_zhi["寅"]["gan"] == "壬", "快照：寅宫宫干壬（壬年五虎遁正月壬寅）")
    check(z.birth_sihua["禄"]["star"] == "天梁" and z.birth_sihua["忌"]["star"] == "武曲",
          "快照：壬年四化 天梁禄 / 武曲忌")
    check(z.laiyin_palace[0]["name"] == "迁移宫", "快照：来因宫在迁移宫")
    check(z.daxian[0]["gong"] == "命宫" and z.daxian[2]["gong"] == "福德宫",
          "快照：第1限命宫 / 第3限福德宫")
    check(z.daxian_of_age(29)["gong"] == "福德宫", "快照：虚29岁在福德宫限")


def test_timeline():
    print("\n[4] 时间轴")
    c = Chart(**MALE)
    tl = c.timeline(1996, 2075)
    check(len(tl) == 80, f"80 年（得 {len(tl)}）")
    check(tl[0]["year"] == 1996 and tl[-1]["year"] == 2075, "区间 1996–2075")
    check(tl[0]["age"] == 5 and tl[-1]["age"] == 84, "虚岁 5–84")
    check(all(r["age"] == r["year"] - 1992 + 1 for r in tl), "逐年虚岁公式成立")
    check(all(r["dayun"] for r in tl), "起运后逐年皆有大运")
    check(all(r["ziwei"]["sihua"] for r in tl), "逐年流年四化齐全")
    check(all(len(r["ziwei"]["liuyao"]) == 10 for r in tl), "逐年流曜 10 颗")
    check(all(r["ziwei"]["palace_names_match"] for r in tl), "逐年运限宫名自校验通过")
    check(all(r["natal_sihua_repeat"] for r in tl if r["gan"] == "壬"),
          "壬年本命四化复现标记正确")
    # 本命命宫在申 → 流年命宫落本命命宫者必为申年（每 12 年一次）
    shen = [r["year"] for r in tl if r["ziwei"]["ming_gong_gong"] == "命宫"]
    check(bool(shen) and all((y - 1992) % 12 == 0 for y in shen),
          f"流年命宫落本命命宫者皆为申年（得 {shen}）")
    check(2016 in shen, "2016（丙申）流年命宫落本命命宫")


def test_no_true_solar():
    print("\n[5] 参数鲁棒性：真太阳时与经度")
    c = Chart(dt=MALE["dt"], gender="男", use_true_solar=False)
    check(c.bazi.true_solar_dt == MALE["dt"], "关闭真太阳时后基准时不变")
    check(c.bazi.gz == ["壬申", "壬寅", "戊寅", "戊午"], "关闭真太阳时四柱不变（同一时辰）")
    # 经度西移 16° → 真太阳时早约 1 小时 → 跨出午时
    c2 = Chart(dt=MALE["dt"], gender="男", longitude=104.0)
    check(c2.bazi.gz[3] == "丁巳",
          f"经度 104°E 时时柱由 戊午 回落至 丁巳（得 {c2.bazi.gz[3]}）")
    check("104" in str(c2.longitude), "经度已生效")
    c3 = Chart(dt=MALE["dt"], gender="男", longitude=120.0)
    check(c3.bazi.gz[3] == "戊午", "经度 120°E 时时柱为 戊午")


def test_engines_diff():
    print("\n[6] 双引擎差异检测")
    # ★ 核心坑：iztro 月柱按「农历月」，八字按「节气月」
    d_m = Chart(**MONTH_DIFF).consistency()["diffs"]
    check(any(d["pos"] == "月" for d in d_m), f"月柱差异应被检出（得 {d_m}）")
    m = next((d for d in d_m if d["pos"] == "月"), None)
    check(m and m["bazi"] == "庚申" and m["ziwei"] == "己未",
          "月柱差异为 庚申(节气月) vs 己未(农历月)")
    # 真太阳时跨时辰：默认口径下两系统同用真太阳时 → 时柱【不应】再有差异；
    # 显式切回钟表时辰（--ziwei-clock）时，差异才会出现（差异检测机制本身仍有效）。
    check(not any(d["pos"] == "时" for d in Chart(**FEMALE).consistency()["diffs"]),
          "默认口径：紫微与八字同时辰，时柱无差异")
    d_f = Chart(ziwei_time="clock", **FEMALE).consistency()["diffs"]
    check(any(d["pos"] == "时" for d in d_f), f"切钟表时辰后时柱差异应被检出（得 {d_f}）")
    # 两引擎一致的情形
    check(not Chart(**MALE).consistency()["diffs"],
          "示例男命两引擎四柱一致（农历月恰为节气月）")


def test_facts_layers():
    print("\n[7] 三层事实表")
    from mingpan import facts as F
    c = Chart(**MALE)

    # ── L1 ──
    n = F.natal_facts(c)
    md = n["markdown"]
    for sec in ["一、出生与历法校正", "二、四柱", "三、十神与五行力量", "四、原局干支关系",
                "五、八字神煞与空亡", "六、紫微斗数本命盘", "七、生年四化",
                "八、飞宫四化总表", "九、四化集中度", "十、三方四正",
                "十一、空宫与借星索引", "十二、两系统运限对照"]:
        check(f"## {sec}" in md, f"L1 含章节「{sec}」")
    check(n["layer"] == "L1" and n["key"] == "natal", "L1 元信息正确")
    check("\n\n\n" not in md, "L1 无三连空行")
    k = n["data"]
    check(k["four_pillars"] == "壬申 壬寅 戊寅 戊午", "快照：L1 key_facts 四柱")
    check(k["strength_ratio"] == 0.967, "快照：L1 key_facts 身强弱比值")
    check(k["ziwei"]["ju"] == "土五局" and k["ziwei"]["soul_palace"] == "戊申",
          "快照：L1 key_facts 五行局 / 命宫")
    check(sorted(k["empty_palaces"]) == ["兄弟宫", "父母宫"], "快照：L1 key_facts 空宫")
    check("八字命宫：**申**" in md, "L1 八字命宫申（子平通法）")
    check("本工具按《子平》通法自算" in md, "L1 已标注命宫口径来源")

    # ── L2 ──
    d = F.dayun_facts(c)
    check(d["layer"] == "L2" and len(d["data"]["dayun"]) >= 8, "L2 大运条数 ≥8")
    _n_dy = len(d["data"]["dayun"])
    check("## 一、" in d["markdown"] and "步总览" in d["markdown"],
          f"L2 含「N步总览」小标题（实际 {_n_dy} 步）")
    # 标题中的步数须与表内行数一致（防空标题与实际不符）
    import re as _re
    _m = _re.search(r"## 一、(.)步总览", d["markdown"])
    _cn = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
           "七": 7, "八": 8, "九": 9, "十": 10}
    _cnt = len(_re.findall(r"^\| \d+ \|", d["markdown"], _re.M))
    check(_m and _cn.get(_m.group(1)) == _cnt,
          f"L2 总览标题步数与表内行数一致（标题 {_m.group(1) if _m else '?'} / 行 {_cnt}）")
    check("须借对宫" in d["markdown"], "L2 空宫已标注须借对宫")

    # ── L3 单年 ──
    y = F.year_facts(c, 2026)
    ymd = y["markdown"]
    check(y["layer"] == "L3" and y["year"] == 2026, "L3 单年元信息")
    check("虚岁 35" in ymd, "快照：L3 2026 虚岁 35")
    check("丙午" in ymd, "快照：L3 2026 干支丙午")
    for sec in ["叠宫", "流年四化", "流曜"]:
        check(f"# {sec}" in ymd, f"L3 含「{sec}」")

    # ── L3 区间 ──
    ys = F.years_facts(c, 2031, 2033, per_year_sections=False)
    check(ys["layer"] == "L3" and len(ys["data"]) == 3, "L3 区间三年")
    check(bool(ys["markdown"]) and "速览总表" in ys["markdown"], "L3 区间含速览总表")
    check("2032" in ys["markdown"], "L3 区间含 2032")


def test_panju():
    """判据层 panju.build：药／病／忌／仇的唯一出处（口径守卫）。

    ★ 2026-10-19：本测试原寄居在 `test_score` 里——评分路线（八维／百分制／
    weights.json）已由用户裁定**整体废弃**，但 panju 不是评分器的一部分，
    它是 `facts`／`careers`／`diverge` 全都要引用的判据层。故搬出来单独立测，
    口径断言逐条保留，只删掉依赖 score 的那最后一条。
    """
    print("\n[8] 判据层 panju（药/病/忌/仇唯一出处）")
    from mingpan import panju as _PJ
    from types import SimpleNamespace as _NS

    # (a) 病药型 · 壬午式边界：病木、药水、水生木 ⇒ 药不入忌、不入仇，只报「药助病」
    _a = _PJ.build(_NS(yongshen={"candidates": ["水"], "method": "病药",
                                 "病药": {"dominant": "木"}}))
    check(_a["use"] == ["水"] and _a["disease"] == "木", "panju：药/病取对")
    check(_a["ji"] == ["木", "土"], f"panju：忌＝病∪克药者（得 {_a['ji']}）")
    check(_a["chou"] == [], f"panju：仇＝生助病者−药（得 {_a['chou']}）")
    check(_a["yao_aids_disease"] == ["水"],
          f"panju：药助病单列（得 {_a['yao_aids_disease']}）")
    check(not (set(_a["ji"]) & set(_a["use"])), "panju：药永不入忌（结构保证）")
    check(_a["ji"] == ["木", "土"] and _a["ji"][0] == "木",
          "panju：五行输出＝木火土金水习惯序（非 unicode 序）")

    # (b) 扶抑型（示例盘 1992-03-03）：无病 ⇒ 忌只含克药者（火克金药、土克水药）
    _c0 = Chart(**MALE)
    _b = _PJ.build(_c0.bazi)
    check(_b["disease"] is None, "panju：扶抑取用时 disease＝None（不把 dominant 当病）")
    check(_b["ji"] == ["火", "土"], f"panju：忌＝克药者（得 {_b['ji']}）")
    check(_b["chou"] == [], "panju：无病则仇集为空")
    check(not (set(_b["ji"]) & set(_b["use"])), "panju：药永不入忌（扶抑盘）")

    # (c) 无病药输入 ⇒ disease None、忌只含克药者
    _c3 = _PJ.build(_NS(yongshen={"candidates": ["金"], "method": "扶抑"}))
    check(_c3["disease"] is None and _c3["ji"] == ["火"],
          f"panju：无病 ⇒ 忌只含克药者（得 {_c3['ji']}）")

    # (d) ★ 忌∩仇互斥（定案 A，2026-10-08）：一物既伤药又以伤药论
    #     药金、病土 ⇒ 生土者＝火，火又克金药 ⇒ 火只入忌、不入仇
    _d = _PJ.build(_NS(yongshen={"candidates": ["金"], "method": "病药",
                                 "病药": {"dominant": "土"}}))
    check("火" in _d["ji"] and "土" in _d["ji"],
          f"panju：既克药又生病的五行仍入忌（得 {_d['ji']}）")
    check(_d["chou"] == [],
          f"panju：忌∩仇互斥——以伤药论，不再入仇（得 {_d['chou']}）")
    check(not (set(_d["ji"]) & set(_d["chou"])), "panju：忌与仇恒不相交")

    # (e) 特殊格局（从格/专旺）：panju 采纳反转喜忌
    _sp = _PJ.build(_NS(yongshen={
        "candidates": ["土", "金"], "method": "从杀格",
        "special": {"name": "从杀格", "use_wx": ["土", "金"], "ji_wx": ["木", "火", "水"],
                    "chou_wx": [], "reason": "从杀"}
    }))
    check(_sp["use"] == ["土", "金"] and _sp["ji"] == ["木", "火", "水"] and _sp["disease"] is None,
          f"panju：特殊格局采纳反转用忌（得 use={_sp['use']}, ji={_sp['ji']}）")

def test_time_basis_and_relation_dedup():
    print("\n[9] 时辰口径一致 & 干支关系去重")
    from mingpan import relations as R
    # ① 两系统必须用同一个时辰：真太阳时跨了时辰界时，紫微命宫不得仍按钟表时辰定
    c = Chart(**FEMALE)                      # 03:00 → 真太阳时回落至丑时
    check(C.ZHI[c.ziwei.time_index % 12] == c.bazi.gz[3][1],
          "紫微取时辰 == 八字时柱地支（两系统同一时辰）")
    c_clock = Chart(ziwei_time="clock", **FEMALE)
    check(c_clock.ziwei.time_index != c.ziwei.time_index,
          "显式 --ziwei-clock 时才切回钟表时辰（开关有效）")
    # ② 关系去重按【柱位对】不按【地支对】：大运与原局同支造成的重复冲/合必须都列出
    rel = R.analyze_branches(["卯", "寅", "亥", "巳", "巳"],
                             label_map=["年", "月", "日", "时", "大运"])
    chong = rel["六冲"]
    check(len(chong) == 2 and
          {tuple(x["who"]) for x in chong} ==
          {("日·亥", "时·巳"), ("日·亥", "大运·巳")},
          "大运同支：二巳冲一亥两条都报（原局一条 + 大运一条）")


def test_calendar_epoch():
    """年界双口径：八字年柱按【立春】、紫微生年干支按【正月初一】。
    生的日子落在「立春之后、春节之前」时，两系统必分属两年 —— 各用各的，不混用。"""
    from datetime import datetime
    from mingpan.chart import Chart
    from mingpan import facts as F

    # ① 夹缝盘（虚构示例）1988-02-10：立春 02-04 已过，春节 02-17 未到
    c = Chart(datetime(1988, 2, 10, 12, 0), "男", longitude=120)
    cz = c.consistency()
    check(cz["year_epoch_diff"] is True, "年界：虚构夹缝盘应检出年界分歧")
    check(cz["bazi_four_pillars"][0] == "戊辰",
          f"年界：八字年柱＝戊辰（得 {cz['bazi_four_pillars'][0]}）")
    check(cz["ziwei_year"] == "丁卯", f"年界：紫微生年干支＝丁卯（得 {cz['ziwei_year']}）")
    check("立春" in cz["note"] and "正月初一" in cz["note"],
          "年界：note 须点明两种年界")
    # 两系统各取各的年干，互不污染
    check(c.ziwei.birth_year_gan == "丁",
          f"年界：紫微生年干＝丁（得 {c.ziwei.birth_year_gan}）")
    check(c.bazi.gz[0][0] == "戊", f"年界：八字年干＝戊（得 {c.bazi.gz[0][0]}）")

    # ② 事实层必须自带声明（不靠撰写者自己想起来）
    md = F.natal_facts(c)["markdown"]
    check("两系统年界不同" in md, "年界：L1 须输出分歧声明块")
    check("紫微生年干支" in md and "丁卯" in md, "年界：L1 须列出紫微生年干支")
    check("各说各的、不混用" in md, "年界：L1 须写明不混用")

    # ③ 无反例 1992-03-03（立春＝春节＝02-04）→ 不出声明块，但仍给紫微生年干支
    c2 = Chart(datetime(1992, 3, 3, 12, 0), "男", longitude=120)
    check(c2.consistency()["year_epoch_diff"] is False, "年界：1992-03-03 年界一致")
    md2 = F.natal_facts(c2)["markdown"]
    check("紫微生年干支" in md2, "年界：无反例也列出紫微生年干支")
    check("两系统年界不同" not in md2, "年界：无反例不得误报分歧")


def test_pdf_pipeline():
    """交付形态不变量：打印化 HTML 必定「全展开 + 注入打印样式」；PDF 转换器可探测。"""
    from mingpan import export as E
    html = ('<html><head><title>t</title></head><body>'
            '<details class="th"><summary>理论</summary><p>甲</p></details>'
            '<details class="th" open><summary>乙</summary><p>乙</p></details>'
            '</body></html>')
    out = E.prepare_print_html(html)
    # ① 所有 details 都被展开（PDF 里点不开，必须预先展开）
    heads = out.split("<details")[1:]
    check(len(heads) == 2 and all("open" in h.split(">")[0] for h in heads),
          "打印化：全部 <details> 被展开")
    # ② @page / 打印样式已注入，且只注入一次（可重复调用）
    check("@page" in out and out.count('id="mingpan-print"') == 1,
          "打印化：注入 @page 打印样式一次")
    twice = E.prepare_print_html(out)
    check(twice.count('id="mingpan-print"') == 1,
          "打印化：重复调用不叠加打印样式")
    # ③ 已展开的不会被二次改写（幂等）
    check(twice.count("<details") == out.count("<details"),
          "打印化：幂等")
    # ④ 能找到 Chrome（本机有 google-chrome-stable；找不到也不报错，仅提示）
    check(isinstance(E.find_chrome(), (str, type(None))),
          "PDF：find_chrome 可探测")


def test_document_structure_gate():
    """
    命书结构闸：开闭不平衡、以及「计数平衡但已嵌套」的 <details>，都必须被拦下。

    这一条是有来历的：漏写 `</details>` 不会报错，只会把后续章节层层嵌进去，
    每层多画一道左边框 ⇒ 成品 PDF 左右两侧出现一束竖向条纹、页数暴涨
    （实测删 8 个闭合：81 页→87 页，第 54 页起出现条纹）。
    """
    import tempfile
    from mingpan import export as E

    ok = ('<html><body>'
          '<details class="th" open><summary>甲</summary><p>一</p></details>'
          '<details class="th" open><summary>乙</summary><p>二</p></details>'
          '</body></html>')
    check(E.audit_html_structure(ok) == [], "结构闸：并列单层 details 通过")
    check(E.max_depth(ok, "details") == 1, "结构闸：max_depth 报 1")

    # ① 漏写闭合：开闭数不平衡
    missing = ok.replace("</details>", "", 1)
    probs = E.audit_html_structure(missing)
    check(any("开 2 / 闭 1" in p for p in probs), "结构闸：漏写 </details> 被拦下")

    # ② 开闭数相同、但闭合挪错位：计数平衡而结构已嵌套 → 只能靠深度拦
    nested = ('<html><body>'
              '<details class="th" open><summary>甲</summary><p>一</p>'
              '<details class="th" open><summary>乙</summary><p>二</p></details>'
              '</details></body></html>')
    check(E.max_depth(nested, "details") == 2, "结构闸：嵌套深度计数正确")
    check(E.audit_html_structure(nested) == ["<details> 最大嵌套深度 2（命书允许 1 层）"],
          "结构闸：计数平衡但嵌套，仍被深度拦下")

    # ③ 闸门在真出口上也生效：html_to_pdf 必须在启动 Chrome 之前就拒绝
    d = tempfile.mkdtemp()
    p = os.path.join(d, "broken.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(missing)
    try:
        E.html_to_pdf(p, chrome="/bin/true")       # chrome 参数只为跳过探测
        check(False, "结构闸：html_to_pdf 拒绝不平衡 HTML")
    except ValueError as e:
        check("结构自检未通过" in str(e), "结构闸：html_to_pdf 拒绝不平衡 HTML")


def test_pdf_stripe_gate():
    """
    成品扫描闸：竖条判据（**按列覆盖率**）＋ 端到端能检出「绕过 CLI」打出的条纹 PDF。

    ① 纯函数部分（不依赖外部工具）：
       - 某一列整列都是金 → 记 1 道；同一行里横着一串金段 → 记 0 道。
         后者是重要回归点：前身用「行内金段数」判，干净命书被误报 5 页
         （正文里的金色文字与表格线，一行就能凑出十几段），故锁死这条。
    ② 端到端部分（需 Chrome + pdftoppm + magick，缺任一就跳过并标注未验）：
       短路闸①后，用真的 `html_to_pdf` 打一份 6 层嵌套的 PDF，闸②必须检出。
    """
    import shutil as sh
    import tempfile
    from mingpan import export as E

    rows, band = 10, 12
    head = f"# ImageMagick pixel enumeration: {band},{rows},255,srgb"

    def txt_of(gold):
        out = [head]
        for y in range(rows):
            for x in range(band):
                c = E.GOLD if gold[y][x] else (255, 255, 255)
                out.append(f"{x},{y}: ({c[0]},{c[1]},{c[2]})  "
                           f"#{c[0]:02X}{c[1]:02X}{c[2]:02X}  srgb(...)")
        return "\n".join(out) + "\n"

    def blank():
        return [[False] * band for _ in range(rows)]

    # A) 两整列 ＋ 一列六成（够）＋ 一列仅一行（不够，cover=0.25 ⇒ 需 ≥2 行）⇒ 2 道
    g = blank()
    for y in range(rows):
        g[y][1] = g[y][2] = True
    for y in range(6):
        g[y][5] = True
    g[0][8] = True
    check(E._vertical_bars(txt_of(g), rows) == 2,
          "成品闸：按列覆盖计数（2 道；只占一行的那列不算）")

    # B) 只有一行横着一串金段 ⇒ 0 道（前身的误报来源）
    g2 = blank()
    for x in range(band):
        g2[0][x] = True
    check(E._vertical_bars(txt_of(g2), rows) == 0,
          "成品闸：单行横金段不算竖条（防误报回归）")

    # C) 端到端：绕过闸①打出来的嵌套 PDF，闸②必须查得出
    if not E.find_chrome() or not sh.which("pdftoppm") or not sh.which("magick"):
        print("   （跳过端到端一段：缺 Chrome/pdftoppm/magick ⇒ 成品闸未经外部验证）")
        return
    d = tempfile.mkdtemp()
    css = ('<style>details.th{border-left:4px solid #8A6D2F;padding-left:22px;'
           'border-right:1px solid #8A6D2F;padding-right:22px}</style>')
    # 6 层真嵌套，且在最里层塞满内容 —— 现实里的故障正是这样：嵌套是**累积**的，
    # 到后段「整页都在嵌套块里」，竖条贯穿整页高，才会被按列判据认出来。
    filler = "".join(f"<p>正文占位第 {i + 1} 行，撑住嵌套块的高度。</p>"
                     for i in range(40))
    body = ('<details class="th" open><summary>理论分析</summary><div class="thb">' * 6
            + filler + "</div></details>" * 6)
    p = os.path.join(d, "nested.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(f"<html><head><meta charset='utf-8'>{css}</head>"
                f"<body>{body}</body></html>")
    real = E.audit_html_structure
    E.audit_html_structure = lambda _h: []          # 短路闸①，模拟「有人绕过 cli」
    try:
        pdf = E.html_to_pdf(p, os.path.join(d, "nested.pdf"))
    finally:
        E.audit_html_structure = real
    r = E.audit_pdf_pages(pdf)
    check(r["max_bars"] >= 3 and r["stripe_pages"],
          "成品闸：绕过 cli 打出的 6 层嵌套 PDF 被检出")

    # D) 同样内容、只是单层 ⇒ 不该被误报
    ok = os.path.join(d, "ok.html")
    with open(ok, "w", encoding="utf-8") as f:
        f.write(f"<html><head><meta charset='utf-8'>{css}</head><body>"
                '<details class="th" open><summary>理论分析</summary>'
                f'<div class="thb">{filler}</div></details></body></html>')
    r2 = E.audit_pdf_pages(E.html_to_pdf(ok, os.path.join(d, "ok.pdf")))
    check(r2["stripe_pages"] == [] and r2["max_bars"] <= 2,
          "成品闸：同等内容的单层文件不被误报")


def test_career():
    """择业落点不变量：三链取证、可追溯、去重、「病」只随病药法出现。"""
    from mingpan import careers as CR
    from mingpan.chart import Chart

    # ① 病药法盘（示例盘 1988-08-08，乙木日主·财多身弱）—— 病必须成立且进忌路
    c = Chart(datetime(1988, 8, 8, 8, 8), "男", longitude=120)
    adv = CR.career_advice(c)
    i = adv["input"]
    check(i["use_wx"] == c.bazi.yongshen["candidates"],
          "择业：用神五行与八字取用一致（同源）")
    check(i["method"] == "病药" and i["dominant"] == "土",
          f"择业：病药法盘病＝土（得 {i['method']}/{i['dominant']}）")
    check(all(r["rank"] == "主路" for r in adv["industries"]
              if r["wx"] in i["use_wx"]),
          "择业：每个用神五行都进「主路」")
    check(any(a["wx"] == i["dominant"] and a["why"] == "病"
              for a in adv["avoid"]),
          "择业：病五行出现在忌路")
    # ② 十神链按强度降序，且十神↔五行映射与八字同一套关系
    vals = [g["value"] for g in adv["gods"]]
    check(vals == sorted(vals, reverse=True), "择业：十神按强度降序")
    check(set(i["wx2god"].values()) == {"印", "比劫", "食伤", "财", "官杀"},
          "择业：十神↔五行映射完整（印/比劫/食伤/财/官杀）")
    # ③ 候选清单：非空、字段齐、方向不重复、必有首选
    dirs = [x["方向"] for x in adv["candidates"]]
    check(len(dirs) == len(set(dirs)), "择业：候选方向去重")
    check(all({"方向", "匹配", "why", "示例"} <= set(x) for x in adv["candidates"]),
          "择业：候选条目字段齐")
    check(any(x["匹配"] == "首选" for x in adv["candidates"]), "择业：至少一条首选")
    # ④ 宫星链取证非空（官禄/命/迁移至少命中一个）
    check(len(adv["mode"]["evidence"]) >= 2, "择业：宫星链有取证")
    # ⑤ 忌路必有说明，且不含用神五行
    check(all(a["wx"] not in i["use_wx"] for a in adv["avoid"]),
          "择业：忌路不与用神重叠（去重生效）")
    # ⑥ 渲染 markdown 结构完整
    md = CR.render_markdown(adv)
    for sec in ("一、五行链", "二、十神链", "三、宫星链", "四、候选清单", "五、忌路"):
        check(sec in md, f"择业：markdown 含「{sec}」")
    check("不下吉凶断语" in md or "非吉凶判词" in md, "择业：markdown 带声明")

    # ⑦ 扶抑法盘（示例 A）—— 不得把 dominant 当作「病」
    c2 = Chart(datetime(1992, 3, 3, 12, 0), "男", longitude=120)
    adv2 = CR.career_advice(c2)
    if c2.bazi.yongshen["method"] != "病药":
        check(adv2["input"]["dominant"] is None,
              "择业：非病药法盘不报「病」")
        check(not any(a["why"] == "病" for a in adv2["avoid"]),
              "择业：非病药法盘的忌路不含「病」")
        # 定案丙后：扶抑盘**也有**忌路（＝克药者），why＝「伤药·克用神」
        check(adv2["input"]["ji"] and adv2["avoid"],
              "择业：扶抑盘忌集非空（克药者）")
        check(all(a["why"] == "伤药·克用神" for a in adv2["avoid"]),
              "择业：扶抑盘忌路 why＝伤药·克用神")
        check(not (set(adv2["input"]["ji"]) & set(adv2["input"]["use_wx"])),
              "择业：扶抑盘忌集不含用神（药永不入忌）")


def test_places():
    """出生地 → 经度 → 真太阳时：地点表、解析、经度修正与跨时辰。"""
    from mingpan import places as PL
    from mingpan import facts as F

    # ① 表规模与省级覆盖
    check(len(PL.PLACES) >= 300, f"地点表不少于 300 条（得 {len(PL.PLACES)}）")
    for p in ("北京", "上海", "广州", "成都", "乌鲁木齐", "拉萨", "银川", "台北",
              "香港", "澳门"):
        check(p in PL.PLACES, f"地点表含「{p}」")
    check(len(PL.BY_PROVINCE) >= 30, f"覆盖省级行政区不少于 30（得 {len(PL.BY_PROVINCE)}）")
    for prov in ("河北", "山西", "辽宁", "江苏", "广东", "四川", "云南", "宁夏",
                 "新疆", "西藏", "中国台湾", "中国香港", "中国澳门"):
        check(prov in PL.BY_PROVINCE, f"覆盖省级「{prov}」")

    # ② 解析：精确 / 别名 / 省级近似 / 去后缀 / 包含匹配 / 失败
    r = PL.resolve("银川")
    check(r["ok"] and abs(r["lon"] - 106.23) < 0.05 and not r["approximate"],
          f"解析：银川→106.23°E 精确（得 {r['lon']} 近似={r['approximate']}）")
    r = PL.resolve("宁夏")
    check(r["ok"] and r["approximate"] and r["name"] == "银川",
          "解析：省级「宁夏」→ 按省会银川近似并标记")
    r = PL.resolve("宁夏回族自治区石嘴山市")
    check(r["ok"] and r["name"] == "石嘴山", f"解析：全称串→石嘴山（得 {r['name']}）")
    r = PL.resolve("大武口")
    check(r["ok"] and r["name"] == "石嘴山", f"解析：别名「大武口」→石嘴山（得 {r['name']}）")
    r = PL.resolve("贺兰")
    check(r["ok"] and abs(r["lon"] - 106.35) < 0.05, "解析：贺兰县（不误判为省会）")
    r = PL.resolve("火星")
    check(not r["ok"], "解析：不存在的出生地应失败（不硬凑）")
    check(PL.resolve("")["ok"] is False, "解析：空输入应失败")

    # ③ 地点表不越界：全部在中国经度范围内
    bad = [n for n, v in PL.PLACES.items() if not (73.0 <= v["lon"] <= 136.0)]
    check(not bad, f"地点表经度全在 73–136°E 内（越界：{bad[:3]}）")

    # ④ 经度修正必须真的改变真太阳时（示例盘，非真实生辰）
    base = Chart(datetime(1992, 3, 3, 12, 0), "男", longitude=120.0)
    west = Chart(datetime(1992, 3, 3, 12, 0), "男", longitude=106.23)
    d_min = (base.bazi.true_solar_dt - west.bazi.true_solar_dt).total_seconds() / 60.0
    check(abs(d_min - 55.08) < 0.2,
          f"经度修正：120°E 与 106.23°E 的真太阳时差 ≈55.08 分（得 {d_min:.2f}）")

    # ⑤ ★ 跨时辰：同一个钟表 12:00，在银川是巳时、在 120°E 是午时
    check(west.bazi.gz[3] != base.bazi.gz[3],
          f"跨时辰：12:00 银川时柱 {west.bazi.gz[3]} ≠ 120°E 时柱 {base.bazi.gz[3]}")
    check(C.hour_to_time_index(west.bazi.true_solar_dt.hour) == 5,   # 巳
          f"跨时辰：银川真太阳时落巳时（得 {west.bazi.true_solar_dt:%H:%M}）")
    check(C.hour_to_time_index(base.bazi.true_solar_dt.hour) == 6,   # 午
          f"跨时辰：120°E 真太阳时落午时（得 {base.bazi.true_solar_dt:%H:%M}）")

    # ⑥ 两系统时辰仍须一致（真太阳时口径下）
    check(west.bazi.gz[3] == west.ziwei.chart.chinese_date.split()[3],
          "跨时辰：紫微时柱与八字时柱仍同源（同一真太阳时）")

    # ⑦ geo() 字段与「是否用了默认经度」的标记
    g = base.geo()
    for k in ("place", "longitude", "source", "is_default", "lon_offset_min",
              "equation_of_time_min", "total_min", "true_solar",
              "hour_shifted", "day_shifted"):
        check(k in g, f"geo()：含字段 {k}")
    check(g["is_default"] is True and g["source"] == "default",
          "geo()：构造时未指定来源 → is_default=True")
    c2 = Chart(datetime(1992, 3, 3, 12, 0), "男", longitude=106.23,
               place="银川", longitude_source="place")
    check(c2.geo()["is_default"] is False and c2.geo()["place"] == "银川",
          "geo()：给了出生地 → is_default=False 且带地名")
    check(c2.geo()["hour_shifted"] is True, "geo()：跨时辰标记为 True")
    check(g["hour_shifted"] is False, "geo()：未跨时辰标记为 False")

    # ⑧ 事实表必须自带出生地与「未提供」警示（不靠撰写者记）
    md_place = F.natal_facts(c2)["markdown"]
    check("出生地：**银川**" in md_place, "L1：显示出生地名")
    check("106.23°E" in md_place, "L1：显示经度")
    check("真太阳时改变了时辰" in md_place, "L1：跨时辰须显式声明")
    check("未提供出生地（重要）" not in md_place, "L1：已给地点 → 不出「未提供」警示")
    md_def = F.natal_facts(base)["markdown"]
    check("未提供出生地（重要）" in md_def, "L1：未给地点 → 必出警示块")
    check("偏离 120°E 超过 1°" in md_def, "L1：警示须写明风险量级")

    # ⑨ 关闭真太阳时时不得静默——事实表须留痕
    off = Chart(datetime(1992, 3, 3, 12, 0), "男", use_true_solar=False)
    md_off = F.natal_facts(off)["markdown"]
    check("未启用真太阳时校正" in md_off, "L1：关闭真太阳时必须留痕")
    check(off.bazi.true_solar_dt == off.bazi.clock_dt,
          "关闭真太阳时：真太阳时＝钟表时")


def test_geju():
    """子平格局法：取格/成败/相神/用神真假/层次 —— 结构 · 出处 · 隔离 · 无分数。

    只用两枚脱敏示例盘（1992-03-03 / 1988-08-08），不引入任何真实生辰。
    """
    import json
    from mingpan import geju as G

    ALLOWED = {"正官格", "七杀格", "正财格", "偏财格", "正印格", "偏印格",
               "食神格", "伤官格", "建禄格", "月劫格", "不成格"}
    DANG = {"上格", "中格", "下格", "破格", "不成格"}

    # ① 月令类型映射（纯规则）
    check(G._month_type("酉") == "四仲月" and G._month_type("子") == "四仲月",
          "格局：四仲月映射")
    check(G._month_type("寅") == "四孟月" and G._month_type("亥") == "四孟月",
          "格局：四孟月映射")
    check(G._month_type("辰") == "四库月" and G._month_type("戌") == "四库月",
          "格局：四库月映射")

    # ② 根气（纯函数）：正根 / 无根 / 根被冲 → 假
    r = G._root_info("木", ["寅", "酉"])
    check(r["has"] and r["kind"] == "本气" and r["branch"] == "寅" and not r["chong"],
          f"格局：木通根寅（得 {r}）")
    check(not G._root_info("金", ["卯", "午"])["has"], "格局：地支无金 → 无根")
    r2 = G._root_info("木", ["卯", "酉"])
    check(r2["has"] and r2["chong"], "格局：卯酉相冲 → 根受破（判假）")

    # ③ 示例盘 A（1992-03-03，戊寅·寅月）：取格与结构
    c = Chart(**MALE)
    ysz_before = json.dumps(c.bazi.yongshen, ensure_ascii=False, sort_keys=True)
    res = G.analyze(c)
    check(set(res) == {"格", "成败", "相神", "用神真假", "层次", "出处"},
          f"格局：顶层键集固定（得 {sorted(res)}）")
    g, ch = res["格"], res["成败"]
    check(set(g) == {"name", "月令", "月令类型", "取格依据", "透干", "例外"},
          "格局：格字段齐")
    check(g["月令"] == "寅" and g["月令类型"] == "四孟月",
          f"格局：示例A 月令寅·四孟月（得 {g['月令']}/{g['月令类型']}）")
    check(g["name"] in ALLOWED, f"格局：格名在允许集内（得 {g['name']}）")
    check(ch["verdict"] in {"成格", "破格", "成中带损", "败中有救", "不成格"},
          "格局：成败 verdict 合法")
    check(set(res["层次"]) == {"档", "六维"} and res["层次"]["档"] in DANG,
          "格局：层次只出档位")
    check(set(res["层次"]["六维"]) == {"月令真神得用", "相神有情有力", "清浊",
                                       "有病有药", "损益得当", "调候"},
          "格局：层次六维齐备")
    check(set(res["相神"]) == {"十神", "位置", "有力", "受破"}, "格局：相神字段齐")
    check(set(res["用神真假"]) == {"真", "根", "根受破", "说明"}, "格局：用神真假字段齐")

    # ④ 破格/救应条目：字段齐、带实况与原文；出处皆标篇名
    for x in ch["破格"] + ch["救应"]:
        check(set(x) == {"项", "实况", "原文"} and bool(x["原文"]) and bool(x["实况"]),
              f"格局：破/救条目带实况与原文（{x.get('项')}）")
    check(all(v.startswith("《") and v.endswith("》") for v in res["出处"].values()),
          "格局：出处皆为篇名（书名号）")
    check(all("子平真诠" in v for k, v in res["出处"].items() if k != "调候"),
          "格局：除调候（《穷通宝鉴》）外，出处皆标《子平真诠》篇名")
    check(res["出处"]["成败"] == "《子平真诠·论用神成败救应》", "格局：成败出处正确")
    check(res["出处"]["相神"] == "《子平真诠·论相神紧要》", "格局：相神出处正确")
    check(res["出处"]["层次"] == "《子平真诠·论用神格局高低》", "格局：层次出处正确")

    # ⑤ 无分数、无断语；且 analyze 不读不写 bazi.yongshen（同名异实隔离）
    blob = json.dumps(res, ensure_ascii=False)
    for k in ("score", "评分", "分"):
        check(k not in blob, f"格局：结果不含「{k}」")
    check(not any(ch2.isdigit() for ch2 in res["层次"]["档"]), "格局：档位不含数字")
    check("yongshen" not in blob, "格局：结果不含 yongshen（两套用神不混）")
    check(json.dumps(c.bazi.yongshen, ensure_ascii=False, sort_keys=True) == ysz_before,
          "格局：analyze 不改动 bazi.yongshen")
    md = G.render_markdown(res)
    for sec in ("一、取格", "二、成败", "三、相神", "四、用神真假", "五、层次"):
        check(f"### {sec}" in md, f"格局：markdown 含「{sec}」")
    check("不含吉凶断语" in md and "不含分数" in md, "格局：markdown 带免责声明")
    check("《子平真诠" in md, "格局：markdown 带篇名出处")

    # ⑥ 幂等（同盘两次结果一致）
    check(G.analyze(Chart(**MALE)) == res, "格局：同盘可复算（幂等）")

    # ⑦ 示例盘 A：七杀格逢财无制 → 破格（如实保留，不调规则迁就好看）
    terms = {x["项"] for x in ch["破格"]}
    check(g["name"] == "七杀格" and "七煞逢财无制" in terms and ch["verdict"] == "破格",
          f"格局：示例A 七杀逢财无制 → 破格（得 {g['name']}/{terms}/{ch['verdict']}）")

    # ⑧ 示例盘 B（1988-08-08，乙未·申月）：正官格·成格·上格，正财为相
    rb = G.analyze(Chart(**MONTH_DIFF))
    check(rb["格"]["name"] == "正官格", f"格局：示例B 正官格（得 {rb['格']['name']}）")
    check(rb["格"]["月令"] == "申" and rb["格"]["透干"] is True, "格局：示例B 申月透干")
    check(rb["成败"]["verdict"] == "成格", f"格局：示例B 成格（得 {rb['成败']['verdict']}）")
    check(rb["相神"]["十神"] == "正财", f"格局：示例B 相神正财（得 {rb['相神']['十神']}）")
    check(rb["用神真假"]["真"] is True and rb["层次"]["档"] == "上格",
          "格局：示例B 真神得用 → 上格")


def test_geju_edges():
    """子平格局法·边界与出处纪律（回归锁）。

    ① 阴干「月劫」——《论建禄月劫》「禄即是劫」：月令本气对日主为劫财即月劫。
       旧版只查阳干《YANGREN_BY_GAN》，故漏判阴干帝旺月；此处锁死四个阴干盘。
    ② 反例不误伤——阴干禄月（乙卯）仍建禄；阳干禄月（庚辰男·辛日酉月）仍建禄。
    ③ 出处纪律——加引号的直引必须真实存在：已删去两条核不到出处的伪引，
       渲染输出里不得再出现；伤官救应改用今拟判据表述。
    ④ 取格回归——多枚（虚构脱敏）盘，格名写死，防将来改坏。

    ★ 说明：任务原拟以某组真实生辰六盘做回归，但本仓 `.gitignore` 明令
      「含真实生辰，属私有数据，绝不入库」。故此处改用**虚构脱敏盘**覆盖同类
      月令（四库/四仲/四孟）；六盘的改前/改后一致性另在提交说明中一次性核对。
    """
    from mingpan import geju as G

    def ge(dt, gender="男", lon=120.0):
        return G.analyze(Chart(dt, gender, longitude=lon))

    # ① 阴干帝旺（劫财）月 → 月劫格（旧版漏判的四个）
    for lab, args, want in [
        ("乙日寅月", (1990, 2, 9, 5, 30), "月劫格"),
        ("丁日巳月", (1990, 5, 12, 12, 0), "月劫格"),
        ("辛日申月", (1990, 8, 14, 12, 0), "月劫格"),
        ("癸日亥月", (1990, 11, 14, 12, 0), "月劫格"),
    ]:
        r = ge(datetime(*args))
        check(r["格"]["name"] == want and r["格"]["例外"] == "月劫",
              f"格局边界：{lab} → {want}（得 {r['格']['name']}）")

    # ② 反例：不得误伤阴干禄月 / 阳干禄月
    r = ge(datetime(1990, 3, 11, 12, 0))               # 乙日卯月
    check(r["格"]["name"] == "建禄格" and r["格"]["例外"] == "建禄",
          f"格局边界：乙日卯月（反例）仍建禄格（得 {r['格']['name']}）")
    rq = G.analyze(Chart(datetime(1990, 9, 13, 12, 0), "男",
                         longitude=120.0))              # 辛日·酉月（禄）
    check(rq["格"]["name"] == "建禄格",
          f"格局边界：辛日酉月（禄月反例）仍建禄格（得 {rq['格']['name']}）")

    # ③ 伪引清零：两条核不到出处的直引，渲染输出里不得出现
    for kw in (MALE, MONTH_DIFF):
        md = G.render_markdown(G.analyze(Chart(**kw)))
        check("真假之辨" not in md, "格局边界：伪引「真假之辨」已清除")
        check("去财存印" not in md, "格局边界：伪引「去财存印」已清除")
    rs = ge(datetime(1990, 3, 8, 12, 0))               # 伤官格 · 印制伤救应
    check(rs["格"]["name"] == "伤官格" and bool(rs["成败"]["救应"]),
          f"格局边界：伤官格含救应盘成立（{rs['格']['name']}）")
    md_s = G.render_markdown(rs)
    check("去财存印" not in md_s, "格局边界：伤官救应渲染不含伪引")
    check("伤官用印以制伤护官" in md_s, "格局边界：伤官救应改用今拟判据表述")

    # ④ 取格回归：格名写死（覆盖四库/四仲/四孟；含帝旺、禄、伤官、印、杀、官）
    REG = [
        ("乙日寅月·帝旺", (1990, 2, 9, 5, 30), "月劫格"),
        ("丁日巳月·帝旺", (1990, 5, 12, 12, 0), "月劫格"),
        ("辛日申月·帝旺", (1990, 8, 14, 12, 0), "月劫格"),
        ("癸日亥月·帝旺", (1990, 11, 14, 12, 0), "月劫格"),
        ("乙日卯月·禄", (1990, 3, 11, 12, 0), "建禄格"),
        ("壬日卯月", (1990, 3, 8, 12, 0), "伤官格"),
        ("辛日寅月", (1990, 2, 5, 10, 0), "正印格"),
        ("丁日辰月", (1990, 4, 12, 10, 0), "偏印格"),
    ]
    for lab, args, want in REG:
        got = ge(datetime(*args))["格"]["name"]
        check(got == want, f"格局回归：{lab} → {want}（得 {got}）")
    check(G.analyze(Chart(**MALE))["格"]["name"] == "七杀格",
          "格局回归：示例男命·寅月 七杀格")
    check(G.analyze(Chart(**MONTH_DIFF))["格"]["name"] == "正官格",
          "格局回归：月柱差异盘·申月 正官格")


def test_events():
    """干支关系柱级事件（WO4）：检测器正反例 · 出处纪律 · **不进评分红线锁**。

    期望值由四柱手工推演（示例男命 壬申 壬寅 戊寅 戊午）：
      双冲＝天克地冲（甲申年 vs 日柱戊寅）；双合＝天合地合（丁亥年 vs 月柱壬寅）；
      柱级伏吟＝干支全同（壬寅年＝月柱）；墓库冲开（库盘 乙丑年柱，辛未年冲开）；
      拱＝流年支＋原局支成三合两翼缺中神（辰年＋申拱子）；夹＝隔一位夹中间（戌年＋申夹酉）。
    """
    from mingpan import events as EV

    c = Chart(**MALE)
    check(c.bazi.gz == ["壬申", "壬寅", "戊寅", "戊午"], "事件：示例男命四柱（前置）")

    def types(evs):
        return [e["type"] for e in evs]

    # ── 双冲（天克地冲）──────────────────────────────────────
    ev04 = EV.year_events(c, 2004)                       # 甲申 vs 日柱戊寅：甲克戊∧申冲寅
    sc04 = [e for e in ev04 if e["type"] == "双冲"]
    check(len(sc04) == 1 and sc04[0]["pillars"] == ["流年·甲申", "原局日柱·戊寅"],
          f"事件：2004 甲申 双冲日柱恰一条（得 {[(e['pillars']) for e in sc04]}）")
    check(all("壬申" not in p and "壬寅" not in p for e in sc04 for p in e["pillars"]),
          "事件：2004 不误报他柱双冲（壬壬无克）")
    ev22 = EV.year_events(c, 2022)                       # 壬寅：克对与冲对不重合 → 无双冲
    check("双冲" not in types(ev22), f"事件：2022 壬寅 无双冲（反例，得 {types(ev22)}）")

    # ── 双合（天合地合）──────────────────────────────────────
    ev07 = EV.year_events(c, 2007)                       # 丁亥 vs 月柱壬寅：丁壬合∧亥寅合
    sh07 = [e for e in ev07 if e["type"] == "双合"]
    check(len(sh07) == 1 and sh07[0]["pillars"] == ["流年·丁亥", "原局月柱·壬寅"],
          f"事件：2007 丁亥 双合月柱恰一条（得 {[(e['pillars']) for e in sh07]}）")
    check("双合" not in types(ev04), "事件：2004 无双合（反例）")

    # ── 柱级伏吟 ────────────────────────────────────────────
    fu22 = [e for e in ev22 if e["type"] == "伏吟"]
    check(len(fu22) == 1 and fu22[0]["pillars"] == ["流年·壬寅", "原局月柱·壬寅"],
          f"事件：2022 壬寅 柱级伏吟月柱（得 {[(e['pillars']) for e in fu22]}）")
    check("伏吟" not in types(ev07), "事件：2007 无伏吟（反例）")

    # ── 墓库冲开（确定性库盘：1986-01-15 ⇒ 乙丑 己丑 己未 庚午）──
    ku = None
    for yy in range(1986, 2001):
        for mm in range(1, 13):
            try:
                c2 = Chart(datetime(yy, mm, 15, 12, 0), "男")
            except Exception:
                continue
            for i, z in enumerate(c2.bazi.zhi):
                if z in EV.MU_KU:
                    ku = (c2, z, c2.bazi.labels[i])
                    break
            if ku:
                break
        if ku:
            break
    c2, kz, klb = ku
    target = C.ZHI[(C.zi(kz) + 6) % 12]
    y_ku = next(y for y in range(1985, 2045) if (y - 1984) % 12 == C.zi(target))
    evku = [e for e in EV.year_events(c2, y_ku) if e["type"] == "墓库冲开"]
    check(len(evku) >= 1 and all(EV.MU_KU[kz] in e["fact"] for e in evku),
          f"事件：{y_ku}（流年支{target}）冲开原局{klb}支{kz}＝{EV.MU_KU[kz]}"
          f"（得 {[(e['fact']) for e in evku]}）")
    check(all(p.startswith("原局") for e in evku for p in e["pillars"][1:]),
          "事件：墓库冲开柱位带原局柱标")
    check("墓库冲开" not in types(ev04) and "墓库冲开" not in types(ev07),
          "事件：无库之盘（示例男命）不报墓库冲开（反例）")

    # ── 拱（流年支＋原局支成三合两翼、缺中神）─────────────────
    ev88 = EV.year_events(c, 1988)                       # 辰年＋原局年支申 → 拱子（水）
    g88 = [e for e in ev88 if e["type"] == "拱"]
    check(len(g88) == 1 and "拱出子" in g88[0]["fact"] and "年支申" in g88[0]["fact"],
          f"事件：1988 辰年＋申 拱子恰一条（得 {[(e['fact']) for e in g88]}）")
    check("拱" not in types(ev22), "事件：2022 寅＋午缺的是翼不是中神 → 不报拱（反例）")

    # ── 夹（隔一位夹中间支；中间支须不现）─────────────────────
    ev18 = EV.year_events(c, 2018)                       # 戌年＋年支申 → 夹酉
    j18 = [e for e in ev18 if e["type"] == "夹"]
    check(len(j18) == 1 and "夹出酉" in j18[0]["fact"],
          f"事件：2018 戌年＋申 夹酉恰一条（得 {[(e['fact']) for e in j18]}）")
    check("夹" not in types(EV.year_events(c, 1993)), "事件：1993 癸酉 零事件（反例）")
    check(len(EV.year_events(c, 1993)) == 0, "事件：1993 确无任何柱级事件")

    # ── 出处与置信纪律 ───────────────────────────────────────
    all_evs = ev88 + ev04 + ev07 + ev18 + ev22 + EV.year_events(c2, y_ku)
    check(all(set(e) == {"type", "pillars", "fact", "tag", "source", "confidence"}
              for e in all_evs), "事件：字典六键固定（含 source/confidence）")
    check(all(e["confidence"] == "统计性规则" for e in all_evs), "事件：confidence 全为统计性规则")
    check(all(e["source"].startswith("《") or e["source"] == "传统通法" for e in all_evs),
          "事件：source 皆为篇目或传统通法")
    check(all(EV.DISCLAIMER in e["tag"] for e in all_evs), "事件：标签带固定免责尾注")

    # ── facts 接线：L3 单年小节＋区间速览「事件」列 ───────────
    from mingpan import facts as F
    yd = F.year_facts(c, 2004)
    check("干支关系事件" in yd["markdown"] and "双冲" in yd["markdown"],
          "L3 单年：含「干支关系事件」小节且列出双冲")
    yd0 = F.year_facts(c, 1993)
    check("本年无柱级事件命中" in yd0["markdown"], "L3 单年：无命中年出占位行")
    yr = F.years_facts(c, 2003, 2005, per_year_sections=False)
    check("| 事件 |" in yr["markdown"], "L3 区间：速览表含「事件」列")
    check("双冲1" in yr["markdown"], "L3 区间：2004 行计 双冲1")

    # ── 事件层只进事实表，不进任何数值读数 ──
    #   ★ 2026-10-19：原「红线锁」拿 score_chart 的 sha1 当锁——评分路线已整体废弃，
    #   这把锁随之作废（留着的唯一作用是把死代码锁住）。现只守事实层一侧：
    #   事件必须出现在 L3 正文里，且事实表里不许冒出百分制读数。
    _md_ev = F.years_facts(c, 2003, 2005, per_year_sections=False)["markdown"]
    check("双冲" in _md_ev, "事件：双冲进入 L3 事实表正文")
    check(not any(k in _md_ev for k in ("结构分", "波动指数", "评分")),
          "事件：事实表不含百分制读数")

    # ── v2 新增：大运事件与岁运事件 ──
    sy26 = EV.suiyun_events(c, 2026)     # 2026 丙午与大运丙午岁运并临（伏吟）
    check(any(e["type"] == "伏吟" for e in sy26), "事件：岁运同柱检出岁运伏吟")
    dy_evs = EV.dayun_events(c, "甲申")
    check(any(e["type"] == "双冲" for e in dy_evs), "事件：dayun_events 可检出大运双冲日柱")


def test_outcome():
    """准头台账（WO7）：--add → --stats roundtrip。

    全程用 `.tmp/outcomes_selftest` 临时目录，**不碰真实 references/outcomes/**。
    """
    import json as _json
    import shutil
    import subprocess

    tmpd = os.path.abspath(os.path.join(HERE, "..", ".tmp", "outcomes_selftest"))
    shutil.rmtree(tmpd, ignore_errors=True)
    cli = os.path.abspath(os.path.join(HERE, "..", "cli.py"))

    def run(*args):
        return subprocess.run([sys.executable, cli, "outcome", "--dir", tmpd, *args],
                              capture_output=True, text=True)

    r0 = run("--stats")
    check("暂无记录" in r0.stdout, "outcome：空目录 stats 出占位提示")

    r1 = run("--add", "--chart-ref", "壬申年男命_自测", "--layer", "盲验铁断",
             "--item", "测试断语A", "--verdict", "准", "--predicted-year", "2026",
             "--note", "自测", "--verified-at", "2026-10-08")
    check("已入册" in r1.stdout, "outcome：--chart-ref 身份可入册")
    r2 = run("--add", "--chart-ref", "壬申年男命_自测", "--layer", "盲验铁断",
             "--item", "测试断语B", "--verdict", "不准", "--predicted-year", "2026",
             "--verified-at", "2026-10-08")
    check("已入册" in r2.stdout and "_02.json" in r2.stdout,
          "outcome：同盘同日第二条序号递增（_02）")
    r3 = run("--add", "--date", "1992-03-03", "--time", "12:00", "--gender", "男",
             "--layer", "流年逐年", "--item", "测试断语C", "--verdict", "未到应期",
             "--predicted-year", "2030", "--verified-at", "2026-10-08")
    check("已入册" in r3.stdout, "outcome：--date/--time 身份可入册")

    files = sorted(fn for fn in os.listdir(tmpd) if fn.endswith(".json"))
    check(len(files) == 3, f"outcome：临时目录恰 3 个 JSON（得 {len(files)}）")
    rec = _json.load(open(os.path.join(tmpd, files[0]), encoding="utf-8"))
    check(set(rec) == {"chart", "book", "layer", "item", "predicted_year",
                       "verdict", "verified_at", "note"}, "outcome：记录八键固定（WO7 格式）")

    rs = run("--stats")
    check("共 3 条" in rs.stdout, "outcome：stats 总数正确")
    check("准 1" in rs.stdout and "不准 1" in rs.stdout and "未到应期 1" in rs.stdout,
          "outcome：stats verdict 分布正确")
    check("盲验铁断：2 条" in rs.stdout and "流年逐年：1 条" in rs.stdout,
          "outcome：stats 按 layer 分组")
    check("1/2" in rs.stdout, "outcome：盲验铁断准头率 1/2")

    r4 = run("--add", "--chart-ref", "x", "--layer", "乱写", "--item", "y",
             "--verdict", "准", "--verified-at", "2026-10-08")
    check(r4.returncode != 0 and "--layer 必须是" in r4.stdout, "outcome：非法 layer 被拒")
    r5 = run("--add", "--chart-ref", "x", "--layer", "盲验铁断", "--item", "y",
             "--verdict", "差不多", "--verified-at", "2026-10-08")
    check(r5.returncode != 0 and "--verdict 必须是" in r5.stdout, "outcome：非法 verdict 被拒")

    shutil.rmtree(tmpd, ignore_errors=True)


def test_timeline_harvest():
    """年谱收割（WO9）：干支↔公历换算 · 极性词表 · 统一账本。

    ★ 2026-10-19 缩编：原测试覆盖两个脚本——`harvest_life_events.py`（收割年谱锚点）
    与 `timeline_audit.py`（对照仪器）。后者测的是「引擎逐年评分能否区分已知好年/坏年」，
    评分路线既已整体废弃，`timeline_audit.py` 随之删除，其全部用例一并移除。
    `harvest_life_events.py` 保留（纯文本收割，不读任何数值读数）——但它跑的是
    **真实大赛年谱**（`references/exams/`，含真实生辰，不入库），本机无数据时直接跳过，
    不假装通过。
    """
    import harvest_life_events as H

    # ── 干支 → 公历（60 甲子换算与消歧；1894 与 1954 同为甲午）──
    check(H.gz_to_year("甲午", 1890, 1900) == 1894, "timeline: 甲午(界1890–1900)→1894")
    check(H.gz_to_year("甲午", 1950, 1960) == 1954, "timeline: 甲午(界1950–1960)→1954")
    check(H.gz_to_year("甲午", 1890, 1960) is None, "timeline: 甲午宽界双解→消歧失败")
    check(H.gz_to_year("己巳", 1985, 1992) == 1989, "timeline: 己巳(界1985–1992)→1989")
    check(H.gz_to_year("甲子", 1980, 1990) == 1984, "timeline: 甲子→1984")
    # 虚岁换算
    check(H.age_to_year(1970, 52) == 2021, "timeline: 虚岁公式 出生年+年龄−1")

    # ── 极性词表（凶/吉/neutral 各≥2例＋mixed＋再婚语境防污染）──
    check(H.polarity_of("需开刀手术住院三个月") == "凶", "timeline: 极性-手术→凶")
    check(H.polarity_of("查出癌症晚期") == "凶", "timeline: 极性-重病→凶")
    check(H.polarity_of("结婚并于次年生子") == "吉", "timeline: 极性-婚育→吉")
    check(H.polarity_of("升职加薪") == "吉", "timeline: 极性-升职→吉")
    check(H.polarity_of("再婚") == "neutral", "timeline: 极性-再婚不入吉凶（语境歧义）")

    # ── 统一账本：行与事件分开计，neutral 不过滤 ──
    L_fix = [
        {"year": 2018, "polarity": "吉", "qid": 1, "age_derived": False,
         "domain": "事业", "time_precision": "exact_year", "event_id": "A"},
        {"year": 2019, "polarity": "neutral", "qid": 2, "age_derived": False,
         "domain": "事业", "time_precision": "exact_year", "event_id": "B"},
        {"year": 2002, "polarity": "凶", "qid": 3, "age_derived": False,
         "domain": "六亲", "time_precision": "year_window", "event_id": "C"},
        {"year": 2003, "polarity": "凶", "qid": 3, "age_derived": False,
         "domain": "六亲", "time_precision": "year_window", "event_id": "C"},
        {"year": 2020, "polarity": "mixed", "qid": 5, "age_derived": False,
         "domain": "事业", "time_precision": "unknown", "event_id": "E"},
    ]
    led = H.anchor_ledger(L_fix)
    check(led["rows"] == 5 and led["events"] == 4, "账本：全量行数/事件数")
    check(led["strict_rows"] == 1 and led["strict_events"] == 1,
          "账本：严格候选＝exact×吉凶")
    check([w["event_id"] for w in led["windows_labeled"]] == ["C"],
          "账本：诊断层只含有吉凶标签的窗口事件（neutral 窗口不入诊断）")


def test_shensha_full_and_palace_geom():
    """神煞全谱（2026-10-20）· 紫微宫位几何 · 八字流年天干层。

    ★ 立此测试的原因：应期题需要「流年 × 原局 × 大运」三层关系，
      而 2026-10-20 前地支层虽有大运支、天干层整层缺失（岁运天干五合/相冲/
      相克算不出）；神煞也只起 7 类。本测试锁起法与几何的正确性。
    """
    from mingpan import relations as R, constants as C
    # ── 神煞起法抽查（口诀级） ──
    ss = R.shensha_of("子", "甲")
    check(ss["驿马"] == "寅", "神煞：申子辰马在寅")
    check(ss["桃花"] == "酉", "神煞：申子辰桃花在酉")
    check(ss["华盖"] == "辰", "神煞：申子辰华盖在辰")
    check(R.shensha_of("午", "丙")["灾煞"] == "子",
          "神煞：灾煞＝将星相冲（寅午戌将星在午→灾煞在子）")
    check(ss["红鸾"] == "卯" and ss["天喜"] == "酉", "神煞：子年红鸾卯/天喜酉")
    check(R.shensha_of("寅", "甲")["孤辰"] == "巳"
          and R.shensha_of("寅", "甲")["寡宿"] == "丑",
          "神煞：寅卯辰孤辰巳/寡宿丑")
    check(ss["禄神"] == "寅" and ss["羊刃"] == "卯", "神煞：甲禄在寅、甲刃在卯")
    check(ss["文昌"] == "巳", "神煞：甲文昌在巳")
    check(ss["天乙贵人"] == ["丑", "未"], "神煞：甲戊庚贵人丑未")
    check(R.shensha_month("寅") == {"天德贵人": "丁", "月德贵人": "丙"},
          "神煞：寅月天德丁/月德丙")
    check(R.day_pillar_sha("丙子") == ["阴差阳错"], "神煞：丙子日阴差阳错")
    check("魁罡" in R.day_pillar_sha("庚辰"), "神煞：庚辰日魁罡")
    check("十灵日" in R.day_pillar_sha("甲辰"), "神煞：甲辰日十灵日")
    check(R.day_pillar_sha("己巳") == [], "神煞：普通日柱不误报")
    # ── 天干相克桶 ──
    g = R.analyze_stems(["甲", "戊"], label_map=["年", "月"])
    check(g["相克"] and g["相克"][0]["rel"] == "木克土", "干系：甲木克戊土（相克桶在册）")
    # ── 宫位几何 ──
    c = Chart(**MALE)
    soul = c.ziwei.soul_palace["name"]
    gm = c.ziwei.palace_geom[soul]
    i = C.zi(c.ziwei.soul_zhi)
    check(gm["本宫"] == c.ziwei.soul_zhi
          and gm["三方"] == [C.ZHI[(i + 4) % 12], C.ZHI[(i + 8) % 12]]
          and gm["四正"] == C.ZHI[(i + 6) % 12],
          "几何：本宫/三方(±4)/四正(+6)与地支索引一致")
    sf = c.ziwei.sanfang[soul]
    check(set(sf) == {gm["本宫"], *gm["三方"], gm["四正"]},
          "几何：三方四正表与 palace_geom 互相印证")
    # ── 八字流年天干层 + 岁运并临 ──
    bl = [y for y in range(c.dt.year, c.dt.year + 80)
          if c.bazi.liunian(y)["binglin"]]
    check(bool(bl), "流年：该盘一生中存在岁运并临之年")
    for y in bl[:3]:
        r = c.bazi.liunian(y)
        check(r["gz"] == r["dayun"]["gz"], f"流年：{y} 岁运并临＝流年大运同干支")
    lv = c.bazi.liunian(bl[0] if bl else 2010)
    check(isinstance(lv.get("gan_relations"), dict) and
          all("who" in x for v in lv["gan_relations"].values() for x in v),
          "流年：天干关系层（五合/相冲/相克）带 who 标签在册")


def test_qiongtong_120():
    """《穷通宝鉴》10 天干 × 12 月支 = 120 格查表与透/藏/缺识别。"""
    from mingpan import qiongtong as QT
    check(len(QT.QIONGTONG) == 120, f"穷通表须恰 120 格（得 {len(QT.QIONGTONG)}）")
    for g in C.GAN:
        for z in C.ZHI:
            ent = QT.QIONGTONG.get((g, z))
            check(bool(ent and ent["primary"] and ent["summary"]), f"穷通缺格或空项：({g},{z})")
    check(QT.QIONGTONG[("庚", "辰")]["primary"] == ["甲", "丁"],
          f"穷通：庚生辰月主用甲丁（得 {QT.QIONGTONG[('庚', '辰')]['primary']}）")
    c = Chart(**MALE)  # 戊日寅月 → 主用丙甲癸
    qt = c.bazi.qiongtong
    check(qt["day_master"] == "戊" and qt["month_zhi"] == "寅", "穷通：日主与月支对齐")
    check(qt["primary"] == ["丙", "甲", "癸"], f"穷通：戊寅月主用丙甲癸（得 {qt['primary']}）")
    check("癸" in qt["missing_primary"] and not ("丙" in qt["missing_primary"] or "甲" in qt["missing_primary"]),
          f"穷通：MALE 盘甲丙藏支而全缺癸（missing={qt['missing_primary']}）")


def test_bazi_roots_and_special_frames():
    """四柱通根虚实、真假从格/专旺格识别、大运盖头截脚与冲提纲。"""
    c = Chart(**MALE)
    roots = c.bazi.pillar_roots
    check(len(roots) == 4 and roots[2]["shishen"] == "日主", "通根：四柱齐备且日柱标为日主")
    check(roots[0]["seating"] == "自坐强根" or roots[0]["seating"] == "自坐相生",
          f"通根：壬申年柱坐支（得 {roots[0]['seating']}）")
    check(c.bazi.special_frame is None, "常格：示例男命不误判为特殊格局")
    check(bool(c.bazi.boundary_warning), "临界：示例男命 ratio=0.967 触发临界预警")
    # 大运新字段
    dy1 = next(d for d in c.bazi.dayun if not d.get("is_pre_yun"))
    check(all(k in dy1 for k in ("zhi_shishen", "pair_mode", "chong_tigang", "chong_rizhi", "qiongtong_hit")),
          "大运：含支十神/盖头截脚/冲提纲/冲日支/补穷通字段")
    # 申运冲寅月提纲与寅日支
    shen_dy = next((d for d in c.bazi.dayun if d.get("zhi") == "申"), None)
    if shen_dy:
        check(shen_dy["chong_tigang"] and shen_dy["chong_rizhi"], "大运：申运准确标出冲提纲与冲日支")

    # 专旺格（稼穑格）：1978-08-04 戊午 己未 戊戌 戊午
    czw = Chart(datetime(1978, 8, 4, 12, 0), "男", longitude=120.0)
    check(czw.bazi.special_frame and czw.bazi.special_frame["name"] == "稼穑格",
          f"专旺：1978-08-04 识别为稼穑格（得 {czw.bazi.special_frame}）")
    check("土" in czw.bazi.yongshen["candidates"] and "木" not in czw.bazi.yongshen["candidates"],
          "专旺：稼穑格顺势用土不取木克")

    # 从财/从杀格：1977-08-04（癸巳从财）、1981-08-24（甲戌从杀）
    ccf = Chart(datetime(1977, 8, 4, 12, 0), "男", longitude=120.0)
    check(ccf.bazi.special_frame and ccf.bazi.special_frame["name"] == "从财格",
          f"从格：1977-08-04 识别为从财格（得 {ccf.bazi.special_frame}）")
    check("水" not in ccf.bazi.yongshen["candidates"] and "火" in ccf.bazi.yongshen["candidates"],
          "从财：顺从火木财食，不扶水身")
    csf = Chart(datetime(1981, 8, 24, 12, 0), "男", longitude=120.0)
    check(csf.bazi.special_frame and csf.bazi.special_frame["name"] == "从杀格",
          f"从格：1981-08-24 识别为从杀格（得 {csf.bazi.special_frame}）")


def test_ziwei_3layer_and_chong():
    """紫微三代叠宫、对宫冲照、自化、童限隔离、夹缝年干复现与通用换太极。"""
    c = Chart(**MALE)
    sh = c.ziwei.sihua_landing("甲")
    check(all("chong_gong" in v and "brightness" in v and "opp_zhi" in v for v in sh.values()),
          "四化：sihua_landing 带 brightness/opp_zhi/chong_gong 且保留 star/zhi/gong")
    # 1993 虚岁2，土五局5岁起限 → 必须走童限且 daxian_sihua 为空（不消费假回退四化）
    r93 = c.year_record(1993)
    check(r93["daxian"] is None and r93["daxian_sihua"] == {},
          "童限：未起限时不消费任何回退大限四化")
    check(r93["tongxian"] and r93["tongxian"]["gong"] == "财帛宫",
          f"童限：2虚岁落财帛宫（得 {r93['tongxian']}）")
    # 2026 虚岁35 三代全息矩阵
    r26 = c.year_record(2026)
    p3 = r26["palaces_3layer"]
    check(set(p3) == set(C.ZHI), "三代矩阵：覆盖全部十二地支")
    check(any(ent["sihua_opp"] for ent in p3.values()), "三代矩阵：计算了对宫冲照四化")
    check(bool(r26["highlights"]), "单年雷达：2026 岁运并临+叠忌生成高敏共振列表")
    check(any(h["category"] == "岁运并临" for h in r26["highlights"]), "单年雷达：2026 检出岁运并临")
    # 通用换太极
    tj = c.ziwei.taiji_of("官禄宫", p3)
    check(tj["base_palace"] == "官禄宫" and len(tj["palaces"]) == 12, "换太极：以官禄立极出12宫")
    check(tj["by_taiji"]["命宫"]["natal_gong"] == "官禄宫", "换太极：太极命宫即本命官禄宫")
    # 夹缝盘（1988-02-10 八字戊辰 vs 紫微丁卯）：生年四化复现按紫微丁干判定（1997丁丑=True, 1998戊寅=False）
    c_ep = Chart(datetime(1988, 2, 10, 12, 0), "男", longitude=120.0)
    check(c_ep.year_record(1997)["natal_sihua_repeat"] is True
          and c_ep.year_record(1998)["natal_sihua_repeat"] is False,
          "年界：夹缝盘生年四化复现按紫微生年干(丁)判定")


def main():
    print("=" * 68)
    print("mingpan 冒烟测试")
    print("=" * 68)
    for fn in [test_reference_regression, test_bazi_invariants, test_ziwei_invariants,
               test_timeline, test_no_true_solar, test_engines_diff, test_facts_layers,
               test_panju, test_time_basis_and_relation_dedup,
               test_calendar_epoch, test_pdf_pipeline, test_document_structure_gate,
               test_pdf_stripe_gate, test_career, test_places,
               test_geju, test_geju_edges, test_events, test_outcome,
               test_timeline_harvest,
               test_shensha_full_and_palace_geom,
               test_qiongtong_120, test_bazi_roots_and_special_frames,
               test_ziwei_3layer_and_chong]:
        fn()
    print("\n" + "=" * 68)
    print(f"结果：通过 {_n['pass']}　失败 {_n['fail']}")
    if _fails:
        for f in _fails:
            print("  ✗", f)
    print("=" * 68)
    return 0 if _n["fail"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
