# -*- coding: utf-8 -*-
"""
mingpan.geju —— 子平格局法（事实层 · 资料）
==============================================
只做一件事：按《子平真诠》的骨架，从**月令取格** → **论成败** → **定相神**
→ **判用神真假** → **层次档**，输出**可追溯的事实与判据**。
**本模块不下吉凶断语、不返回任何分数。**

★ 与 `bazi.yongshen` 的隔离（本模块最重要的一条纪律）
  `bazi.yongshen` 是**病药／扶抑用神**，语义是**五行**（木火土金水），管「顺逆／应期」；
  本模块的「格」是**格局用神**，语义是**十神**（正官/七杀/…），管「层次／位次」。
  两套「用神」**同名异实**（《子平真诠》沈孝瞻一系 vs《神峰通考》张楠一系）：
  本模块**既不读 `bazi.yongshen`，也不往它写**；结果只放在 `analyze()` 的返回值里，
  **不挂到 Chart / BaZi 对象上**。命书里「药」谈顺逆、「格」谈位次，不许一句混用。

出处体例：古籍以**篇名**为准（《子平真诠》各篇），每条判据都带篇名与原文。
"""
from __future__ import annotations

from . import constants as C

# ══════════════════════════════════════════════════════════════════
# 表 · 十神 → 格名（比劫不能取格；建禄/月劫为命名格，另行处理）
# ══════════════════════════════════════════════════════════════════
GE_NAME = {
    "正官": "正官格", "七杀": "七杀格",
    "正财": "正财格", "偏财": "偏财格",
    "正印": "正印格", "偏印": "偏印格",
    "食神": "食神格", "伤官": "伤官格",
}

# 月令类型（《子平真诠·论用神》／《论杂气如何取用》）
SIZHONG = set("子午卯酉")     # 四仲月（专气）
SIMENG = set("寅申巳亥")      # 四孟月（多藏）
SIKU = set("辰戌丑未")        # 四库月（杂气，须透方可取格）

# 相神表（《子平真诠·论相神紧要》）：使月令用神成格的那一个字
XIANG_SHEN = {
    "正官格": ["正财", "偏财", "正印", "偏印"],   # 财生官 / 印护官
    "正财格": ["食神", "伤官", "正官", "七杀"],   # 食伤生财 / 官杀护财
    "偏财格": ["食神", "伤官", "正官", "七杀"],
    "正印格": ["正官", "七杀", "比肩", "劫财"],   # 官杀生印 / 比劫护印
    "偏印格": ["正官", "七杀", "比肩", "劫财"],
    "食神格": ["比肩", "劫财", "正财", "偏财"],   # 比劫 / 财
    "七杀格": ["食神", "正印", "偏印"],           # 食神制 / 印化
    "伤官格": ["正印", "偏印", "正财", "偏财"],   # 印制 / 财泄
}

# 破格项 → 对应救应项（用于判「败中有救 / 成中带损」）
RESCUE_OF = {
    "官逢伤": "印护官",
    "财轻比重": "官杀制劫护财",
    "食神逢枭": "财制枭",
    "七煞逢财无制": "食神制杀",
    "伤官见官": "印制伤",
}

# 篇名（每条判据的出处）
ORIGIN = {
    "取格": "《子平真诠·论用神》",
    "取格·杂气": "《子平真诠·论杂气如何取用》",
    "建禄月劫": "《子平真诠·论建禄月劫》",          # 通行篇名无「格」字
    "成败": "《子平真诠·论用神成败救应》",
    "相神": "《子平真诠·论相神紧要》",
    "用神真假": "《子平真诠·论用神》",
    "层次": "《子平真诠·论用神格局高低》",          # 通行篇名
    "调候": "《穷通宝鉴》",
}

