#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""strength_audit.py —— 身强弱灵敏度分析（WO6，只读，阈值扰动体检）
====================================================================
动机：身强弱是全系统地（→用神→喜忌仇→分数符号），但由拍的阈值判定
（病药触发 share≥0.28、强弱 verdict 的 ratio 带 >1.1／<0.9）。本脚本回答：
**阈值微扰下，多少盘的结论会翻转**——把最软的地基照出来，不改它。

红线：只读消费 `mingpan/`（不改任何文件）；**不重写五行加权求和**——
力量（`wuxing_power`）与/help/consume 全部取 `bazi` 公开字段，脚本只
**重做阈值比较这一步**，并用默认阈值复判必须与 `bazi` 原判一致作哨兵。

报告只出事实与翻转率，不出修法建议。用法：
    .venv/bin/python strength_audit.py
    .venv/bin/python strength_audit.py | tee .tmp/strength_audit_首份报告.md
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mingpan.chart import Chart                      # noqa: E402
from mingpan import constants as C, verify as V      # noqa: E402

HOURS = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22]
N_TARGET, N_FALLBACK = 2000, 1000
TIME_BUDGET_S = 480

SHARE0, RATIO_UP0, RATIO_DN0 = 0.28, 1.1, 0.9        # 与 bazi._build_strength 一致
PERTURB = [("−5%", 0.95), ("+5%", 1.05), ("−10%", 0.90), ("+10%", 1.10),
           ("−20%", 0.80), ("+20%", 1.20)]


def _discover_focus():
    """重点盘：从本地私有基线自动发现（源码不硬编码任何真实生辰）＋ 虚构示例盘。"""
    found = []
    d = getattr(V, "_BASELINE_DIR", None)
    if d and os.path.isdir(d):
        for i, fn in enumerate(sorted(os.listdir(d)), 1):
            if not fn.endswith(".json"):
                continue
            try:
                with open(os.path.join(d, fn), encoding="utf-8") as fh:
                    raw = json.load(fh) or {}
                inp = raw.get("input") or {}
                clock = (inp.get("clock") or "")[:16]
                y, mo, dd = (int(x) for x in clock[:10].split("-"))
                hh, mi = (int(x) for x in clock[11:16].split(":"))
                kind = ((raw.get("meta") or {}).get("kind")
                        or (raw.get("_meta") or {}).get("kind") or "baseline")
                found.append((f"本地基线#{i}({kind})",
                              dict(dt=datetime(y, mo, dd, hh, mi),
                                   gender=inp.get("gender") or "男")))
            except (OSError, ValueError, TypeError):
                continue
    found.append(("示例盘 1992-03-03 男", dict(dt=datetime(1992, 3, 3, 12, 0), gender="男")))
    found.append(("示例盘 1988-08-08 男", dict(dt=datetime(1988, 8, 8, 8, 8), gender="男")))
    return found


FOCUS = _discover_focus()


def five_groups(me: str):
    """五行 → 五神分组（纯映射，非加权求和；与 bazi._build_strength 同式）。"""
    yin = {k for k, v in C.SHENG.items() if v == me}         # 印（生我）
    bijie = {me}                                             # 比劫
    shishang = {C.SHENG[me]}                                 # 食伤（我生）
    cai = {C.KE[me]}                                         # 财（我克）
    guansha = {k for k, v in C.KE.items() if v == me}        # 官杀（克我）
    return yin, bijie, shishang, cai, guansha


def judge(b, share_thr: float, r_up: float, r_dn: float) -> dict:
    """用扰动后的阈值重判：verdict／扶抑／病药是否触发／合采用神。

    只重做阈值比较：力量取 `b.wuxing_power`（公开字段），help/consume 取
    `b.strength`（公开字段）；分组映射用纯映射并与公开字段核对（漂移即抛错）。
    """
    w = b.wuxing_power
    help_p, cons_p = b.strength["help"], b.strength["consume"]
    yin, bijie, shishang, cai, guansha = five_groups(b.day_master_wx)
    help_wx, consume_wx = yin | bijie, shishang | cai | guansha
    if sorted(help_wx) != b.strength["help_wx"] or sorted(consume_wx) != b.strength["consume_wx"]:
        raise RuntimeError(f"分组映射与 bazi 公开字段不一致：{b.gz}")

    verdict = ("身偏强" if help_p > cons_p * r_up else
               "身偏弱" if help_p < cons_p * r_dn else "中和")

    if verdict == "身偏强":
        fuyi = sorted(consume_wx)
    elif verdict == "身偏弱":
        fuyi = sorted(help_wx)
    else:
        fuyi = (sorted(help_wx) if min(w[k] for k in help_wx) < min(w[k] for k in consume_wx)
                else sorted(consume_wx))

    ranked = sorted(w, key=lambda k: -w[k])
    dom, dom_v = ranked[0], w[ranked[0]]
    share = dom_v / (help_p + cons_p) if (help_p + cons_p) else 0.0
    bingyao = None
    if dom in yin and share >= share_thr and verdict != "身偏强":
        bingyao = sorted(bijie | shishang)
    elif dom in guansha and share >= share_thr and verdict != "身偏强":
        bingyao = sorted(yin | bijie)
    elif dom in cai and share >= share_thr and verdict != "身偏强":
        bingyao = sorted(bijie | yin)
    elif dom in shishang and share >= share_thr:
        bingyao = sorted(yin | bijie)

    use, method = (bingyao, "病药") if bingyao else (fuyi, "扶抑")
    return {"verdict": verdict, "fuyi": fuyi, "bingyao": bingyao,
            "method": method, "use": use, "dom": dom, "share": share}


