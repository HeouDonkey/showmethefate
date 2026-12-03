# -*- coding: utf-8 -*-
"""
mingpan.progressive —— 四阶状态递进推演引擎（v2 核心）
========================================================
把「批命 / 出命书」还原为真人师父按时间顺序逐步推演的过程：

    Stage 1   natal         本命定盘（锁定格局上限、喜忌准星、性格/事业/婚恋/健康底盘）
    Stage 1b  calibration   过往校盘（挑 2–3 个过往高敏流年核对校准；<12 岁幼童盘自动跳过）
    Stage 2   decades       大运 × 大限逐步递进（合并双轨，锁死每十年波幅上下限）
    Stage 3   year:YYYY     逐年全息推演（单年所有信息聚齐再写，写完结转给下一年；严禁跳年）
    Stage 4   synthesis     收束行动指南（节奏总表 + 实操建议 + 结语）

底层状态持久化于 `<outdir>/state.json`，既支持命令行一步步交互推演，
也支持全部完成后由 `mingpan.book` 渲染成单本实用命书 HTML/PDF。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta

from . import careers as CR
from . import constants as C
from . import events as EV
from . import geju as GJ
from . import panju as PJ
from . import relations as R

STATE_SCHEMA = "showmethefate/progressive/v2"
_SHA = {"擎羊", "陀罗", "火星", "铃星", "地空", "地劫"}


def _chart_id(chart) -> str:
    return f"{chart.dt:%Y-%m-%d_%H%M}_{chart.gender}_{chart.longitude:.4f}"


def _state_path(outdir: str) -> str:
    return os.path.join(outdir, "state.json")


def load_state(outdir: str) -> dict:
    p = _state_path(outdir)
    if not os.path.isfile(p):
        raise FileNotFoundError(f"找不到推演状态文件：{p}（请先运行 init）")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_state(outdir: str, state: dict) -> str:
    os.makedirs(outdir, exist_ok=True)
    p = _state_path(outdir)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    return p


def _parse_known_events(raw_events: list[str] | list[dict] | None) -> list[dict]:
    out: list[dict] = []
    for item in raw_events or []:
        if isinstance(item, dict):
            if "year" in item and item.get("event"):
                out.append({"year": int(item["year"]), "event": str(item["event"]).strip()})
            continue
        s = str(item).strip()
        if not s:
            continue
        sep = ":" if ":" in s else ("：" if "：" in s else None)
        if sep:
            y_str, ev = s.split(sep, 1)
            try:
                out.append({"year": int(y_str.strip()), "event": ev.strip()})
                continue
            except ValueError:
                pass
        out.append({"year": None, "event": s})
    return out


def init_workspace(chart, outdir: str, *,
                   years_from: int | None = None,
                   years_to: int | None = None,
                   status: str = "",
                   known_events: list | None = None,
                   focus: str = "",
                   current_year: int | None = None) -> dict:
    """初始化或更新递进推演工作区 `<outdir>/state.json` 并生成首步材料包。"""
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(os.path.join(outdir, "steps"), exist_ok=True)
    now_y = current_year or datetime.now().year
    y0 = years_from if years_from is not None else now_y
    y1 = years_to if years_to is not None else (y0 + 4)
    if y1 < y0:
        raise ValueError(f"流年区间反向：{y0} > {y1}")
    if y1 - y0 > 120:
        raise ValueError(f"流年区间跨度超过 120 年（{y0}–{y1}），拒绝执行")

    cid = _chart_id(chart)
    actual_age = now_y - chart.birth_year
    parsed_events = _parse_known_events(known_events)
    is_infant = (actual_age < 12) and (not parsed_events)

    p = _state_path(outdir)
    existing = None
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            old = json.load(f)
        if old.get("chart_id") == cid and old.get("schema") == STATE_SCHEMA:
            existing = old

    if existing:
        state = existing
        state["meta"].update({
            "name": chart.name or state["meta"].get("name") or "命主",
            "use_true_solar": chart.use_true_solar,
            "ziwei_time": chart.ziwei_time,
            "longitude_source": chart.longitude_source,
            "current_year": now_y,
            "years_from": y0,
            "years_to": y1,
            "is_infant": is_infant,
        })
        if status:
            state["profile"]["status"] = status
        if parsed_events:
            state["profile"]["known_events"] = parsed_events
            if (state.get("stage1b_calibration") or {}).get("mode") == "infant_skip":
                state["stage1b_calibration"] = None
        if focus:
            state["profile"]["focus"] = focus
    else:
        state = {
            "schema": STATE_SCHEMA,
            "chart_id": cid,
            "meta": {
                "name": chart.name or "命主",
                "gender": chart.gender,
                "birth_clock": chart.dt.strftime("%Y-%m-%d %H:%M"),
                "place": chart.place or "",
                "longitude": chart.longitude,
                "longitude_source": chart.longitude_source,
                "use_true_solar": chart.use_true_solar,
                "ziwei_time": chart.ziwei_time,
                "birth_year": chart.birth_year,
                "current_year": now_y,
                "years_from": y0,
                "years_to": y1,
                "is_infant": is_infant,
            },
            "profile": {
                "status": status,
                "known_events": parsed_events,
                "focus": focus,
            },
            "stage1_natal": None,
            "stage1b_calibration": None,
            "stage2_decades": None,
            "stage3_years": {},
            "stage4_synthesis": None,
        }

    if is_infant and not state.get("stage1b_calibration"):
        state["stage1b_calibration"] = {
            "completed": True,
            "mode": "infant_skip",
            "summary": f"命主当前实岁 {max(0, actual_age)} 岁（不满 12 岁且无过往事件），自动跳过往年校盘。",
            "verified_events": [],
            "calibrated_rule": "幼童盘无可验往事：12 岁前流年重点看家庭养育环境、照护变动与作息体质，不硬断个人功名与婚恋。",
        }

    save_state(outdir, state)
    nxt = next_step(chart, outdir)
    return {"state": state, "next": nxt, "state_path": p}


# ═══════════════════════════════════════════════════════════════════
# 辅助格式化与时辰贴界检测
# ═══════════════════════════════════════════════════════════════════
def _star_line(stars: list[dict]) -> str:
    if not stars:
        return "—"
    parts = []
    for s in stars:
        t = s["name"]
        if s.get("brightness"):
            t += f"[{s['brightness']}]"
        if s.get("mutagen"):
            t += f"〔生年化{s['mutagen']}〕"
        parts.append(t)
    return "、".join(parts)


def _time_boundary_check(chart) -> dict:
    """检测真太阳时是否靠近时辰交界（奇整点 ±15 分钟内高危）。"""
    geo = chart.geo()
    ts = chart.bazi.true_solar_dt
    # 时辰边界位于 01:00, 03:00, 05:00, ..., 23:00（距当天 00:00 的奇数小时）
    mins_day = ts.hour * 60 + ts.minute + ts.second / 60.0
    nearest_dist = 999.0
    nearest_boundary_min = 0
    for bh in range(1, 24, 2):
        bmin = bh * 60
        for offset in (0, -1440, 1440):
            dist = mins_day - (bmin + offset)
            if abs(dist) < abs(nearest_dist):
                nearest_dist = dist
                nearest_boundary_min = bmin + offset
    abs_dist = abs(nearest_dist)
    total_min = geo["lon_offset_min"] + geo["equation_of_time_min"]
    boundary_dt = ts.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=nearest_boundary_min)
    critical_clock_dt = boundary_dt - timedelta(minutes=total_min)
    direction = "之后" if nearest_dist >= 0 else "之前"
    return {
        "geo": geo,
        "near_boundary": abs_dist <= 15.0,
        "dist_min": round(abs_dist, 2),
        "direction": direction,
        "boundary_str": boundary_dt.strftime("%H:%M"),
        "critical_clock_str": critical_clock_dt.strftime("%H:%M:%S"),
    }


def _select_calibration_years(chart, state: dict) -> list[dict]:
    """合并用户提供的过往事件年份与系统挑选的 2–3 个高强引动过往年份。"""
    now_y = state["meta"]["current_year"]
    birth_y = chart.birth_year
    known = {e["year"]: e["event"] for e in (state.get("profile", {}).get("known_events") or [])
             if e.get("year") and e["year"] < now_y}

    scored: list[tuple[int, int]] = []
    start_scan = max(birth_y + 12, now_y - 25)
    if start_scan >= now_y:
        start_scan = birth_y + 1
    for y in range(start_scan, now_y):
        if y in known:
            continue
        r = chart.year_record(y)
        pts = sum(3 if h["level"] == "重大共振" else (2 if h["level"] == "关键引动" else 1)
                  for h in r["highlights"])
        if pts > 0:
            scored.append((pts, y))
    scored.sort(key=lambda kv: (-kv[0], -kv[1]))
    picks = [y for _, y in scored[:3]]
    all_years = sorted(set(known.keys()) | set(picks))
    return [{"year": y, "known_event": known.get(y, "")} for y in all_years]


def _find_decade_for_year(state: dict | None, year: int) -> dict | None:
    if not state or not state.get("stage2_decades"):
        return None
    for d in state["stage2_decades"].get("decades") or []:
        sy, ey = d.get("start_year"), d.get("end_year")
        if sy is not None and ey is not None and sy <= year <= ey:
            return d
    return None


def _rel_text(rels: dict) -> str:
    parts = []
    for k, items in (rels or {}).items():
        if not items:
            continue
        parts.append(f"{k}：" + "；".join(
            f"{''.join(x.get('zhi') or x.get('gan') or [])}{x.get('ju') or x.get('rel') or ''}（{'、'.join(x.get('who') or [])}）"
            for x in items
        ))
    return "｜".join(parts) or "无"


# ═══════════════════════════════════════════════════════════════════
# Stage 1：本命定盘数据包
# ═══════════════════════════════════════════════════════════════════
def build_natal_packet(chart, profile: dict | None = None, *, with_template: bool = True) -> dict:
    """生成 Stage 1 本命定盘全息包（八字精算 + 紫微本命全图 + 择业三链 + 时辰校核）。"""
    bz, zw = chart.bazi, chart.ziwei
    tb = _time_boundary_check(chart)
    geo = tb["geo"]
    cz = chart.consistency()
    pj = PJ.build(bz)
    gj = GJ.analyze(chart)
    adv = CR.career_advice(chart)
    qt = bz.qiongtong

    L: list[str] = [f"# Stage 1 · 本命定盘全息包 —— {chart.name or '命主'}（{chart.gender}）", ""]
    if profile and (profile.get("status") or profile.get("focus") or profile.get("known_events")):
        L.append("## 零、命主现实锚点")
        if profile.get("status"):
            L.append(f"- **当前处境**：{profile['status']}")
        if profile.get("focus"):
            L.append(f"- **重点关注**：{profile['focus']}")
        if profile.get("known_events"):
            evs = "；".join(
                f"{e['year']}年：{e['event']}" if e.get("year") else e["event"]
                for e in profile["known_events"]
            )
            L.append(f"- **已提供过往事件**：{evs}")
        L.append("")

    L.append("## 一、出生时间与校盘边界")
    place_lbl = geo["place"] or "未提供（暂按 120°E 东八区基准，误差风险高！）"
    L.append(f"- **钟表出生**：{geo['clock']}　**出生地**：{place_lbl}（经度 {geo['longitude']:.2f}°E）")
    L.append(f"- **真太阳时**：{geo['true_solar']}（经度差 {geo['lon_offset_min']:+.1f} 分，均时差 {geo['equation_of_time_min']:+.1f} 分，合计 {geo['total_min']:+.1f} 分）")
    if geo["hour_shifted"] or geo["day_shifted"]:
        L.append(f"- ⚠️ **校时改变干支**：真太阳时已{'跨日且' if geo['day_shifted'] else ''}跨时辰"
                 f"（钟表 {C.TIME_INDEX_CN.get(geo['time_index_clock'])} → 真太阳时 {C.TIME_INDEX_CN.get(geo['time_index_true'])}）")
    if tb["near_boundary"]:
        L.append(f"- 🚨 **【高危贴界预警】**：真太阳时落在时辰边界（{tb['boundary_str']}）{tb['direction']}仅 **{tb['dist_min']:.1f} 分钟**！"
                 f"临界钟表时刻约为 **{tb['critical_clock_str']}**；若实际出生早/晚数分钟即换时柱与命宫，必须提醒命主复核时间或通过校盘印证。")
    if cz["diffs"]:
        L.append(f"- **双历口径差异**：{cz['note']}（{'；'.join(d['pos'] + '柱 八字' + d['bazi'] + '/紫微' + d['ziwei'] for d in cz['diffs'])}）")
    L.append("")

    L.append("## 二、八字原局精算")
    L.append(f"- **四柱**：**{' '.join(bz.gz)}**　｜　**日主**：{bz.day_master}（{bz.day_master_wx}）　｜　**寒暖**：{bz.climate}")
    L.append(f"- **旬空**：年空 {'、'.join(bz.year_xunkong)}　日空 {'、'.join(bz.day_xunkong)}　｜　**胎元/命宫(八字)**：{bz.tai_yuan} / {bz.ming_gong}")
    L.append("")
    L.append("| 柱 | 干支 | 天干十神 | 坐支状态 | 干在四支通根情况 | 综合根气 | 地支藏干（十神） | 十二长生 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for p, pr in zip(bz.pillars, bz.pillar_roots):
        if pr["roots"]:
            r_txt = "、".join(
                f"{r['pos']}{r['zhi']}({r['kind']}{'·被冲' if r['chong'] else ''})"
                for r in pr["roots"]
            )
        else:
            r_txt = "无根"
        cg_txt = "、".join(f"{h}({ss})" for h, ss in zip(p["canggan"], p["canggan_shishen"]))
        L.append(f"| {p['pos']}柱 | **{p['gz']}** | {pr['shishen']} | {pr['seating']} | {r_txt} | **{pr['status']}** | {cg_txt} | {p['dishi']} |")
    L.append("")

    st = bz.strength
    tot_w = sum(bz.wuxing_power.values()) or 1.0
    wx_line = "　".join(f"{k} {v}({v / tot_w:.0%})" for k, v in bz.wuxing_power.items())
    L.append(f"- **五行力量**：{wx_line}")
    L.append(f"- **强弱结构**：帮身（{'、'.join(st['help_wx'])}）{st['help']} vs 耗身（{'、'.join(st['consume_wx'])}）{st['consume']} → 比值 **{st['ratio']}**（常规判词：**{st['verdict']}**）")
    if bz.special_frame:
        sf = bz.special_frame
        L.append(f"- ★ **特殊格局识别**：**{sf['name']}（{sf['authenticity']}）** —— {sf['reason']}")
    if bz.boundary_warning:
        L.append(f"- ⚠️ **边界敏感提示**：{bz.boundary_warning}")
    L.append(f"- **取用与忌仇**：主取 **{pj['method']}** —— 用神 **{'、'.join(pj['use']) or '—'}**；"
             f"忌神 **{'、'.join(pj['ji']) or '—'}**；仇神 **{'、'.join(pj['chou']) or '—'}**"
             + (f"；⚠️ 药助病：{'、'.join(pj['yao_aids_disease'])}" if pj["yao_aids_disease"] else ""))
    if bz.yongshen.get("conflict"):
        L.append(f"  - 注：扶抑取 {'、'.join(bz.yongshen['扶抑']['use'])}，病药取 {'、'.join(bz.yongshen['病药']['use'])}（{bz.yongshen['病药']['disease']}），两法相冲，须结合校盘确定主线。")
    L.append(f"- **《穷通宝鉴》查表**（{qt['day_master']}日生{qt['month_zhi']}月）：主用 **{'、'.join(qt['primary'])}**（辅 {'、'.join(qt['secondary'])}）—— {qt['summary']}")
    L.append(f"  - 原局落点：已透 **{'、'.join(qt['present_tou']) or '无'}**｜仅藏 **{'、'.join(qt['present_cang']) or '无'}**｜全缺待运补 **{'、'.join(qt['missing_primary']) or '无'}**")
    L.append(f"- **子平月令格局**：**{gj['格']['name']}**（{gj['成败']['verdict']}；相神：{gj['相神']['十神'] or '无'}；格神{'真' if gj['用神真假']['真'] else '假'}；档位 **{gj['层次']['档']}**）")
    L.append(f"- **原局地支关系**：{_rel_text(bz.relations)}")
    L.append(f"- **原局天干关系**：{_rel_text(bz.gan_relations)}")
    ss_yr = "、".join(f"{k}:{','.join(v) if isinstance(v, list) else v}" for k, v in bz.shensha_year.items())
    ss_dy = "、".join(f"{k}:{','.join(v) if isinstance(v, list) else v}" for k, v in bz.shensha_day.items())
    ss_m = "、".join(f"{k}:{v}" for k, v in C.TIANDE.items() if k == bz.zhi[1])
    dp_sha = "、".join(R.day_pillar_sha(bz.gz[2])) or "无"
    L.append(f"- **神煞要略**：日柱专名 **{dp_sha}**｜月令天德 {C.TIANDE[bz.zhi[1]]} / 月德 {C.YUEDE[bz.zhi[1]]}")
    L.append(f"  - 年支起：{ss_yr}")
    L.append(f"  - 日支起：{ss_dy}")
    L.append("")

    L.append("## 三、紫微斗数本命全图")
    L.append(f"- **五行局**：**{zw.five_elements_class}**　**命主**：{zw.soul_star}　**身主**：{zw.body_star}　**命宫**：{zw.soul_palace['gz']}　**身宫**：{zw.body_palace['gz']}（{zw.body_palace['name']}）　**来因宫**：{'、'.join(p['name'] for p in zw.laiyin_palace) or '—'}")
    L.append("- **生年四化（含对宫冲照）**：" + "｜".join(
        f"化{t}·{v['star']}[{v.get('brightness') or '—'}] → **{v['gong']}({v['zhi']})**（冲照 **{v.get('chong_gong')}**）"
        for t in C.SIHUA_TAGS for v in [zw.birth_sihua.get(t, {})] if v.get("gong")
    ))
    L.append("")
    L.append("| 地支 | 宫位（宫干） | 主星[亮度] / 空宫借星 | 吉辅与煞星 | 自化 / 飞冲对宫 | 三方四正与夹宫 | 大限虚岁 |")
    L.append("|---|---|---|---|---|---|---|")
    for p in zw.palace_list:
        tag = "〔身〕" if p["is_body"] else ""
        if p["majors"]:
            m_txt = _star_line(p["majors"])
        else:
            m_txt = f"**空宫**（借{p['borrow_from']}：{_star_line(p['borrowed_majors'])}）"
        minors_txt = "、".join(
            m["name"] + (f"[{m['brightness']}]" if m.get("brightness") else "")
            for m in p["minors"]
        ) or "—"
        muts = []
        if p["self_mutagen"]:
            muts.append("自化" + "".join(p["self_mutagen"]))
        if p["fly_to_opp"]:
            muts.append("飞" + "".join(p["fly_to_opp"]) + "入对宫")
        mut_txt = "；".join(muts) or "—"
        geom = zw.palace_geom[p["name"]]
        sf_names = "·".join(zw.by_zhi[x]["name"] for x in geom["三方"])
        sz_name = zw.by_zhi[geom["四正"]]["name"]
        jia_names = "·".join(zw.by_zhi[x]["name"] for x in geom["夹"])
        dx_rng = f"{p['decadal_range'][0]}–{p['decadal_range'][1]}" if p["decadal_range"] else "—"
        L.append(f"| {p['zhi']} | **{p['name']}{tag}**（{p['gan']}） | {m_txt} | {minors_txt} | {mut_txt} | 三合[{sf_names}] 对[{sz_name}] 夹[{jia_names}] | {dx_rng} |")
    L.append("")

    # 飞宫集中度简标
    tally = {p["name"]: {"禄": 0, "权": 0, "科": 0, "忌": 0} for p in zw.palace_list}
    for _src, fx in zw.feixing.items():
        for tag, v in fx.items():
            if v.get("gong"):
                tally[v["gong"]][tag] += 1
    hot = [f"{k}(禄{v['禄']}权{v['权']}科{v['科']}忌{v['忌']})" for k, v in sorted(tally.items(), key=lambda kv: -sum(kv[1].values()))[:4]]
    zero = [k for k, v in tally.items() if sum(v.values()) == 0]
    L.append(f"- **全盘飞宫聚散**：最聚宫位 {'、'.join(hot)}｜全零收化宫位 {'、'.join(zero) or '无'}")
    L.append("")

    L.append("## 四、择业方向三链参考")
    for c_item in adv["candidates"][:6]:
        L.append(f"- **[{c_item['匹配']}] {c_item['方向']}**：{c_item['why']}（例：{c_item['示例']}）")
    if adv["avoid"]:
        L.append("- **五行忌路**：" + "；".join(f"{a['wx']}（{a['why']}：{a['families']}）" for a in adv["avoid"]))
    L.append("")

    if with_template:
        L.append("## 五、Stage 1 推演任务与 JSON 模板")
        L.append("> 本步目标是**把这个人看透、把全盘天花板与喜忌准星锁死**。说直白人话，关键处括号附星曜/干支依据即可。")
        tpl = {
            "headline": "一句话定盘总断（格局量级、核心性格与主走路线）",
            "personality": "性格底色与行为模式（天性/处事/内心；括号附关键星曜/十神）",
            "career_wealth": "事业赛道、组织形态、适合岗位与财富量级上限（紫微官财+八字格局喜忌互证）",
            "family_marriage": "六亲底色与婚姻感情模式（配偶象意、相处痛点与适合节奏）",
            "health": "体质薄弱环节与作息健康底线",
            "yongshen_anchor": "全盘核心喜忌准星（综合扶抑/病药/从格/穷通真神，明确什么最帮身、什么最耗损）",
            "ceiling_note": "一生量级天花板与波幅边界（锁定什么级别的事才算大事，防后续流年一惊一乍）",
        }
        L.append("```json\n" + json.dumps(tpl, ensure_ascii=False, indent=2) + "\n```")
    return {"stage": "natal", "title": f"{chart.name or '命主'} 本命定盘全息包", "markdown": "\n".join(L)}


# ═══════════════════════════════════════════════════════════════════
# Stage 1b：过往校盘数据包
# ═══════════════════════════════════════════════════════════════════
def build_calibration_packet(chart, state: dict, *, with_template: bool = True) -> dict:
    """挑选过往高强引动年份＋用户已知大事年份，做实战校盘核验。"""
    picks = _select_calibration_years(chart, state)
    s1 = state.get("stage1_natal") or {}
    L: list[str] = [f"# Stage 1b · 过往校盘全息包 —— {chart.name or '命主'}", ""]
    if s1:
        L.append("## 继承 · Stage 1 本命定盘结论")
        L.append(f"- **总断**：{s1.get('headline', '—')}")
        L.append(f"- **喜忌准星**：{s1.get('yongshen_anchor', '—')}")
        L.append(f"- **量级边界**：{s1.get('ceiling_note', '—')}")
        L.append("")

    L.append("## 待校盘年份切片（用已发生的事实对准盘面反应）")
    L.append("")
    if not picks:
        L.append("（出生至今尚无适合校盘的成年高敏年份，请据已有本命与边界提示写明校盘基准。）")
    for item in picks:
        y = item["year"]
        r = chart.year_record(y)
        zw = r["ziwei"]
        dx_str = f"第{r['daxian']['n']}限 {r['daxian']['gong']}({r['daxian']['gz']})" if r["daxian"] else (f"童限 {r['tongxian']['gong']}" if r.get("tongxian") else "未起限")
        dy_str = f"第{r['dayun']['index']}运 {r['dayun']['gz']}({r['dayun']['gan_shishen']})" if r["dayun"] else "未起运"
        L.append(f"### {y} 年（{r['gz']}｜虚岁 {r['ziwei_age']}｜实岁 {y - chart.birth_year}）")
        if item["known_event"]:
            L.append(f"- **命主已知大事**：**{item['known_event']}**")
        L.append(f"- **运限坐标**：八字 {dy_str} ｜ 紫微 {dx_str} ｜ 流年命宫叠 **{zw['ming_gong_gong']}**（流官→{zw['guanlu_gong']}、流财→{zw['cai_gong']}、流夫→{zw['furen_gong']}）")
        if r["highlights"]:
            for h in r["highlights"]:
                L.append(f"- **[{h['level']}] {h['category']}**：{h['detail']}")
        else:
            L.append("- 高敏雷达：无强共振（以流年四化与八字合冲为主）")
        ln_sh = "；".join(
            f"化{t}·{v['star']}[{v.get('brightness') or '—'}]→{v['gong']}(流年{r['palaces_3layer'][v['zhi']]['liunian_gong']}，冲照{v.get('chong_gong')})"
            for t, v in (zw.get("sihua") or {}).items()
        )
        L.append(f"- **流年四化**：{ln_sh}")
        L.append(f"- **八字互动**：地支[{_rel_text(r['bazi']['relations'])}]｜天干[{_rel_text(r['bazi']['gan_relations'])}]")
        L.append("")

    if with_template:
        L.append("## 校盘任务与 JSON 模板")
        L.append("> 先对照已知事件或盲断这些强引动年最可能发生过的事（供命主对账），核验「时辰贴界是否成立」「本盘对哪路信号最敏感」「喜忌准星要不要微调」。")
        tpl = {
            "summary": "过往校盘综述：盘面与已知现实/强引动年份的吻合度与反应规律",
            "verified_events": [
                {
                    "year": picks[0]["year"] if picks else chart.birth_year + 18,
                    "prediction_or_match": "该年盘面核心触发与对应事件（已有事实写印证，未知写待核验盲断）",
                    "verdict": "准 / 待核 / 偏差",
                }
            ],
            "calibrated_rule": "校准后锁死的应事规律与喜忌准星（供后文大运和逐年推演继承）",
        }
        L.append("```json\n" + json.dumps(tpl, ensure_ascii=False, indent=2) + "\n```")
    return {"stage": "calibration", "title": f"{chart.name or '命主'} 过往校盘包", "markdown": "\n".join(L)}


# ═══════════════════════════════════════════════════════════════════
# Stage 2：大运 × 大限逐步递进数据包
# ═══════════════════════════════════════════════════════════════════
def build_decades_packet(chart, state: dict | None = None, *, with_template: bool = True) -> dict:
    """合并八字大运（含盖头截脚/冲提纲/补穷通）与紫微大限轨道，按时间顺序逐步推演。"""
    bz, zw = chart.bazi, chart.ziwei
    L: list[str] = [f"# Stage 2 · 大运 × 大限逐步递进全息包 —— {chart.name or '命主'}", ""]
    if state:
        s1 = state.get("stage1_natal") or {}
        s1b = state.get("stage1b_calibration") or {}
        if s1:
            L.append("## 继承 · Stage 1 & 1b 定盘与校准")
            L.append(f"- **定盘总断**：{s1.get('headline', '—')}")
            L.append(f"- **喜忌准星**：{s1.get('yongshen_anchor', '—')}")
            L.append(f"- **量级边界**：{s1.get('ceiling_note', '—')}")
        if s1b:
            L.append(f"- **校准准星**：{s1b.get('calibrated_rule', '—')}")
        L.append("")

    L.append("## 一、八字大运逐步明细（含前五年干/后五年支与原局互动）")
    L.append(f"- **起运**：{bz.qiyun['note']}（{bz.qiyun['solar']}，{'顺行' if bz.qiyun['forward'] else '逆行'}）")
    L.append("")
    for d in bz.dayun:
        if d.get("is_pre_yun"):
            if d["end_year"] < d["start_year"]:
                L.append(f"- **起运前**：出生当年（{bz.qiyun['solar']}）即交大运，无独立起运前空窗期。")
            else:
                L.append(f"- **起运前**（{d['start_year']}–{d['end_year']}，虚 {d['start_age']}–{d['end_age']} 岁）：尚未交入大运，以月柱提纲与童年家庭环境为主。")
            continue
        flags = []
        if d.get("chong_tigang"):
            flags.append("⚠️ 冲月令提纲（易换环境/变动大）")
        if d.get("chong_rizhi"):
            flags.append("⚠️ 冲日支夫妻宫（感情/家庭/内境波动）")
        if d.get("qiongtong_hit"):
            flags.append("★ " + "、".join(d["qiongtong_hit"]))
        L.append(f"### 第 {d['index']} 步运 · {d['gz']}（{d['start_year']}–{d['end_year']}｜虚 {d['start_age']}–{d['end_age']} 岁）")
        L.append(f"- **十神与干支结构**：运干 **{d['gan_shishen']}** / 运支本气 **{d.get('zhi_shishen', '—')}** ｜ **{d.get('pair_mode', '—')}** ｜ 旬空 {d['xunkong']}")
        if flags:
            L.append(f"- **关键标记**：{'；'.join(flags)}")
        nrels = d.get("natal_rels") or {}
        b_txt = _rel_text(nrels.get("branches"))
        g_txt = _rel_text(nrels.get("stems"))
        dy_evs = EV.dayun_events(chart, d["gz"])
        ev_txt = "；".join(f"{e['type']}({e['fact']})" for e in dy_evs) or "无"
        L.append(f"- **与原局互动**：地支[{b_txt}]｜天干[{g_txt}]｜柱级事件[{ev_txt}]")
    L.append("")

    L.append("## 二、紫微十二大限轨道（独立十年尺度）")
    first_dx_age = zw.daxian[0]["start_age"] if zw.daxian else 6
    if first_dx_age > 1:
        tx_items = [f"{a}岁:{zw.tongxian_of_age(a)['gong']}({zw.tongxian_of_age(a)['gz']})"
                    for a in range(1, first_dx_age) if zw.tongxian_of_age(a)]
        L.append(f"- **起限前童限（1–{first_dx_age - 1} 虚岁）**：{' → '.join(tx_items)}")
    L.append("")
    L.append("| 限 | 宫（支｜干） | 虚岁 | 公历 | 本宫主星[亮度] / 借星 | 吉辅煞 | 生年四化 | 大限宫干四化（落宫 → 冲照对宫） | 三方四正会星 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for d in zw.daxian:
        p = zw.by_zhi[d["zhi"]]
        if p["majors"]:
            m_txt = _star_line(p["majors"])
        else:
            m_txt = f"空宫(借{p['borrow_from']}:{_star_line(p['borrowed_majors'])})"
        minors = "、".join(m["name"] for m in p["minors"]) or "—"
        natal_here = [f"{v['star']}化{t}" for t, v in (zw.birth_sihua or {}).items() if v.get("gong") == p["name"]]
        dx_sh = "；".join(
            f"化{t}·{v['star']}→{v['gong']}(冲照{v.get('chong_gong')})"
            for t in C.SIHUA_TAGS for v in [(d.get("sihua") or {}).get(t, {})] if v.get("gong")
        )
        geom = zw.palace_geom[p["name"]]
        hui = []
        for z2 in geom["三方"] + [geom["四正"]]:
            q = zw.by_zhi[z2]
            qm = _star_line(q["majors"]) if q["majors"] else f"空(借{q['borrow_from']})"
            hui.append(f"{q['name']}({qm})")
        sy = chart.birth_year + d["start_age"] - 1
        ey = chart.birth_year + d["end_age"] - 1
        L.append(f"| 第{d['n']}限 | **{d['gong']}**({d['zhi']}｜{d['gan']}) | {d['start_age']}–{d['end_age']} | {sy}–{ey} | {m_txt} | {minors} | {'、'.join(natal_here) or '—'} | {dx_sh} | {'；'.join(hui)} |")
    L.append("")

    if with_template:
        y0 = (state or {}).get("meta", {}).get("years_from", chart.birth_year)
        y1 = (state or {}).get("meta", {}).get("years_to", y0 + 4)
        L.append("## 三、Stage 2 推演任务与 JSON 模板")
        L.append(f"> 按时间先后**一步接一步**推演大运（务必覆盖命主从早年到晚年的核心步数，且必须明确覆盖所看流年区间 `{y0}–{y1}` 所在的每一步运）。每一步必须锁定 `ceiling_and_floor`（十年波幅上下限），供后续逐年推演继承。")
        ex_steps = []
        for d in bz.dayun:
            if d.get("is_pre_yun"):
                continue
            if len(ex_steps) < 3 or (d["start_year"] <= y1 and d["end_year"] >= y0):
                dx_match = zw.daxian_of_age(d["start_age"] + 2)
                dx_lbl = f"第{dx_match['n']}限{dx_match['gong']}" if dx_match else "大限同步"
                ex_steps.append({
                    "label": f"第{d['index']}步 {d['gz']}运（{d['start_year']}–{d['end_year']} / {dx_lbl}）",
                    "start_year": d["start_year"],
                    "end_year": d["end_year"],
                    "direction": "顺 / 逆 / 动荡 / 守成",
                    "theme": "这十年的人生主轴（分清运干前五年与运支后五年，结合紫微大限宫位与四化）",
                    "ceiling_and_floor": "十年事件波幅上下限（最好能走多高，遇冲最多波动到什么程度）",
                    "advice": "十年期大方向建议",
                    "carry_over": "本步运结束时留给下一步运的状态结转",
                })
        tpl = {
            "summary": "一生大势曲线综述（哪几步是黄金上升期、哪几步是筑底/转型/防守期）",
            "decades": ex_steps,
        }
        L.append("```json\n" + json.dumps(tpl, ensure_ascii=False, indent=2) + "\n```")
    return {"stage": "decades", "title": f"{chart.name or '命主'} 大运×大限全息包", "markdown": "\n".join(L)}


# ═══════════════════════════════════════════════════════════════════
# Stage 3：单年全息推演数据包（全息一次配齐）
# ═══════════════════════════════════════════════════════════════════
def build_year_packet(chart, year: int, state: dict | None = None, *,
                      taiji: str | None = None,
                      with_template: bool = True) -> dict:
    """为单一年份组装完整全息包：状态继承 + 高敏雷达 + 三代十二宫矩阵 + 四化明细 + 立太极 + 八字六柱。"""
    r = chart.year_record(year)
    zw = r["ziwei"]
    bz = chart.bazi
    p3 = r["palaces_3layer"]
    actual_age = year - chart.birth_year

    L: list[str] = [f"# Stage 3 · {year}（{r['gz']}）单年全息推演包 —— {chart.name or '命主'}", ""]

    # ── 状态承接区 ──
    if state:
        s1 = state.get("stage1_natal") or {}
        s1b = state.get("stage1b_calibration") or {}
        dec = _find_decade_for_year(state, year)
        prev_y = (state.get("stage3_years") or {}).get(str(year - 1))
        L.append("## 〇、状态承接（从本命与去年接棒）")
        L.append(f"- **年份年龄**：{year} 年（实岁 {actual_age} / 紫微虚岁 {r['ziwei_age']}）"
                 + (f"｜**现实背景**：{state['profile']['status']}" if state.get("profile", {}).get("status") else ""))
        if s1:
            L.append(f"- **本命底盘**：{s1.get('headline', '—')}")
            L.append(f"- **喜忌准星**：{s1.get('yongshen_anchor', '—')}")
        if s1b:
            L.append(f"- **校盘校准**：{s1b.get('calibrated_rule', '—')}")
        if dec:
            L.append(f"- **所在大运/大限（{dec.get('label', '')} · {dec.get('direction', '')}）**：{dec.get('theme', '')}")
            L.append(f"  - **十年波幅上下限（防夸大）**：{dec.get('ceiling_and_floor', '—')}")
        if prev_y:
            L.append(f"- **上一年（{year - 1}）结转**：【{prev_y.get('headline', '')}】—— {prev_y.get('carry_over', '')}")
        L.append("")

    # ── 一、本年坐标与高敏共振雷达 ──
    L.append("## 一、本年坐标与高敏共振雷达")
    dy = r["dayun"]
    dx = r["daxian"]
    tx = r.get("tongxian")
    dy_obj = bz.dayun_of_year(year)
    dy_str = f"第{dy['index']}运 {dy['gz']}（运干{dy['gan_shishen']}，{dy_obj.get('pair_mode', '') if dy_obj else ''}）" if dy else "尚未起运"
    dx_str = f"第{dx['n']}限 {dx['gong']}({dx['gz']})" if dx else (f"童限 {tx['gong']}({tx['gz']})" if tx else "尚未起限")
    L.append(f"- **干支坐标**：流年 **{r['gz']}**（天干十神：{r['bazi']['gan_shishen']}）｜八字大运：{dy_str}｜紫微运限：{dx_str}")
    L.append(f"- **流年核心叠宫**：流年命宫＝本命 **{zw['ming_gong_gong']}({zw['ming_gong_zhi']})** ｜ 流年官禄＝本命 **{zw['guanlu_gong']}** ｜ 流年财帛＝本命 **{zw['cai_gong']}** ｜ 流年夫妻＝本命 **{zw['furen_gong']}**")
    if r["natal_sihua_repeat"]:
        L.append(f"- ★ **生年四化复现**：流年天干与紫微生年干同为「{r['gan']}」，原局先天四化整体引动！")
    if r["highlights"]:
        for h in r["highlights"]:
            L.append(f"- **[{h['level']}] {h['category']}**：{h['detail']}")
    else:
        L.append("- 本年无极端复合共振，属常规起伏年份，按四化落宫与八字生克平实断事即可。")
    L.append("")

    # ── 二、紫微三代（本命×大限×流年）十二宫全息矩阵 ──
    L.append("## 二、紫微三代十二宫全息矩阵（本命 × 大限 × 流年）")
    L.append("| 支(干) | 本命宫 | 大限宫 | 流年宫 | 主星[亮度] / 借星 | 辅煞/自化 | 落入本宫四化 | 对宫冲(忌)/照(吉)四化 | 流曜与岁将 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for b in C.ZHI:
        ent = p3[b]
        if ent["majors"]:
            m_txt = _star_line(ent["majors"])
        else:
            m_txt = f"空(借{ent['borrow_from']}:{_star_line(ent['borrowed_majors'])})"
        min_names = [m["name"] for m in ent["minors"]]
        if ent["self_mutagen"]:
            min_names.append("自化" + "".join(ent["self_mutagen"]))
        if ent["fly_to_opp"]:
            min_names.append("飞" + "".join(ent["fly_to_opp"]) + "对宫")
        sh_in = "；".join(x["label"] for x in ent["sihua_in"]) or "—"
        sh_op = "；".join(x["label"] for x in ent["sihua_opp"]) or "—"
        ly_txt = "·".join(ent["liuyao_in"] + [ent["suiqian"], ent["jiangqian"]])
        L.append(f"| {b}({ent['gan']}) | **{ent['natal_gong']}** | {ent['daxian_gong']} | {ent['liunian_gong']} | {m_txt} | {'·'.join(min_names) or '—'} | {sh_in} | {sh_op} | {ly_txt} |")
    L.append("")

    # ── 三、三代四化明细 & 流年命宫三方四正深描 ──
    L.append("## 三、四层四化去向 & 流年命宫三方四正")
    for lname, smap in [
        ("生年四化", chart.ziwei.birth_sihua),
        ("大限四化", r["daxian_sihua"] or ({} if not tx else tx["sihua"])),
        ("流年四化", zw["sihua"]),
        ("流年命宫飞化", r["liunian_ming_sihua"]),
    ]:
        if not smap:
            L.append(f"- **{lname}**：—（未起限）")
            continue
        items = []
        for t in C.SIHUA_TAGS:
            v = smap.get(t) or {}
            if not v.get("zhi"):
                continue
            ent = p3[v["zhi"]]
            opp_ent = p3[v["opp_zhi"]] if v.get("opp_zhi") else None
            eff = "冲" if t == "忌" else "照"
            opp_desc = f"，{eff}本命{opp_ent['natal_gong']}(流年{opp_ent['liunian_gong']})" if opp_ent else ""
            items.append(f"化{t}·{v['star']}[{v.get('brightness') or '—'}] → 本命{ent['natal_gong']}(流年{ent['liunian_gong']}){opp_desc}")
        L.append(f"- **{lname}**：{'｜'.join(items)}")
    L.append("")

    ln_ming_z = zw["ming_gong_zhi"]
    ln_ming_n = zw["ming_gong_gong"]
    geom = chart.ziwei.palace_geom[ln_ming_n]
    L.append(f"### 流年命宫（{ln_ming_n}·{ln_ming_z}）三方四正与夹宫")
    for role_lbl, zlist in [("本宫", [ln_ming_z]), ("三方", geom["三方"]), ("四正(对宫)", [geom["四正"]]), ("夹宫(左右邻)", geom["夹"])]:
        for zz in zlist:
            ent = p3[zz]
            ms = _star_line(ent["majors"]) if ent["majors"] else f"空(借{ent['borrow_from']}:{_star_line(ent['borrowed_majors'])})"
            L.append(f"- **{role_lbl}** 本命{ent['natal_gong']}({zz}｜流年{ent['liunian_gong']})：{ms}｜"
                     f"落入[{'、'.join(x['label'] for x in ent['sihua_in']) or '—'}]｜"
                     f"对冲照[{'、'.join(x['label'] for x in ent['sihua_opp']) or '—'}]｜"
                     f"流曜[{'、'.join(ent['liuyao_in']) or '—'}]")
    L.append("")

    # ── 四、六大事项立太极速查 ──
    L.append("## 四、重点事项立太极引动速查（太极命 / 官 / 财 / 父）")
    domains = [
        ("事业发展", "官禄宫"), ("财运收入", "财帛宫"), ("婚姻感情", "夫妻宫"),
        ("学业考证/文书", "父母宫"), ("作品产出/子女", "子女宫"), ("房产家庭", "田宅宫"),
    ]
    L.append("| 事项（立太极宫） | 太极命宫 | 太极官禄（推进/成就） | 太极财帛 | 太极父母（文书/评审/名分） |")
    L.append("|---|---|---|---|---|")
    for dname, base_p in domains:
        tj = chart.ziwei.taiji_of(base_p, p3)
        cells = []
        for k in ("命宫", "官禄宫", "财帛宫", "父母宫"):
            kp = tj["key_palaces"][k]
            hits = [f"{x['layer']}{x['tag']}" for x in kp.get("sihua_in", []) if x["layer"] in ("生年", "大限", "流年")]
            opp_ji = [f"被{x['layer']}忌冲" for x in kp.get("sihua_opp", []) if x["tag"] == "忌" and x["layer"] in ("生年", "大限", "流年")]
            marks = "·".join(hits + opp_ji) or "静"
            cells.append(f"{kp['natal_gong']}({marks})")
        L.append(f"| **{dname}**（{base_p}） | {cells[0]} | {cells[1]} | {cells[2]} | {cells[3]} |")
    L.append("")

    if taiji:
        tj_full = chart.ziwei.taiji_of(taiji, p3)
        L.append(f"### 专项换太极展开：以「{taiji}」立太极（{tj_full['base_zhi']}）")
        L.append("| 太极宫 | 本命宫 | 流年宫 | 支 | 主星[亮度] | 落入四化 | 对宫冲照四化 |")
        L.append("|---|---|---|---|---|---|---|")
        for ent in tj_full["palaces"]:
            ms = _star_line(ent["majors"]) if ent["majors"] else f"空(借{ent['borrow_from']})"
            L.append(f"| **{ent['taiji_gong']}** | {ent['natal_gong']} | {ent.get('liunian_gong', '—')} | {ent['zhi']} | {ms} | {'、'.join(x['label'] for x in ent.get('sihua_in', [])) or '—'} | {'、'.join(x['label'] for x in ent.get('sihua_opp', [])) or '—'} |")
        L.append("")

    # ── 五、八字六柱全息互动 ──
    L.append("## 五、八字六柱（原局 × 大运 × 流年）全息互动")
    byr = r["bazi"]
    L.append(f"- **流年干支**：**{r['gz']}**（流年干 **{r['gan']}**＝{byr['gan_shishen']}；流年支 **{r['zhi']}** 藏干 {'·'.join(C.CANGAN[r['zhi']])}）｜流年旬空 {'、'.join(r['xunkong'])}")
    L.append(f"- **地支互动（原局+大运+流年）**：{_rel_text(byr['relations'])}")
    L.append(f"- **天干互动（原局+大运+流年）**：{_rel_text(byr['gan_relations'])}")
    all_evs = r["events"]["suiyun"] + r["events"]["year"]
    L.append(f"- **柱级事件**：{'；'.join(e['type'] + '：' + e['fact'] for e in all_evs) or '无'}")
    L.append(f"- **流年神煞命中原局支**：{'、'.join(r['bazi_shensha']['命中本命支']) or '无'}｜**太岁/岁破**：{'、'.join(r['bazi_shensha']['太岁岁破']) or '无'}")
    L.append("")

    if with_template:
        L.append("## 六、本年推演任务与 JSON 模板")
        L.append(f"> 请只专注推演 **{year} 年**，务必结合本命上限、当前大运波幅与上一年结转状态，写出有轻重分寸、有具体盘面依据、有现实可行动作的年度详批，并把留给 {year + 1} 年的状态写进 `carry_over`。")
        tpl = {
            "year": year,
            "headline": f"{year}年（{r['gz']} · {r['ziwei_age']}虚岁）一句话定调",
            "overall": "综合今年高低势与分量（结合大运波幅上限与去年结转，避免夸大）",
            "career_study": "事业 / 学业动态与机会、阻力所在",
            "wealth": "财运与资金流向（防耗还是宜进取）",
            "love_family": "感情婚姻与家庭六亲互动",
            "health": "身体健康与情绪节奏提示",
            "action": "今年最关键的 2–3 条可执行建议",
            "check_anchor": "可证伪的年底对账标准（怎么算中、怎么算不中）",
            "carry_over": f"2句话结转：{year}年走完后，哪些局势/余波或新局面带入 {year + 1} 年",
        }
        L.append("```json\n" + json.dumps(tpl, ensure_ascii=False, indent=2) + "\n```")
    return {"stage": f"year:{year}", "title": f"{chart.name or '命主'} {year}年全息包", "markdown": "\n".join(L)}


# ═══════════════════════════════════════════════════════════════════
# Stage 4：收束与行动指南数据包
# ═══════════════════════════════════════════════════════════════════
def build_synthesis_packet(chart, state: dict, *, with_template: bool = True) -> dict:
    """汇总前序各阶全部已写结论，生成 Stage 4 收束行动指南包。"""
    s1 = state.get("stage1_natal") or {}
    s1b = state.get("stage1b_calibration") or {}
    s2 = state.get("stage2_decades") or {}
    s3 = state.get("stage3_years") or {}
    y0, y1 = state["meta"]["years_from"], state["meta"]["years_to"]
    adv = CR.career_advice(chart)

    L: list[str] = [f"# Stage 4 · 行动总纲与收束全息包 —— {chart.name or '命主'}", ""]
    L.append("## 一、前序推演全链摘要")
    L.append(f"- **本命定盘**：{s1.get('headline', '—')}")
    L.append(f"- **喜忌准星**：{s1.get('yongshen_anchor', '—')}")
    L.append(f"- **校盘校准**：{s1b.get('calibrated_rule', '—')}")
    L.append(f"- **大运大势**：{s2.get('summary', '—')}")
    L.append("")
    L.append(f"## 二、{y0}–{y1} 年逐年推进汇总")
    L.append("| 年份 | 年度定调 | 核心行动 | 结转下年 |")
    L.append("|---|---|---|---|")
    for y in range(y0, y1 + 1):
        yr = s3.get(str(y)) or {}
        L.append(f"| {y} | {yr.get('headline', '—')} | {yr.get('action', '—')} | {yr.get('carry_over', '—')} |")
    L.append("")
    L.append("## 三、择业与环境方位参考（源自用神与宫星）")
    L.append("- **有利方向**：" + "；".join(f"{c['方向']}（{c['示例']}）" for c in adv["candidates"][:4]))
    if adv["avoid"]:
        L.append("- **宜避行业/损耗源**：" + "；".join(f"{a['wx']}（{a['why']}）" for a in adv["avoid"]))
    L.append("")

    if with_template:
        L.append("## 四、Stage 4 任务与 JSON 模板")
        tpl = {
            "rhythm_overview": f"对 {y0}–{y1} 年整体节奏的提炼（哪年发力、哪年转折、哪年稳守）",
            "action_plan": "分条可执行方案（职业选择、财务风控、婚恋家庭沟通、健康作息与有利环境）",
            "closing": "全书收束：一句抓得住命门的实用忠告",
        }
        L.append("```json\n" + json.dumps(tpl, ensure_ascii=False, indent=2) + "\n```")
    return {"stage": "synthesis", "title": f"{chart.name or '命主'} 收束行动包", "markdown": "\n".join(L)}


# ═══════════════════════════════════════════════════════════════════
# 区间流年速览（供 cli.py years 使用）
# ═══════════════════════════════════════════════════════════════════
def build_years_overview(chart, y0: int, y1: int) -> dict:
    """生成区间流年双轨共振速览表（不替代逐年详批，用于快速定位重点年）。"""
    L: list[str] = [f"# {chart.name or '命主'} 流年共振速览（{y0}–{y1}）", ""]
    L.append("| 公历 | 干支 | 虚岁 | 大运 | 紫微限 | 流年命宫 | 流年四化 | 柱级事件 | 高敏共振提示 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for y in range(y0, y1 + 1):
        r = chart.year_record(y)
        zw = r["ziwei"]
        dy = r["dayun"]["gz"] if r["dayun"] else "—"
        dx = f"第{r['daxian']['n']}限{r['daxian']['gong']}" if r["daxian"] else (f"童限·{r['tongxian']['gong']}" if r.get("tongxian") else "—")
        sh = " ".join(f"{t}{v['star']}→{v['gong']}" for t, v in zw["sihua"].items())
        evs = EV.counts(r["events"]["year"] + r["events"]["suiyun"])
        hl = "；".join(f"[{h['level']}]{h['category']}" for h in r["highlights"][:3]) or "平稳"
        L.append(f"| {y} | {r['gz']} | {r['ziwei_age']} | {dy} | {dx} | {zw['ming_gong_gong']}({zw['ming_gong_zhi']}) | {sh} | {evs} | {hl} |")
    L.append("")
    return {"stage": "years_overview", "title": f"{chart.name or '命主'} {y0}–{y1} 速览", "markdown": "\n".join(L)}


# ═══════════════════════════════════════════════════════════════════
# 状态机调度与严格顺序门禁
# ═══════════════════════════════════════════════════════════════════
def current_step(state: dict) -> str:
    if not state.get("stage1_natal"):
        return "natal"
    if not state.get("stage1b_calibration"):
        return "calibration"
    if not state.get("stage2_decades"):
        return "decades"
    y0, y1 = state["meta"]["years_from"], state["meta"]["years_to"]
    s3 = state.get("stage3_years") or {}
    for y in range(y0, y1 + 1):
        if str(y) not in s3:
            return f"year:{y}"
    if not state.get("stage4_synthesis"):
        return "synthesis"
    return "done"


def progress_summary(state: dict) -> dict:
    y0, y1 = state["meta"]["years_from"], state["meta"]["years_to"]
    s3 = state.get("stage3_years") or {}
    years_done = [y for y in range(y0, y1 + 1) if str(y) in s3]
    years_todo = [y for y in range(y0, y1 + 1) if str(y) not in s3]
    return {
        "current": current_step(state),
        "natal": bool(state.get("stage1_natal")),
        "calibration": state.get("stage1b_calibration", {}).get("mode", "done") if state.get("stage1b_calibration") else False,
        "decades": bool(state.get("stage2_decades")),
        "years_done": years_done,
        "years_todo": years_todo,
        "synthesis": bool(state.get("stage4_synthesis")),
    }


def _step_filename(step: str) -> str:
    if step == "natal":
        return "01_natal"
    if step == "calibration":
        return "01b_calibration"
    if step == "decades":
        return "02_decades"
    if step.startswith("year:"):
        return f"03_year_{step.split(':', 1)[1]}"
    if step == "synthesis":
        return "04_synthesis"
    return "done"


def _extract_tpl_json(md: str) -> dict:
    idx = md.rfind("```json\n")
    if idx < 0:
        return {}
    tail = md[idx + 8:]
    end = tail.find("\n```")
    if end < 0:
        return {}
    return json.loads(tail[:end])


def next_step(chart, outdir: str, *, taiji: str | None = None) -> dict:
    """获取当前待推演阶段的数据包，并将材料与空白作答模板写入 `<outdir>/steps/`。"""
    state = load_state(outdir)
    step = current_step(state)
    if step == "done":
        return {"step": "done", "packet_path": None, "template_path": None,
                "markdown": "✅ 全部四阶推演已完成，可直接运行 `render` 合成命书！"}

    if step == "natal":
        pkt = build_natal_packet(chart, state.get("profile"))
    elif step == "calibration":
        pkt = build_calibration_packet(chart, state)
    elif step == "decades":
        pkt = build_decades_packet(chart, state)
    elif step.startswith("year:"):
        yr = int(step.split(":", 1)[1])
        pkt = build_year_packet(chart, yr, state, taiji=taiji)
    else:
        pkt = build_synthesis_packet(chart, state)

    stem = _step_filename(step)
    sdir = os.path.join(outdir, "steps")
    os.makedirs(sdir, exist_ok=True)
    p_md = os.path.join(sdir, f"{stem}.md")
    p_js = os.path.join(sdir, f"{stem}.template.json")
    with open(p_md, "w", encoding="utf-8") as f:
        f.write(pkt["markdown"])
    tpl = _extract_tpl_json(pkt["markdown"])
    with open(p_js, "w", encoding="utf-8") as f:
        json.dump(tpl, f, ensure_ascii=False, indent=2)
    return {
        "step": step,
        "title": pkt["title"],
        "packet_path": p_md,
        "template_path": p_js,
        "markdown": pkt["markdown"],
        "template": tpl,
    }


def _require_fields(payload: dict, fields: tuple[str, ...], stage_name: str) -> None:
    if not isinstance(payload, dict):
        raise ValueError(f"{stage_name} 提交内容必须是 JSON 对象")
    missing = [k for k in fields if not str(payload.get(k, "")).strip()]
    if missing:
        raise ValueError(f"{stage_name} 缺少必填非空字段：{missing}")


def apply_step(chart, outdir: str, payload: dict, *, step: str | None = None) -> dict:
    """校验顺序门禁与字段完整性，提交当前阶段结果并推进状态机。"""
    state = load_state(outdir)
    if state.get("chart_id") != _chart_id(chart):
        raise ValueError("当前生辰参数与工作区 state.json 不一致，请核对生辰或重新 init")

    expected = current_step(state)
    # 若显式指定 step，或 payload 自带 year 字段，做严格顺序校验
    target = step
    if target is None:
        if expected.startswith("year:") and "year" in payload:
            target = f"year:{int(payload['year'])}"
        elif "year" in payload and not expected.startswith("year:"):
            target = f"year:{int(payload['year'])}"
        else:
            target = expected

    # 顺序门禁校验
    if target == "natal":
        pass
    elif target == "calibration":
        if not state.get("stage1_natal"):
            raise ValueError("顺序门禁拦截：必须先完成 Stage 1（natal），才能提交校盘（calibration）")
    elif target == "decades":
        if not state.get("stage1_natal") or not state.get("stage1b_calibration"):
            raise ValueError("顺序门禁拦截：必须先完成本命定盘（natal）与校盘（calibration），才能提交大运推演（decades）")
    elif target.startswith("year:"):
        if not state.get("stage2_decades"):
            raise ValueError("顺序门禁拦截：必须先完成大运×大限推演（decades），才能逐年推演流年")
        yr = int(target.split(":", 1)[1])
        y0, y1 = state["meta"]["years_from"], state["meta"]["years_to"]
        if yr < y0 or yr > y1:
            raise ValueError(f"年份 {yr} 超出本工作区流年范围 {y0}–{y1}")
        s3 = state.get("stage3_years") or {}
        if yr > y0 and str(yr - 1) not in s3:
            raise ValueError(f"严禁跳年推演：必须先完成 {yr - 1} 年推演，才能提交 {yr} 年！")
    elif target == "synthesis":
        if expected != "synthesis" and expected != "done":
            raise ValueError(f"顺序门禁拦截：当前尚在「{expected}」，必须逐年全部写完才能提交收束（synthesis）")
    else:
        raise ValueError(f"未知或已完成的阶段：{target}")

    # 字段校验与写入
    if target == "natal":
        _require_fields(
            payload,
            ("headline", "personality", "career_wealth", "family_marriage",
             "health", "yongshen_anchor", "ceiling_note"),
            "Stage 1 (natal)",
        )
        state["stage1_natal"] = dict(payload)
    elif target == "calibration":
        _require_fields(payload, ("summary", "calibrated_rule"), "Stage 1b (calibration)")
        ve = payload.get("verified_events")
        if not isinstance(ve, list):
            raise ValueError("Stage 1b (calibration) 的 verified_events 必须是数组")
        state["stage1b_calibration"] = {**payload, "completed": True, "mode": "calibrated"}
    elif target == "decades":
        _require_fields(payload, ("summary",), "Stage 2 (decades)")
        decs = payload.get("decades")
        if not isinstance(decs, list) or not decs:
            raise ValueError("Stage 2 (decades) 的 decades 必须是非空数组")
        for idx, d in enumerate(decs):
            _require_fields(
                d, ("label", "direction", "theme", "ceiling_and_floor", "advice", "carry_over"),
                f"Stage 2 decades[{idx}]",
            )
            if "start_year" not in d or "end_year" not in d:
                raise ValueError(f"Stage 2 decades[{idx}] 缺少 start_year / end_year")
        state["stage2_decades"] = dict(payload)
    elif target.startswith("year:"):
        yr = int(target.split(":", 1)[1])
        if int(payload.get("year", yr)) != yr:
            raise ValueError(f"提交 JSON 的 year={payload.get('year')} 与目标年份 {yr} 不符")
        _require_fields(
            payload,
            ("headline", "overall", "career_study", "wealth",
             "love_family", "health", "action", "check_anchor", "carry_over"),
            f"Stage 3 (year:{yr})",
        )
        state.setdefault("stage3_years", {})[str(yr)] = {**payload, "year": yr}
    elif target == "synthesis":
        _require_fields(
            payload, ("rhythm_overview", "action_plan", "closing"), "Stage 4 (synthesis)"
        )
        state["stage4_synthesis"] = dict(payload)

    save_state(outdir, state)
    nxt_step = current_step(state)
    nxt_info = next_step(chart, outdir) if nxt_step != "done" else None
    return {
        "applied": target,
        "next_step": nxt_step,
        "next_packet": nxt_info["packet_path"] if nxt_info else None,
        "next_template": nxt_info["template_path"] if nxt_info else None,
        "progress": progress_summary(state),
    }
