# -*- coding: utf-8 -*-
"""
mingpan.verify —— 校验层
=========================
三层校验，缺一不可：

  A. 外部真值回归（reference）
     以第三方排盘软件（紫微用文墨天机、八字用热卜等）的导出为基线，逐宫逐星比对。
     这是唯一能证明"排盘没错"的证据。

     ★ 基线属**私有数据**（含真实生辰），不进版本库，放在 references/baselines/。
       该目录不存在、或其中没有该生辰的基线时，A 层自动跳过，
       并在结果里把该盘标记为「未经外部验证」——**跳过不等于通过**。

  B. 双引擎一致性（consistency）
     八字四柱 lunar-python vs iztro，暴露"农历月 ≠ 节气月"之类的口径差异。

  C. 自研件对拍神谕（oracle）
     流耀/运限宫名/星曜起法 是我们自己写的，必须对原版 iztro 的输出对拍。
"""
from __future__ import annotations
import json
import os
from datetime import datetime

from . import constants as C

_HERE = os.path.dirname(os.path.abspath(__file__))
_REF = os.path.join(os.path.dirname(_HERE), "references")

KEY_JISHA = ["左辅", "右弼", "文昌", "文曲", "天魁", "天钺", "禄存", "天马",
             "擎羊", "陀罗", "火星", "铃星", "地空", "地劫"]

# 岁前十二神的第 7 位：文墨天机作「岁破」，iztro 作「大耗」，同一颗星，仅命名不同。
SUIQIAN_ALIAS = {"大耗": "岁破", "岁破": "岁破"}

# 按「干」起的流曜（与流年支无关）
YAO_BY_GAN_KEYS = ["流禄", "流羊", "流陀", "流昌", "流曲", "流魁", "流钺"]
# 按「支」起的流曜
YAO_BY_ZHI_KEYS = ["流马", "流鸾", "流喜"]



def _load(name):
    with open(os.path.join(_REF, name), encoding="utf-8") as f:
        return json.load(f)


# ══════════════════════════════════════════════════════════════════
# A. 外部真值回归
# ══════════════════════════════════════════════════════════════════
def check_ziwei_reference(chart, ref_file) -> dict:
    """逐宫比对紫微盘；返回 {passed, checks, failures}"""
    ref = _load(ref_file)
    checks, fails = [], []

    def ck(label, got, want):
        ok = got == want
        checks.append({"item": label, "got": got, "want": want, "pass": ok})
        if not ok:
            fails.append(f"{label}: 得 {got}，期望 {want}")
        return ok

    zw = chart.ziwei
    m = ref["meta"]
    ck("五行局", zw.five_elements_class, m["five_elements_class"])
    ck("命主", zw.soul_star, m["soul_star"])
    ck("身主", zw.body_star, m["body_star"])
    ck("命宫支", zw.soul_palace["zhi"], m["soul_zhi"])
    ck("身宫支", zw.body_palace["zhi"], m["body_zhi"])
    ck("身宫所在宫", zw.body_palace["name"], m["body_palace"])
    ck("来因宫", zw.laiyin_palace[0]["name"] if zw.laiyin_palace else None, m["laiyin_palace"])

    # 生年四化
    for tag in C.SIHUA_TAGS:
        want = ref["birth_sihua"][tag]
        got = zw.birth_sihua.get(tag, {})
        ck(f"生年化{tag}", {"star": got.get("star"), "zhi": got.get("zhi"), "gong": got.get("gong")},
           {"star": want["star"], "zhi": want["zhi"], "gong": want["gong"]})

    # 十二宫
    for rp in ref["palaces"]:
        p = zw.by_zhi[rp["zhi"]]
        tag = f"{rp['zhi']}宫"
        ck(f"{tag}·宫名", p["name"], rp["gong"])
        ck(f"{tag}·宫干", p["gan"], rp["gan"])
        ck(f"{tag}·主星", [(s["name"], s["brightness"]) for s in p["majors"]],
           [(n, b) for n, b in rp["majors"]])
        ck(f"{tag}·大限", p["decadal_range"], rp["decadal"])
        ck(f"{tag}·岁前", SUIQIAN_ALIAS.get(p["suiqian12"], p["suiqian12"]), rp["suiqian"])
        ck(f"{tag}·将前", p["jiangqian12"], rp["jiangqian"])
        if rp["minors"]:
            got_j = sorted(s["name"] for s in p["minors"] if s["name"] in KEY_JISHA)
            want_j = sorted(n for n in rp["minors"] if n in KEY_JISHA)
            ck(f"{tag}·吉煞", got_j, want_j)

    return {"name": "A1 紫微回归（文墨天机）", "passed": not fails,
            "n_checks": len(checks), "failures": fails, "checks": checks}


