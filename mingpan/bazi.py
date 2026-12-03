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
from . import qiongtong as QT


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
        self._build_roots()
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
    # 四柱通根虚实与坐支诊断
    # ──────────────────────────────────────────────────────────
    def _build_roots(self):
        """判断四柱天干在原局四支的通根深浅、冲损情况及坐支盖头截脚关系。"""
        roots_list = []
        for i, p in enumerate(self.pillars):
            g, z = p["gan"], p["zhi"]
            g_wx = C.WX_GAN[g]
            zb = C.CANGAN[z][0]
            zb_wx = C.WX_GAN[zb]
            if g_wx == zb_wx:
                seating = "自坐强根"
            elif C.SHENG[zb_wx] == g_wx:
                seating = "自坐相生"
            elif C.KE[zb_wx] == g_wx:
                seating = "自坐截脚"
            elif C.KE[g_wx] == zb_wx:
                seating = "自坐盖头"
            else:
                seating = "自坐泄气"

            found = []
            for q in self.pillars:
                for idx, h in enumerate(q["canggan"]):
                    if C.WX_GAN[h] == g_wx:
                        kind = ("本气", "中气", "余气")[min(idx, 2)]
                        chong = any(
                            frozenset((q["zhi"], oz)) in C.FS_CHONG
                            for oz in self.zhi if oz != q["zhi"]
                        )
                        found.append({
                            "pos": q["pos"], "zhi": q["zhi"],
                            "canggan": h, "kind": kind, "chong": chong,
                        })
            alive = [r for r in found if not r["chong"]]
            alive_strong = sum(1 for r in alive if r["kind"] in ("本气", "中气"))
            if any(r["pos"] == "月" and r["kind"] in ("本气", "中气") for r in alive):
                status = "得令通根"
            elif alive_strong > 0:
                status = "通强根"
            elif alive:
                status = "通微根"
            elif found:
                status = "根受冲损"
            else:
                status = "虚浮无根"

            roots_list.append({
                "pos": p["pos"], "gan": g, "zhi": z, "gz": p["gz"],
                "shishen": "日主" if i == 2 else p["gan_shishen"],
                "seating": seating,
                "roots": found,
                "alive_strong_roots": alive_strong,
                "status": status,
            })
        self.pillar_roots = roots_list
        self.dm_root_info = roots_list[2]

    # ──────────────────────────────────────────────────────────
    # 五行力量 / 身强弱 / 特殊格局 / 用神候选
    # ──────────────────────────────────────────────────────────
    @staticmethod
    def _wx_ordered(ks) -> list[str]:
        return [x for x in "木火土金水" if x in ks]

    def _detect_special_frame(self, w: dict, help_wx: set, consume_wx: set,
                              yin: set, bijie: set, shishang: set,
                              cai: set, guansha: set,
                              help_p: float, cons_p: float,
                              detail: dict) -> dict | None:
        """识别真假从格（从财/从杀/从儿/从势）与专旺格（曲直/炎上/稼穑/从革/润下/从强）。"""
        total = help_p + cons_p
        if total <= 0:
            return None
        help_share = help_p / total
        mz_wx = C.WX_ZHI[self.zhi[1]]
        dm_wx = self.day_master_wx

        # 1) 专旺 / 从强格：月令帮身且印比占比极高，无强根财官破局
        if mz_wx in help_wx and help_share >= 0.78:
            n_help_zhi = sum(1 for z in self.zhi if C.WX_ZHI[z] in help_wx)
            has_help_ju = any(
                x.get("ju", " ")[0] in help_wx
                for x in (self.relations.get("三合局", []) + self.relations.get("三会", []))
            )
            broken_by_cg = any(
                C.WX_GAN[self.gan[i]] in (cai | guansha)
                and self.pillar_roots[i]["alive_strong_roots"] > 0
                for i in (0, 1, 3)
            )
            if (n_help_zhi >= 3 or has_help_ju) and not broken_by_cg:
                n_dm_zhi = sum(1 for z in self.zhi if C.WX_ZHI[z] == dm_wx)
                yin_p = sum(w[k] for k in yin)
                if n_dm_zhi >= 2 and w[dm_wx] >= yin_p:
                    name = {"木": "曲直格", "火": "炎上格", "土": "稼穑格",
                            "金": "从革格", "水": "润下格"}.get(dm_wx, "专旺格")
                else:
                    name = "从强格"
                auth = "真从旺" if help_share >= 0.85 else "假从旺"
                use_wx = self._wx_ordered(help_wx | shishang)
                ji_wx = self._wx_ordered(guansha | cai)
                return {
                    "name": name, "kind": "专旺", "authenticity": auth,
                    "help_share": round(help_share, 3),
                    "use_wx": use_wx, "ji_wx": ji_wx, "chou_wx": [],
                    "reason": (f"印比占 {help_share:.0%} 且月令顺势成{name}（{auth}），"
                               f"宜顺其旺势取{'、'.join(use_wx)}，切忌{'、'.join(ji_wx)}犯旺破格"),
                }

        # 2) 从弱格：月令耗泄，日主四支无未冲强根，印比极轻且无强根印干
        yin_strong_stem = any(
            C.WX_GAN[self.gan[i]] in yin and self.pillar_roots[i]["alive_strong_roots"] > 0
            for i in (0, 1, 3)
        )
        if (mz_wx in consume_wx
                and self.dm_root_info["alive_strong_roots"] == 0
                and help_share <= 0.18
                and not yin_strong_stem):
            has_stem_help = any(C.WX_GAN[self.gan[i]] in help_wx for i in (0, 1, 3))
            has_any_dm_root = bool(self.dm_root_info["roots"])
            auth = "真从" if (help_share <= 0.12 and not has_stem_help and not has_any_dm_root) else "假从"
            mz_benqi = C.CANGAN[self.zhi[1]][0]
            mz_grp = C.shi_shen_group(C.ten_god(self.day_master, mz_benqi))
            scores = {k: detail[k] for k in ("食伤", "财", "官杀")}
            ranked = sorted(scores.items(), key=lambda kv: -kv[1])
            top_grp, top_val = ranked[0]
            second_val = ranked[1][1]

            if top_grp == "食伤" and (top_val >= second_val * 1.1 or mz_grp == "食伤"):
                name = "从儿格"
                use_wx = self._wx_ordered(shishang | cai)
                ji_wx = self._wx_ordered(yin | guansha)
                chou_wx = self._wx_ordered(bijie)
                why_tail = "以食伤泄秀、财星转生为主用，大忌印绶夺食与官杀逆势"
            elif top_grp == "财" and (top_val >= second_val * 1.1 or mz_grp == "财"):
                name = "从财格"
                use_wx = self._wx_ordered(cai | shishang)
                ji_wx = self._wx_ordered(bijie | yin)
                chou_wx = []
                why_tail = "弃命从财，喜财星及食伤生财，大忌比劫夺财、印星生身还原"
            elif top_grp == "官杀" and (top_val >= second_val * 1.1 or mz_grp == "官杀"):
                name = "从杀格"
                use_wx = self._wx_ordered(guansha | cai)
                ji_wx = self._wx_ordered(bijie | yin | shishang)
                chou_wx = []
                why_tail = "弃命从杀，喜官杀及财星滋杀，大忌印比帮身与食伤破杀"
            else:
                name = "从势格"
                use_wx = self._wx_ordered(cai | guansha | shishang)
                ji_wx = self._wx_ordered(bijie | yin)
                chou_wx = []
                why_tail = "财官食伤多方势旺而日主无根，顺势而从，大忌比劫印星逆势"

            return {
                "name": name, "kind": "从弱", "authenticity": auth,
                "help_share": round(help_share, 3),
                "use_wx": use_wx, "ji_wx": ji_wx, "chou_wx": chou_wx,
                "reason": (f"日主无强根且帮身仅占 {help_share:.0%}，成{name}（{auth}）："
                           f"{why_tail}"),
            }
        return None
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

        # ③ 调候（气候粗判 + 《穷通宝鉴》120 格真查表）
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

        qt = QT.lookup(self)
        self.qiongtong = qt

        # ④ 特殊格局检测（真假从格 / 专旺格）与合参
        detail = self.strength["detail"]
        self.special_frame = self._detect_special_frame(
            w, help_wx, consume_wx, yin, bijie, shishang, cai, guansha,
            help_p, cons_p, detail)

        if self.special_frame:
            use = list(self.special_frame["use_wx"])
            method = self.special_frame["name"]
            reason = self.special_frame["reason"]
        elif bingyao:
            use, method = bingyao, "病药"
            reason = by_reason
        else:
            use, method = fuyi, "扶抑"
            reason = fuyi_reason

        ratio = self.strength["ratio"]
        warns = []
        if self.special_frame and self.special_frame["authenticity"].startswith("假"):
            warns.append(f"该盘属{self.special_frame['name']}（{self.special_frame['authenticity']}），"
                         f"原局微带破格余气，逢印比或克泄大运最易在「真从/还原本气」之间摇摆，必须校盘核验")
        elif not self.special_frame:
            if ratio is not None and 0.85 <= ratio <= 1.15:
                warns.append(f"强弱比 {ratio} 落在临界敏感区（0.85–1.15），阈值微扰可能翻转强弱判词，"
                             f"宜结合通根实况与过往大运流年实证核定喜忌")
            if 0.25 <= share <= 0.31:
                warns.append(f"最旺五行「{dom}」占比 {share:.1%} 靠近病药触发线（28%），"
                             f"须结合实际流年反应确认是否已成病")
        self.boundary_warning = "；".join(warns) if warns else ""

        self.yongshen = {
            "candidates": use, "method": method, "reason": reason,
            "special": self.special_frame,
            "扶抑": {"use": fuyi, "reason": fuyi_reason},
            "病药": {"use": bingyao, "disease": bing, "reason": by_reason,
                     "dominant": dom, "dominant_share": round(share, 3)},
            "调候": {"use": qt["use_wx"], "climate_use": tiaohou,
                     "climate": self.climate,
                     "month_zhi": self.zhi[1], "month_wx": month_wx,
                     "primary": qt["primary"], "secondary": qt["secondary"],
                     "present_tou": qt["present_tou"], "present_cang": qt["present_cang"],
                     "missing_primary": qt["missing_primary"], "summary": qt["summary"]},
            "conflict": bool((not self.special_frame) and bingyao and set(bingyao) != set(fuyi)),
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
        missing_qt = set(self.qiongtong.get("missing_primary") or [])
        self.dayun = []
        for dy in self.yun.getDaYun():
            gz = dy.getGanZhi() or ""
            extra = {}
            if len(gz) >= 2:
                g_dy, z_dy = gz[0], gz[1]
                zb = C.CANGAN[z_dy][0]
                g_wx, zb_wx = C.WX_GAN[g_dy], C.WX_GAN[zb]
                if g_wx == zb_wx:
                    pair_mode = "干支一气（同气力量最纯）"
                elif C.SHENG[g_wx] == zb_wx:
                    pair_mode = "干生支（重在地支后五年）"
                elif C.SHENG[zb_wx] == g_wx:
                    pair_mode = "支生干（地支扶助天干，全运有力）"
                elif C.KE[g_wx] == zb_wx:
                    pair_mode = "盖头（干克支·前五年透干、后五年受压）"
                else:
                    pair_mode = "截脚（支克干·天干减力、重在后五年）"
                qt_hit = []
                if g_dy in missing_qt:
                    qt_hit.append(f"运干透出所缺{g_dy}")
                if zb in missing_qt:
                    qt_hit.append(f"运支本气补所缺{zb}")
                rel_b = R.analyze_branches(
                    list(self.zhi) + [z_dy],
                    label_map=list(self.labels) + [f"大运{gz}"])
                rel_g = R.analyze_stems(
                    list(self.gan) + [g_dy],
                    label_map=list(self.labels) + [f"大运{gz}"])
                b_hits = {k: [x for x in v if any("大运" in w for w in x["who"])]
                          for k, v in rel_b.items()
                          if any(any("大运" in w for w in x["who"]) for x in v)}
                g_hits = {k: [x for x in v if any("大运" in w for w in x["who"])]
                          for k, v in rel_g.items()
                          if any(any("大运" in w for w in x["who"]) for x in v)}
                extra = {
                    "zhi_shishen": C.ten_god(self.day_master, zb),
                    "pair_mode": pair_mode,
                    "chong_tigang": frozenset((z_dy, self.zhi[1])) in C.FS_CHONG,
                    "chong_rizhi": frozenset((z_dy, self.zhi[2])) in C.FS_CHONG,
                    "qiongtong_hit": qt_hit,
                    "natal_rels": {"branches": b_hits, "stems": g_hits},
                }
            self.dayun.append({
                "index": dy.getIndex(), "gz": gz,
                "gan": gz[0] if gz else None, "zhi": gz[1] if len(gz) > 1 else None,
                "start_age": dy.getStartAge(), "end_age": dy.getEndAge(),
                "start_year": dy.getStartYear(), "end_year": dy.getEndYear(),
                "xun": dy.getXun(), "xunkong": dy.getXunKong(),
                "gan_shishen": C.ten_god(self.day_master, gz[0]) if gz else None,
                "is_pre_yun": not gz,
                **extra,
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
        """某公历年的流年干支与关系（对原局 + 对大运）

        2026-10-20 补：天干层关系（流年干 × 原局四干／大运干的五合·相冲·
        相克）与「岁运并临」标记——应期题的主战场；地支层 analyze_branches
        早已含大运支，天干层此前是缺的。
        """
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
        # 天干层：流年干 × 原局四干／大运干（五合·相冲·相克）
        gpool = list(self.gan) + ([dy["gz"][0]] if dy else [])
        glabels = list(self.labels) + ([f"大运{dy['gz']}"] if dy else [])
        grel = R.analyze_stems(gpool + [g], label_map=glabels + [f"流年{g}{z}"])
        gan_vs = {k: involving(v) for k, v in grel.items() if involving(v)}
        return {
            "year": year, "gz": g + z, "gan": g, "zhi": z,
            "gan_shishen": C.ten_god(self.day_master, g),
            "gan_wuxing": C.WX_GAN[g], "zhi_wuxing": C.WX_ZHI[z],
            "dayun": {"gz": dy["gz"], "index": dy["index"]} if dy else None,
            "relations": vs_fixed,
            "gan_relations": gan_vs,
            "binglin": bool(dy) and dy["gz"] == g + z,     # 岁运并临（同干支）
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
            "pillar_roots": self.pillar_roots,
            "dm_root_info": self.dm_root_info,
            "special_frame": self.special_frame,
            "qiongtong": self.qiongtong,
            "boundary_warning": self.boundary_warning,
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
