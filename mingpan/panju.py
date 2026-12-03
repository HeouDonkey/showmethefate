# -*- coding: utf-8 -*-
"""
mingpan.panju —— 判据层：定体用 · 喜忌仇（唯一出处）
=====================================================
本模块是**「定体用 · 喜忌仇」的唯一出处**（设计总纲契约 B；
《断法总纲》§1.3 一致性铁律：同一信号，同一方向，同一路由）。

`score`（评分器）／`facts`（事实层）／`careers`（择业）**一律引用此处的
`build()`**，不许各自推导喜忌——历史上曾有三处各写一套
（「病＋生病者」 vs 「克用神者」 vs 「只取 dominant」），在壬午盘分岔，
正是铁律禁止的「同类信号两套规则」。

口径（2026-10-08 定案「方案丙」，依据见
`docs/忌神推法_调研与定案建议.md` §二，出处：《滴天髓阐微·闲神》任铁樵注
「忌神者，损害体用之神也」、《千里命稿》「造成偏枯之字，皆曰忌神」）：

  · 药（用神）＝`bazi.yongshen["candidates"]`（推导不动，bazi 层已算）
  · 病 ＝`yongshen["病药"]["dominant"]`，仅当 `method=="病药"` 时成立
    （采用 careers 的严门；病药优先的合参逻辑保证二者等价）
  · 忌 ＝（病 ∪ 克药者）− 药　　　　（药永不入忌集——结构保证，不靠分支顺序）
  · 仇 ＝ 生助病者 − 药 − 忌　　　　（生助太过者入仇槽，单列降档；
    　三集互斥——**一物既直接伤药，其罪以伤药论，不再论助病**，定案 A 2026-10-08）
  · 药 ∩ 生助病者 ＝「药助病」信号（药不清纯），不进忌集、不进仇集

只 import `constants`，不碰其他模块（防循环依赖）。纯函数，不写文件。

★ 双流架构（2026-10-19，docs/双流架构.md）：本模块产出的是**流派观点**（药／病／
忌／仇）——归 **B 流**，默认入口为 `cli.py views` §二；A 流事实表
（organize/factdump/ziwei-primary）不再引用它。`careers` 仍共用此一处。
"""
from __future__ import annotations

from . import constants as C

# 五行输出一律「木火土金水」习惯序（不用 sorted() 的 unicode 序）
_WX_ORDER = "木火土金水"


def _ordered(s: set) -> list:
    return [w for w in _WX_ORDER if w in s]


def build(bz) -> dict:
    """由一张盘的 `yongshen` 表算出判据集（`bz` 可传 BaZi 对象或 yongshen dict）。

    返回::

        {
          "method": str,            # "病药" | "扶抑"
          "use":    [五行...],       # 药/用神（保持原顺序）
          "disease": str | None,     # 病（仅病药法；扶抑/调候为 None，不乱判）
          "ji":     [五行...],       # 忌 ＝（病 ∪ 克药者）− 药
          "chou":   [五行...],       # 仇 ＝ 生助病者 − 药 − 忌（单列降档；与忌互斥）
          "yao_aids_disease": [...], # 药 ∩ 生助病者（药不清纯信号）
          "conflict": bool, "reason": str,
        }

    边界（壬午型：病木、药水、水生木）⇒ ji==["木","土"]、chou==[]、
    yao_aids_disease==["水"]——药生病者，药不入忌、不入仇，只报「药助病」。
    """
    ys = getattr(bz, "yongshen", bz) or {}
    special = ys.get("special")
    if special:
        use = list(special.get("use_wx") or [])
        ji_set = set(special.get("ji_wx") or []) - set(use)
        chou_set = set(special.get("chou_wx") or []) - set(use) - ji_set
        return {
            "method": special.get("name") or ys.get("method") or "",
            "use": use,
            "disease": None,
            "ji": _ordered(ji_set),
            "chou": _ordered(chou_set),
            "yao_aids_disease": [],
            "conflict": False,
            "reason": special.get("reason") or ys.get("reason") or "",
        }
    use = list(ys.get("candidates") or [])
    use_set = set(use)
    # 「病」只在取用法＝病药时成立；扶抑/调候取用时无独旺之病
    # （不可把 dominant 当病——bazi 层扶抑盘也填了 dominant）
    disease = None
    if ys.get("method") == "病药":
        disease = ((ys.get("病药") or {}).get("dominant")) or None
    ke_yao = {k for k, v in C.KE.items() if v in use_set}          # 克药者
    sheng_disease = ({k for k, v in C.SHENG.items() if v == disease}
                     if disease else set())                        # 生助病者
    ji_set = (({disease} if disease else set()) | ke_yao) - use_set
    yao_aids = use_set & sheng_disease
    # 三集互斥（定案 A 2026-10-08）：一物既伤药又以伤药论，故仇须再剔忌
    chou_set = sheng_disease - use_set - ji_set
    return {
        "method": ys.get("method") or "",
        "use": use,
        "disease": disease,
        "ji": _ordered(ji_set),
        "chou": _ordered(chou_set),
        "yao_aids_disease": _ordered(yao_aids),
        "conflict": bool(ys.get("conflict")),
        "reason": ys.get("reason") or "",
    }