# ★ 今拟判据：属**我们自己的判据表述**，**非《子平真诠》原文直引**，
#   渲染时不加引号（硬约束：凡加引号/书名号的直引，原文必须真实存在）。
#   —— 这些条目是「核不到出处」时按判据自述的替代写法，不再冒充古籍原文。
_NON_QUOTE_ORIGIN = {
    "伤官用印以制伤护官，属救应之法",
    "财逢劫夺，以食神化劫、官杀制劫，属救应之法",
}

# ══════════════════════════════════════════════════════════════════
# 基础工具
# ══════════════════════════════════════════════════════════════════
def _god_wx(day_wx: str, god: str) -> str:
    """某十神相对日主的**五行**（印/比劫/食伤/财/官杀 → 五行）。"""
    return C.ten_god_wx(day_wx)[C.shi_shen_group(god)]


def _is_chong(a: str, b: str) -> bool:
    return frozenset((a, b)) in C.FS_CHONG


def _tou_positions(gan_char: str, gan: list) -> list:
    """该天干（月令藏干的天干形式）出现在哪些**非日主**天干位。

    ★ 日干是日主本身，不算「透干」（《子平真诠》以月令透出为用，日主非其比）。
    """
    out = []
    for i, lab in ((0, "年干"), (1, "月干"), (3, "时干")):
        if gan[i] == gan_char:
            out.append(lab)
    return out


def _root_info(wx: str, zhi: list) -> dict:
    """某五行在四支的**根**：返回最佳根，并判该根是否被冲。

    根序：本气 / 中气（正根）＞ 余气（偏根，力微）。
    `chong`＝**能用的根全被六冲**（即无 survivor）⇒ 根受破。
    有 survivor 时取 survivor 里最强的那个作「根」。
    """
    roots = []                                   # (支, 根名, 强弱序)
    for z in zhi:
        for i, h in enumerate(C.CANGAN[z]):
            if C.WX_GAN[h] == wx:
                roots.append((z, ("本气", "中气", "余气")[min(i, 2)], min(i, 2)))
    if not roots:
        return {"has": False, "kind": None, "branch": None, "chong": False}

    def _chong(r) -> bool:
        z = r[0]
        return any(_is_chong(z, o) for o in zhi if o != z)

    alive = [r for r in roots if not _chong(r)]
    pool = alive or roots
    best = min(pool, key=lambda r: (r[2], zhi.index(r[0])))
    return {"has": True, "kind": best[1], "branch": best[0], "chong": not alive}


def _find_god(cands: list, day_gan: str, gan: list, zhi: list) -> dict:
    """在四柱中定位相神：先扫非日主天干（年/月/时），再扫四支藏干。"""
    cs = set(cands)
    for i, lab in ((0, "年干"), (1, "月干"), (3, "时干")):
        g = C.ten_god(day_gan, gan[i])
        if g in cs:
            return {"十神": g, "位置": lab}
    for i, lab in ((0, "年支"), (1, "月支"), (2, "日支"), (3, "时支")):
        for h in C.CANGAN[zhi[i]]:
            g = C.ten_god(day_gan, h)
            if g in cs:
                return {"十神": g, "位置": lab}
    return {"十神": None, "位置": None}


# ══════════════════════════════════════════════════════════════════
# ① 取格
# ══════════════════════════════════════════════════════════════════
def _month_type(mz: str) -> str:
    if mz in SIZHONG:
        return "四仲月"
    if mz in SIMENG:
        return "四孟月"
    return "四库月"


def _derive_from_gans(day_gan: str, gan: list) -> dict | None:
    """建禄 / 月劫例外：从四柱天干另寻财/官杀/印/食伤，优先级 官杀>财>印>食伤。

    同级取先透者（年→月→时）。日主本身（比肩）不参与。
    """
    PRIORITY = ("官杀", "财", "印", "食伤")
    poslab = {0: "年干", 1: "月干", 3: "时干"}
    for grp in PRIORITY:
        for i in (0, 1, 3):
            god = C.ten_god(day_gan, gan[i])
            if C.shi_shen_group(god) == grp:
                return {"grp": grp, "god": god, "lab": gan[i], "pos": poslab[i]}
    return None


