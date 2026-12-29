#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/yutianchenc-create/nature-or-nothing-skill.git"
SKILL_NAME="nature-or-nothing-skill"
TARGET="${1:-gemini}"

install_to() {
  local dir="$1"
  mkdir -p "$(dirname "$dir")"
  if [ -d "$dir/.git" ]; then
    echo "[Updating] $dir"
    git -C "$dir" pull --ff-only
  elif [ -d "$dir" ]; then
    echo "[Skipping] Directory exists (not a git clone): $dir"
  else
    echo "[Installing] $dir"
    git clone "$REPO_URL" "$dir"
  fi
}

case "$TARGET" in
  gemini) install_to "$HOME/.gemini/config/skills/$SKILL_NAME" ;;
  codex)  install_to "$HOME/.codex/skills/$SKILL_NAME" ;;
  claude) install_to "$HOME/.claude/skills/$SKILL_NAME" ;;
  all)
    install_to "$HOME/.gemini/config/skills/$SKILL_NAME"
    install_to "$HOME/.codex/skills/$SKILL_NAME"
    install_to "$HOME/.claude/skills/$SKILL_NAME"
    ;;
  *)
    echo "Usage: $0 [gemini|codex|claude|all]"
    exit 1
    ;;
esac

echo "Done! Install Python deps with: pip install -r requirements.txt"
