# -*- coding: utf-8 -*-
"""
mingpan.relations —— 干支关系引擎
==================================
所有"合会刑冲害破"的判断只从这里出。
输入地支集合，输出结构化结果；不返回文字结论，只返回事实。
"""
from __future__ import annotations
from itertools import combinations
from . import constants as C


# ══════════════════════════════════════════════════════════════════
# 一、两地支关系
# ══════════════════════════════════════════════════════════════════
def pair_relation(a: str, b: str) -> list:
    """返回 a-b 的全部关系标签（六合/六冲/相刑/自刑/六害/相破/同支伏吟）"""
    out = []
    p = frozenset([a, b])
    if a == b:
        if a in C.ZIXING:
            out.append("自刑")
        out.append("同支")
        return out
    if p in C.FS_HE:    out.append("六合")
    if p in C.FS_CHONG: out.append("六冲")
    if p in C.FS_XING:  out.append("相刑")
    if p in C.FS_HAI:   out.append("六害")
    if p in C.FS_PO:    out.append("相破")
    return out


def pair_gan_relation(a: str, b: str) -> list:
    out = []
    p = frozenset([a, b])
    if a == b:
        return ["同干"]
    if p in {frozenset(x) for x in C.WUHE}:      out.append("天干五合")
    if p in {frozenset(x) for x in C.GAN_CHONG}: out.append("天干相冲")
    return out


# ══════════════════════════════════════════════════════════════════
# 二、集合级关系
# ══════════════════════════════════════════════════════════════════
def analyze_branches(branches, *, label_map=None) -> dict:
    """
    branches: 地支序列（可含重复，用于标注"哪一柱"）
    label_map: 与 branches 等长的标签（如 ['年','月','日','时','大运','流年']）
    返回：
      三合局 / 半合 / 三会 / 拱合 / 六合 / 六冲 / 相刑 / 六害 / 相破
      —— 每项均为 [{'zhi': [...], 'who': [...], ...}] 形式，可追溯来源
    """
    items = list(zip(branches, label_map or branches))
    zhis = [z for z, _ in items]
    present = set(zhis)

    def who(zs):
        return [f"{lbl}·{z}" for z, lbl in items if z in zs]

    res = {"三合局": [], "半合": [], "三会": [], "拱合": [],
           "六合": [], "六冲": [], "相刑": [], "六害": [], "相破": [], "伏吟": []}

    # 三合局（三支齐）
    for key, wx in C.SANHE_JU.items():
        if set(key) <= present:
            res["三合局"].append({"zhi": list(key), "ju": wx + "局", "who": who(set(key))})
    # 三会方
    for key, wx in C.SANHUI.items():
        if set(key) <= present:
            res["三会"].append({"zhi": list(key), "ju": wx + "方", "who": who(set(key))})
    # 半合（含中神才算半合）
    for a, b, wx in C.BANHE:
        if a in present and b in present:
            mid = [k for k, v in C.SANHE_JU.items() if a in k and b in k]
            if mid and mid[0][1] in (a, b):        # 含旺神
                res["半合"].append({"zhi": [a, b], "ju": wx + "半合", "who": who({a, b})})
    # 拱合（缺中神，两支夹拱）
    for key, wx in C.SANHE_JU.items():
        miss = set(key) - present
        if len(miss) == 1:
            got = set(key) & present
            m = list(miss)[0]
            if key.index(m) == 1 and len(got) == 2:      # 缺中神
                res["拱合"].append({"zhi": sorted(got), "ju": f"拱{wx}", "who": who(got)})

    # 两两关系（按【柱位对】去重，不按地支对去重）
    #   ★ 按地支对去重会把「大运/流年与某一柱同支」的重复关系吞掉：
    #     如原局日支亥、时支巳本有巳亥冲，大运再见巳时，应是「二巳冲一亥」，
    #     地支对去重只剩一条 who=['日·亥','时·巳']，大运那一冲凭空消失。
    seen = set()
    for (z1, l1), (z2, l2) in combinations(items, 2):
        poskey = tuple(sorted([(l1, z1), (l2, z2)]))
        if z1 == z2:
            # 同支 → 伏吟（大运/流年与原局同支即「伏吟本命」，旧事重提、原地打转）
            if ("伏吟",) + poskey not in seen:
                seen.add(("伏吟",) + poskey)
                res["伏吟"].append({"zhi": [z1, z2], "rel": "伏吟",
                                    "who": [f"{l1}·{z1}", f"{l2}·{z2}"]})
            if z1 in C.ZIXING and ("自刑",) + poskey not in seen:
                seen.add(("自刑",) + poskey)
                res["相刑"].append({"zhi": [z1, z2], "rel": "自刑", "who": [f"{l1}·{z1}", f"{l2}·{z2}"]})
            continue
        for rel in pair_relation(z1, z2):
            tag = (rel,) + poskey
            if tag in seen:
                continue
            seen.add(tag)
            bucket = {"六合": "六合", "六冲": "六冲", "相刑": "相刑",
                      "六害": "六害", "相破": "相破"}.get(rel)
            if bucket:
                res[bucket].append({"zhi": [z1, z2], "rel": rel,
                                    "who": [f"{l1}·{z1}", f"{l2}·{z2}"]})
    return res