def _take_ge(b) -> tuple:
    """取格。返回 (格 dict, 格神十神 or None)。"""
    day_gan = b.day_master
    gan, zhi = b.gan, b.zhi
    mz = zhi[1]
    mtype = _month_type(mz)
    cangs = list(C.CANGAN[mz])

    # ── 建禄 / 月劫（月令为日主之禄/刃之地）─────────────────────
    #   主判据走**内生十神**：月令本气对日主为「比肩」⇒建禄、「劫财」⇒月劫
    #   （《子平真诠·论建禄月劫》「禄即是劫」—— 月令本气与日主同类即比劫，
    #     此判在阴阳干上**一律成立**）。旧版只查阳干《YANGREN_BY_GAN》，
    #     故漏判阴干帝旺月（乙寅/丁巳/辛申/癸亥四盘）。
    #   ★ 土日（戊/己）寄禄于火：戊禄巳、己禄午，而巳/午本气为火（对土为**印**），
    #     「本气即比劫」不成立，故仍以禄/刃位（LUCUN_BY_GAN / YANGREN_BY_GAN）
    #     兜底，保「月令本气为比肩/劫财/**禄神**」之全（见 docs/子平格局法_调研与落地 §三）。
    #     此兜底只**并入**旧判据、不作裁剪 ⇒ 除上述四个阴干例外，行为逐字不变。
    cang0 = C.CANGAN[mz][0]
    god0 = C.ten_god(day_gan, cang0)
    if god0 == "比肩":
        is_lu, why = True, f"月令{mz}本气{cang0}为日主{day_gan}之比肩（禄）"
    elif god0 == "劫财":
        is_lu, why = False, f"月令{mz}本气{cang0}为日主{day_gan}之劫财（月劫）"
    elif mz == C.LUCUN_BY_GAN.get(day_gan):
        is_lu, why = True, f"月令{mz}为日主{day_gan}之禄（本气{cang0}属印，取禄位）"
    elif mz == C.YANGREN_BY_GAN.get(day_gan):
        is_lu, why = False, f"月令{mz}为日主{day_gan}之阳刃（本气{cang0}属印，取刃位）"
    else:
        is_lu, why = None, None
    if is_lu is not None:
        name = "建禄格" if is_lu else "月劫格"
        exc = "建禄" if is_lu else "月劫"
        d = _derive_from_gans(day_gan, gan)
        if d:
            basis = (f"{why}，比劫不能取格，改从四柱天干另寻："
                     f"{d['pos']}见{d['lab']}（{d['god']}）→ {name}")
            god = d["god"]
        else:
            basis = (f"{why}，比劫不能取格，四柱天干未见财/官杀/印/食伤 → {name}")
            god = None
        return ({"name": name, "月令": mz, "月令类型": mtype,
                 "取格依据": basis, "透干": bool(d), "例外": exc}, god)

    # ── 常格：从月令藏干取（先剔除比劫，比劫不取格）──────────────
    pool = [(h, C.ten_god(day_gan, h)) for h in cangs
            if C.shi_shen_group(C.ten_god(day_gan, h)) != "比劫"]
    if not pool:
        return ({"name": "不成格", "月令": mz, "月令类型": mtype,
                 "取格依据": "月令藏干皆比劫，比劫不能取格", "透干": False,
                 "例外": None}, None)

    tou = [(h, g) for h, g in pool if _tou_positions(h, gan)]

    if mtype == "四仲月":
        chosen = pool[0]                                   # 专气：透与不透皆取本气
    elif mtype == "四孟月":
        if tou and tou[0][0] == pool[0][0]:
            chosen = pool[0]                               # 多个透 → 取本气那个
        elif tou:
            chosen = tou[0]                                # 透哪个取哪个
        else:
            chosen = pool[0]                               # 都不透 → 本气
    else:                                                  # 四库月（杂气）
        if not tou:
            return ({"name": "不成格", "月令": mz, "月令类型": mtype,
                     "取格依据": "杂气不透，格局不清", "透干": False,
                     "例外": None}, None)
        chosen = pool[0] if tou[0][0] == pool[0][0] else tou[0]

    h, g = chosen
    idx = cangs.index(h)
    kind = ("本气", "中气", "余气")[min(idx, 2)]
    hwx = C.WX_GAN[h]
    pos = _tou_positions(h, gan)
    if pos:
        basis = f"月令{mz}中{h}{hwx}（{kind}）透{'、'.join(pos)} → {g}"
    elif mtype == "四仲月":
        basis = f"月令{mz}中{h}{hwx}（{kind}，专气）不透 → 四仲专气取本气 → {g}"
    else:
        basis = f"月令{mz}藏干皆不透，取本气{h}{hwx} → {g}"

    return ({"name": GE_NAME[g], "月令": mz, "月令类型": mtype,
             "取格依据": basis, "透干": bool(pos), "例外": None}, g)


