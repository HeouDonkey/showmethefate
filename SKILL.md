---
name: showmethefate
description: >-
  showmethefate —— 排八字／紫微斗数命盘，并把命盘**整理成分层事实表**，供 AI 依事实表撰写命书。
  工具出「资料」，AI 写「论断」——工具不下吉凶断语。
  当用户说「排盘」「排个八字」「起个紫微盘」「整理一下这张盘」「写命书」「看大运」
  「看某年流年」「算合婚」「命盘数据不对」「校验一下这张盘」时使用。
  也用于从零建／重建此类工具。关键词：八字、紫微斗数、排盘、四柱、十神、用神、
  大运、大限、流年、流曜、叠宫、飞宫四化、命宫、身宫、合婚、lunar-python、iztro、showmethefate。
agent_created: true
---

# showmethefate —— 命盘整理工具（AI 辅助出命书）

> 项目名 **showmethefate**（"把命摆出来给你看"）。旧名 `bazi-ziwei-chart-toolkit` 已弃用。
> 仓库根目录 = 技能根目录，二者同一份代码；`~/.workbuddy/skills/showmethefate/` 是分发快照。

## 0. 一句话定位（先记住这个，否则会做错方向）

> **工具出「资料」，AI 写「论断」。**

工具**只做两件事**：排准盘、把盘拆成可核对的分层事实表。
**不下吉凶断语**——断语口径随流派与用户需要而变，写死在代码里等于把口径焊死。
命书由撰写者（AI）依事实表撰写。

**交付物是「AI 辅助」而非「一本渲染好的命书」**：输出的是 markdown 事实表，
不是成品 HTML。用户要成品时，再由 AI 把事实表＋论断合成为文件。

## 1. 三层递进工作流（★ 核心用法）

```
L0 排盘          排准（八字走 lunar-python，紫微走 iztro-py）
   ↓
L1 本命整理      ← 出书必做，稳定层。默认只做到这里
   ↓
L2 大运          ← 用户要「看大运」时才下钻
   ↓
L3 流年          ← 用户要「看某年／某段」时才下钻
   ↓
AI 依事实表写命书 → 按需合成为 HTML / docx
```

**铁律：默认只出 L1。** 不要一上来就把 80 个流年全铺开——
那是上一版的错误做法（写了 82KB 渲染器，把口径焊死在代码里）。
用户要哪里，才下钻到哪里。

| 用户说 | 出哪层 | 命令 |
|---|---|---|
| 「排个盘」「整理一下」 | L1 | `cli.py organize` |
| 「看大运」「这十年怎么样」 | L2 | `cli.py dayun` |
| 「今年怎么样」「看某年」 | L3 | `cli.py year --year Y` |
| 「逐流年分析」「20X1–20X9」 | L3 区间 | `cli.py years --from A --to B` |
| 「写命书」（要成品） | L1 打底 → 按需 L2/L3 → AI 合成 | — |

## 2. 命令速查

工作目录：`/home/heou/WorkBuddy/算命/showmethefate/`（带 `.venv`，本机直接用这份；
技能目录 `~/.workbuddy/skills/showmethefate/` 是它的快照副本，用于分发）。

> **技能目录里没有 `.venv`**（依赖不进版本库）。所以：**本机一律用工作区那份跑**；
> 换机器／刚 clone 时先建环境：
> ```bash
> export TMPDIR=$PWD/.tmp && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
> ```

```bash
cd /home/heou/WorkBuddy/算命/showmethefate
export TMPDIR=$PWD/.tmp        # 本机 /tmp 是 10M tmpfs，不设 pip 必报 No space left

P=.venv/bin/python
G=(--date 1992-03-03 --time 12:00 --gender 男 --name 示例男命 --lon 120)

$P cli.py organize $G                     # L1 本命整理 → out/…_L1本命整理.md
$P cli.py dayun    $G                     # L2 大运层
$P cli.py year     $G --year 2026         # L3 单年
$P cli.py years    $G --from 2031 --to 2033            # L3 区间（含逐年明细）
$P cli.py years    $G --from 2031 --to 2040 --no-sections   # 只要速览总表
$P cli.py chart    $G --timeline --from 1996 --to 2075 -o out/mingju.json   # 原始数据源
$P cli.py verify   $G                     # 校验
```

- 每层加 `--json out/x.json` 可附带机器可读版；加 `--stdout` 直接打印不落盘。
- 区间跨度 >120 年会拒绝（防手滑）。

