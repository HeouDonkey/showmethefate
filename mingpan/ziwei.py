# -*- coding: utf-8 -*-
"""
mingpan.ziwei —— 紫微斗数引擎
==============================
底座：iztro-py（iztro 的 Python 移植，MIT）。本命盘（十二宫/主辅星/亮度/生年四化/
      五行局/命身主/宫干/大限/小限）取自该库，已与文墨天机逐宫核对一致。

本模块补齐底座缺的部分：
  1) 流耀（运禄/运羊/运陀/运昌/运曲/运魁/运钺/运马/运鸾/运喜）
     —— iztro-py 的 stars 字段恒为 None，起法表由 engines/oracle_dump.js 从原版抽出
  2) 飞宫四化（十二宫宫干各飞一组四化 → 落于何宫）
  3) 叠宫（大限/流年命宫落本命何宫，运限十二宫名 → 本命宫位）
  4) 自校验：本引擎算出的运限宫名须与 iztro 返回的 palace_names 完全一致
"""
from __future__ import annotations
from datetime import datetime

from iztro_py import astro

from . import constants as C


class Ziwei:
    def __init__(self, dt: datetime, gender: str = "男", *,
                 time_index: int | None = None, fix_leap: bool = True):
        self.dt = dt
        self.gender = gender
        self.time_index = C.hour_to_time_index(dt.hour, dt.minute) if time_index is None else time_index
        self.chart = astro.by_solar(f"{dt.year}-{dt.month}-{dt.day}",
                                    self.time_index, gender, fix_leap, "zh-CN")
        self._build_natal()

    # ──────────────────────────────────────────────────────────
    # 本命
    # ──────────────────────────────────────────────────────────
    def _star_obj(self, s) -> dict:
        cn = C.star_cn(s.name)
        return {"key": s.name, "name": cn, "brightness": s.brightness,
                "mutagen": s.mutagen, "scope": getattr(s, "scope", None)}

    def _build_natal(self):
        ch = self.chart
        self.five_elements_class = ch.five_elements_class
        self.soul_star = C.star_cn(ch.soul)          # 命主
        self.body_star = C.star_cn(ch.body)          # 身主
        self.palace_list = []
        for p in ch.palaces:
            zz = self._cn_zhi(p.earthly_branch)
            gg = self._cn_gan(p.heavenly_stem)
            name = C.PALACE_CN.get(p.name, p.name)
            majors = [self._star_obj(s) for s in (p.major_stars or [])]
            minors = [self._star_obj(s) for s in (p.minor_stars or [])]
            adjs = [self._star_obj(s) for s in (p.adjective_stars or [])]
            self.palace_list.append({
                "index": p.index, "zhi": zz, "gan": gg, "gz": gg + zz,
                "name": name,
                "is_body": bool(p.is_body_palace),
                "is_original": bool(p.is_original_palace),
                "stars_all": majors + minors,
                "majors": majors, "minors": minors, "adjs": adjs,
                "empty_major": len(majors) == 0,
                "changsheng12": p.changsheng12, "boshi12": p.boshi12,
                "suiqian12": p.suiqian12, "jiangqian12": p.jiangqian12,
                "decadal_range": list(getattr(p.decadal, "range", []) or []),
                "xiaoxian_ages": list(p.ages or []),
            })
        # 地支 → 宫
        self.by_zhi = {p["zhi"]: p for p in self.palace_list}
        self.by_name = {}
        for p in self.palace_list:
            self.by_name.setdefault(p["name"], p)
        # 星 → 宫（用于飞宫四化定位）
        self.star_palace = {}
        for p in self.palace_list:
            for s in p["stars_all"]:
                self.star_palace.setdefault(s["name"], p)
        self.soul_palace = self.by_name["命宫"]
        self.body_palace = next(p for p in self.palace_list if p["is_body"])
        self.soul_zhi = self.soul_palace["zhi"]
        self.body_zhi = self.body_palace["zhi"]
        # 生年干 / 来因宫
        self.birth_year_gan = self.chart.chinese_date.split()[0][0] if self.chart.chinese_date else None
        self.laiyin_palace = [p for p in self.palace_list if p["gan"] == self.birth_year_gan]
        # 生年四化
        self.birth_sihua = self.sihua_landing(self.birth_year_gan)
        # 十二宫宫干各飞四化（飞宫四化）
        self.feixing = {p["name"]: self.sihua_landing(p["gan"]) for p in self.palace_list}
        # 三方四正
        self.sanfang = {}
        for p in self.palace_list:
            names = C.PALACE_SANFANG.get(p["name"], [p["name"]])
            self.sanfang[p["name"]] = [self.by_name[n]["zhi"] for n in names if n in self.by_name]
        # 宫位几何（2026-10-20 补）：每一宫的 本宫/三方（三合两宫）/四正（对宫）/
        #   夹（左右邻宫）——纯位置关系，不含吉凶。
        self.palace_geom = {}
        for p in self.palace_list:
            i = C.zi(p["zhi"])
            opp_zhi = C.ZHI[(i + 6) % 12]
            opp_p = self.by_zhi[opp_zhi]
            p["opp_zhi"] = opp_zhi
            p["opp_name"] = opp_p["name"]
            if p["empty_major"]:
                p["borrow_from"] = opp_p["name"]
                p["borrowed_majors"] = list(opp_p["majors"])
            else:
                p["borrow_from"] = None
                p["borrowed_majors"] = []
            fx = self.feixing.get(p["name"]) or {}
            p["self_mutagen"] = [t for t in C.SIHUA_TAGS if (fx.get(t) or {}).get("zhi") == p["zhi"]]
            p["fly_to_opp"] = [t for t in C.SIHUA_TAGS if (fx.get(t) or {}).get("zhi") == opp_zhi]
            self.palace_geom[p["name"]] = {
                "本宫": p["zhi"],
                "三方": [C.ZHI[(i + 4) % 12], C.ZHI[(i + 8) % 12]],
                "四正": opp_zhi,
                "夹": [C.ZHI[(i + 1) % 12], C.ZHI[(i + 11) % 12]],
            }
        # 大限表
        self.daxian = []
        for p in self.palace_list:
            if p["decadal_range"]:
                a, b = p["decadal_range"]
                self.daxian.append({
                    "n": len(self.daxian) + 1, "gong": p["name"], "zhi": p["zhi"],
                    "gz": p["gz"], "gan": p["gan"],
                    "start_age": a, "end_age": b,
                    "start_year": self.dt.year + a - 1, "end_year": self.dt.year + b - 1,
                    "sihua": p["gz"] and self.sihua_landing(p["gan"]),
                })
        self.daxian.sort(key=lambda d: d["start_age"])
        for i, d in enumerate(self.daxian, 1):     # 编号按时间顺序重排（否则会沿宫位序）
            d["n"] = i

    # 中文干支（iztro-py 的字段是英文枚举，需翻译）
    _GAN_MAP = {"jiaHeavenly": "甲", "yiHeavenly": "乙", "bingHeavenly": "丙",
                "dingHeavenly": "丁", "wuHeavenly": "戊", "jiHeavenly": "己",
                "gengHeavenly": "庚", "xinHeavenly": "辛", "renHeavenly": "壬",
                "guiHeavenly": "癸"}
    _ZHI_MAP = {"ziEarthly": "子", "chouEarthly": "丑", "yinEarthly": "寅",
                "maoEarthly": "卯", "chenEarthly": "辰", "siEarthly": "巳",
                "wuEarthly": "午", "weiEarthly": "未", "shenEarthly": "申",
                "youEarthly": "酉", "xuEarthly": "戌", "haiEarthly": "亥"}

    @classmethod
    def _cn_gan(cls, g):
        return g if (isinstance(g, str) and g in C.GAN) else cls._GAN_MAP.get(str(g), str(g))

    @classmethod
    def _cn_zhi(cls, z):
        return z if (isinstance(z, str) and z in C.ZHI) else cls._ZHI_MAP.get(str(z), str(z))

    # ──────────────────────────────────────────────────────────
    # 四化
    # ──────────────────────────────────────────────────────────
    def sihua_landing(self, gan: str) -> dict:
        """某天干四化 → 各化曜落在本命哪个宫，并标注亮度与对冲/照会宫位。"""
        if not gan or gan not in C.SIHUA:
            return {}
        stars = C.SIHUA[gan]
        out = {}
        for tag, star in zip(C.SIHUA_TAGS, stars):
            p = self.star_palace.get(star)
            bri, opp_zhi, chong_gong = None, None, None
            if p:
                st = next((s for s in p["stars_all"] if s["name"] == star), None)
                bri = st.get("brightness") if st else None
                opp_zhi = C.ZHI[(C.zi(p["zhi"]) + 6) % 12]
                chong_gong = self.by_zhi[opp_zhi]["name"]
            out[tag] = {
                "star": star,
                "zhi": p["zhi"] if p else None,
                "gong": p["name"] if p else None,
                "brightness": bri,
                "opp_zhi": opp_zhi,
                "chong_gong": chong_gong,
            }
        return out

    # ──────────────────────────────────────────────────────────
    # 流耀
    # ──────────────────────────────────────────────────────────
    @staticmethod
    def liuyao(gan: str, zhi: str, scope: str = "yearly") -> dict:
        """按干/支起流耀。scope: decadal→运曜, yearly→流曜, monthly→月曜"""
        pre = C.LIUYAO_SCOPE_PREFIX.get(scope, "流")
        out = {}
        for k, v in C.LIUYAO_BY_GAN.get(gan, {}).items():
            out[pre + k[1:]] = {"zhi": v, "base": C.YAO_BASE_NAME.get(k, k)}
        for k, v in C.LIUYAO_BY_ZHI.get(zhi, {}).items():
            out[pre + k[1:]] = {"zhi": v, "base": C.YAO_BASE_NAME.get(k, k)}
        return out

    # ──────────────────────────────────────────────────────────
    # 运限
    # ──────────────────────────────────────────────────────────
    def horoscope(self, dt: datetime, time_index: int | None = None) -> dict:
        ti = self.time_index if time_index is None else time_index
        h = self.chart.horoscope(f"{dt.year}-{dt.month}-{dt.day}", ti)
        out = {"date": dt.strftime("%Y-%m-%d"), "nominal_age": h.nominal_age}
        for key, sc in [("decadal", "decadal"), ("yearly", "yearly"),
                        ("monthly", "monthly"), ("daily", "daily"), ("hourly", "hourly")]:
            o = getattr(h, key, None)
            if o is None:
                continue
            g = self._cn_gan(o.heavenly_stem)
            z = self._cn_zhi(o.earthly_branch)
            # 运限十二宫名（iztro 下标 0..11 = 寅..丑）
            names = {}
            for i, nm in enumerate(o.palace_names or []):
                zz = C.ZHI[(2 + i) % 12]
                names[zz] = C.PALACE_CN.get(nm, nm)
            rec = {
                "gz": g + z, "gan": g, "zhi": z,
                "palace_names": names,
                "ming_gong_zhi": z, "ming_gong_gong": self.by_zhi[z]["name"],
                "sihua": self.sihua_landing(g),
                "liuyao": self.liuyao(g, z, sc),
            }
            # 运限十二宫名 vs 自算（自校验）
            rec["palace_names_selfcheck"] = self._palace_names_from(z)
            rec["palace_names_match"] = (rec["palace_names"] == rec["palace_names_selfcheck"])
            out[key] = rec
        return out

    @staticmethod
    def _palace_names_from(ming_zhi: str) -> dict:
        """自算运限十二宫名：以命宫支起，逆时针（地支递减）依次为十二宫"""
        out = {}
        z0 = C.zi(ming_zhi)
        for k, nm in enumerate(C.PALACE_ORDER):
            out[C.ZHI[(z0 - k) % 12]] = nm
        return out

    def daxian_of_age(self, age: int):
        for d in self.daxian:
            if d["start_age"] <= age <= d["end_age"]:
                return d
        return None

    _TONGXIAN_ORDER = {
        1: "命宫", 2: "财帛宫", 3: "疾厄宫",
        4: "夫妻宫", 5: "福德宫", 6: "官禄宫",
    }

    def tongxian_of_age(self, age: int) -> dict | None:
        """起限前童限（1–6 虚岁：一命二财三疾四夫五福六官）。"""
        if not self.daxian or age < 1 or age >= self.daxian[0]["start_age"]:
            return None
        gong = self._TONGXIAN_ORDER.get(age)
        if not gong or gong not in self.by_name:
            return None
        p = self.by_name[gong]
        return {
            "age": age, "gong": gong, "zhi": p["zhi"],
            "gan": p["gan"], "gz": p["gz"],
            "sihua": self.sihua_landing(p["gan"]),
        }

    def taiji_of(self, base_palace: str, palaces_3layer: dict | None = None) -> dict:
        """通用换太极（立极转换）：以任意本命宫位为太极命宫，逆排十二宫并提取六要位。"""
        if base_palace not in self.by_name:
            raise ValueError(f"未知本命宫位：{base_palace}")
        i0 = C.zi(self.by_name[base_palace]["zhi"])
        palaces = []
        by_taiji = {}
        for k, nm in enumerate(C.PALACE_ORDER):
            zz = C.ZHI[(i0 - k) % 12]
            p = self.by_zhi[zz]
            ent = {
                "taiji_gong": nm, "natal_gong": p["name"],
                "zhi": zz, "gan": p["gan"], "gz": p["gz"],
                "majors": p["majors"], "borrowed_majors": p["borrowed_majors"],
                "borrow_from": p["borrow_from"], "minors": p["minors"],
                "self_mutagen": p["self_mutagen"], "fly_to_opp": p["fly_to_opp"],
            }
            if palaces_3layer and zz in palaces_3layer:
                l3 = palaces_3layer[zz]
                ent["daxian_gong"] = l3["daxian_gong"]
                ent["liunian_gong"] = l3["liunian_gong"]
                ent["sihua_in"] = l3["sihua_in"]
                ent["sihua_opp"] = l3["sihua_opp"]
                ent["liuyao_in"] = l3["liuyao_in"]
            palaces.append(ent)
            by_taiji[nm] = ent

        key_names = ("命宫", "官禄宫", "财帛宫", "迁移宫", "夫妻宫", "父母宫")
        key_palaces = {}
        for kn in key_names:
            ent = by_taiji[kn]
            geom = self.palace_geom.get(ent["natal_gong"]) or {}
            key_palaces[kn] = {
                **ent,
                "sanfang": geom.get("三方") or [],
                "sizheng": geom.get("四正"),
                "jia": geom.get("夹") or [],
            }
        return {
            "base_palace": base_palace,
            "base_zhi": self.by_name[base_palace]["zhi"],
            "palaces": palaces,
            "by_taiji": by_taiji,
            "key_palaces": key_palaces,
        }

    # ──────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            "engine": "iztro-py",
            "solar": self.dt.strftime("%Y-%m-%d %H:%M"),
            "time_index": self.time_index,
            "time_name": C.TIME_INDEX_CN.get(self.time_index),
            "lunar": self.chart.lunar_date,
            "chinese_date_iztro": self.chart.chinese_date,
            "five_elements_class": self.five_elements_class,
            "soul_star": self.soul_star, "body_star": self.body_star,
            "soul_zhi": self.soul_zhi, "body_zhi": self.body_zhi,
            "body_palace": self.body_palace["name"],
            "birth_year_gan": self.birth_year_gan,
            "laiyin_palace": [p["name"] for p in self.laiyin_palace],
            "birth_sihua": self.birth_sihua,
            "palaces": self.palace_list,
            "daxian": self.daxian,
            "feixing": self.feixing,
            "sanfang": self.sanfang,
            "palace_geom": self.palace_geom,
            "oracle": C.ORACLE_META,
        }
