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
else
  # 降级：tar 管道（不删除目标侧多余文件）
  tar -C "$SRC" \
    --exclude='./.venv' --exclude='./node_modules' --exclude='./.tmp' \
    --exclude='./out' --exclude='__pycache__' --exclude='*.pyc' \
    -cf - . | tar -C "$DST" -xf -
fi

echo "✅ 已同步到 $DST"
find "$DST" -maxdepth 2 -not -path '*/__pycache__*' | sort | sed 's|^|   |'
