#!/usr/bin/env bash
# aici-env.sh — 将本项目所有可控写入路径重定向到非系统盘
# 用法: source ./scripts/aici-env.sh   (脚本本身不做任何安装)
# 约束: 只影响当前进程及其子进程，不修改全局系统环境变量。

AICI_ROOT="${AICI_ROOT:-/f/AI-Creator-Intelligence}"
export AICI_ROOT

# ---- 临时目录 ----
export TMP="$AICI_ROOT/.cache/tmp"
export TEMP="$AICI_ROOT/.cache/tmp"
export TMPDIR="$AICI_ROOT/.cache/tmp"

# ---- Python 缓存 ----
export PIP_CACHE_DIR="$AICI_ROOT/.cache/pip"
export UV_CACHE_DIR="$AICI_ROOT/.cache/uv"
export PYTHONPYCACHEPREFIX="$AICI_ROOT/.cache/pycache"

# ---- Node 缓存 ----
export npm_config_cache="$AICI_ROOT/.cache/npm"
export NPM_CONFIG_CACHE="$AICI_ROOT/.cache/npm"

# ---- 模型 / 数据集缓存 ----
export HF_HOME="$AICI_ROOT/.cache/hf"
export HF_HUB_CACHE="$AICI_ROOT/.cache/hf/hub"
export HF_DATASETS_CACHE="$AICI_ROOT/.cache/hf/datasets"
export TRANSFORMERS_CACHE="$AICI_ROOT/.cache/hf/transformers"
export TORCH_HOME="$AICI_ROOT/.cache/torch"

# ---- 通用 ----
export XDG_CACHE_HOME="$AICI_ROOT/.cache/xdg"
export PLAYWRIGHT_BROWSERS_PATH="$AICI_ROOT/.cache/playwright"

mkdir -p "$TMP" "$PIP_CACHE_DIR" "$UV_CACHE_DIR" "$npm_config_cache" \
  "$HF_HOME" "$TORCH_HOME" "$XDG_CACHE_HOME" "$PLAYWRIGHT_BROWSERS_PATH" \
  "$PYTHONPYCACHEPREFIX" 2>/dev/null || true

echo "[aici-env] AICI_ROOT=$AICI_ROOT"
echo "[aici-env] TMP=$TMP"
echo "[aici-env] PIP_CACHE_DIR=$PIP_CACHE_DIR"
echo "[aici-env] npm_config_cache=$npm_config_cache"
echo "[aici-env] HF_HOME=$HF_HOME"