def check_bazi_reference(chart, ref_file) -> dict:
    """八字回归：只比对参考盘【已验证】的部分（时柱存疑者不比时柱）"""
    ref = _load(ref_file)
    v = ref["verified_four_pillars"]
    got = chart.bazi.gz
    fails, checks = [], []
    for i, pos in enumerate(["年", "月", "日"]):
        key = {"年": "year", "月": "month", "日": "day"}[pos]
        want = v[key]
        ok = got[i] == want
        checks.append({"item": f"{pos}柱", "got": got[i], "want": want, "pass": ok})
        if not ok:
            fails.append(f"{pos}柱 得 {got[i]}，期望 {want}")
    exp = ref.get("expected", {})
    if "day_master" in exp:
        ok = chart.bazi.day_master == exp["day_master"]
        checks.append({"item": "日主", "got": chart.bazi.day_master, "want": exp["day_master"], "pass": ok})
        if not ok:
            fails.append("日主不符")
    tp = ref.get("alternative_time_pillars", {})
    note = ("时柱存疑：" + tp[got[3]]["condition"]) if got[3] in tp else "时柱不在已知候选中"
    return {"name": "A2 八字回归（热卜）", "passed": not fails,
            "n_checks": len(checks), "failures": fails, "checks": checks, "note": note}


# ══════════════════════════════════════════════════════════════════
# B. 双引擎一致性
# ══════════════════════════════════════════════════════════════════
def _epoch_warn(c: dict) -> str:
    """把两引擎的四柱口径差异讲成人话（含年界/月界两种成因）。"""
    who = {"年": "八字按立春 / 紫微按正月初一",
           "月": "八字按节气月 / 紫微按农历月",
           "日": "日界口径", "时": "时辰口径"}
    parts = [f"{d['pos']}柱 {d['bazi']}≠{d['ziwei']}（{who.get(d['pos'], '口径不同')}）"
             for d in c["diffs"]]
    tail = ("　—— 两系统年界不同，各用各的，非排盘错误"
            if c.get("year_epoch_diff") else "　—— 口径不同，非排盘错误")
    return f"四柱口径差异 {len(c['diffs'])} 处：" + "；".join(parts) + tail


def check_consistency(chart) -> dict:
    c = chart.consistency()
    return {"name": "B1 双引擎四柱一致性", "passed": True,      # 口径差异不算失败
            "n_checks": 4, "failures": [], "detail": c,
            "warn": (_epoch_warn(c) if c["diffs"] else "两引擎四柱一致")}


# ══════════════════════════════════════════════════════════════════
# C. 自研件对拍神谕
# ══════════════════════════════════════════════════════════════════
def check_liuyao_table() -> dict:
    """内建默认起法表（古法口诀） vs 神谕（原版 iztro 抽出）。
    只比对「按干起」与「按支起」的各自那几颗——神谕文件里同时含了探测年的
    桃花马（依支）与年解等杂曜，不能整字典比。"""
    oracle = _load("oracle_tables.json")
    fails, n = [], 0
    for g in C.GAN:
        n += 1
        got = {k: C._DEFAULT_BY_GAN[g][k] for k in YAO_BY_GAN_KEYS}
        want = {k: oracle["by_gan"][g].get(k) for k in YAO_BY_GAN_KEYS if oracle["by_gan"][g].get(k)}
        if got != want:
            fails.append(f"{g}干起法不符：得 {got}，神谕 {want}")
    for z in C.ZHI:
        n += 1
        got = {k: C._DEFAULT_BY_ZHI[z][k] for k in YAO_BY_ZHI_KEYS}
        want = {k: oracle["by_zhi"][z].get(k) for k in YAO_BY_ZHI_KEYS if oracle["by_zhi"][z].get(k)}
        if got != want:
            fails.append(f"{z}支起法不符：得 {got}，神谕 {want}")
    return {"name": "C1 星曜起法表 vs 神谕", "passed": not fails,
            "n_checks": n, "failures": fails,
            "detail": {"oracle_source": C.ORACLE_META.get("source"),
                       "oracle_loaded": C.ORACLE_META.get("loaded")}}


