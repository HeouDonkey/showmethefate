# -*- coding: utf-8 -*-
"""
mingpan.careers —— 择业落点（事实层 · 资料）
=============================================
只做一件事：把「该往哪个方向择业」拆成**可追溯的三条链**，输出候选项与依据。
**本模块不下吉凶断语、不写「你适合当 X」**——那是命书撰写者的活。

三条链（互相独立取证，同向才写进命书）：

  ① 五行链：用神五行 → 行业族 → 具体行当与岗位
     用神 = 该走的方向（顺）｜病 = 忌（逆）｜用神所生 = 输出口（通）
  ② 十神链：十神强度 → 岗位性质（做什么）
     印＝积累/资历｜比劫＝手艺/同行｜食伤＝输出/创造｜财＝经营｜官杀＝职级/规范
     ★ 若某十神本身就是用神 ⇒ 该性质即「该走的路」；若某十神是病 ⇒ 该性质须节制
  ③ 宫星链：紫微官禄/命/迁移宫星曜 → 组织形态与工作方式（在哪做、怎么做）

三条链各自带 evidence（依据标签），命书里逐条可追。

口径声明：行业/星曜的对应取自传统通说（五行行业分类、斗数星性），属**资料**不是定论；
匹配度高 ≠ 吉，只表示「与用神同向、耗损小」。
"""
from __future__ import annotations

from . import constants as C
from . import panju as PJMOD

# ══════════════════════════════════════════════════════════════════════════
# 表 1 · 五行 → 行业族 → 具体行当与岗位
# ══════════════════════════════════════════════════════════════════════════
INDUSTRY = {
    "金": {
        "label": "金 · 精密与法度",
        "note": "金主肃杀、边界、规范——把东西做精、把标准立起来",
        "families": [
            ("精密制造", ["机械·精密仪器", "半导体·电子硬件", "汽车与零部件",
                          "医疗器械", "军工·航天·航空"]),
            ("金融", ["银行·证券·基金", "保险精算", "会计·审计", "风控·合规"]),
            ("法度", ["法律·律所·法务", "标准·计量·质检认证", "安全·保密·信息安全"]),
            ("器物", ["工具·模具", "钟表·珠宝·精工"]),
        ],
        "roles": ["硬件/结构/工艺工程师", "质量与认证工程师", "精算师", "审计师",
                  "法务·合规官", "标准工程师", "风控分析师", "信息安全工程师"],
    },
    "水": {
        "label": "水 · 信息与流通",
        "note": "水主智、流动、润泽——把信息理清、把知识传下去",
        "families": [
            ("信息", ["软件·系统", "数据·算法·人工智能", "网络安全", "通信·网络"]),
            ("流通", ["物流·供应链", "贸易·外贸", "航运·水务", "交通"]),
            ("润泽", ["教育·科研", "咨询·智库", "传媒·出版", "医疗健康服务"]),
        ],
        "roles": ["软件工程师·架构师", "数据科学家·算法工程师", "安全研究员",
                  "高校教师·研究员", "咨询顾问·分析师", "编辑·技术作者·撰稿"],
    },
    "木": {
        "label": "木 · 生发与文教",
        "note": "木主生发、条达——把想法长成东西（用神所生，可作输出口）",
        "families": [
            ("文教", ["出版·编辑", "教育培训", "文化·内容"]),
            ("生发", ["医药·中医", "农林·园林", "纺织·服饰", "木材·家具"]),
            ("策划设计", ["规划·策划", "设计"]),
        ],
        "roles": ["内容创作者", "编辑", "教育培训师", "规划师", "设计师", "医药研发"],
    },
    "土": {
        "label": "土 · 承载与基建",
        "note": "土主厚重、承载与制度化沉淀（视本盘为喜为忌定深浅）",
        "families": [
            ("建设与资产", ["建筑·工程土木", "地产·不动产运营", "基础设施·园区管理"]),
            ("制造与资源", ["矿业·能源开采", "新材料·陶瓷·水泥", "现代农业·仓储物流"]),
            ("治理与中台", ["风控·合规·内审", "运营支撑·行政体系", "标准建设·质量保障"]),
        ],
        "roles": ["项目总监/工程交付", "风控合规与标准体系", "运营中台与资源统筹", "供应链与仓储调度", "不动产/园区管理"],
    },
    "火": {
        "label": "火 · 能源与传播",
        "note": "火主光明、热能、传播与前台影响力（视本盘喜忌定攻守）",
        "families": [
            ("能源与硬科技", ["电力·新能源·光伏", "算力中心·光电半导体", "航空航天·热能动力"]),
            ("内容与品牌", ["品牌传播·公关", "新媒体·影视内容", "教育培训·演讲咨询"]),
            ("消费与体验", ["文旅·酒店餐饮", "美妆时尚·消费品营销", "赛事演出·体育竞技"]),
        ],
        "roles": ["品牌/市场与对外传播", "能源与算力基础设施", "产品布道与咨询培训", "内容制作与活动统筹", "前台业务开拓"],
    },
}

