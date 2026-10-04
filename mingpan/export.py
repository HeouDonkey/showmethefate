# -*- coding: utf-8 -*-
"""
mingpan.export —— 导出层
=========================
只读 Chart，不重算任何数据。输出 JSON（给程序）与 Markdown（给人）。
"""
from __future__ import annotations
import json
import os

from . import constants as C


def _star_str(stars) -> str:
    parts = []
    for s in stars:
        t = s["name"]
        if s.get("brightness"):
            t += f"[{s['brightness']}]"
        if s.get("mutagen"):
            t += f"[化{s['mutagen']}]"
        parts.append(t)
    return "·".join(parts) or "—"


def to_json(chart, path: str, *, with_timeline: bool = False,
            year_from: int | None = None, year_to: int | None = None) -> str:
    d = chart.to_dict(with_timeline=with_timeline,
                      year_from=year_from, year_to=year_to)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return path


def summary_md(chart) -> str:
    """一份紧凑的 Markdown 摘要：八字 + 紫微 + 四化 + 飞宫四化"""
    bz, zw = chart.bazi, chart.ziwei
    L = []
    A = L.append
    A(f"# {chart.name or '命盘'}　排盘摘要")
    A("")
    A(f"- 出生（钟表）：{bz.clock_dt:%Y-%m-%d %H:%M}　性别：{chart.gender}")
    if bz.use_true_solar:
        A(f"- 真太阳时：{bz.true_solar_dt:%Y-%m-%d %H:%M:%S}"
          f"（经度校正 {bz.lon_offset_minutes:+.1f} 分，均时差 {bz.eot_minutes:+.1f} 分）")
    A(f"- 农历：{bz.lunar}　时辰：{C.TIME_INDEX_CN.get(zw.time_index)}")
    A(f"- 四柱：**{' '.join(bz.gz)}**　　日主：{bz.day_master}（{bz.day_master_wx}）")
    A(f"- 五行力量：{bz.wuxing_power}　→ {bz.strength['verdict']}"
      f"（帮身 {bz.strength['help']} : 耗身 {bz.strength['consume']}）")
    A(f"  十神力量：{bz.strength['detail']}")
    ys = bz.yongshen
    A(f"- **用神（{ys['method']}取用）：{'、'.join(ys['candidates'])}**　—　{ys['reason']}")
    if ys["病药"]["disease"]:
        A(f"  病药：{ys['病药']['disease']}　主气 {ys['病药']['dominant']}"
          f"占 {ys['病药']['dominant_share']:.0%}")
    if ys["conflict"]:
        A(f"  ⚠️ 扶抑取用得 {'、'.join(ys['扶抑']['use'])}，与病药取用 "
          f"{'、'.join(ys['病药']['use'])} **相冲**——已采病药（扶抑只看强弱，病药看病在何处）")
    if ys["调候"]["use"]:
        A(f"  调候：{ys['调候']['climate']}，宜 {'、'.join(ys['调候']['use'])}"
          f"（月令 {ys['调候']['month_zhi']}·{ys['调候']['month_wx']}）")
    A(f"- 格局寒暖：{bz.climate}　命宫(八字)：{bz.ming_gong}　身宫(八字)：{bz.shen_gong}")
    A(f"- 日柱旬空：{'、'.join(bz.day_xunkong)}　年柱旬空：{'、'.join(bz.year_xunkong)}")
    A("")
    A("## 八字大运")
    A("")
    A("| 步 | 干支 | 十神 | 虚岁 | 公历 | 旬空 |")
    A("|---|---|---|---|---|---|")
    for d in bz.dayun:
        if d.get("is_pre_yun"):
            continue
        A(f"| {d['index']} | {d['gz']} | {d['gan_shishen']} | {d['start_age']}–{d['end_age']} "
          f"| {d['start_year']}–{d['end_year']} | {d['xunkong']} |")
    A(f"\n起运：{bz.qiyun['note']}（{bz.qiyun['solar']}）　"
      f"方向：{'顺行' if bz.qiyun['forward'] else '逆行'}")
    A("")
    A("## 原局地支关系")
    A("")
    for k, v in bz.relations.items():
        if v:
            A(f"- **{k}**：" + "；".join(
                f"{''.join(x.get('zhi', []))}{x.get('ju', x.get('rel', ''))}"
                f"（{'、'.join(x['who'])}）" for x in v))
    if bz.gan_relations.get("五合"):
        A("- **天干五合**：" + "；".join("、".join(x["who"]) for x in bz.gan_relations["五合"]))
    A("")
    A("## 紫微斗数")
    A("")
    A(f"- 五行局：**{zw.five_elements_class}**　命主：{zw.soul_star}　身主：{zw.body_star}")
    A(f"- 命宫：{zw.soul_palace['gz']}　身宫：{zw.body_palace['gz']}（{zw.body_palace['name']}）")
    A(f"- 来因宫：{'、'.join(p['name'] for p in zw.laiyin_palace)}　"
      f"命身同宫：{'是' if zw.soul_palace['zhi'] == zw.body_palace['zhi'] else '否'}")
    A("")
    A("| 地支 | 宫位 | 宫干支 | 主星 | 辅星 | 大限 | 长生 | 博士 | 岁前 | 将前 |")
    A("|---|---|---|---|---|---|---|---|---|---|")
    for p in zw.palace_list:
        A(f"| {p['zhi']} | {p['name']}{'〔身〕' if p['is_body'] else ''} | {p['gz']} "
          f"| {_star_str(p['majors'])} | {_star_str(p['minors'])} "
          f"| {p['decadal_range'][0]}–{p['decadal_range'][1]} | {p['changsheng12']} "
          f"| {p['boshi12']} | {p['suiqian12']} | {p['jiangqian12']} |")
    A("")
    A("### 生年四化落宫")
    A("")
    A("| 四化 | 星曜 | 落宫 |")
    A("|---|---|---|")
    for tag in C.SIHUA_TAGS:
        v = zw.birth_sihua.get(tag, {})
        A(f"| 化{tag} | {v.get('star', '—')} | {v.get('gong', '—')}（{v.get('zhi', '—')}） |")
    A("")
    A("### 飞宫四化总表（本宫宫干 → 四化落宫）")
    A("")
    A("| 本宫 | 宫干 | 化禄→ | 化权→ | 化科→ | 化忌→ |")
    A("|---|---|---|---|---|---|")
    for p in zw.palace_list:
        fx = zw.feixing.get(p["name"], {})
        A(f"| {p['name']} | {p['gan']} | {fx.get('禄', {}).get('gong', '—')} "
          f"| {fx.get('权', {}).get('gong', '—')} | {fx.get('科', {}).get('gong', '—')} "
          f"| {fx.get('忌', {}).get('gong', '—')} |")
    A("")
    A("### 四化集中度（各宫收到几个禄/权/科/忌）")
    A("")
    tally = {p["name"]: {"禄": 0, "权": 0, "科": 0, "忌": 0} for p in zw.palace_list}
    for src, fx in zw.feixing.items():
        for tag, v in fx.items():
            if v.get("gong"):
                tally[v["gong"]][tag] += 1
    A("| 宫位 | 禄 | 权 | 科 | 忌 | 合计 |")
    A("|---|---|---|---|---|---|")
    for name, t in sorted(tally.items(), key=lambda kv: -sum(kv[1].values())):
        A(f"| {name} | {t['禄']} | {t['权']} | {t['科']} | {t['忌']} | {sum(t.values())} |")
    A("")
    A("---")
    A("")
    A("> 本摘要由 mingpan 工具自动生成；数据源为 lunar-python（八字）与 iztro-py（紫微），"
      "经参考盘回归校验。仅供研究与娱乐用途，不构成任何决策依据。")
    return "\n".join(L)


def verify_md(res: dict) -> str:
    from .verify import print_report
    return "```\n" + print_report(res) + "\n```\n"
