# showmethefate v2

> 排八字 · 排紫微斗数 · **四阶状态递进推演，出直白好用的实战命书与逐年批断。**
>
> **工具把「多代叠宫、对宫冲照、通根虚实、真假从格、《穷通宝鉴》120 格、高敏共振」全部算准摆齐；AI 按「本命定盘 → 过往校盘 → 大运大限 → 逐年全息 → 行动收束」顺次推演，上一步结论喂给下一步，每一年所有信息齐备后再写那一年。**

详细工作流与实战断法见 [`SKILL.md`](SKILL.md)，架构细节见 [`docs/架构与推演指南.md`](docs/架构与推演指南.md)。

---

## v2 核心升级亮点

| 维度 | v1（已归档 `legacy/`） | v2（现行实战架构） |
|---|---|---|
| **推演顺序** | 19 个模块横向割裂填表，先断分项最后才看运年 | **四阶递进状态机**：本命 → 校盘 → 大运×大限 → 一年一包逐年结转 → 收束 |
| **紫微深度** | 只列流年四化落本命何宫 | **本命×大限×流年三代十二宫矩阵**、**化忌冲对宫/吉化照对宫**、自化飞冲、童限、通用换太极 |
| **八字精度** | 固定豆子加减判强弱；`火-水` 粗判调候 | **四柱通根虚实与盖头截脚**、**真假从格/专旺格识别**、**《穷通宝鉴》120 格真查表**、大运前五后五拆解 |
| **交互与交付** | 双流隔离横幅 + 谜语人禁词 + 两本学术 PDF | **说人话**（括号附核心依据）、**单本清爽实用 PDF**、内置完整表格渲染与条纹自检 |
| **准头校准** | 易被单一局部信号带偏、一惊一乍 | **过往大事校盘**（幼童盘自动跳过）+ **十年大运波幅锁死** + 单年高敏共振雷达 |

---

## 快速开始

```bash
git clone https://github.com/HeouDonkey/showmethefate.git && cd showmethefate
export TMPDIR=$PWD/.tmp          # 可选：若运行环境 /tmp 空间受限可指定本地临时目录

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

P=.venv/bin/python
G=(--date 1992-03-03 --time 12:00 --gender 男 --name 示例男命 --place 银川)
```

### 1. 四阶递进出完整命书（单本 PDF）

```bash
# ① 初始化工作区（可选 --status 现实处境 / --event YYYY:过往大事 / --from --to 区间）
$P cli.py init $G --status "34岁，技术骨干，已婚" --from 2025 --to 2029

# ② 循环：看当前步数据包 → 填 JSON → apply 推进（严禁跳年）
$P cli.py next   -d out/壬申年男命_示例男命
$P cli.py apply  -d out/壬申年男命_示例男命 -f <已填写的JSON>
$P cli.py status -d out/壬申年男命_示例男命

# ③ 全部推完后合成单本命书 HTML + PDF 并做条纹自检
$P cli.py render -d out/壬申年男命_示例男命 --pdf
$P cli.py audit  --pdf out/壬申年男命_示例男命/命书_示例男命.pdf
```

### 2. 即时看盘与专项查询

```bash
$P cli.py places                        # 查内置 331 市县经度表
$P cli.py natal   $G                    # Stage 1：本命定盘全息包
$P cli.py decades $G                    # Stage 2：大运×大限双轨详表
$P cli.py year    $G --year 2026        # Stage 3：单年全息包（三代叠宫+冲照+六柱）
$P cli.py year    $G --year 2026 --taiji 官禄宫   # 附指定宫位换太极全表
$P cli.py years   $G --from 2025 --to 2030       # 区间流年共振速览
$P cli.py career  $G                    # 择业三链取证
$P cli.py geju    $G                    # 子平月令格局
$P cli.py verify  $G                    # 第三方基线回归 + 双引擎 + 神谕对拍
```

---

## 排盘校验与引擎底座

- **八字底座**：`lunar-python`（MIT）；补自研真太阳时校正（331 市县经度 + 均时差）、四柱通根与盖头截脚、真假从格/专旺识别、《穷通宝鉴》120 格查表、干支合冲与神煞全谱。
- **紫微底座**：`iztro-py`（MIT）；补自研流曜/运曜（原版 iztro 抽表对拍）、三代叠宫、对宫冲照、自化飞冲、童限、通用换太极与高敏共振雷达。
- **外部真值回归**：本地私有基线 `references/baselines/`（文墨天机 225 项、热卜 130 项）全量通过，不进版本库。
- **测试套件**：
  - `.venv/bin/python tests/test_mingpan.py`（排盘内核、基线回归、穷通 120 格、从格、三代叠宫与 PDF 结构闸）
  - `.venv/bin/python tests/test_progressive.py`（四阶状态机、跳年拦截、幼童免校盘、单本命书渲染与 PDF 自检）

---

## 目录结构

```
showmethefate/
├── SKILL.md                   v2 实战工作流与断法准则
├── cli.py                     统一 CLI（init/next/apply/status/render + natal/decades/year/years/verify/pdf/audit）
├── exam_blind.py              大赛真题盲测工具（v2 递进材料包）
├── mingpan/
│   ├── constants.py           干支/五行/十神/神煞/四化/起法表唯一常量源
│   ├── places.py              331 市县经度表与真太阳时解析
│   ├── relations.py           干支合会刑冲害破与神煞全谱
│   ├── qiongtong.py           《穷通宝鉴》10干×12月 120 格查表
│   ├── bazi.py                八字引擎（通根虚实、真假从格/专旺、病药扶抑、大运结构）
│   ├── ziwei.py               紫微引擎（流曜、四化冲照、自化飞冲、童限、通用换太极）
│   ├── chart.py               统一命盘对象（三代十二宫全息矩阵、单年高敏共振雷达）
│   ├── panju.py               用神/忌神/仇神判据层
│   ├── geju.py                子平月令格局分析
│   ├── careers.py             择业三链取证
│   ├── events.py              大运与岁运柱级事件（双冲/双合/伏吟/墓库/拱夹）
│   ├── progressive.py         ★ v2 四阶状态递进推演引擎与顺序门禁
│   ├── book.py                ★ v2 单本实用命书 HTML/PDF 渲染器（含完整表格排版）
│   ├── export.py              JSON/摘要导出与 Chrome 无头 PDF 打印 + 结构闸
│   └── verify.py              三层校验（外部基线 + 双引擎一致性 + 神谕对拍）
├── docs/
│   └── 架构与推演指南.md      v2 架构设计与准头保障说明
├── tests/
│   ├── test_mingpan.py        核心引擎与回归测试
│   └── test_progressive.py    四阶递进状态机与成书渲染端到端测试
├── legacy/                    v1 旧版渲染器与学术双流归档（参考备查）
└── references/                神谕表与私有测试数据（baselines/exams/outcomes 不入库）
```

---

## 许可

本项目以 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 发布（个人学习、研究、非商业机构免费；商业用途须另行授权）。第三方组件许可见 [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md)。

> 排盘正确 ≠ 论断绝对准确。全部推演仅供研究、复盘与参考用途，不构成投资、医疗、婚姻或职业决策依据。