# ══════════════════════════════════════════════════════════════════
# ② 成败（破格清单 + 救应清单）
# ══════════════════════════════════════════════════════════════════
def _broken_and_rescued(b, ge, ge_god) -> tuple:
    """逐格查表：破格清单 + 救应清单。出处《子平真诠·论用神成败救应》。"""
    day_gan, day_wx = b.day_master, b.day_master_wx
    gan, zhi = b.gan, b.zhi
    mz = zhi[1]
    detail = b.strength["detail"]
    ver = b.strength["verdict"]

    gods_other = [C.ten_god(day_gan, g) for g in (gan[0], gan[1], gan[3])]

    def tou(*names) -> bool:
        return any(x in names for x in gods_other)

    def grp_tou(grp) -> bool:
        return any(C.shi_shen_group(x) == grp for x in gods_other)

    breaks, rescues = [], []

    def brk(term, hit, quote):
        breaks.append({"项": term, "实况": hit, "原文": quote})

    def res(term, hit, quote):
        rescues.append({"项": term, "实况": hit, "原文": quote})

    mz_chong = [z for z in (zhi[0], zhi[2], zhi[3]) if _is_chong(mz, z)]

    name = ge["name"]
    if name == "正官格":
        if tou("伤官"):
            brk("官逢伤", "天干见伤官克月令正官", "官逢伤克刑冲，官格败也")
        if mz_chong:
            brk("官逢刑冲", f"月令{mz}被{'、'.join(mz_chong)}冲", "官逢伤克刑冲，官格败也")
        if any(x["项"] == "官逢伤" for x in breaks) and grp_tou("印"):
            res("印护官", "正印透干，制伤以护官", "官逢伤而透印以解之")
    elif name in ("正财格", "偏财格"):
        if detail["比劫"] >= detail["财"]:
            brk("财轻比重", f"比劫{detail['比劫']} ≥ 财{detail['财']}",
                "财轻比重，财透七煞，财格败也")
        if tou("七杀"):
            brk("财透七煞", "天干见七杀，财生煞攻身", "财轻比重，财透七煞，财格败也")
        if any(x["项"] == "财轻比重" for x in breaks) and grp_tou("官杀"):
            # 原「财逢劫而透食以化之，生官以制其劫」核不到通行本原文（且措辞有误），
            # 按修例改为**非直引的判据表述**（见 _NON_QUOTE_ORIGIN），不冒充古籍原文。
            res("官杀制劫护财", "官杀透干，制比劫以护财",
                "财逢劫夺，以食神化劫、官杀制劫，属救应之法")
    elif name in ("正印格", "偏印格"):
        if grp_tou("财") and detail["印"] < detail["财"]:
            brk("印轻逢财", f"财透而印轻（印{detail['印']} < 财{detail['财']}）",
                "印轻逢财，或身强印重而透煞，印格败也")
        if ver == "身偏强" and detail["印"] == max(detail.values()) and tou("七杀"):
            brk("身强印重而透煞", "身偏强、印最旺而七杀透",
                "印轻逢财，或身强印重而透煞，印格败也")
    elif name == "食神格":
        if tou("偏印"):
            brk("食神逢枭", "天干见偏印（枭神）夺食",
                "食神逢枭，或生财露煞，食神格败也")
        if grp_tou("财") and tou("七杀"):
            brk("生财露煞", "财透又见七杀", "食神逢枭，或生财露煞，食神格败也")
        if any(x["项"] == "食神逢枭" for x in breaks) and grp_tou("财"):
            res("财制枭", "财透干，制枭神以护食",
                "食逢枭而就煞以成格，或生财以护食")
    elif name == "七杀格":
        if grp_tou("财") and not tou("食神") and not grp_tou("印"):
            brk("七煞逢财无制", "财透而食神、印皆不透，煞无制化",
                "七煞逢财无制，七煞格败也")
        if any(x["项"] == "七煞逢财无制" for x in breaks) and tou("食神"):
            res("食神制杀", "食神透干以制煞", "煞逢食制")
    elif name == "伤官格":
        jinshui = ((day_wx == "金" and C.WX_ZHI[mz] == "水") or
                   (day_wx == "水" and C.WX_ZHI[mz] == "金"))
        if not jinshui and tou("正官"):
            brk("伤官见官", "伤官格见正官（非金水伤官，不作例外）",
                "伤官非金水而见官，或生财带煞，或佩印而伤轻身旺，伤官格败也")
        if grp_tou("财") and tou("七杀"):
            brk("生财带煞", "财透又见七杀",
                "伤官非金水而见官，或生财带煞，或佩印而伤轻身旺，伤官格败也")
        if grp_tou("印") and ver == "身偏强" and detail["食伤"] < detail["印"]:
            brk("佩印而伤轻身旺", "印透、身偏强而伤官轻",
                "伤官非金水而见官，或生财带煞，或佩印而伤轻身旺，伤官格败也")
        if any(x["项"] == "伤官见官" for x in breaks) and grp_tou("印"):
            # 原「伤官而用印，而财透伤，以去财存印」核不到《论用神成败救应》救应段，
            # 按修例改为**非直引的判据表述**（见 _NON_QUOTE_ORIGIN），不冒充古籍原文。
            res("印制伤", "印透干，制伤以护官", "伤官用印以制伤护官，属救应之法")
    elif name == "月劫格":
        if not tou("正官") and not tou("七杀"):
            brk("阳刃无官煞", "四柱无官杀（正官、七杀均不透干）", "阳刃无官煞，刃格败也")
    elif name == "建禄格":
        no_cai_guan = (not grp_tou("财")) and (not tou("正官"))
        if no_cai_guan and tou("七杀") and grp_tou("印"):
            brk("建禄月劫无财官透煞印", "无财官而煞、印并透",
                "建禄月劫，无财官，透煞印，建禄月劫之格败也")

    return breaks, rescues