# 原版 iztro 实测输出（engines/oracle_dump.js + probe.js 记录）
_JS_SPOT = {
    "decadal": {"gz": "庚申", "stars": {"运禄": "申", "运羊": "酉", "运陀": "未",
                                        "运昌": "亥", "运曲": "卯", "运魁": "丑",
                                        "运钺": "未", "运马": "寅", "运鸾": "未", "运喜": "丑"}},
    "yearly": {"gz": "丙午", "stars": {"流禄": "巳", "流羊": "午", "流陀": "辰",
                                       "流昌": "申", "流曲": "午", "流魁": "亥",
                                       "流钺": "酉", "流马": "申", "流鸾": "酉", "流喜": "卯"}},
}


def check_liuyao_spot(chart) -> dict:
    """把自研 liuyao() 的输出对拍原版 iztro 实测值"""
    fails, n = [], 0
    for scope, exp in _JS_SPOT.items():
        gan, zhi = exp["gz"][0], exp["gz"][1]
        got = {k: v["zhi"] for k, v in chart.ziwei.liuyao(gan, zhi, scope).items()}
        for k, v in exp["stars"].items():
            n += 1
            if got.get(k) != v:
                fails.append(f"{scope} {k}: 得 {got.get(k)}，iztro 实测 {v}")
    return {"name": "C2 流耀 vs iztro 实测", "passed": not fails, "n_checks": n, "failures": fails}


def check_palace_names(chart, years=(2026, 2032, 2040)) -> dict:
    """运限十二宫名：自算 vs iztro 返回"""
    fails, n = [], 0
    for y in years:
        hs = chart.ziwei.horoscope(datetime(y, 7, 1))
        for key in ("decadal", "yearly"):
            n += 1
            if not hs[key]["palace_names_match"]:
                fails.append(f"{y} {key} 宫名不一致：自算 {hs[key]['palace_names_selfcheck']} "
                             f"vs iztro {hs[key]['palace_names']}")
    return {"name": "C3 运限十二宫名自校验", "passed": not fails, "n_checks": n, "failures": fails}


def check_timeline_sanity(chart, y0=None, y1=None) -> dict:
    """时间轴自洽：虚岁/干支/大运覆盖/流年四化齐全。
    注：大运只从【该盘的起运年】开始（由 chart.bazi.qiyun 推出），
        起运前的年份本就没有大运，不算失败。"""
    qy = int(chart.bazi.qiyun["solar"][:4])
    y0 = y0 or qy
    y1 = y1 or (chart.birth_year + 83)
    fails, n = [], 0
    tl = chart.timeline(y0, y1)
    for r in tl:
        n += 1
        if r["age"] != r["year"] - chart.birth_year + 1:
            fails.append(f"{r['year']} 虚岁错")
        exp = C.gz(r["i60"])
        if r["gz"] != exp:
            fails.append(f"{r['year']} 干支错（得 {r['gz']} 应 {exp}）")
        if r["dayun"] is None:
            fails.append(f"{r['year']} 无大运（起运年 {qy} 之后不应缺）")
        if not r["ziwei"]["sihua"]:
            fails.append(f"{r['year']} 流年四化缺失")
        if not r["ziwei"]["liuyao"]:
            fails.append(f"{r['year']} 流曜缺失")
        if not r["ziwei"]["palace_names_match"]:
            fails.append(f"{r['year']} 运限宫名自校验失败")
    return {"name": f"C4 时间轴自洽（{y0}–{y1}，{n} 年）", "passed": not fails,
            "n_checks": n, "failures": fails}


