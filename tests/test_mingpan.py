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
    # 真太阳时跨时辰 → 时柱差异
    d_f = Chart(**FEMALE).consistency()["diffs"]
    check(any(d["pos"] == "时" for d in d_f), f"时柱差异应被检出（得 {d_f}）")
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
    check("不含任何吉凶判断" in md, "L1 含免责声明")
    check("\n\n\n" not in md, "L1 无三连空行")
    k = n["data"]
    check(k["four_pillars"] == "壬申 壬寅 戊寅 戊午", "快照：L1 key_facts 四柱")
    check(k["strength"] == "中和", "快照：L1 key_facts 身强弱")
    check(set(k["yongshen"]["use"]) == {"木", "水", "金"}, "快照：L1 key_facts 用神")
    check(k["ziwei"]["ju"] == "土五局" and k["ziwei"]["soul_palace"] == "戊申",
          "快照：L1 key_facts 五行局 / 命宫")
    check(sorted(k["empty_palaces"]) == ["兄弟宫", "父母宫"], "快照：L1 key_facts 空宫")
    check("八字命宫：**申**" in md, "L1 八字命宫申（子平通法）")
    check("本工具按《子平》通法自算" in md, "L1 已标注命宫口径来源")

    # ── L2 ──
    d = F.dayun_facts(c)
    check(d["layer"] == "L2" and len(d["data"]["dayun"]) >= 8, "L2 大运条数 ≥8")
    check("## 一、八步总览" in d["markdown"], "L2 含八步总览")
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


def main():
    print("=" * 68)
    print("mingpan 冒烟测试")
    print("=" * 68)
    for fn in [test_reference_regression, test_bazi_invariants, test_ziwei_invariants,
               test_timeline, test_no_true_solar, test_engines_diff, test_facts_layers]:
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
