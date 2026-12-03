# -*- coding: utf-8 -*-
"""
mingpan.events —— 流年（及大运）干支关系**柱级事件**检测（事实层 ＋ 提示标签）
==============================================================================
定位（依据 `docs/干支关系口径_调研与试水方案.md`，2026-10-08 定案「暂列旁证」）：
  只做**事实检测 ＋ 主题提示标签**，**不进评分**（不动 `score.py`／`weights.json`，
  不进本命底分与逐年分——红线）。每条事件带 `source`（篇目出处）与
  `confidence="统计性规则"`；标签是**提示主题**，不是吉凶断语。

范围界定：
  · 双冲／双合／伏吟：流年柱 × 原局四柱，逐柱判定（柱位对去重与 `relations.py`
    现有规则一致——按柱位对去重，不按干支对去重）；
  · 墓库冲开：原局四支有辰戌丑未、被流年支冲开（辰戌／丑未）；
  · 拱／夹：**只认「流年支 ＋ 原局支」成对**。纯原局两支的拱／夹是原局固有结构，
    已在 L1「原局干支关系」出场，不逐年重复进 L3（否则每年同挂一条，属噪音）；
  · 暗带：定义无法从仓库材料（`references/oracle_tables.json`、古籍引文）追实，
    按「存疑值不进事实表」纪律**省略**，signals 台账单列 🟡（SKILL §6 坑 6 教训）。

大运侧复用同一判据（把大运干支代入流年位即可）；本版只接流年。
"""
from __future__ import annotations

from . import constants as C
from . import relations as R

# 柱位 → 所主主题（传统通法；供提示标签措辞，非断语）
PILLAR_THEME = {"年": "祖上·父母", "月": "父母·兄弟", "日": "自身·配偶", "时": "子女·晚辈"}

# 四墓库（《滴天髓》「生方怕动库宜开」：辰戌丑未为四库，逢冲则开）
MU_KU = {"辰": "水库", "戌": "火库", "丑": "金库", "未": "木库"}

# 固定免责尾注（梁湘润自定的统计性上限；标签只提示主题、不定吉凶）
DISCLAIMER = "统计性规则（梁湘润自定上限七成），提示主题不定吉凶"

# 出处（篇目；引文纪律与 geju 同——加书名号的引用必须真实存在，此处只引篇目条目名）
SOURCE_SHUANGCHONG = "《三命通会·卷二》「日犯岁君」条"
SOURCE_SHUANGHE = "《三命通会·卷二》「明合不如暗合」条"
SOURCE_MUKU = "《滴天髓》「生方怕动库宜开」"
SOURCE_GONG_JIA = "《子平母法总则》"
SOURCE_FUYIN = "传统通法"


def _mk(type_: str, pillars: list, fact: str, tag: str, source: str) -> dict:
    return {"type": type_, "pillars": pillars, "fact": fact,
            "tag": f"{tag}——{source}；{DISCLAIMER}",
            "source": source, "confidence": "统计性规则"}


def _pillar_head(lb: str, gz: str, day_master: str) -> str:
    """「年柱（所主：祖上·父母；十神七杀）」式的柱位头（标签措辞用）。"""
    tg = C.ten_god(day_master, gz[0])
    return f"{lb}柱（所主：{PILLAR_THEME.get(lb, lb)}；{tg}）"