## 3. L1 本命整理包含什么

13 节：出生与历法校正 · 四柱（含藏干十神/纳音/星运/旬空）· 十神与五行力量 ·
身强弱 · **用神三法并陈** · 原局干支关系 · 神煞与空亡 · **紫微十二宫总表** ·
生年四化落宫 · **飞宫四化总表** · **四化集中度** · 三方四正 · 空宫与借星索引 ·
**两系统运限对照**（八字大运 × 紫微大限，按联合边界压段）。

同时输出一份紧凑 `data`（四柱／日主／身强弱／用神／最旺最弱／紫微关键位／空宫／四化集中度），
供程序或 AI 快速取用。

## 4. AI 撰写命书的口径（★ 这是本技能最容易被忽略的部分）

1. **事实表里有什么，就写什么。** 不得凭空补数据。表里没给的（如流月流日、
   流年斗君、具体应期到月），就说「本工具未输出」，别编。
2. **空宫必须借对宫。** 工具已在 L1「空宫与借星索引」和 L2 里直接标出
   「（空宫，须借对宫 X：…）」。判空宫之限/宫，**先借再断**，
   只读本宫那几颗煞星就下判断是错的（上一版就栽在这）。
3. **用神三法并陈，冲突必须显式标注。** 工具给「扶抑／病药／调候」三组，
   `conflict: true` 表示扶抑与病药相冲，此时**采病药**，并在命书里写明冲突。
   典型：土多金埋的身弱命，扶抑给「土金」是错的。
4. **八字命宫／身宫 ≠ 紫微命宫／身宫。** 两套系统各有命身宫，别当同一件事讲。
   工具的八字命宫/身宫是按《子平》通法自算的（见第 5 节陷阱 6）。
5. **时间轴错位是真实差异，不要平滑。** 八字大运按公历年归属、紫微大限按虚岁归属，
   首年可能差一年。工具已按联合边界压段。
6. **论断层必须带免责**。事实表自带免责声明，合成成品时保留它。
7. **给数据出处。** 引用时说明来自哪一层（L1/L2/L3）。

## 5. 引擎与口径（结论，别重挑）

| 领域 | 用 | 理由 |
|---|---|---|
| 八字／历法 | **lunar-python**（6tail, MIT） | 纯 Python 无依赖；四柱/十神/藏干/纳音/旬空/起运/大运/流年一次给全 |
| 紫微斗数 | **iztro-py**（MIT） | iztro 的 Python 移植；本命盘与文墨天机逐宫逐星一致 |
| 流耀／飞宫四化／叠宫／干支关系 | **自研** | iztro-py 的 `stars` 恒为 `None`；起法表从**原版 iztro (JS)** 抽出作神谕 |

淘汰：`py-iztro`（在 Python 里跑 JS，重且脆）、`sxtwl`/`cnlunar`（只管历法）、`bazi`（停更）。

## 6. ⚠️ 必踩的坑（全部已在本工具内处理，重建时别忘）

1. **iztro 的月柱按「农历月」，不是节气月。**
   两者恰好重合时会**巧合掩盖**（示例盘 1992-03-03 即如此，两引擎四柱一致）；
   错位时立刻暴露（示例盘 1988-08-08：iztro 给 **己未**，节气月实为 **庚申**，差一个节气）。
   → **八字走 lunar-python，iztro 只用于紫微。**
   紫微定命宫本就用「农历月+时辰」，两者不矛盾。工具 `chart` 命令会自动报差异。
2. **`astro.by_solar(date, time_index, gender)` 的 `time_index` 是时辰序号 0–12**
   （0=早子，1=丑，…，10=戌，12=晚子），**不是小时**。12:00（午时）→ 6。
3. **iztro-py 的 `horoscope().stars` 恒为 `None`**，流耀没实现；`palace_names` 下标
   0..11 = **寅..丑**（不是子..亥）。
4. **岁前十二神第 7 位：文墨天机作「岁破」，iztro 作「大耗」** —— 同星异名，别当 bug。
5. **本机 `/tmp` 是 10M tmpfs**，pip 必报 `No space left on device`；
   须 `export TMPDIR=$PWD/.tmp`。