# ══════════════════════════════════════════════════════════════════════════
# 表 2 · 十神 → 岗位性质（做什么）
# ══════════════════════════════════════════════════════════════════════════
SHISHEN_ROLE = {
    "印":  {"label": "印 · 学术·资历·文书", "way": "靠积累与资历立身",
            "roles": ["研究员·学者", "教师·讲师", "资深工程师/技术专家",
                      "分析师·情报/文献", "评审·鉴定·标准起草", "档案·资料"],
            "warn": "印为病时：不宜一味加学历/职称求解——印多反埋没日主，须以实作与输出破局"},
    "比劫": {"label": "比劫 · 同行·手艺·独立", "way": "靠自己的手艺与同行网络",
            "roles": ["独立顾问", "技术负责人", "同业合作者", "自由职业·个人工作室"],
            "warn": "比劫弱时：独立门户吃力，宜先借平台练手，再谈自立"},
    "食伤": {"label": "食伤 · 输出·创造·表达", "way": "靠把东西做出来、说出来",
            "roles": ["研发/工程设计", "产品·技术方案", "写作·内容·科普",
                      "设计与实现", "教学·讲授", "开源/作品型产出"],
            "warn": ""},
    "财":  {"label": "财 · 经营·交易·调度", "way": "靠经营与资源调度",
            "roles": ["商务·运营", "投资·投研", "销售·市场开拓", "采购·供应链"],
            "warn": "财为忌或不透时：宜「管钱」不宜「赌钱」，经营型岗位须配风控"},
    "官杀": {"label": "官杀 · 职级·规范·责任", "way": "靠体系与责任",
            "roles": ["体制内专业技术岗", "大机构职级岗", "管理与审核·监督",
                      "合规·质控·安全"],
            "warn": "官杀压身时：可入有规范的体系做专业岗，不宜争实权与拼抢"},
}

# ══════════════════════════════════════════════════════════════════════════
# 表 3 · 紫微星曜 → 星性取向（组织形态 / 工作方式）
# ══════════════════════════════════════════════════════════════════════════
STAR_TRAIT = {
    "天梁": ("荫星·把关·评审", "顾问/评审/监督/教学/医疗/风控", "替人把关、替人担责"),
    "天同": ("福星·和缓·不喜争", "稳定平台·服务型·生活型部门", "不做激烈竞争"),
    "紫微": ("帝星·统御·负责", "主导一方·负责制岗位", "挂帅、担总责"),
    "天府": ("库星·管理·稳重", "管理/财务/后勤/资产", "管资源、守盘子"),
    "太阴": ("财星·细腻·静", "财务/规划/内务/不动产", "细算、长线"),
    "太阳": ("显星·外照·公益", "对外/公共/传播/教育", "台前、对外"),
    "武曲": ("财星·刚断·执行", "金融/实业/审计/工程", "硬指标、务实"),
    "天机": ("智星·变通·谋划", "策划/研究/技术/分析", "动脑、机变"),
    "贪狼": ("欲星·交际·多才", "市场/公关/多元经营", "多线、交际"),
    "巨门": ("暗星·口舌·钻研", "研究/法律/审计/口才型", "深挖、辨析"),
    "天相": ("印星·辅佐·公正", "辅佐/文书/合规/协调", "居中协调"),
    "七杀": ("将星·刚硬·独立", "开创/一线/压力型岗位", "独当一面"),
    "破军": ("耗星·破立·变革", "变革/攻坚/项目制", "破旧立新"),
    "文昌": ("文星·书写·科第", "文书/学术/写作/考试型", "靠笔、靠考"),
    "文曲": ("才星·才艺·表达", "创作/表达/艺术", "靠才艺"),
    "左辅": ("辅星·协作", "协作/辅助位/团队", "做副手、成团队"),
    "右弼": ("弼星·助力", "协作/辅助位/团队", "做副手、成团队"),
    "禄存": ("禄星·保守·积累", "稳收/积累型", "稳中积"),
    "擎羊": ("刑星·锋利", "技术攻坚/竞争位", "锋利易摩擦"),
    "陀罗": ("暗星·拖磨·坚持", "长期打磨型", "慢工"),
    "火星": ("火星·急·爆发", "短线/攻坚", "快而急"),
    "铃星": ("火星·阴·隐忍", "隐忍型/危机处理", "忍而后发"),
    "地空": ("空星·虚·创意", "创意/务虚", "想法多"),
    "地劫": ("劫星·夺·意外", "变革/风险位", "易波动"),
    "天魁": ("贵人·阳", "有长辈/上级贵人", "上助"),
    "天钺": ("贵人·阴", "有平辈/异性贵人", "平助"),
}

