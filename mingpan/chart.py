# -*- coding: utf-8 -*-
"""
mingpan.chart —— 统一命盘对象（全局唯一数据源）
================================================
Chart 是唯一允许被报告层引用的对象。所有逐年/逐运信息都由它派生，
不允许多处各算一遍。

时间轴口径（三者对齐的唯一约定）：
    虚岁 age = 公历年 year - 出生公历年 + 1        （如 1992 年生 → 1996 年为虚 5 岁）
    八字大运 用 lunar-python 的起运时刻，按【公历年】归属
    紫微大限 用火六局虚 6 岁起限，按【虚岁】归属
    ⇒ 二者在起运首年可能错位 1 年，这是真实差异，不做平滑。
"""
from __future__ import annotations
from datetime import datetime

from . import constants as C
from . import relations as R
from . import events as EV
from .bazi import BaZi
from .ziwei import Ziwei


class Chart:
    def __init__(self, dt: datetime, gender: str = "男", *,
                 name: str = "", longitude: float = C.STD_MERIDIAN,
                 use_true_solar: bool = True, sect: int = 2,
                 gender_zw: str | None = None,
                 ziwei_time: str = "true-solar",
                 place: str = "", place_meta: dict | None = None,
                 longitude_source: str = "default"):
        """
        place            : 出生地（人可读名，如「宁夏石嘴山」）
        place_meta       : 地点解析结果（`places.resolve()` 的返回，含 province/lon 等）
        longitude_source : 经度来源 —— "place"（由地名解析）/ "lon"（直接给经度）/
                           "default"（都没给，按 120°E 中央经线）

        ★ 为什么要把"来源"记下来：`longitude` 默认为 120°E，此时经度修正恒为 0，
          真太阳时只剩均时差 —— 那不是真太阳时，是"假装算过了"。
          中国经度跨 73°E–135°E，与 120°E 最大差 ±188 分钟，足以改变时辰与命宫。
          所以事实层必须能区分「真的有出生地」和「按北京中央经线凑的」。
        """
        self.dt = dt
        self.gender = gender
        self.name = name
        self.longitude = longitude
        self.use_true_solar = use_true_solar
        self.ziwei_time = ziwei_time
        self.place = place
        self.place_meta = place_meta or {}
        self.longitude_source = longitude_source
        self.bazi = BaZi(dt, gender, longitude=longitude,
                         use_true_solar=use_true_solar, sect=sect)
        # ★ 时辰口径必须两系统一致：紫微定命宫所用的"时辰"与八字时柱是同一个时辰。
        #   默认取与八字相同的基准（真太阳时）；若跨了时辰界，只让八字改而紫微不改，
        #   会出现同一张盘里"时柱是巳时、命宫却按午时定"的自相矛盾。
        #   需要按钟表时辰排紫微时，显式传 ziwei_time="clock"。
        zw_dt = self.bazi.true_solar_dt if ziwei_time == "true-solar" else dt
        self.ziwei = Ziwei(zw_dt, gender_zw or gender)
        self.birth_year = dt.year

    # ──────────────────────────────────────────────────────────
    @property
    def longitude_is_default(self) -> bool:
        """经度是否只是默认的 120°E（＝用户没提供出生地）。"""
        return self.longitude_source == "default"

    def geo(self) -> dict:
        """
        出生地 / 经度 / 真太阳时修正 的汇总，供事实层与命书引用。

        不再让撰写者自己去算 `(lon-120)*4 + 均时差`，也不再让"用没用真太阳时"
        成为一个查不出来的状态。
        """
        b = self.bazi
        ti_clock = C.hour_to_time_index(b.clock_dt.hour, b.clock_dt.minute)
        ti_true = C.hour_to_time_index(b.true_solar_dt.hour, b.true_solar_dt.minute)
        return {
            "place": self.place,
            "place_meta": self.place_meta,
            "longitude": self.longitude,
            "source": self.longitude_source,          # place / lon / default
            "is_default": self.longitude_is_default,
            "use_true_solar": b.use_true_solar,
            "lon_offset_min": round(b.lon_offset_minutes, 2),
            "equation_of_time_min": round(b.eot_minutes, 2),
            "total_min": round(b.lon_offset_minutes + b.eot_minutes, 2),
            "clock": b.clock_dt.strftime("%Y-%m-%d %H:%M"),
            "true_solar": b.true_solar_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "time_index_clock": ti_clock,
            "time_index_true": ti_true,
            "hour_shifted": ti_clock != ti_true,      # 真太阳时改了时辰
            "day_shifted": b.true_solar_dt.date() != b.clock_dt.date(),
        }

    # ──────────────────────────────────────────────────────────
    def xusui(self, year: int) -> int:
        return year - self.birth_year + 1

    def year_of(self, age: int) -> int:
        return self.birth_year + age - 1

    # ──────────────────────────────────────────────────────────
    # 一致性校验：两个引擎对四柱的说法
    # ──────────────────────────────────────────────────────────
    def consistency(self) -> dict:
        """
        两引擎对「四柱」的说法对照。

        ★ 年界双口径（不是 bug）：
          八字年柱以【立春】为界（节气历／回归年），
          紫微生年干支以【农历正月初一】为界（农历年／朔望月年）。
          生的日子若落在「立春之后、春节之前」这段夹缝里，两系统必分属两年
          （如 1988-02-10：八字 戊辰，紫微 丁卯）。同理，月柱也会分属两月
          （八字按节气月、紫微按农历月）。
        """
        bz = self.bazi.gz
        zw_raw = (self.ziwei.chart.chinese_date or "").split()
        diffs = []
        for i, pos in enumerate(["年", "月", "日", "时"]):
            if i < len(zw_raw) and zw_raw[i] != bz[i]:
                diffs.append({"pos": pos, "bazi": bz[i], "ziwei": zw_raw[i]})
        year_diff = any(d["pos"] == "年" for d in diffs)
        month_diff = any(d["pos"] == "月" for d in diffs)
        if year_diff:
            note = ("★ 年界分歧：八字年柱以【立春】为界、紫微生年干支以【正月初一】为界。"
                    "生于「立春之后、春节之前」者，两系统必分属两年——各用各的，不混用，"
                    "非排盘错误。")
        elif month_diff:
            note = ("iztro 的 chinese_date 月柱按【农历月】，八字须按【节气月】。"
                    "差异非 bug 而是口径不同；八字一律以 lunar-python 为准。")
        else:
            note = "两引擎四柱一致（该生辰的农历月恰好等于节气月）"
        return {
            "bazi_four_pillars": bz,
            "ziwei_chinese_date": zw_raw,
            "diffs": diffs,
            "year_epoch_diff": year_diff,      # 年界不同（立春 vs 正月初一）
            "month_epoch_diff": month_diff,    # 月界不同（节气月 vs 农历月）
            "ziwei_year": zw_raw[0] if zw_raw else None,
            "note": note,
        }

    # ──────────────────────────────────────────────────────────
    # 逐年
    # ──────────────────────────────────────────────────────────
    def _build_year_highlights(self, year: int, rec: dict) -> list[dict]:
        """提取单年高敏复合共振信号（只做结构归类与强弱提醒，不打百分制分数）。"""
        highlights: list[dict] = []
        p3 = rec["palaces_3layer"]
        b_yr = rec["bazi"]
        yr_evs = rec["events"]["year"]
        sy_evs = rec["events"]["suiyun"]
        key_pals = {"命宫", "官禄宫", "财帛宫", "夫妻宫", "疾厄宫", "田宅宫", "父母宫"}
        _SHA = {"擎羊", "陀罗", "火星", "铃星", "地空", "地劫"}

        def _pal_condition(ent: dict) -> str:
            stars = ent["majors"] or ent["borrowed_majors"]
            prefix = f"借对宫{ent['borrow_from']} " if (not ent["majors"] and ent["borrowed_majors"]) else ""
            m_str = "、".join(f"{m['name']}[{m.get('brightness') or '—'}]" for m in stars) or "空宫无主星"
            bris = {m.get("brightness") for m in stars}
            sha_hits = [m["name"] for m in ent["minors"] if m["name"] in _SHA]
            liuyao_sha = [x for x in ent["liuyao_in"] if any(s in x for s in ("羊", "陀"))]
            weak = ("陷" in bris or "不" in bris or not stars or bool(sha_hits) or bool(liuyao_sha))
            strong = bool(bris & {"庙", "旺", "得", "利"})
            sha_note = (f"｜煞星{'、'.join(sha_hits + liuyao_sha)}" if (sha_hits or liuyao_sha) else "")
            if weak:
                tone = "（落陷/空宫或叠煞，防实质受阻与损耗）"
            elif strong:
                tone = "（主星庙旺有力，多主高压磨砺与劳中推进）"
            else:
                tone = "（主星平势，多主劳心磨合与反复沟通）"
            return f"{prefix}{m_str}{sha_note}{tone}"

        # 1) 紫微双忌/叠忌同宫或对冲 + 单忌冲大限/流年要位
        for zz in C.ZHI:
            ent = p3[zz]
            jis_in = [s for s in ent["sihua_in"]
                      if s["tag"] == "忌" and s["layer"] in ("生年", "大限", "流年")]
            jis_opp = [s for s in ent["sihua_opp"]
                       if s["tag"] == "忌" and s["layer"] in ("生年", "大限", "流年")]
            pal_tag = (f"本命{ent['natal_gong']}({zz})｜流年{ent['liunian_gong']}"
                       + (f"｜大限{ent['daxian_gong']}" if ent["daxian_gong"] not in ("—", "未起限") else ""))

            if len(jis_opp) >= 2:
                src = " + ".join(f"{x['layer']}忌({x['star']})" for x in jis_opp)
                highlights.append({
                    "level": "重大共振", "category": "双忌齐冲",
                    "detail": f"{src} 齐冲 {pal_tag}；该宫{_pal_condition(ent)}",
                })
            if len(jis_in) >= 2:
                src = " + ".join(f"{x['layer']}忌({x['star']})" for x in jis_in)
                highlights.append({
                    "level": "重大共振", "category": "叠忌坐守",
                    "detail": f"{src} 叠入 {pal_tag}；该宫{_pal_condition(ent)}",
                })
            if jis_in and jis_opp:
                s_in = "、".join(f"{x['layer']}忌({x['star']})" for x in jis_in)
                s_op = "、".join(f"{x['layer']}忌({x['star']})" for x in jis_opp)
                highlights.append({
                    "level": "关键引动", "category": "化忌对冲夹击",
                    "detail": f"{pal_tag} 本宫坐 {s_in} 且受对宫 {s_op} 对冲；{_pal_condition(ent)}",
                })
            if len(jis_opp) == 1 and not jis_in:
                x = jis_opp[0]
                if x["layer"] in ("大限", "流年") and (
                    ent["liunian_gong"] in key_pals or ent["daxian_gong"] in key_pals
                ):
                    highlights.append({
                        "level": "关键引动", "category": f"{x['layer']}忌冲要位",
                        "detail": f"{x['layer']}化忌·{x['star']} 在对宫冲 {pal_tag}；{_pal_condition(ent)}",
                    })

        # 2) 双禄交流 / 禄马交驰 / 三奇科权禄照流年要位
        for zz in C.ZHI:
            ent = p3[zz]
            is_key = (ent["natal_gong"] in {"命宫", "官禄宫", "财帛宫", "父母宫"}
                      or ent["liunian_gong"] in {"命宫", "官禄宫", "财帛宫", "父母宫"})
            if not is_key:
                continue
            lus_in = [s["layer"] + "禄(" + s["star"] + ")" for s in ent["sihua_in"]
                      if s["tag"] == "禄" and s["layer"] in ("生年", "大限", "流年")]
            lucun_in = ([m["name"] for m in ent["minors"] if m["name"] == "禄存"]
                        + [y for y in ent["liuyao_in"] if y in ("流禄", "运禄")])
            lus_opp = [s["layer"] + "禄(" + s["star"] + ")" for s in ent["sihua_opp"]
                       if s["tag"] == "禄" and s["layer"] in ("生年", "大限", "流年")]
            mas = ([m["name"] for m in ent["minors"] if m["name"] == "天马"]
                   + [y for y in ent["liuyao_in"] if y in ("流马", "运马")])
            opp_ent = p3[C.ZHI[(C.zi(zz) + 6) % 12]]
            opp_mas = ([m["name"] for m in opp_ent["minors"] if m["name"] == "天马"]
                       + [y for y in opp_ent["liuyao_in"] if y in ("流马", "运马")])
            pal_tag = f"本命{ent['natal_gong']}({zz})｜流年{ent['liunian_gong']}"
            if len(lus_in) + len(lucun_in) >= 2 or (lus_in and lus_opp):
                all_lu = lus_in + lucun_in + ([f"对宫{x}" for x in lus_opp] if lus_in else [])
                highlights.append({
                    "level": "顺势助力", "category": "双禄交会",
                    "detail": f"{pal_tag} 聚 {' + '.join(all_lu)}",
                })
            if (lus_in or lucun_in) and (mas or opp_mas):
                lu_lbl = "、".join(lus_in + lucun_in)
                ma_lbl = "、".join(mas or [f"对宫{m}" for m in opp_mas])
                highlights.append({
                    "level": "顺势助力", "category": "禄马交驰",
                    "detail": f"{pal_tag} 成禄马交驰（{lu_lbl} × {ma_lbl}），利变动求财或跨地推进",
                })

        # 流年命宫三方四正吉化汇总
        ln_ming_zz = rec["ziwei"]["ming_gong_zhi"]
        sf_zhis = [ln_ming_zz] + (self.ziwei.palace_geom[self.ziwei.by_zhi[ln_ming_zz]["name"]].get("三方") or []) + [C.ZHI[(C.zi(ln_ming_zz) + 6) % 12]]
        good_tags = set()
        good_items = []
        for z2 in sf_zhis:
            for s in p3[z2]["sihua_in"]:
                if s["tag"] in ("禄", "权", "科") and s["layer"] in ("生年", "大限", "流年"):
                    good_tags.add(s["tag"])
                    good_items.append(f"{s['layer']}化{s['tag']}({s['star']}@{p3[z2]['liunian_gong']})")
        if len(good_tags) >= 3:
            highlights.append({
                "level": "顺势助力", "category": "三奇会照流命",
                "detail": f"流年命宫({p3[ln_ming_zz]['natal_gong']}·{ln_ming_zz})三方四正聚齐禄权科：{'、'.join(good_items[:6])}",
            })

        # 3) 婚恋桃花窗口
        marriage_sigs = []
        for zz in C.ZHI:
            ent = p3[zz]
            if ent["liunian_gong"] in ("命宫", "夫妻宫") or ent["natal_gong"] == "夫妻宫":
                hl = [y for y in ent["liuyao_in"] if y in ("流鸾", "流喜", "运鸾", "运喜")]
                hl += [m["name"] for m in ent["minors"] if m["name"] in ("红鸾", "天喜")]
                if hl:
                    marriage_sigs.append(f"{'/'.join(hl)}入本命{ent['natal_gong']}(流年{ent['liunian_gong']})")
                if ent["liunian_gong"] == "夫妻宫" or ent["natal_gong"] == "夫妻宫":
                    sh = [f"{s['layer']}化{s['tag']}" for s in ent["sihua_in"]
                          if s["layer"] in ("大限", "流年")]
                    if sh:
                        marriage_sigs.append(f"本命{ent['natal_gong']}/流年{ent['liunian_gong']}见{'、'.join(sh)}")
        dz_rels = [k for k, v in b_yr["relations"].items()
                   if any(any("日·" in w for w in x["who"]) for x in v)]
        if dz_rels:
            marriage_sigs.append(f"流年{rec['gz']}与日支(夫妻宫)发生{'、'.join(dz_rels)}")
        if len(marriage_sigs) >= 2:
            highlights.append({
                "level": "关键引动", "category": "婚恋情感窗口",
                "detail": "；".join(dict.fromkeys(marriage_sigs)),
            })

        # 4) 八字岁运重信号
        if b_yr.get("binglin"):
            highlights.append({
                "level": "重大共振", "category": "岁运并临",
                "detail": f"流年{rec['gz']}与大运{rec['dayun']['gz']}干支全同（岁运并临）",
            })
        for ev in sy_evs + yr_evs:
            if ev["type"] == "伏吟" and ev in sy_evs and b_yr.get("binglin"):
                continue
            if ev["type"] in ("双冲", "双合", "伏吟", "墓库冲开"):
                lvl = "重大共振" if ev["type"] == "双冲" and ("日柱" in ev["fact"] or "月柱" in ev["fact"] or "大运" in ev["fact"]) else "留意信号"
                highlights.append({
                    "level": lvl, "category": f"八字{ev['type']}",
                    "detail": ev["fact"],
                })
        for k in ("三合局", "三会"):
            for x in b_yr["relations"].get(k, []):
                highlights.append({
                    "level": "关键引动", "category": f"八字{k}",
                    "detail": f"{''.join(x['zhi'])}{x['ju']}（{'、'.join(x['who'])}）",
                })
        missing_qt = set((self.bazi.qiongtong or {}).get("missing_primary") or [])
        if missing_qt:
            yr_zb = C.CANGAN[rec["zhi"]][0]
            hits = []
            if rec["gan"] in missing_qt:
                hits.append(f"流年天干透出所缺「{rec['gan']}」")
            if yr_zb in missing_qt:
                hits.append(f"流年地支本气补足所缺「{yr_zb}」")
            if hits:
                highlights.append({
                    "level": "顺势助力", "category": "穷通真神到位",
                    "detail": "，".join(hits),
                })

        # 去重保序
        seen = set()
        uniq = []
        for h in highlights:
            k = (h["category"], h["detail"])
            if k not in seen:
                seen.add(k)
                uniq.append(h)
        return uniq

    def year_record(self, year: int) -> dict:
        age = self.xusui(year)
        i60 = (year - 1984) % 60
        g, z = C.GAN[i60 % 10], C.ZHI[i60 % 12]

        bz_year = self.bazi.liunian(year)
        dy = self.bazi.dayun_of_year(year)

        # 紫微流年 / 大限 / 童限（按紫微 nominal_age 匹配，未起限不消费假大限四化）
        hs = self.ziwei.horoscope(datetime(year, 7, 1))
        ziwei_age = hs.get("nominal_age") or age
        yr = hs["yearly"]
        dx = self.ziwei.daxian_of_age(ziwei_age)
        tx = self.ziwei.tongxian_of_age(ziwei_age) if dx is None else None

        if dx is not None:
            daxian_names = self.ziwei._palace_names_from(dx["zhi"])
            daxian_sihua = dx["sihua"] or {}
            daxian_liuyao = self.ziwei.liuyao(dx["gan"], dx["zhi"], "decadal")
        else:
            daxian_names = {}
            daxian_sihua = {}
            daxian_liuyao = {}

        # 叠宫：流年十二宫名 → 本命宫位
        overlay = {}
        for zz, nm in yr["palace_names"].items():
            overlay[nm] = self.ziwei.by_zhi[zz]["name"]

        # 流年四化落本命宫
        sihua_hits = {}
        for tag, v in yr["sihua"].items():
            if v.get("gong"):
                sihua_hits[tag] = v

        # 流年命宫宫干飞化（落本命何宫、叠流年何宫、冲何宫）
        ln_ming_pal = self.ziwei.by_zhi[yr["zhi"]]
        ln_ming_sihua_raw = self.ziwei.sihua_landing(ln_ming_pal["gan"])
        liunian_ming_sihua = {}
        for tag, v in ln_ming_sihua_raw.items():
            if not v.get("zhi"):
                continue
            liunian_ming_sihua[tag] = {
                **v,
                "liunian_gong": yr["palace_names"].get(v["zhi"]),
                "daxian_gong": daxian_names.get(v["zhi"]) if dx else None,
                "chong_liunian_gong": yr["palace_names"].get(v["opp_zhi"]) if v.get("opp_zhi") else None,
            }

        # 岁前/将前（流年支起）
        sq = C.SUIQIAN12[(C.zi(z) - C.zi(z)) % 12]        # 岁建恒在流年支
        jq_base = C.JIANGXING[z]
        jq = C.JIANGQIAN12[(C.zi(z) - C.zi(jq_base)) % 12]

        # 岁前十二神 / 将前十二神 —— 铺全到十二支
        zz_i = C.zi(z)
        jq_i = C.zi(jq_base)
        suiqian12 = {b: C.SUIQIAN12[(C.zi(b) - zz_i) % 12] for b in C.ZHI}
        jiangqian12 = {b: C.JIANGQIAN12[(C.zi(b) - jq_i) % 12] for b in C.ZHI}

        # 组装三代十二宫全息矩阵（palaces_3layer）
        sihua_by_zhi: dict[str, list[dict]] = {b: [] for b in C.ZHI}

        def _collect_sihua(layer_name: str, smap: dict):
            for tag, v in (smap or {}).items():
                if not isinstance(v, dict) or not v.get("zhi"):
                    continue
                sihua_by_zhi[v["zhi"]].append({
                    "layer": layer_name,
                    "tag": tag,
                    "star": v.get("star"),
                    "brightness": v.get("brightness"),
                    "label": f"{layer_name}化{tag}·{v.get('star')}"
                             + (f"[{v['brightness']}]" if v.get("brightness") else ""),
                })

        _collect_sihua("生年", self.ziwei.birth_sihua)
        if dx is not None:
            _collect_sihua("大限", daxian_sihua)
        elif tx is not None:
            _collect_sihua("童限", tx["sihua"])
        _collect_sihua("流年", sihua_hits)
        _collect_sihua("流命飞", liunian_ming_sihua)

        liuyao_by_zhi: dict[str, list[str]] = {b: [] for b in C.ZHI}
        for name_ly, info_ly in (yr["liuyao"] or {}).items():
            if info_ly.get("zhi") in liuyao_by_zhi:
                liuyao_by_zhi[info_ly["zhi"]].append(name_ly)
        for name_ly, info_ly in (daxian_liuyao or {}).items():
            if info_ly.get("zhi") in liuyao_by_zhi:
                liuyao_by_zhi[info_ly["zhi"]].append(name_ly)

        palaces_3layer: dict[str, dict] = {}
        for p in self.ziwei.palace_list:
            b = p["zhi"]
            opp_b = p["opp_zhi"]
            opp_p = self.ziwei.by_zhi[opp_b]
            opp_sihua = []
            for item in sihua_by_zhi[opp_b]:
                eff = "冲" if item["tag"] == "忌" else "照"
                opp_sihua.append({
                    **item,
                    "effect": eff,
                    "from_zhi": opp_b,
                    "from_natal_gong": opp_p["name"],
                    "label": f"{item['layer']}化{item['tag']}·{item['star']}"
                             f"（在对宫{opp_p['name']}{opp_b}{eff}入）",
                })
            palaces_3layer[b] = {
                "zhi": b, "gan": p["gan"], "gz": p["gz"],
                "natal_gong": p["name"],
                "daxian_gong": daxian_names.get(b) if dx else (f"童限·{tx['gong']}" if tx and tx["zhi"] == b else "未起限"),
                "liunian_gong": yr["palace_names"].get(b, "—"),
                "majors": p["majors"],
                "borrowed_majors": p["borrowed_majors"],
                "borrow_from": p["borrow_from"],
                "minors": p["minors"],
                "self_mutagen": p["self_mutagen"],
                "fly_to_opp": p["fly_to_opp"],
                "sihua_in": sihua_by_zhi[b],
                "sihua_opp": opp_sihua,
                "liuyao_in": liuyao_by_zhi[b],
                "suiqian": suiqian12[b],
                "jiangqian": jiangqian12[b],
            }

        # 八字侧流年神煞（以流年支／流年干起，回看是否落于本命四支）
        ln_ss = R.shensha_of(z, g)
        pairs = list(zip(self.bazi.labels, self.bazi.zhi))

        def _who(branch):
            return "/".join(lb for lb, zz2 in pairs if zz2 == branch)

        ss_hits = []
        for nm, val in ln_ss.items():
            for t in (val if isinstance(val, (list, tuple)) else [val]):
                if t in self.bazi.zhi:
                    ss_hits.append(f"{nm}·{_who(t)}{t}")
        # 太岁（值流年支）／岁破（冲流年支）落于本命支
        tai_hit = [f"{nm}·{_who(b)}{b}" for nm, b in
                   (("太岁", z), ("岁破", C.ZHI[(zz_i + 6) % 12])) if b in self.bazi.zhi]

        # 本命四化复现（严格按紫微生年干比对，修复立春后春节前夹缝盘口径）
        natal_sihua_repeat = (yr["gan"] == self.ziwei.birth_year_gan)

        rec = {
            "year": year, "age": age, "ziwei_age": ziwei_age,
            "gz": g + z, "gan": g, "zhi": z, "i60": i60,
            "bazi": bz_year,
            "dayun": {"index": dy["index"], "gz": dy["gz"],
                      "gan_shishen": dy["gan_shishen"]} if dy else None,
            "daxian": {"n": dx["n"], "gong": dx["gong"], "zhi": dx["zhi"], "gz": dx["gz"]} if dx else None,
            "tongxian": tx,
            "ziwei": {
                "liunian_gz": yr["gz"],
                "ming_gong_zhi": yr["zhi"],
                "ming_gong_gong": self.ziwei.by_zhi[yr["zhi"]]["name"],
                "furen_gong": overlay.get("夫妻宫"),
                "guanlu_gong": overlay.get("官禄宫"),
                "cai_gong": overlay.get("财帛宫"),
                "suiqian": sq, "jiangqian": jq,
                "suiqian12": suiqian12, "jiangqian12": jiangqian12,
                "sihua": sihua_hits,
                "liuyao": yr["liuyao"],
                "overlay": overlay,
                "palace_names_match": yr.get("palace_names_match"),
            },
            "daxian_sihua": daxian_sihua,
            "liunian_ming_sihua": liunian_ming_sihua,
            "palaces_3layer": palaces_3layer,
            "natal_sihua_repeat": natal_sihua_repeat,
            "xunkong": list(C.xunkong(i60)),
            "bazi_shensha": {"流年神煞": ln_ss, "命中本命支": ss_hits, "太岁岁破": tai_hit},
        }
        rec["events"] = {
            "year": EV.year_events(self, year, record=rec),
            "suiyun": EV.suiyun_events(self, year, record=rec),
        }
        rec["highlights"] = self._build_year_highlights(year, rec)
        return rec

    def timeline(self, year_from: int | None = None, year_to: int | None = None) -> list:
        y0 = year_from or self.birth_year
        y1 = year_to or (self.birth_year + 83)
        return [self.year_record(y) for y in range(y0, y1 + 1)]

    # ──────────────────────────────────────────────────────────
    def to_dict(self, *, with_timeline: bool = False,
                year_from: int | None = None, year_to: int | None = None) -> dict:
        out = {
            "meta": {
                "name": self.name, "gender": self.gender,
                "birth_clock": self.dt.strftime("%Y-%m-%d %H:%M"),
                "engines": {"bazi": "lunar-python", "ziwei": "iztro-py"},
                "schema": "mingpan/1.0",
            },
            "bazi": self.bazi.to_dict(),
            "ziwei": self.ziwei.to_dict(),
            "consistency": self.consistency(),
        }
        if with_timeline:
            out["timeline"] = self.timeline(year_from, year_to)
        return out