def draw(rng: random.Random) -> Chart:
    dt = datetime(rng.randint(1950, 2020), rng.randint(1, 12), rng.randint(1, 28),
                  rng.choice(HOURS), 0)
    return Chart(dt, rng.choice("男女"))                     # 经度默认 120°E


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", "--samples", type=int, default=0)
    ap.add_argument("-o", "--output", default=None)
    args = ap.parse_args()

    L: list[str] = []
    flags: list[str] = []
    t_all = time.time()
    L.append("# 身强弱灵敏度报告（WO6，只读阈值扰动体检）")
    L.append("")
    L.append("## ① 方法与限制")
    L.append("")
    L.append(f"- 扰动参数与默认值：病药触发 share 阈值 **{SHARE0}**、verdict ratio 带 "
             f"**>{RATIO_UP0} 偏强 / <{RATIO_DN0} 偏弱**（与 `bazi._build_strength` 实际代码一致）。")
    L.append("- 扰动档：±5%／±10%／±20%，**share 阈值与 ratio 带同档联动缩放**"
             "（如 −5% ⇒ share 0.266、带 1.045/0.855）；单参数归因不在本单范围。")
    L.append("- **不重写五行加权求和**：力量与 help/consume 取 `bazi` 公开字段，脚本只重做"
             "阈值比较；每盘用默认阈值复判，必须与 `bazi` 原判一致（哨兵），不一致计数上报。")
    L.append("- 每盘每档记录三项：**verdict 翻转**、**用神候选集翻转**（集合比较）、"
             "**口径切换**（扶抑↔病药）。")
    L.append("- 抽样：年 1950–2020、月日随机（日 1–28）、时辰整点 12 选 1、性别各半、"
             "经度一律 120°E；种子固定可复现。")
    L.append("- help/consume 取的是公开字段里的**两位小数舍入值**——恰在阈值边界上的盘，"
             "复判与内部值理论上可有 ~1e-3 级偏差，此类盘会落入「基线复判不一致」计数。")
    L.append("")

    # ── 定 N ──
    rng0 = random.Random(12345)
    t0 = time.time()
    for _ in range(10):
        judge(draw(rng0).bazi, SHARE0, RATIO_UP0, RATIO_DN0)
    t_chart = (time.time() - t0) / 10
    n = args.samples or (N_TARGET if N_TARGET * t_chart <= TIME_BUDGET_S else N_FALLBACK)

    print(f"采样 {n} 张盘（单盘≈{t_chart*1000:.0f}ms）…", file=sys.stderr)
    rng = random.Random(42)
    rows_cnt = {lab: {"verdict": 0, "use": 0, "method": 0, "n": 0} for lab, _ in PERTURB}
    baseline_mismatch = 0
    examples: dict[str, list] = {lab: [] for lab, _ in PERTURB}
    ok = fail = 0
    t0 = time.time()
    while ok < n:
        try:
            c = draw(rng)
            base_b = judge(c.bazi, SHARE0, RATIO_UP0, RATIO_DN0)
        except RuntimeError:
            baseline_mismatch += 1
            continue
        except Exception:
            fail += 1
            continue
        # 哨兵：默认阈值复判必须与 bazi 原判一致
        if (base_b["verdict"] != c.bazi.strength["verdict"]
                or base_b["method"] != c.bazi.yongshen["method"]
                or set(base_b["use"]) != set(c.bazi.yongshen["candidates"])):
            baseline_mismatch += 1
            continue
        ok += 1
        for lab, f in PERTURB:
            pj = judge(c.bazi, SHARE0 * f, RATIO_UP0 * f, RATIO_DN0 * f)
            cnt = rows_cnt[lab]
            cnt["n"] += 1
            vf = pj["verdict"] != base_b["verdict"]
            uf = set(pj["use"]) != set(base_b["use"])
            mf = pj["method"] != base_b["method"]
            cnt["verdict"] += vf
            cnt["use"] += uf
            cnt["method"] += mf
            if uf and len(examples[lab]) < 40:
                examples[lab].append({
                    "gz": " ".join(c.bazi.gz),
                    "day": c.bazi.day_master,
                    "base": f"{base_b['verdict']}·{base_b['method']}"
                            f"（{'、'.join(base_b['use'])}）",
                    "pert": f"{pj['verdict']}·{pj['method']}（{'、'.join(pj['use'])}）",
                })
        if ok % 400 == 0:
            print(f"  [{ok}/{n}　{time.time()-t0:.0f}s]", file=sys.stderr)
    t_samp = time.time() - t0

    L.append(f"- 实际完成 **{ok}** 盘（构造失败 {fail}；**基线复判不一致 {baseline_mismatch}**"
             f"——该数应≈0，非零即「舍入边界盘」个数）；采样耗时 {t_samp:.0f}s。")
    L.append("")

    # ── ② 翻转率表 ──
    L.append("## ② 翻转率表（扰动档 × 翻转类型）")
    L.append("")
    L.append("| 扰动档 | verdict 翻转 | 用神候选集翻转 | 口径切换（扶抑↔病药） |")
    L.append("|---|---|---|---|")
    for lab, _ in PERTURB:
        cnt = rows_cnt[lab]
        nn = cnt["n"]
        L.append(f"| {lab} | {cnt['verdict']}/{nn}（{cnt['verdict']/nn:.1%}） "
                 f"| **{cnt['use']}/{nn}（{cnt['use']/nn:.1%}）** "
                 f"| {cnt['method']}/{nn}（{cnt['method']/nn:.1%}） |")
    L.append("")

    # ── ③ 翻转案例明细（±5% 优先，不足由 ±10% 递补；同一盘只列一次）──
    L.append("## ③ 翻转案例明细（20 例；优先取扰动最小的 ±5% 档——在最小扰动下就翻转的盘"
             "才是最软的地基，不足由 ±10% 档递补；同盘多档翻转只列一次）")
    L.append("")
    seen_keys: set = set()
    pool = []
    for lab in ("−5%", "+5%", "−10%", "+10%"):
        for e in examples[lab]:
            key = (e["gz"], e["base"], e["pert"])
            if key in seen_keys:
                continue
            seen_keys.add(key)
            pool.append((e, lab))
    pool = pool[:20]
    if pool:
        L.append("| # | 四柱 | 日主 | 原判 | 扰动后 | 档 |")
        L.append("|---|---|---|---|---|---|")
        for i, (e, lab) in enumerate(pool, 1):
            L.append(f"| {i} | {e['gz']} | {e['day']} | {e['base']} | {e['pert']} | {lab} |")
    else:
        L.append("（±5%／±10% 档无翻转案例。）")
    L.append("")

    # ── ④ 重点盘标旗 ──
    L.append("## ④ 重点盘标旗（已出命书／基线盘是否落在翻转集）")
    L.append("")
    for lab, kw in FOCUS:
        try:
            c = Chart(**kw)
        except Exception as ex:
            L.append(f"- {lab}：构造失败（{ex}）")
            continue
        base_b = judge(c.bazi, SHARE0, RATIO_UP0, RATIO_DN0)
        hit = []
        for plc, f in PERTURB:
            pj = judge(c.bazi, SHARE0 * f, RATIO_UP0 * f, RATIO_DN0 * f)
            if (set(pj["use"]) != set(base_b["use"])
                    or pj["verdict"] != base_b["verdict"]):
                hit.append(f"{plc}（verdict {base_b['verdict']}→{pj['verdict']}，"
                           f"用神 {'、'.join(base_b['use'])}→{'、'.join(pj['use'])}）")
        gz = " ".join(c.bazi.gz)
        if hit:
            flags.append(f"重点盘落在翻转集｜{lab}（{gz}）：{'；'.join(hit)}")
            L.append(f"- ⚠️ **{lab}（{gz}）落在翻转集**：原判 "
                     f"{base_b['verdict']}·{base_b['method']}"
                     f"（{'、'.join(base_b['use'])}）；翻转档：{'；'.join(hit)}")
        else:
            L.append(f"- {lab}（{gz}）：六档全稳（原判 {base_b['verdict']}·{base_b['method']}"
                     f"，用神 {'、'.join(base_b['use'])}）。")
    L.append("")

    # ── ⑤ 结论事实 ──
    L.append("## ⑤ 结论事实")
    L.append("")
    for lab, _ in PERTURB:
        cnt = rows_cnt[lab]
        L.append(f"- {lab} 扰动下：用神候选集变化 {cnt['use']/cnt['n']:.1%}、"
                 f"verdict 变化 {cnt['verdict']/cnt['n']:.1%}、口径切换 {cnt['method']/cnt['n']:.1%}。")
    L.append("")
    L.append("## ⑥ 原始限制声明")
    L.append("")
    L.append("- 本报告只出事实与翻转率，**不含修法建议**（调阈值属另一定案批次）。")
    L.append("- 经度一律 120°E；样本为随机虚构生辰，不含真实人盘；"
             "重点盘仅引用 `references/baselines/` 的 input 段（只读，未改动基线文件）。")
    L.append(f"- 总耗时 {time.time()-t_all:.0f}s。脚本 `strength_audit.py` 在仓库根"
             "（与 score_audit.py 同级），只读消费 mingpan/，不属于运行链路。")
    L.append("")

    if flags:
        L.append("---")
        L.append("")
        L.append("**旗标汇总**")
        L.append("")
        for i, f in enumerate(sorted(set(flags)), 1):
            L.append(f"{i}. {f}")
        L.append("")

    text = "\n".join(L)
    print(text)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"✅ 报告已写入 {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