# 十神 → 五行（相对日主；与 bazi._build_strength 同一套关系，不另起口诀）
def _god_of_wx(bz) -> dict:
    """返回 {五行: 十神名}。日主为我：印＝生我、比劫＝同我、食伤＝我生、财＝我克、官杀＝克我。"""
    me = bz.day_master_wx
    yin = {k for k, v in C.SHENG.items() if v == me}
    bijie = {me}
    shishang = {C.SHENG[me]}
    cai = {C.KE[me]}
    guansha = {k for k, v in C.KE.items() if v == me}
    m = {}
    for wx in yin:
        m[wx] = "印"
    for wx in bijie:
        m[wx] = "比劫"
    for wx in shishang:
        m[wx] = "食伤"
    for wx in cai:
        m[wx] = "财"
    for wx in guansha:
        m[wx] = "官杀"
    return m


def _path_wx(pj) -> list:
    """五行链：用神（主）／用神所生（辅）／忌（病∪克药者）／仇（生助病者）。

    去重规则：**忌路优先**——某五行若既是用神所生、又是忌或仇，
    只保留忌路（逆向更该被看见）。
    `pj` ＝ `panju.build(bz)`（唯一出处，2026-10-08 定案「方案丙」）。
    """
    use = list(pj["use"])
    aux = sorted({C.SHENG[w] for w in use} - set(use))          # 用神所生 = 输出口
    avoid, why_avoid = [], {}
    for w in pj["ji"]:
        avoid.append(w)
        why_avoid[w] = "病" if w == pj["disease"] else "伤药·克用神"
    for w in pj["chou"]:
        if w not in avoid:
            avoid.append(w)
            why_avoid[w] = "仇·助病"
    aux = [w for w in aux if w not in avoid]                    # 忌路优先，去重
    out = []
    for wx in use:
        out.append({"wx": wx, "rank": "主路", "why": "用神五行"})
    for wx in aux:
        out.append({"wx": wx, "rank": "辅路", "why": "用神所生（输出口）"})
    for wx in avoid:
        out.append({"wx": wx, "rank": "忌路", "why": why_avoid[wx]})
    return out


def _path_shishen(bz, pj) -> list:
    """十神链：按强度排序，标注是否属用神侧／病源侧。"""
    wx2god = _god_of_wx(bz)
    detail = bz.strength["detail"]
    use = set(pj["use"])
    disease = pj["disease"]
    rows = []
    for god, val in sorted(detail.items(), key=lambda kv: -kv[1]):
        wx = next((w for w, g in wx2god.items() if g == god), None)
        if wx in use:
            fit = "用神"
        elif wx == disease:
            fit = "病源"
        else:
            fit = "—"
        rows.append({"god": god, "wx": wx, "value": val, "fit": fit,
                     **SHISHEN_ROLE[god]})
    return rows


def _palace(z, name):
    return next((p for p in z.palace_list if p["name"] == name), None)