def _verdict(name, breaks, rescues) -> str:
    """成格 / 败中有救 / 成中带损 / 破格 / 不成格。"""
    if name == "不成格":
        return "不成格"
    if not breaks:
        return "成格"
    have = {x["项"] for x in rescues}
    rescued = sum(1 for x in breaks if RESCUE_OF.get(x["项"]) in have)
    if rescued == 0:
        return "破格"
    if rescued == len(breaks):
        return "败中有救"
    return "成中带损"


# ══════════════════════════════════════════════════════════════════
# 主入口
# ══════════════════════════════════════════════════════════════════
def analyze(chart) -> dict:
    """子平格局事实：取格 · 成败 · 相神 · 用神真假 · 层次档（不含分数、不含断语）。"""
    b = chart.bazi
    day_gan, day_wx = b.day_master, b.day_master_wx
    gan, zhi = b.gan, b.zhi
    detail = b.strength["detail"]

    ge, ge_god = _take_ge(b)
    name = ge["name"]

    # ── ② 成败 ──────────────────────────────────────────────
    breaks, rescues = _broken_and_rescued(b, ge, ge_god)
    verdict = _verdict(name, breaks, rescues)

    # ── ③ 相神（按格名查表；建禄/月劫同其所取之格）──────────
    if name in XIANG_SHEN:
        cands = XIANG_SHEN[name]
    elif name in ("建禄格", "月劫格") and ge_god:
        cands = XIANG_SHEN.get(GE_NAME.get(ge_god, ""), [])
    else:
        cands = []
    xs = _find_god(cands, day_gan, gan, zhi)
    if xs["十神"]:
        ri_x = _root_info(_god_wx(day_wx, xs["十神"]), zhi)
        xs["有力"] = ri_x["has"]
        xs["受破"] = ri_x["chong"]
    else:
        xs["有力"] = False
        xs["受破"] = False

    # ── ④ 用神真假（根气）──────────────────────────────────
    if ge_god:
        gw = _god_wx(day_wx, ge_god)
        ri = _root_info(gw, zhi)
        zhen = ri["has"] and not ri["chong"]
        root = f"{ri['kind']}（{ri['branch']}）" if ri["has"] else "无根"
        if ri["has"]:
            note = (f"格神{ge_god}（{gw}）通根于{root}，"
                    + ("该根被冲，根气受伤 → 假" if ri["chong"] else "根气未伤 → 真"))
        else:
            note = f"格神{ge_god}（{gw}）只透天干、地支全无根 → 虚透为假"
        root_broken = ri["chong"]
    else:
        zhen, root, root_broken = False, "无根", False
        note = "建禄月劫未见财官印食透干，无从论格神之根"

    # ── ⑤ 层次六维 → 档 ─────────────────────────────────────
    xiang_ok = bool(xs["十神"]) and xs["有力"] and not xs["受破"]
    gods_other = [C.ten_god(day_gan, g) for g in (gan[0], gan[1], gan[3])]
    qing = "浊" if any((a in gods_other and b2 in gods_other) for a, b2 in
                       (("正官", "七杀"), ("正财", "偏财"), ("正印", "偏印"))) else "清"
    youbing = None if not breaks else bool(rescues)
    sunyi = (detail["比劫"] > 0 or detail["印"] > 0)

    six = {
        "月令真神得用": zhen,
        "相神有情有力": xiang_ok,
        "清浊": qing,
        "有病有药": youbing,
        "损益得当": sunyi,
        "调候": b.climate,
    }
    if name == "不成格":
        dang = "不成格"
    elif verdict == "破格":
        dang = "破格"
    elif zhen and xiang_ok and qing == "清":
        dang = "上格"
    elif zhen and (not xiang_ok or qing == "浊"):
        dang = "中格"
    else:
        dang = "下格"

    return {
        "格": ge,
        "成败": {"verdict": verdict, "破格": breaks, "救应": rescues},
        "相神": xs,
        "用神真假": {"真": zhen, "根": root, "根受破": root_broken, "说明": note},
        "层次": {"档": dang, "六维": six},
        "出处": dict(ORIGIN),
    }


