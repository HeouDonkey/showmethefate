# showmethefate

> 排八字 · 排紫微斗数 · 把命盘**整理成分层事实表**，供 AI 依事实表撰写命书。
>
> **工具出「资料」，AI 写「论断」。** 工具只做两件事：排准盘、把盘拆成可核对的事实表。
> **不下吉凶断语**——断语口径随流派与用户需要而变，写死在代码里等于把口径焊死。
>
> 完整工作流与撰写口径见 [`SKILL.md`](SKILL.md)。

项目名取自「show me the fate」——**它不替你算命，只把命盘摆出来给你看**。
旧名 `bazi-ziwei-chart-toolkit` 已弃用。

---

## 三层递进（按需下钻）

| 层 | 内容 | 命令 |
|---|---|---|
| **L1 本命整理** | 13 节：出生历法 · 四柱 · 十神五行 · 身强弱 · **用神三法并陈** · 干支关系 · 神煞 · 紫微十二宫 · 生年四化 · 飞宫四化 · 四化集中度 · 三方四正 · 空宫借星 · **两系统运限对照** | `cli.py organize` |
| **L2 大运** | 八步大运逐运：十神 · 与原局刑冲合会 · 对应紫微大限（含宫干四化、空宫借星）· 该运流年索引 | `cli.py dayun` |
| **L3 流年** | 单年／区间：干支 · 运限 · 流年命宫落宫 · 叠宫表 · 流年四化 · 流曜 · 合会刑冲 · 标旗 | `cli.py year` / `cli.py years` |
| L0 数据源 | 统一 JSON（八字＋紫微全部原始结构） | `cli.py chart` |

**默认只出 L1。** 用户要哪层才下钻——不要一上来铺 80 年。
（早期版本写过 82KB 的「整本命书渲染器」，把论断口径焊死在 Python 里，已停用并归档于
[`legacy/`](legacy/README.md)。）

## 快速开始

```bash
git clone <repo> && cd showmethefate
export TMPDIR=$PWD/.tmp          # ★ 本机 /tmp 仅 10M，不设这条 pip 必报 No space left

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

P=.venv/bin/python
G=(--date 1992-03-03 --time 12:00 --gender 男 --name 示例男命 --lon 120)

$P cli.py organize $G                              # L1 → out/…_L1本命整理.md
$P cli.py dayun    $G                              # L2 → out/…_L2大运.md
$P cli.py year     $G --year 2026                  # L3 → out/…_L3流年_2026.md
$P cli.py years    $G --from 2031 --to 2033        # L3 区间
$P cli.py verify   $G                              # 校验
$P tests/test_mingpan.py                           # 冒烟测试
```

每层加 `--json out/x.json` 附机器可读版；`--stdout` 直接打印不落盘。
`cli.py --help` 看全部子命令。

## 引擎与口径

| 领域 | 用 | 理由 |
|---|---|---|
| 八字／历法 | **lunar-python**（6tail, MIT） | 纯 Python 无依赖；四柱/十神/藏干/纳音/旬空/起运/大运/流年一次给全 |
| 紫微斗数 | **iztro-py**（MIT） | iztro 的 Python 移植；本命盘与文墨天机逐宫逐星一致 |
| 流耀／飞宫四化／叠宫／干支关系／取用 | **自研** | iztro-py 的 `stars` 恒为 `None`；起法表从原版 iztro (JS) 抽出作神谕 |

淘汰：`py-iztro`（在 Python 里跑 JS，重且脆）、`sxtwl`/`cnlunar`（只管历法）、`bazi`（停更）。

### ⚠️ 已处理的关键坑

1. **iztro 的月柱按「农历月」不是节气月**（示例盘 1992-03-03 两月重合、恰好掩盖；
   1988-08-08 错位即暴露：iztro 给己未、节气月应为庚申）
   → 八字走 lunar-python，iztro 只用于紫微。`chart` 命令自动报差异。
2. `astro.by_solar(date, time_index, gender)` 的 `time_index` 是**时辰序号 0–12**（戌=10），不是小时。
3. iztro-py 的 `palace_names` 下标 0..11 = **寅..丑**；`horoscope().stars` 恒为 `None`。
4. 岁前第 7 位：文墨作「岁破」、iztro 作「大耗」——同星异名，非 bug。
5. **八字命宫/身宫**：lunar-python 的两个函数与其「寅起正月逆数」通法差两位，
   本工具**不用**，改按通法自算（`facts._ming_shen_gong`），并在输出中标注。
6. 机内 `/tmp` 仅 10M，pip 须先 `export TMPDIR=$PWD/.tmp`。

## 校验：只认第三方软件的输出

**基线只能用第三方软件的输出，不能用自己推的**，否则是自证。三层：

- **A 外部真值回归** — 逐宫逐星比对（宫名/宫干/主星+亮度/大限/岁前/将前/吉煞/生年四化）
- **B 双引擎一致性** — lunar-python vs iztro，自动暴露月差坑
- **C 自研件对拍神谕** — 流耀／运限宫名 vs 原版 iztro