def _mode(z) -> dict:
    """宫星链：官禄宫（事业主场）＋命宫（本人气质）＋迁移宫（在外形象）
    ＋ 官禄宫宫干四化（事业资源流向）→ 组织形态与工作方式。"""
    org, style, ev = [], [], []
    for pname, role in (("官禄宫", "事业主场"), ("命宫", "本人气质"), ("迁移宫", "在外形象")):
        p = _palace(z, pname)
        if not p:
            continue
        stars = (p.get("majors") or []) or (p.get("stars_all") or [])[:2]
        for s in stars[:2]:
            nm = s.get("name") if isinstance(s, dict) else s
            bri = s.get("brightness") if isinstance(s, dict) else None
            t = STAR_TRAIT.get(nm)
            if not t:
                continue
            kind, forms, style_txt = t
            if pname == "官禄宫":
                org.append(forms)
            style.append(f"{style_txt}")
            tag = f"{nm}[{bri}]" if bri else nm
            weak = "　⚠️[陷]力弱或取反，该取向须打折看" if bri == "陷" else ""
            ev.append(f"{pname}（{p['zhi']}）{tag}——{kind} ⇒ {forms}{weak}")
        if p.get("empty_major"):
            ev.append(f"{pname}（{p['zhi']}）无主星 ⇒ 本宫不主动定位，须借对宫与全局")
    # 官禄宫宫干四化：事业这条线把资源/麻烦投向哪里
    fx = z.feixing.get("官禄宫", {})
    hits, back = [], []
    for t in ("禄", "权", "科", "忌"):
        v = fx.get(t) or {}
        if v.get("gong"):
            hits.append(f"化{t}·{v.get('star', '—')}→{v['gong']}")
            if v["gong"] == "命宫":
                back.append(f"{t}·{v.get('star')}")
    if back:
        ev.append(f"官禄宫宫干 {'、'.join(back)} **双双落回命宫** "
                  f"⇒ 事业成果最终汇到「本人」身上（事业荣身之象）")
    if hits:
        ev.append("官禄宫四化去向：" + "、".join(hits))
    return {"org": org, "style": style, "evidence": ev}


def career_advice(chart) -> dict:
    """择业落点：三条链各自取证，再合成候选清单。返回 dict（不含吉凶断语）。"""
    bz = chart.bazi
    z = chart.ziwei
    PJ = PJMOD.build(bz)                      # 判据层（唯一出处）
    wx_path = _path_wx(PJ)
    gods = _path_shishen(bz, PJ)
    mode = _mode(z)

    industries = []
    for row in wx_path:
        tbl = INDUSTRY.get(row["wx"])
        if not tbl:
            continue
        industries.append({**row, **tbl})

    # 合成候选：用神十神 × 用神行业 → 具体方向（去重、具体者优先）
    use = set(PJ["use"])
    wx2god = _god_of_wx(bz)
    candidates, seen = [], set()

    def _add(direction, match, why, ex):
        if direction in seen:
            return
        seen.add(direction)
        candidates.append({"方向": direction, "匹配": match, "why": why, "示例": ex})

    crossed_wx = set()
    for g in gods:
        if g["fit"] == "用神" and g["wx"] in use:
            tbl = INDUSTRY.get(g["wx"], {})
            crossed_wx.add(g["wx"])
            _add(f"{tbl.get('label', g['wx'])}　×　{g['label'].split(' · ')[-1]}", "首选",
                 f"该行属用神（{g['wx']}），且其十神「{g['god']}」正是本盘取用的性质"
                 f"（强度 {g['value']}）—— 顺路且省力",
                 "、".join((tbl.get("roles") or [])[:4]))
    for row in wx_path:
        tbl = INDUSTRY.get(row["wx"], {})
        if row["rank"] == "主路" and row["wx"] not in crossed_wx:
            _add(tbl.get("label", row["wx"]), "首选",
                 f"用神五行（{row['why']}）——方向对，靠后天投入补强度",
                 "、".join((tbl.get("roles") or [])[:5]))
        elif row["rank"] == "辅路":
            _add(tbl.get("label", row["wx"]), "可选",
                 f"{row['why']}——可作输出的落点，不宜当主业主轴",
                 "、".join((tbl.get("roles") or [])[:4]))
    # 官杀：体系内专业岗（可入但须约束）
    gs = next((g for g in gods if g["god"] == "官杀"), None)
    if gs and gs["fit"] != "用神":
        _add("有规范体系中的「专业技术岗」（非实权岗）", "可选",
             f"官杀强度 {gs['value']}（第{_rank_of(gods, '官杀')}位）——可借体系立身；"
             f"{SHISHEN_ROLE['官杀']['warn']}",
             "体制内技术岗、大机构专家岗、标准/质控/审核")
    # 组织形态（在哪做）——由宫星链给出
    if mode["org"]:
        _add("组织形态（在哪做）", "参考",
             "紫微官禄宫取向 —— 决定「进什么类型的平台」",
             "；".join(dict.fromkeys(mode["org"])))

    avoid = []
    for row in wx_path:
        if row["rank"] == "忌路":
            tbl = INDUSTRY.get(row["wx"], {})
            avoid.append({"wx": row["wx"], "why": row["why"],
                          "families": "、".join(f for f, _ in tbl.get("families", [])),
                          "detail": "；".join(f"{f}（{'、'.join(xs[:3])}）"
                                             for f, xs in tbl.get("families", []))})

    return {
        "input": {
            "use_wx": list(bz.yongshen["candidates"]),
            "method": bz.yongshen["method"],
            "disease": (bz.yongshen["病药"].get("disease")
                        if bz.yongshen["method"] == "病药" else None),
            "dominant": (bz.yongshen["病药"].get("dominant")
                         if bz.yongshen["method"] == "病药" else None),
            "ji": list(PJ["ji"]),
            "chou": list(PJ["chou"]),
            "yao_aids_disease": list(PJ["yao_aids_disease"]),
            "verdict": bz.strength["verdict"],
            "ratio": bz.strength["ratio"],
            "detail": bz.strength["detail"],
            "wx2god": wx2god,
        },
        "industries": industries,
        "gods": gods,
        "mode": mode,
        "candidates": candidates,
        "avoid": avoid,
    }


