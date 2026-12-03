# -*- coding: utf-8 -*-
"""
mingpan —— 命局排盘与交叉验证工具
==================================
一个统一入口，把八字与紫微斗数排到同一份数据上，供报告层只读消费。

  from mingpan import Chart
  c = Chart(datetime(1992,3,3,12,0), gender="男", longitude=120.0)   # 生辰为示例
  c.to_dict()          # 全局唯一数据源
  c.verify()           # 对参考盘做回归校验

2026-10-19：**评分路线整体废弃**。八维评分（`score.py`／`weights.json`／
`cli.py score`／`cli.py score-years`／`score_audit.py` 等）已由用户裁定删除，
不再保留兼容入口——`from mingpan import score` 会直接 ImportError，
这是有意的：**任何形式的打分都不再属于本工具**。
另有 `legacy/docs/评分架构v2_问题与选项.md`、`legacy/docs/评测体系.md` 两份评分时代的设计稿，
已随评分器移入 `legacy/`，属历史文档，不与现行口径一致。
"""
from .chart import Chart
from .bazi import BaZi
from .ziwei import Ziwei
from . import (constants, relations, qiongtong, geju, panju, careers,
               events, progressive, book, verify, facts, places, export)

__version__ = "2.0.0"

__all__ = ["Chart", "BaZi", "Ziwei", "constants", "relations", "qiongtong",
           "geju", "panju", "careers", "events", "progressive", "book",
           "verify", "facts", "places", "export"]