def year_events(chart, year: int, record: dict | None = None) -> list[dict]:
    """某流年与原局四柱的柱级关系事件（不含吉凶断语）。

    record：可传入已算好的 `chart.year_record(year)` 复用（区间表逐年在用时免重算）。
    """
    b = chart.bazi
    r = record or chart.year_record(year)
    yg, yz, ygz = r["gan"], r["zhi"], r["gz"]
    ywx = C.WX_GAN[yg]
    day_master = b.day_master
    events: list[dict] = []

    # ── 柱级：流年柱 × 原局四柱 ─────────────────────────────────
    for i, lb in enumerate(b.labels):
        ng, nz, ngz = b.gan[i], b.zhi[i], b.gz[i]
        grel = R.pair_gan_relation(yg, ng)
        zrel = R.pair_relation(yz, nz)
        head = _pillar_head(lb, ngz, day_master)
        pair = [f"流年·{ygz}", f"原局{lb}柱·{ngz}"]

        # 双冲（天克地冲）：天干相克 ∧ 地支相冲
        if "六冲" in zrel and (C.KE[ywx] == C.WX_GAN[ng] or C.KE[C.WX_GAN[ng]] == ywx):
            events.append(_mk(
                "双冲", pair,
                f"流年{ygz}与原局{lb}柱{ngz}天干相克、地支相冲（天克地冲）",
                f"{head}逢双冲，该柱所主事项本年反复/动荡概率高",
                SOURCE_SHUANGCHONG))

        # 双合（天合地合）：天干五合 ∧ 地支六合
        if "六合" in zrel and "天干五合" in grel:
            events.append(_mk(
                "双合", pair,
                f"流年{ygz}与原局{lb}柱{ngz}天干五合、地支六合（天合地合）",
                f"{head}被合动，该主题今年高敏",
                SOURCE_SHUANGHE))

        # 伏吟（柱级：干支全同；支级同支伏吟 relations 已有，此处只认柱级）
        if yg == ng and yz == nz:
            events.append(_mk(
                "伏吟", pair,
                f"流年{ygz}与原局{lb}柱{ngz}干支全同（柱级伏吟）",
                f"{head}逢伏吟，该柱所主事项本年反复/动荡概率高",
                SOURCE_FUYIN))

        # 墓库冲开：原局辰戌丑未被流年支冲开（辰戌／丑未互为六冲）
        if nz in MU_KU and "六冲" in zrel:
            benqi = C.CANGAN[nz][0]
            events.append(_mk(
                "墓库冲开", pair,
                f"原局{lb}支{nz}（{MU_KU[nz]}）被流年支{yz}冲开",
                f"冲开{MU_KU[nz]}（{nz}·本气{C.ten_god(day_master, benqi)}），"
                f"相关主题易有动静",
                SOURCE_MUKU))

    # ── 拱：流年支 ＋ 原局支成三合两翼、缺中神（复用 analyze_branches 判定）──
    union = list(b.zhi) + [yz]
    labels = list(b.labels) + [f"流年·{ygz}"]
    rel = R.analyze_branches(union, label_map=labels)
    for x in rel["拱合"]:
        if not any("流年" in w for w in x["who"]):
            continue                      # 纯原局两支的拱是固有结构，归 L1，不逐年重复
        who_natal = [w for w in x["who"] if "流年" not in w]
        ju_wx = x["ju"][1]                # 「拱水」→ 水
        middle = next(m for k, v in C.SANHE_JU.items() if v == ju_wx
                      for m in k if m not in x["zhi"])
        z_n, lb = who_natal[0].split("·")[1], who_natal[0].split("·")[0]
        events.append(_mk(
            "拱", [f"流年支·{yz}", f"原局{lb}支·{z_n}"],
            f"流年支{yz}与原局{lb}支{z_n}成三合两翼、缺中神，拱出{middle}（{ju_wx}）",
            f"流年支{yz}＋原局{lb}支{z_n}拱出中神{middle}（{ju_wx}），"
            f"本年虚神{middle}挂起待用",
            SOURCE_GONG_JIA))

    # ── 夹：流年支与原局支隔一位、夹出中间之支（中间支须不现于原局∪流年）──
    present = set(union)
    for i, lb in enumerate(b.labels):
        nz = b.zhi[i]
        d = (C.zi(yz) - C.zi(nz)) % 12
        if d == 2:
            middle = C.ZHI[(C.zi(nz) + 1) % 12]
        elif d == 10:
            middle = C.ZHI[(C.zi(yz) + 1) % 12]
        else:
            continue
        if middle in present:
            continue                      # 中间支已现，夹不成立（虚拱须缺）
        events.append(_mk(
            "夹", [f"流年支·{yz}", f"原局{lb}支·{nz}"],
            f"流年支{yz}与原局{lb}支{nz}隔一位，夹出{middle}（{C.WX_ZHI[middle]}）",
            f"流年支{yz}＋原局{lb}支{nz}夹出{middle}（{C.WX_ZHI[middle]}），"
            f"本年虚神{middle}挂起待用",
            SOURCE_GONG_JIA))

    return events


