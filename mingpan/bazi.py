# -*- coding: utf-8 -*-
"""
mingpan.bazi —— 八字引擎
=========================
底座：lunar-python（6tail, MIT）。四柱/十神/藏干/纳音/大运/流年/旬空 均取自该库，
      不自造算法。本模块只做三件底座没给的事：
        1) 真太阳时校正（含均时差）
        2) 五行力量加权计分 → 身强弱 → 用神候选
        3) 干支关系（交给 relations 模块）与神煞的结构化输出

⚠️ 已知陷阱（本工具已处理，勿再踩）：
    八字月柱必须按【节气月】。iztro 输出的 chinese_date 用的是【农历月】，
    在"农历月 ≠ 节气月"的窗口里会错（例：示例盘 1988-08-08 应为庚申月，iztro 给己未）。
    故八字一律走 lunar-python，并对 iztro 结果做一致性告警。
"""
from __future__ import annotations
from datetime import datetime
from lunar_python import Solar

from . import constants as C
from . import relations as R


class BaZi:
    def __init__(self, dt: datetime, gender: str = "男", *,
                 longitude: float = C.STD_MERIDIAN,
                 use_true_solar: bool = True,
                 sect: int = 2):
        """
        dt            : 钟表时间（本地时间，UTC+8 语义）
        longitude     : 出生地经度（东经为正），用于真太阳时
        use_true_solar: 是否启用真太阳时校正
        sect          : 晚子时日柱口径 1=算次日 2=算当日（lunar-python 默认 2）
        """
        self.clock_dt = dt
        self.gender = gender
        self.longitude = longitude
        self.use_true_solar = use_true_solar
        self.sect = sect

        self.true_solar_dt = C.true_solar_time(dt, longitude) if use_true_solar else dt
        self.eot_minutes = C.equation_of_time(dt)
        self.lon_offset_minutes = (longitude - C.STD_MERIDIAN) * 4.0

        self.solar = Solar.fromYmdHms(self.true_solar_dt.year, self.true_solar_dt.month,
                                      self.true_solar_dt.day, self.true_solar_dt.hour,
                                      self.true_solar_dt.minute, self.true_solar_dt.second)
        self.lunar = self.solar.getLunar()
        self.ec = self.lunar.getEightChar()
        self.ec.setSect(sect)

        self._build_pillars()
        self._build_meta()
        self._build_strength()
        self._build_yun()

    # ──────────────────────────────────────────────────────────
    # 四柱
    # ──────────────────────────────────────────────────────────
    def _build_pillars(self):
        ec = self.ec
        spec = [
            ("年", ec.getYearGan(), ec.getYearZhi(), ec.getYearShiShenGan(),
             ec.getYearHideGan(), ec.getYearShiShenZhi(), ec.getYearNaYin(),
             ec.getYearWuXing(), ec.getYearXun(), ec.getYearXunKong(), ec.getYearDiShi()),
            ("月", ec.getMonthGan(), ec.getMonthZhi(), ec.getMonthShiShenGan(),
             ec.getMonthHideGan(), ec.getMonthShiShenZhi(), ec.getMonthNaYin(),
             ec.getMonthWuXing(), ec.getMonthXun(), ec.getMonthXunKong(), ec.getMonthDiShi()),
            ("日", ec.getDayGan(), ec.getDayZhi(), ec.getDayShiShenGan(),
             ec.getDayHideGan(), ec.getDayShiShenZhi(), ec.getDayNaYin(),
             ec.getDayWuXing(), ec.getDayXun(), ec.getDayXunKong(), ec.getDayDiShi()),
            ("时", ec.getTimeGan(), ec.getTimeZhi(), ec.getTimeShiShenGan(),
             ec.getTimeHideGan(), ec.getTimeShiShenZhi(), ec.getTimeNaYin(),
             ec.getTimeWuXing(), ec.getTimeXun(), ec.getTimeXunKong(), ec.getTimeDiShi()),
        ]
        self.pillars = []
        for pos, g, z, ss, hide, hide_ss, nayin, wuxing, xun, xk, dishi in spec:
            self.pillars.append({
                "pos": pos, "gan": g, "zhi": z, "gz": g + z,
                "gan_shishen": ss, "gan_wuxing": C.WX_GAN[g],
                "zhi_wuxing": C.WX_ZHI[z], "nayin": nayin, "wuxing": wuxing,
                "xun": xun, "xunkong": xk, "dishi": dishi,
                "canggan": hide, "canggan_shishen": hide_ss,
            })
        self.gan = [p["gan"] for p in self.pillars]
        self.zhi = [p["zhi"] for p in self.pillars]
        self.gz = [p["gz"] for p in self.pillars]
        self.labels = [p["pos"] for p in self.pillars]
        self.day_master = self.gan[2]
        self.day_master_wx = C.WX_GAN[self.day_master]
        self.day_zhi = self.zhi[2]

    def _build_meta(self):
        ec = self.ec
        self.ming_gong = ec.getMingGong()          # 八字命宫
        self.shen_gong = ec.getShenGong()
        self.tai_yuan = ec.getTaiYuan()
        self.tai_xi = ec.getTaiXi()
        self.nayin_year = ec.getYearNaYin()
        self.day_xunkong = list(ec.getDayXunKong())
        self.year_xunkong = list(ec.getYearXunKong())
        self.relations = R.analyze_branches(self.zhi, label_map=self.labels)
        self.gan_relations = R.analyze_stems(self.gan, label_map=self.labels)
        self.shensha_year = R.shensha_of(self.zhi[0], self.gan[0])   # 以年支/年干起
        self.shensha_day = R.shensha_of(self.day_zhi, self.gan[2])   # 以日支/日干起

    # ──────────────────────────────────────────────────────────
    # 五行力量 / 身强弱 / 用神候选
    # ──────────────────────────────────────────────────────────
    def _build_strength(self):
        w = {k: 0.0 for k in "木火土金水"}
        for i, p in enumerate(self.pillars):
            w[C.WX_GAN[p["gan"]]] += 1.0
            for j, h in enumerate(p["canggan"]):
                base = (C.W_BEN, C.W_ZHONG, C.W_YU)[min(j, 2)]
                if p["pos"] == "月":
                    base *= C.MONTH_MULT
                w[C.WX_GAN[h]] += base
        self.wuxing_power = {k: round(v, 2) for k, v in w.items()}

        me = self.day_master_wx
        yin = {k for k, v in C.SHENG.items() if v == me}        # 印（生我）
        bijie = {me}                                             # 比劫
        shishang = {C.SHENG[me]}                                 # 食伤（我生）
        cai = {C.KE[me]}                                         # 财（我克）
        guansha = {k for k, v in C.KE.items() if v == me}        # 官杀（克我）

        sum_wx = lambda ks: sum(w[k] for k in ks)                # noqa: E731
        help_wx = yin | bijie
        consume_wx = shishang | cai | guansha
        help_p, cons_p = sum_wx(help_wx), sum_wx(consume_wx)
        total = help_p + cons_p
        self.strength = {
            "help": round(help_p, 2), "consume": round(cons_p, 2),
            "help_wx": sorted(help_wx), "consume_wx": sorted(consume_wx),
            "ratio": round(help_p / cons_p, 3) if cons_p else None,
            "verdict": ("身偏强" if help_p > cons_p * 1.1 else
                        "身偏弱" if help_p < cons_p * 0.9 else "中和"),
            "detail": {"印": round(sum_wx(yin), 2), "比劫": round(sum_wx(bijie), 2),
                       "食伤": round(sum_wx(shishang), 2), "财": round(sum_wx(cai), 2),
                       "官杀": round(sum_wx(guansha), 2)},
        }

        # ── 取用三法，并陈不隐 ────────────────────────────────
        v = self.strength["verdict"]
        # ① 扶抑取用
        if v == "身偏强":
            fuyi = sorted(consume_wx)
            fuyi_reason = "身强宜泄宜克：取食伤、财、官杀"
        elif v == "身偏弱":
            fuyi = sorted(help_wx)
            fuyi_reason = "身弱宜生宜扶：取印、比劫"
        else:
            fuyi = sorted(help_wx) if min(w[k] for k in help_wx) < min(w[k] for k in consume_wx) \
                else sorted(consume_wx)
            fuyi_reason = "中和：以偏枯一侧为调候方向"

        # ② 病药取用（古法：先看病在何处，药即用神）
        ranked = sorted(w, key=lambda k: -w[k])
        dom, dom_v = ranked[0], w[ranked[0]]
        share = dom_v / total if total else 0
        bingyao, by_reason, bing = None, "", None
        if dom in yin and share >= 0.28 and v != "身偏强":
            bing = "印重身轻（印旺而日主不旺，如「土多金埋」「母慈灭子」）"
            bingyao = sorted(bijie | shishang)
            by_reason = f"{dom}（印）独旺占 {share:.0%}，反成埋没日主之病——" \
                        f"不宜再取印，当以比劫帮身、食伤泄秀为药"
        elif dom in guansha and share >= 0.28 and v != "身偏强":
            bing = "杀重身轻"
            bingyao = sorted(yin | bijie)
            by_reason = f"{dom}（官杀）独旺占 {share:.0%}，宜印化杀、比劫帮身"
        elif dom in cai and share >= 0.28 and v != "身偏强":
            bing = "财多身弱"
            bingyao = sorted(bijie | yin)
            by_reason = f"{dom}（财）独旺占 {share:.0%}，宜比劫夺财、印生身"
        elif dom in shishang and share >= 0.28:
            bing = "泄气过重"
            bingyao = sorted(yin | bijie)
            by_reason = f"{dom}（食伤）独旺占 {share:.0%}，泄身太过，宜印制食伤、比劫助身"

        # ③ 调候
        fire_water = w["火"] - w["水"]
        self.climate = ("偏燥" if fire_water > 1.5 else
                        "偏寒湿" if fire_water < -1.5 else "寒暖适中")
        tiaohou = (["水"] if self.climate == "偏燥" else
                   ["火"] if self.climate == "偏寒湿" else [])
        # 月令燥湿对调候的加成
        month_wx = C.WX_ZHI[self.zhi[1]]
        if month_wx in ("火", "土") and "水" not in tiaohou and fire_water > 0.5:
            tiaohou.append("水")
        elif month_wx == "水" and "火" not in tiaohou and fire_water < -0.5:
            tiaohou.append("火")

        # ④ 合参：病药优先于扶抑（扶抑只看强弱，病药看病在何处）
        if bingyao:
            use, method = bingyao, "病药"
            reason = by_reason
        else:
            use, method = fuyi, "扶抑"
            reason = fuyi_reason

        self.yongshen = {
            "candidates": use, "method": method, "reason": reason,
            "扶抑": {"use": fuyi, "reason": fuyi_reason},
            "病药": {"use": bingyao, "disease": bing, "reason": by_reason,
                     "dominant": dom, "dominant_share": round(share, 3)},
            "调候": {"use": tiaohou, "climate": self.climate,
                     "month_zhi": self.zhi[1], "month_wx": month_wx},
            "conflict": bool(bingyao and set(bingyao) != set(fuyi)),
            "weakest": min(w, key=w.get), "strongest": max(w, key=w.get),
        }

    # ──────────────────────────────────────────────────────────
    # 大运 / 流年
    # ──────────────────────────────────────────────────────────
    def _build_yun(self):
        g = 1 if self.gender == "男" else 0
        self.yun = self.ec.getYun(g)
        self.qiyun = {
            "years": self.yun.getStartYear(), "months": self.yun.getStartMonth(),
            "days": self.yun.getStartDay(),
            "solar": self.yun.getStartSolar().toYmd(),
            "forward": self.yun.isForward(),
            "note": f"{self.yun.getStartYear()}年{self.yun.getStartMonth()}个月{self.yun.getStartDay()}天",
        }
        self.dayun = []
        for dy in self.yun.getDaYun():
            gz = dy.getGanZhi() or ""
            self.dayun.append({
                "index": dy.getIndex(), "gz": gz,
                "gan": gz[0] if gz else None, "zhi": gz[1] if len(gz) > 1 else None,
                "start_age": dy.getStartAge(), "end_age": dy.getEndAge(),
                "start_year": dy.getStartYear(), "end_year": dy.getEndYear(),
                "xun": dy.getXun(), "xunkong": dy.getXunKong(),
                "gan_shishen": C.ten_god(self.day_master, gz[0]) if gz else None,
                "is_pre_yun": not gz,
            })

    def dayun_of_year(self, year: int):
        for d in self.dayun:
            if d.get("is_pre_yun"):
                continue
            if d["start_year"] <= year <= d["end_year"]:
                return d
        return None

    def dayun_of_age(self, age: int):
        for d in self.dayun:
            if d.get("is_pre_yun"):
                continue
            if d["start_age"] <= age <= d["end_age"]:
                return d
        return None

    def liunian(self, year: int) -> dict:
        """某公历年的流年干支与关系（对原局 + 对大运）"""
        i = (year - 1984) % 60
        g, z = C.gz(i), None
        g, z = C.GAN[i % 10], C.ZHI[i % 12]
        dy = self.dayun_of_year(year)
        pool = list(self.zhi) + ([dy["zhi"]] if dy else [])
        labels = list(self.labels) + ([f"大运{dy['gz']}"] if dy else [])
        rel = R.analyze_branches(pool + [z], label_map=labels + [f"流年{g}{z}"])
        # 只看与流年有关的
        def involving(d):
            return [x for x in d if any("流年" in w for w in x["who"])]
        vs_fixed = {k: involving(v) for k, v in rel.items() if involving(v)}
        return {
            "year": year, "gz": g + z, "gan": g, "zhi": z,
            "gan_shishen": C.ten_god(self.day_master, g),
            "gan_wuxing": C.WX_GAN[g], "zhi_wuxing": C.WX_ZHI[z],
            "dayun": {"gz": dy["gz"], "index": dy["index"]} if dy else None,
            "relations": vs_fixed,
            "shensha_year_base": R.has_shensha(self.zhi[0], z),
            "shensha_day_base": R.has_shensha(self.day_zhi, z),
            "xunkong": list(C.xunkong(i)),
            "is_yima": C.YIMA[self.zhi[0]] == z,
            "is_taohua": C.TAOHUA[self.zhi[0]] == z,
            "is_huagai": C.HUAGAI[self.zhi[0]] == z,
        }

    # ──────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            "engine": "lunar-python",
            "clock": self.clock_dt.strftime("%Y-%m-%d %H:%M"),
            "true_solar": self.true_solar_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "true_solar_applied": self.use_true_solar,
            "correction": {"longitude": self.longitude,
                           "lon_offset_min": round(self.lon_offset_minutes, 2),
                           "equation_of_time_min": round(self.eot_minutes, 2),
                           "total_min": round(self.lon_offset_minutes + self.eot_minutes, 2)},
            "gender": self.gender,
            "sect": self.sect,
            "lunar": self.lunar.toString(),
            "lunar_full": self.lunar.toFullString(),
            "four_pillars": " ".join(self.gz),
            "pillars": self.pillars,
            "day_master": self.day_master, "day_master_wx": self.day_master_wx,
            "ming_gong": self.ming_gong, "shen_gong": self.shen_gong,
            "tai_yuan": self.tai_yuan, "tai_xi": self.tai_xi,
            "nayin_year": self.nayin_year,
            "day_xunkong": self.day_xunkong, "year_xunkong": self.year_xunkong,
            "wuxing_power": self.wuxing_power,
            "strength": self.strength,
            "yongshen": self.yongshen,
            "climate": self.climate,
            "relations": self.relations,
            "gan_relations": self.gan_relations,
            "shensha_year_base": self.shensha_year,
            "shensha_day_base": self.shensha_day,
            "qiyun": self.qiyun,
            "dayun": self.dayun,
        }