def _rank_of(gods, name):
    for i, g in enumerate(gods, 1):
        if g["god"] == name:
            return i
    return "-"


# ══════════════════════════════════════════════════════════════════════════
# 渲染
# ══════════════════════════════════════════════════════════════════════════
def render_markdown(adv: dict) -> str:
    i = adv["input"]
    L = []
    L.append("# 择业落点（三链取证）")
    L.append("")
    L.append(f"- 用神（{i['method']}）：**{'、'.join(i['use_wx'])}**　"
             + (f"病：{i['dominant']}（{i['disease']}）　" if i["dominant"] else "无独旺之病　")
             + f"身强弱：{i['verdict']} {i['ratio']}")
    L.append(f"- 十神强度：" + "、".join(
        f"{k} {v}" for k, v in sorted(i["detail"].items(), key=lambda kv: -kv[1])))
    L.append(f"- 十神↔五行：{'、'.join(f'{w}={g}' for w, g in i['wx2god'].items())}")
    L.append(f"- **忌神**（病∪克药者）：{'、'.join(i.get('ji') or []) or '—'}　"
             f"｜**仇神**（生助病者）：{'、'.join(i.get('chou') or []) or '—'}")
    if i.get("yao_aids_disease"):
        L.append(f"- ⚠️ **药助病**：{'、'.join(i['yao_aids_disease'])}"
                 f"——该五行既是药、又生助病，药不清纯，宜另择替代药")
    L.append("")
    L.append("## 一、五行链：用神 → 行业")
    L.append("")
    for row in adv["industries"]:
        mark = {"主路": "★", "辅路": "○", "忌路": "×"}[row["rank"]]
        L.append(f"### {mark} {row['label']}（{row['wx']} · {row['rank']} · {row['why']}）")
        if row.get("families"):
            for fam, xs in row["families"]:
                L.append(f"- **{fam}**：{'、'.join(xs)}")
        if row.get("roles"):
            L.append(f"- 岗位示例：{'、'.join(row['roles'])}")
        L.append("")
    L.append("## 二、十神链：岗位性质（做什么）")
    L.append("")
    L.append("| 序 | 十神 | 五行 | 强度 | 与用神 | 岗位性质 | 取向 |")
    L.append("|---|---|---|---|---|---|---|")
    for n, g in enumerate(adv["gods"], 1):
        L.append(f"| {n} | {g['label']} | {g['wx']} | {g['value']} | {g['fit']} | "
                 f"{'、'.join(g['roles'][:3])} | {g['way']} |")
    L.append("")
    for g in adv["gods"]:
        if g["fit"] == "病源" and g["warn"]:
            L.append(f"> ⚠️ **{g['god']}为病源**：{g['warn']}")
    L.append("")
    L.append("## 三、宫星链：组织形态与工作方式（在哪做·怎么做）")
    L.append("")
    for e in adv["mode"]["evidence"]:
        L.append(f"- {e}")
    L.append("")
    L.append("## 四、候选清单")
    L.append("")
    L.append("| 方向 | 匹配 | 依据 | 示例岗位 |")
    L.append("|---|---|---|---|")
    for c in adv["candidates"]:
        L.append(f"| {c['方向']} | {c['匹配']} | {c['why']} | {c['示例']} |")
    L.append("")
    L.append("## 五、忌路（回避方向）")
    L.append("")
    for a in adv["avoid"]:
        L.append(f"- **{a['wx']}**（{a['why']}）：{a['detail']}")
    L.append("")
    L.append("> 声明：行业与星曜的对应取自传统通说，属**资料**不是定论；"
             "匹配度高只表示「与用神同向、耗损小」，非吉凶判词。")
    return "\n".join(L)
