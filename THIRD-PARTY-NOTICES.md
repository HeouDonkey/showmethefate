# 第三方组件与数据来源声明

本仓库的许可为 [PolyForm Noncommercial 1.0.0](LICENSE)，**仅覆盖本项目作者原创的代码与文档**。
下列第三方组件与数据仍适用其各自许可条款，不受本项目许可的收缩。

## 一、运行时依赖

直接依赖（见 `requirements.txt`）：

| 组件 | 版本 | 许可 | 版权 |
|---|---|---|---|
| [lunar-python](https://github.com/6tail/lunar-python) | 1.4.8 | MIT | Copyright (c) 2020 6tail |
| [iztro-py](https://pypi.org/project/iztro-py/) | 0.5.0 | MIT | Copyright (c) 2025 Li Xin |

传递依赖（由 pip 自动安装，版本以 `requirements.txt` 锁定为准）：

| 组件 | 版本 | 许可 |
|---|---|---|
| LunarCalendar | 0.0.9 | MIT |
| ephem | 4.2.1 | MIT |
| pydantic / pydantic-core | 2.13.5 / 2.46.5 | MIT |
| annotated-types | 0.8.0 | MIT |
| typing-inspection | 0.4.4 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| python-dateutil | 2.9.0.post0 | BSD-3-Clause 或 Apache-2.0（双许可） |
| six | 1.17.0 | MIT |
| pytz | 2026.5 | MIT |

上述组件的完整许可文本随其发行包一同分发（`site-packages/*.dist-info/licenses/`）。
以 wheel / 可执行包形式再分发本项目时，须一并包含这些许可文本。

## 二、固化在源码中的第三方数据

**紫微斗数起法表**——`references/oracle_tables.json`，以及 `mingpan/constants.py` 中由该表
固化的常量（宫位起法、星曜安法、四化表等）——抽取自
[iztro](https://github.com/SylarLong/iztro) 原版 JavaScript 实现（MIT License，版权归其作者所有），
用途是对拍自研流耀／飞宫四化／叠宫算法的正确性。

按 MIT 许可要求，本仓库保留该部分数据来源的版权与许可声明；该数据不适用本项目的
PolyForm Noncommercial 条款——**任何人均可依 MIT 条款单独使用 iztro 及其原始数据**。

## 三、回归测试基线（不进版本库）

A 层外部真值回归所用的基线，是第三方排盘软件（如文墨天机、热卜等）的**输出结果记录**，
仅作回归校验用途。这些文件**含真实生辰，属私有数据**，存放于 `references/baselines/`，
已由 `.gitignore` 排除——**不在本仓库中，亦未随本仓库分发**。

记录内容限于历法与术数领域的通用事实数据（四柱干支、宫位、星曜名、四化等术语性信息），
不包含上述软件的任何代码、图形界面素材或文档文本。本仓库与上述软件的生产者无隶属或授权关系。

> 本仓库自带的一切示例生辰均为**虚构脱敏数据**，与任何真实人物无关。

## 四、MIT License 文本

适用于上表中所有标注 MIT 的组件，各组件版权归其各自作者所有：

```
MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
