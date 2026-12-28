#!/bin/sh
# 启动独立的、本机回环地址限定的售前模型。不会下载模型或修改项目配置。
set -eu

if ! command -v ollama >/dev/null 2>&1; then
    printf '%s\n' '未检测到 Ollama。可继续使用已安装的文档读取和 OCR 功能。' >&2
    exit 1
fi
PORT=$(printenv PRESALE_AI_PORT || printf '11434')
case "$PORT" in
    ''|*[!0-9]*|??????*) echo "模型端口应为 1024 到 65535 之间的整数" >&2; exit 2 ;;
esac
if [ "$PORT" -lt 1024 ] || [ "$PORT" -gt 65535 ]; then
    printf '%s\n' '模型端口超出范围' >&2
    exit 2
fi
MODELS=$(printenv PRESALE_MODEL_DIR || printenv OLLAMA_MODELS || printf '%s/.ollama/models' "$HOME")
if [ ! -r "$MODELS/manifests/registry.ollama.ai/library/qwen2.5vl/3b" ]; then
    printf '%s\n' '未找到本机 qwen2.5vl:3b，请指定含有已审核模型的 PRESALE_MODEL_DIR。' >&2
    exit 1
fi

export OLLAMA_HOST="127.0.0.1:$PORT"
export OLLAMA_MODELS="$MODELS"
export OLLAMA_NO_CLOUD=1
export OLLAMA_NUM_PARALLEL=1
export OLLAMA_CONTEXT_LENGTH=8192
export OLLAMA_KEEP_ALIVE=5m
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
printf '本机售前模型将监听 %s，按 Control+C 结束。\n' "$OLLAMA_HOST"
printf '%s\n' '如已有程序使用该端口，本次启动会退出，不会关闭已有服务。'
exec ollama serve
