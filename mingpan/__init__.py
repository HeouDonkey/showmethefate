# -*- coding: utf-8 -*-
"""
mingpan —— 命局排盘与交叉验证工具
==================================
一个统一入口，把八字与紫微斗数排到同一份数据上，供报告层只读消费。

  from mingpan import Chart
  c = Chart(datetime(1992,3,3,12,0), gender="男", longitude=120.0)   # 生辰为示例
  c.to_dict()          # 全局唯一数据源
  c.verify()           # 对参考盘做回归校验
"""
from .chart import Chart
from .bazi import BaZi
from .ziwei import Ziwei
from . import constants, relations, verify

__version__ = "1.0.0"
__all__ = ["Chart", "BaZi", "Ziwei", "constants", "relations", "verify"]
