#!/usr/bin/env bash
# 把 showmethefate 同步为个人技能快照（排除运行期目录）
#   用法： ./sync-skill.sh [目标目录]
#   默认： ~/.workbuddy/skills/showmethefate/
# 源（含 .venv 的工作副本）始终是工作区里的 showmethefate/；技能目录只是分发快照。
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DST="${1:-$HOME/.workbuddy/skills/showmethefate}"

EX=(
  --exclude '.venv/'
  --exclude 'node_modules/'
  --exclude '.tmp/'
  --exclude 'out/'
  --exclude 'legacy/'
  # ★ 私有回归基线含真实个人生辰——.gitignore 已排除，
  #   但 rsync 不读 .gitignore，必须在此显式排除，否则每次 sync 都会把生辰拷进分发快照。
  --exclude 'references/baselines/'
  # ★ 准头台账（真实生辰与应验事实）——同 baselines 规格，绝不进分发快照
  --exclude 'references/outcomes/'
  # ★ 大赛真题（真实生辰＋人生事件）——同 outcomes 规格，绝不进分发快照
  --exclude 'references/exams/'
  --exclude '__pycache__/'
  --exclude '*.pyc'
  --exclude '.git/'
  --exclude 'package-lock.json'
)

mkdir -p "$DST"

# 注意：技能目录里的 SKILL.md 可能正被技能加载器占用（bind mount），
# rsync 默认「写临时文件再改名」会报 Device or resource busy，
# 故一律加 --inplace（原地覆写，不改名）。
if command -v rsync >/dev/null 2>&1; then
  rsync -a --inplace --delete "${EX[@]}" "$SRC/" "$DST/" \
    || rsync -a --inplace "${EX[@]}" "$SRC/" "$DST/"
  # --exclude 不会删除目标侧「上次已拷进去」的旧项（rsync 不删被 exclude 的路径），
  # 故显式清理历史泄漏的私有基线。
  rm -rf "$DST/references/baselines"
  rm -rf "$DST/references/outcomes"
  rm -rf "$DST/references/exams"
else
  # 降级：tar 管道（不删除目标侧多余文件）
  tar -C "$SRC" \
    --exclude='./.venv' --exclude='./node_modules' --exclude='./.tmp' \
    --exclude='./out' --exclude='./legacy' \
    --exclude='./references/baselines' \
    --exclude='./references/outcomes' \
    --exclude='./references/exams' \
    --exclude='__pycache__' --exclude='*.pyc' \
    -cf - . | tar -C "$DST" -xf -
  rm -rf "$DST/references/baselines"
  rm -rf "$DST/references/outcomes"
  rm -rf "$DST/references/exams"
fi

echo "✅ 已同步到 $DST"
find "$DST" -maxdepth 2 -not -path '*/__pycache__*' | sort | sed 's|^|   |'