**A 层基线是私有数据**：由第三方排盘软件导出，**含真实生辰**，放
`references/baselines/*.json`，`.gitignore` 已排除，**不进版本库**。
文件靠 `meta` / `_meta` 自描述，须含 `date` 与 `kind`（`ziwei` / `bazi`）。

**没有对应基线时 A 层自动跳过**，并在结果里标注该盘「**未经外部验证**」——
跳过 ≠ 通过；B/C 层一致只说明内部自洽，不等于排盘已被证实。

本机现有基线下的现状（`cli.py verify`）：

- 紫微盘（基线：文墨天机）—— **225 项全通过**（含 93 项逐宫回归）
- 八字盘（基线：热卜）—— **130 项全通过**
- 冒烟测试 `tests/test_mingpan.py` —— **80 余项全通过**（随本地基线有无略有增减；
  示例盘为虚构脱敏生辰，A 层会重放本地基线里的盘）

> 紫微目前只有**一张**第三方参考盘。其余生辰仅做内部自洽、未外部验证——按此如实表述，
> 不要含糊成「已校验」。

## 目录

```
showmethefate/               ← 项目根 = 技能根 = git 仓库根
├── SKILL.md                 技能定义：三层工作流 + AI 撰写口径（★ 最容易被忽略的部分）
├── README.md                本文件
├── requirements.txt         Python 依赖
├── cli.py                   organize / dayun / year / years / chart / verify / summary / oracle
├── mingpan/
│   ├── constants.py         干支/五行/四化/起法表/紫微常量
│   ├── relations.py         刑冲合会、神煞
│   ├── bazi.py              八字引擎（lunar-python 底座）
│   ├── ziwei.py             紫微引擎（iztro-py 底座 + 自研流耀/飞宫/叠宫）
│   ├── chart.py             统一命盘对象（★ 唯一数据源）
│   ├── facts.py             ★ 三层事实表生成器
│   ├── export.py            JSON/Markdown 导出
│   └── verify.py            三层校验
├── references/              起法表神谕
│   └── baselines/           ★ 私有回归基线（含真实生辰，.gitignore 已排除，勿提交）
├── engines/oracle_dump.js   从原版 iztro 抽起法表
├── tests/test_mingpan.py    冒烟测试（示例盘为虚构脱敏生辰）
├── build_report.py          生成「工具说明与校验报告.html」
├── sync-skill.sh            同步到 ~/.workbuddy/skills/showmethefate/
├── LICENSE                  PolyForm Noncommercial 1.0.0（他人不得商用；作者本人不受限）
├── THIRD-PARTY-NOTICES.md   第三方组件与数据来源的许可声明
├── legacy/                  ⚠️ 已停用：旧的整本命书渲染器（见 legacy/README.md）
└── out/                     产出（不进版本库）
```

## 同步为个人技能

工作区里的这个目录是**源**，技能目录只是分发快照：

```bash
./sync-skill.sh                 # → ~/.workbuddy/skills/showmethefate/
./sync-skill.sh /tmp/somewhere  # 或指定目标
```

## 许可与商业授权

本项目以 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 发布。

这是 **source-available（源码公开）** 许可，**不是** OSI 认可的开源许可——
「禁止商业使用」与开源定义第 6 条（不得限制任何领域的使用，例如不得限制用于商业）天然冲突，
本项目不冒充开源。

| 用途 | 是否需要授权 |
|---|---|
| 个人学习、研究、实验、爱好、宗教用途 | 免费，无需申请 |
| 慈善机构、教育机构、公共研究机构、公共安全／卫生机构、环保组织、政府机构 | 免费，无需申请（**不论其资金来源**） |
| 任何以营利为目的的使用（企业内部生产性使用、对外提供服务、二次销售） | **需另行取得商业授权** |
| 本项目作者本人 | 著作权人不受自己发放的许可约束，无需任何手续 |

> 注：第二行的「非商业组织」条款是宽松的——高校或政府机构即便项目由企业出资，
> 其使用仍属许可范围。若这条不符合你的意愿，需改用更严格的许可（如 BUSL-1.1）另行定制。

商业授权、合作或其他事项：请通过本仓库 Issues 联系。

第三方依赖与数据来源的许可见 [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md)。
其中 iztro 起法表等部分依 **MIT** 条款发布，不受本项目许可的收缩——任何人都可依 MIT
单独使用 iztro 及其原始数据。

### 贡献

提交 Pull Request 即表示你同意：你的贡献以本项目许可对外分发，且著作权人保留对其重新
许可（含商业许可）的权利。若不同意，请改以 Issue 形式提出建议。

这一条不是客套——它是维持「作者本人可用、他人不可商用」这个结构的前提：一旦合并了未授予
再许可权的第三方代码，双轨结构就出现缺口。

---

> 排盘正确 ≠ 论断正确。全部推演仅供研究与娱乐用途，
> 不构成投资、医疗、婚姻或职业决策依据。
