#!/usr/bin/env bash
# macOS 通常只有 python3，无 python 命令。在 .local/bin 下创建 python -> python3 软链。
# 用法: source "$SCRIPT_DIR/_python_env.sh" && setup_python_env "$PROJECT_DIR"

setup_python_env() {
  local root="${1:?project root required}"
  mkdir -p "$root/.local/bin"
  if ! command -v python3 >/dev/null 2>&1; then
    echo "❌ python3 not found. Install Python 3 first." >&2
    return 1
  fi
  ln -sf "$(command -v python3)" "$root/.local/bin/python"
  export PATH="$root/.local/bin:$root/bin:${HOME}/.maestro/bin:${PATH}"
}