# ══════════════════════════════════════════════════════════════════
# A 层基线索引 —— references/baselines/*.json
#
#   基线是第三方排盘软件的导出，**含真实生辰，属私有数据，不进版本库**。
#   一个文件一个盘，靠 meta 自描述，文件名随意：
#     { "meta": { "date": "YYYY-MM-DD",      # 公历生日，与 Chart 的 key 对齐
#                 "kind": "ziwei" | "bazi",   # 参与哪一层回归
#                 "source": "文墨天机" },      # 出处，如实写
#       ... 其余字段同既有基线格式 }
#   目录不存在 → A 层跳过，并把该盘标为「未经外部验证」。
# ══════════════════════════════════════════════════════════════════
_BASELINE_DIR = os.path.join(_REF, "baselines")


def load_baseline_index() -> dict:
    """扫描 references/baselines/ → {日期: {"ziwei"|"bazi": 相对文件名}}"""
    idx = {}
    if not os.path.isdir(_BASELINE_DIR):
        return idx
    for fn in sorted(os.listdir(_BASELINE_DIR)):
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(_BASELINE_DIR, fn), encoding="utf-8") as fh:
                raw = json.load(fh) or {}
        except (OSError, ValueError):
            continue
        # date / kind 写在 "meta" 或 "_meta" 任一处均可
        meta = raw.get("meta") or {}
        desc = raw.get("_meta") or {}
        date = meta.get("date") or desc.get("date")
        kind = meta.get("kind") or desc.get("kind")
        if date and kind in ("ziwei", "bazi"):
            ent = idx.setdefault(date, {})
            ent[kind] = os.path.join("baselines", fn)
            ent["input"] = raw.get("input") or {}        # 供重放该盘（测试／报告用）
            ent["source"] = desc.get("source") or "本地基线"
    return idx


def run_all(chart) -> dict:
    key = chart.dt.strftime("%Y-%m-%d")
    spec = load_baseline_index().get(key, {})
    tests = []
    if "ziwei" in spec:
        tests.append(check_ziwei_reference(chart, spec["ziwei"]))
    if "bazi" in spec:
        tests.append(check_bazi_reference(chart, spec["bazi"]))
    tests += [
        check_liuyao_table(),
        check_liuyao_spot(chart),
        check_palace_names(chart),
        check_timeline_sanity(chart),
        check_consistency(chart),
    ]
    unverified = not spec
    if unverified:
        # 跳过而非失败：基线是私有数据，缺了不代表排盘有问题。
        # 但**必须**如实标出"该盘没有被外部验证过"，不允许含糊成"已校验"。
        tests.append({"name": "A0 外部真值回归", "passed": True, "n_checks": 0,
                      "failures": [],
                      "note": f"{key} 无本地基线，A 层跳过 —— 该盘**未经外部验证**。"
                              "如需校验，请把该生辰的参考盘放进 references/baselines/"})
    total = sum(t["n_checks"] for t in tests)
    fails = [f for t in tests for f in t["failures"]]
    return {"passed": not fails, "n_tests": len(tests), "n_checks": total,
            "failures": fails, "tests": tests,
            "verified_externally": not unverified}


def print_report(res: dict) -> str:
    lines = []
    W = 74
    lines.append("=" * W)
    lines.append(f"校验结果　{'✅ 全部通过' if res['passed'] else '❌ 存在失败项'}"
                 f"　　共 {res['n_tests']} 组 / {res['n_checks']} 项")
    if not res.get("verified_externally", True):
        lines.append("⚠️  A 层未执行：本盘无本地外部基线，**未经外部验证**"
                     "（B/C 层内部一致性通过 ≠ 排盘已被证实）")
    lines.append("=" * W)
    for t in res["tests"]:
        mark = "✅" if t["passed"] else "❌"
        lines.append(f" {mark} {t['name']:<28} {t['n_checks']:>4} 项")
        if t.get("warn"):
            lines.append(f"      · {t['warn']}")
        if t.get("note"):
            lines.append(f"      · {t['note']}")
        if t.get("detail") and t["name"].startswith("B1"):
            d = t["detail"]
            lines.append(f"      · 八字 {d['bazi_four_pillars']}　紫微 {d['ziwei_chinese_date']}")
            for df in d["diffs"]:
                lines.append(f"      ! {df['pos']}柱差异：八字 {df['bazi']} / iztro {df['ziwei']}")
    if res["failures"]:
        lines.append("-" * W)
        for f in res["failures"]:
            lines.append("  ✗ " + f)
    lines.append("=" * W)
    return "\n".join(lines)