# ══════════════════════════════════════════════════════════════════
# 渲染（Markdown 事实表：逐节列出，每条判据带篇名出处）
# ══════════════════════════════════════════════════════════════════
def render_markdown(res: dict) -> str:
    ge, ch = res["格"], res["成败"]
    xs, yz, lv, og = res["相神"], res["用神真假"], res["层次"], res["出处"]
    L = ["## 子平格局分析", ""]

    # 一、取格
    mt = {"四仲月": "专气", "四孟月": "多藏", "四库月": "杂气"}[ge["月令类型"]]
    L.append("### 一、取格")
    L.append(f"- 月令 **{ge['月令']}**（{ge['月令类型']} · {mt}）")
    L.append(f"- {ge['取格依据']}")
    L.append(f"- 取定：**{ge['name']}**（透干：{'是' if ge['透干'] else '否'}"
             + (f"｜例外：{ge['例外']}" if ge["例外"] else "") + "）")
    if ge["例外"]:
        L.append(f"- 出处：{og['建禄月劫']}（月令之外另寻财官印食定格——概括，非原文直引）")
    else:
        tail = (f"；{og['取格·杂气']}（杂气须透干方可取用——概括，非原文直引）"
                if ge["月令类型"] == "四库月" else "")
        L.append(f"- 出处：{og['取格']}「八字用神，专求月令」{tail}")
    L.append("")

    # 二、成败
    def _src(x):
        """出处行：真实原文以「」直引；今拟判据不加引号（直引必真的硬约束）。"""
        if x["原文"] in _NON_QUOTE_ORIGIN:
            return f"    - 出处：{og['成败']}（{x['原文']}；今拟判据，非原文直引）"
        return f"    - 出处：{og['成败']}「{x['原文']}」"

    L.append("### 二、成败")
    L.append(f"- 判定：**{ch['verdict']}**")
    if ch["破格"]:
        for x in ch["破格"]:
            L.append(f"- 破格 · {x['项']}：{x['实况']}")
            L.append(_src(x))
    else:
        L.append("- 无破格项")
    if ch["救应"]:
        for x in ch["救应"]:
            L.append(f"- 救应 · {x['项']}：{x['实况']}")
            L.append(_src(x))
    elif ch["破格"]:
        L.append("- 无救应")
    L.append("")

    # 三、相神
    L.append("### 三、相神")
    if xs["十神"]:
        L.append(f"- 相神：**{xs['十神']}**（位置 {xs['位置']}）"
                 f"｜有根：{'是' if xs['有力'] else '否'}"
                 f"｜根受破：{'是' if xs['受破'] else '否'}")
    else:
        L.append("- 相神：无（本格不见护卫之神）")
    L.append(f"- 出处：{og['相神']}「凡全局之格，赖此一字而成者，均谓之相也」")
    L.append("")

    # 四、用神真假
    L.append("### 四、用神真假（根气）")
    L.append(f"- 判：**{'真' if yz['真'] else '假'}**｜根：{yz['根']}"
             f"｜根受破：{'是' if yz['根受破'] else '否'}")
    L.append(f"- {yz['说明']}")
    # 「真假之辨，在于有根无根」核不到《论用神》正文，属今人概括 —— 去引号直引。
    L.append(f"- 出处：{og['用神真假']}（「真假」为今人概括，非原文直引）")
    L.append("")

    # 五、层次
    L.append("### 五、层次（六维 → 档）")
    L.append(f"- 档位：**{lv['档']}**")
    six = lv["六维"]
    L.append(f"- 月令真神得用：{'是' if six['月令真神得用'] else '否'}")
    L.append(f"- 相神有情有力：{'是' if six['相神有情有力'] else '否'}")
    L.append(f"- 清浊：{six['清浊']}")
    yb = six["有病有药"]
    L.append(f"- 有病有药：{'—（原局无破）' if yb is None else ('有（有破有救）' if yb else '无（有破无救）')}")
    L.append(f"- 损益得当：{'是' if six['损益得当'] else '否'}")
    L.append(f"- 调候：{six['调候']}（{og['调候']}）")
    L.append(f"- 出处：{og['层次']}「然其理之大纲，亦在有情无情、有力无力之间而已」")
    L.append("")
    L.append("> 声明：本表只列格局事实与判据，**不含吉凶断语、不含分数**；"
             "「格」为格局用神（**十神**），与病药／扶抑用神（**五行**）分属两套，互不混用。")
    return "\n".join(L)