def counts(events: list[dict]) -> str:
    """事件清单的速览计数串（`cli.py years` 速览表「事件」列用）：如「双冲1·伏吟1·拱1」。"""
    if not events:
        return "—"
    order = ["双冲", "双合", "伏吟", "墓库冲开", "拱", "夹"]
    cnt: dict[str, int] = {}
    for e in events:
        cnt[e["type"]] = cnt.get(e["type"], 0) + 1
    return "·".join(f"{t}{cnt[t]}" for t in order if t in cnt)


def _pair_pillar_events(src_label: str, sg: str, sz: str,
                        targets: list[tuple[str, str, str]],
                        day_master: str) -> list[dict]:
    """通用的两柱干支互动检测（双冲 / 双合 / 伏吟 / 墓库冲开），供大运与岁运共用。"""
    swx = C.WX_GAN[sg]
    out: list[dict] = []
    for t_label, ng, nz in targets:
        grel = R.pair_gan_relation(sg, ng)
        zrel = R.pair_relation(sz, nz)
        pair = [f"{src_label}·{sg}{sz}", f"{t_label}·{ng}{nz}"]
        if "六冲" in zrel and (C.KE[swx] == C.WX_GAN[ng] or C.KE[C.WX_GAN[ng]] == swx):
            out.append(_mk(
                "双冲", pair,
                f"{src_label}{sg}{sz}与{t_label}{ng}{nz}天克地冲",
                f"{t_label}逢双冲，该主题阶段性动荡",
                SOURCE_SHUANGCHONG))
        if "六合" in zrel and "天干五合" in grel:
            out.append(_mk(
                "双合", pair,
                f"{src_label}{sg}{sz}与{t_label}{ng}{nz}天合地合",
                f"{t_label}逢双合，该主题明显牵动",
                SOURCE_SHUANGHE))
        if sg == ng and sz == nz:
            out.append(_mk(
                "伏吟", pair,
                f"{src_label}{sg}{sz}与{t_label}{ng}{nz}干支全同（伏吟）",
                f"{t_label}逢伏吟，旧事重提或原地反复",
                SOURCE_FUYIN))
        if nz in MU_KU and "六冲" in zrel:
            benqi = C.CANGAN[nz][0]
            out.append(_mk(
                "墓库冲开", pair,
                f"{t_label}支{nz}（{MU_KU[nz]}）被{src_label}支{sz}冲开",
                f"冲开{MU_KU[nz]}（{nz}·本气{C.ten_god(day_master, benqi)}）",
                SOURCE_MUKU))
    return out


def dayun_events(chart, dy_gz: str) -> list[dict]:
    """大运柱 × 原局四柱的柱级事件（双冲 / 双合 / 伏吟 / 墓库冲开）。"""
    if not dy_gz or len(dy_gz) < 2:
        return []
    b = chart.bazi
    targets = [(f"原局{lb}柱", b.gan[i], b.zhi[i]) for i, lb in enumerate(b.labels)]
    return _pair_pillar_events("大运", dy_gz[0], dy_gz[1], targets, b.day_master)


def suiyun_events(chart, year: int, record: dict | None = None) -> list[dict]:
    """流年柱 × 大运柱的柱级互动（岁运并临 / 岁运天克地冲 / 岁运天地合 / 冲大运墓库）。"""
    b = chart.bazi
    r = record or chart.year_record(year)
    dy = r.get("dayun")
    if not dy or not dy.get("gz") or len(dy["gz"]) < 2:
        return []
    dgz = dy["gz"]
    return _pair_pillar_events(
        "流年", r["gan"], r["zhi"], [("大运", dgz[0], dgz[1])], b.day_master)
