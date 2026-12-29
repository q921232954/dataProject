# 在 modelPrj 目录执行 source ./env.sh，设置当前终端的模型下载与缓存目录。
export MODEL_PRJ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$MODEL_PRJ/bin:$PATH"
export TMPDIR="$MODEL_PRJ/tmp"
export HF_HOME="$MODEL_PRJ/tmp/hf"
export HF_ENDPOINT=https://hf-mirror.com
export HF_HUB_DISABLE_XET=1
export HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export HF_HUB_DOWNLOAD_TIMEOUT=180
export HF_HUB_ETAG_TIMEOUT=30
export UV_CACHE_DIR="$MODEL_PRJ/tmp/uvcache"
export UV_HTTP_TIMEOUT=1200
export UV_HTTP_RETRIES=5
export VLLM_NO_USAGE_STATS=1
export HF_HUB_DISABLE_TELEMETRY=1
