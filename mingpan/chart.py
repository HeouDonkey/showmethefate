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
from .bazi import BaZi
from .ziwei import Ziwei


class Chart:
    def __init__(self, dt: datetime, gender: str = "男", *,
                 name: str = "", longitude: float = C.STD_MERIDIAN,
                 use_true_solar: bool = True, sect: int = 2,
                 gender_zw: str | None = None):
        self.dt = dt
        self.gender = gender
        self.name = name
        self.longitude = longitude
        self.use_true_solar = use_true_solar
        self.bazi = BaZi(dt, gender, longitude=longitude,
                         use_true_solar=use_true_solar, sect=sect)
        self.ziwei = Ziwei(dt, gender_zw or gender)
        self.birth_year = dt.year

    # ──────────────────────────────────────────────────────────
    def xusui(self, year: int) -> int:
        return year - self.birth_year + 1

    def year_of(self, age: int) -> int:
        return self.birth_year + age - 1

    # ──────────────────────────────────────────────────────────
    # 一致性校验：两个引擎对四柱的说法
    # ──────────────────────────────────────────────────────────
    def consistency(self) -> dict:
        bz = self.bazi.gz
        zw_raw = (self.ziwei.chart.chinese_date or "").split()
        diffs = []
        for i, pos in enumerate(["年", "月", "日", "时"]):
            if i < len(zw_raw) and zw_raw[i] != bz[i]:
                diffs.append({"pos": pos, "bazi": bz[i], "ziwei": zw_raw[i]})
        return {
            "bazi_four_pillars": bz,
            "ziwei_chinese_date": zw_raw,
            "diffs": diffs,
            "note": ("iztro 的 chinese_date 月柱按【农历月】，八字须按【节气月】。"
                     "差异非 bug 而是口径不同；八字一律以 lunar-python 为准。"
                     if diffs else "两引擎四柱一致（该生辰的农历月恰好等于节气月）"),
        }

    # ──────────────────────────────────────────────────────────
    # 逐年
    # ──────────────────────────────────────────────────────────
    def year_record(self, year: int) -> dict:
        age = self.xusui(year)
        i60 = (year - 1984) % 60
        g, z = C.GAN[i60 % 10], C.ZHI[i60 % 12]

        bz_year = self.bazi.liunian(year)
        dy = self.bazi.dayun_of_year(year)
        dx = self.ziwei.daxian_of_age(age)

        # 紫微流年 / 大限
        hs = self.ziwei.horoscope(datetime(year, 7, 1))
        yr = hs["yearly"]
        dc = hs["decadal"]

        # 叠宫：流年十二宫名 → 本命宫位
        overlay = {}
        for zz, nm in yr["palace_names"].items():
            overlay[nm] = self.ziwei.by_zhi[zz]["name"]

        # 流年四化落本命宫
        sihua_hits = {}
        for tag, v in yr["sihua"].items():
            if v.get("gong"):
                sihua_hits[tag] = v

        # 岁前/将前（流年支起）
        sq = C.SUIQIAN12[(C.zi(z) - C.zi(z)) % 12]        # 岁建恒在流年支
        jq_base = C.JIANGXING[z]
        jq = C.JIANGQIAN12[(C.zi(z) - C.zi(jq_base)) % 12]

        # 本命四化复现（流年干 = 生年干时，本命四化整体复现）
        natal_sihua_repeat = (g == self.bazi.gan[0])

        return {
            "year": year, "age": age, "gz": g + z, "gan": g, "zhi": z, "i60": i60,
            "bazi": bz_year,
            "dayun": {"index": dy["index"], "gz": dy["gz"],
                      "gan_shishen": dy["gan_shishen"]} if dy else None,
            "daxian": {"n": dx["n"], "gong": dx["gong"], "zhi": dx["zhi"], "gz": dx["gz"]} if dx else None,
            "ziwei": {
                "liunian_gz": yr["gz"],
                "ming_gong_zhi": yr["zhi"],
                "ming_gong_gong": self.ziwei.by_zhi[yr["zhi"]]["name"],
                "furen_gong": overlay.get("夫妻宫"),
                "guanlu_gong": overlay.get("官禄宫"),
                "cai_gong": overlay.get("财帛宫"),
                "suiqian": sq, "jiangqian": jq,
                "sihua": sihua_hits,
                "liuyao": yr["liuyao"],
                "overlay": overlay,
                "palace_names_match": yr.get("palace_names_match"),
            },
            "daxian_sihua": dc["sihua"],
            "natal_sihua_repeat": natal_sihua_repeat,
            "xunkong": list(C.xunkong(i60)),
        }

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