def analyze_stems(stems, *, label_map=None) -> dict:
    items = list(zip(stems, label_map or stems))
    res = {"五合": [], "相冲": [], "相克": []}
    seen = set()
    for (g1, l1), (g2, l2) in combinations(items, 2):
        for rel in pair_gan_relation(g1, g2):
            if rel == "同干":
                continue
            key = (rel,) + tuple(sorted([(l1, g1), (l2, g2)]))   # 同地支：按柱位对去重
            if key in seen:
                continue
            seen.add(key)
            bucket = "五合" if rel == "天干五合" else "相冲"
            res[bucket].append({"gan": [g1, g2], "rel": rel,
                                "who": [f"{l1}·{g1}", f"{l2}·{g2}"]})
        # 相克（2026-10-20 补）：纯五行几何，不判轻重
        w1, w2 = C.WX_GAN.get(g1), C.WX_GAN.get(g2)
        if w1 and w2 and C.KE.get(w1) == w2:
            key = ("克",) + tuple(sorted([(l1, g1), (l2, g2)]))
            if key not in seen:
                seen.add(key)
                res["相克"].append({"gan": [g1, g2], "rel": f"{w1}克{w2}",
                                    "who": [f"{l1}·{g1}", f"{l2}·{g2}"]})
    return res


# ══════════════════════════════════════════════════════════════════
# 三、神煞（按基准支/干起）
# ══════════════════════════════════════════════════════════════════
# 起法说明（2026-10-20 全谱化）：
#   · 以 base_zhi 起（三合局系）：驿马、桃花、华盖、将星、劫煞、亡神、灾煞、
#     红鸾、天喜、孤辰、寡宿——起法均无争议；
#   · 以 gan 起（日干系）：天乙贵人、禄神、羊刃、文昌贵人；
#   · 月支起（天德/月德）与日柱起（阴差阳错/十灵日/魁罡）另见专用函数，
#     因为它们的基准不是「支+干」两个参数。
def shensha_of(base_zhi: str, gan: str = None) -> dict:
    """以 base_zhi（年支或日支）为基准起神煞，返回 {神煞名: 所在支}"""
    out = {
        "驿马": C.YIMA[base_zhi], "桃花": C.TAOHUA[base_zhi],
        "华盖": C.HUAGAI[base_zhi], "将星": C.JIANGXING[base_zhi],
        "劫煞": C.JIECHA[base_zhi], "亡神": C.WANGSHEN[base_zhi],
        "灾煞": C.ZAISHA[base_zhi], "红鸾": C.HONGLUAN[base_zhi],
        "天喜": C.TIANXI[base_zhi], "孤辰": C.GUCHEN[base_zhi],
        "寡宿": C.GUASU[base_zhi],
    }
    if gan:
        if gan in C.TIANYI:
            out["天乙贵人"] = list(C.TIANYI[gan])
        if gan in C.LUSHEN:
            out["禄神"] = C.LUSHEN[gan]
            out["羊刃"] = C.YANGREN[gan]
            out["文昌"] = C.WENCHANG[gan]
    return out


def shensha_month(month_zhi: str) -> dict:
    """以月支起的天德贵人／月德贵人（落点在天干）。"""
    return {"天德贵人": C.TIANDE[month_zhi], "月德贵人": C.YUEDE[month_zhi]}


def day_pillar_sha(day_gz: str) -> list:
    """日柱专名神煞：阴差阳错／十灵日／魁罡（命中即列名）。"""
    out = []
    if day_gz in C.YINCHA_YANGCHA:
        out.append("阴差阳错")
    if day_gz in C.SHILING:
        out.append("十灵日")
    if day_gz in C.KUIGANG:
        out.append("魁罡")
    return out


def has_shensha(base_zhi: str, target_zhi: str) -> list:
    """查询 target_zhi 命中了哪些（以 base_zhi 为基准的）神煞"""
    hit = []
    s = shensha_of(base_zhi)
    for name, val in s.items():
        if isinstance(val, (list, tuple)):
            if target_zhi in val:
                hit.append(name)
        elif val == target_zhi:
            hit.append(name)
    return hit


# ══════════════════════════════════════════════════════════════════
# 四、旬空
# ══════════════════════════════════════════════════════════════════
def xunkong_of(g: str, z: str) -> tuple:
    i = C.gz_index(g, z)
    if i < 0:
        return ()
    return C.xunkong(i)