6. **八字命宫/身宫的流派分歧。** lunar-python 的 `getMingGong/getShenGong` 用
   `MONTH_ZHI`（含空白头的寅..丑表）直接相加后对 14 取补，与「寅起正月、顺至生月、
   再起子时逆数至生时」的**通法相差两位**。**本工具不用它的这两个函数**，改按通法自算于
   `facts._ming_shen_gong`，并在输出里标注「本工具按《子平》通法自算」。
   事实表也不输出该库的胎息（口径不透明）。
   （教训：**存疑值不进事实表**。）
7. **紫微目前只有一张第三方参考盘**（文墨天机）。其余生辰的紫微只做内部自洽，
   未外部验证——**说清楚**，别含糊成「已校验」。

## 7. 校验：参考盘回归（唯一能证明排盘没错的办法）

**基线只能用第三方软件的输出，不能用自己推的**，否则是自证。三层：

- **A 外部真值回归** — 逐宫逐星比对（宫名/宫干/主星+亮度/大限/岁前/将前/吉煞/生年四化）
- **B 双引擎一致性** — lunar-python vs iztro，自动暴露月柱坑
- **C 自研件对拍神谕** — 流耀／运限宫名 vs 原版 iztro

**★ A 层基线是私有数据**：由第三方排盘软件导出，**含真实生辰**，放
`references/baselines/*.json`，`.gitignore` 已排除，**不进版本库**。
文件靠 `meta` / `_meta` 自描述，须含 `date`（公历生日）与 `kind`
（`"ziwei"` / `"bazi"`）；索引由 `mingpan/verify.load_baseline_index()` 扫描建立。

**无对应基线时 A 层自动跳过**，结果里会显式标注该盘「**未经外部验证**」——
跳过 ≠ 通过；B/C 层内部一致不等于排盘已被证实。

现状（本机，含私有基线）：紫微盘 **225 项全通过**（含 93 项逐宫回归）；
八字盘 130 项通过；冒烟测试 `tests/test_mingpan.py` **80 余项全通过**
（随本地基线有无略有增减；示例盘为虚构脱敏生辰，跑机制断言／行为快照／
A 层重放／B·C 层交叉验证）。

## 8. 若从零重建

1. `pip install lunar-python iztro-py`（记得设 TMPDIR）
2. 用**已知答案**验证两个底座：四柱、起运岁数、八步大运、十二宫主星、五行局、命身主
3. 原版 iztro 作神谕：`npm install iztro`，写 dump 抽 `horoscope(y).yearly.stars`
   （按干起：禄/羊/陀/昌/曲/魁/钺；按支起：马/鸾/喜）。**不要凭记忆写起法表**，
   交叉核对口诀（如文昌「甲乙巳午报君知，丙戊申宫丁己鸡，庚猪辛鼠壬逢虎，癸人见卯」）
4. 起法表内建**白名单**，否则会把神谕文件里的杂曜/探测年字段当流耀吃进去
5. **先把回归写出来，再写事实表层**（顺序不能反）
6. 事实表层（`mingpan/facts.py`）只读 `Chart` 对象，不重算任何数据——
   全局唯一数据源原则：一处算，处处引用

## 9. 目录

```
showmethefate/               ← 项目根 = 技能根 = git 仓库根
├── SKILL.md                 本文件（技能定义）
├── README.md                项目说明
├── requirements.txt         Python 依赖（lunar-python / iztro-py）
├── cli.py                   organize / dayun / year / years / chart / verify / summary / oracle
├── mingpan/
│   ├── constants.py         干支/五行/四化/起法表/紫微常量
│   ├── relations.py         干支刑冲合会、神煞
│   ├── bazi.py              八字引擎（lunar-python 底座）
│   ├── ziwei.py             紫微引擎（iztro-py 底座 + 自研流耀/飞宫/叠宫）
│   ├── chart.py             统一命盘对象（唯一数据源）
│   ├── facts.py             ★ 三层事实表生成器
│   ├── export.py            JSON/Markdown 导出
│   └── verify.py            三层校验
├── references/              起法表神谕（可入库）
│   └── baselines/           ★ 私有回归基线（含真实生辰，.gitignore 已排除，勿提交）
├── engines/oracle_dump.js   从原版 iztro 抽起法表
├── tests/test_mingpan.py    冒烟测试
├── build_report.py          生成「工具说明与校验报告.html」
├── sync-skill.sh            同步到 ~/.workbuddy/skills/showmethefate/
├── legacy/                  ⚠️ 已停用：旧的整本命书渲染器（方向错误，见 legacy/README.md）
└── out/                     产出（不进版本库）
```
