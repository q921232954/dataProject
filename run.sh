#!/usr/bin/env bash
# 每个阶段执行完毕后退出 Python 进程，下一阶段再加载模型。
set -euo pipefail
umask 077
source "$(dirname "$0")/env.sh"
cd "$MODEL_PRJ"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_WORKER_MULTIPROC_METHOD=spawn
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}" TOKENIZERS_PARALLELISM=false
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
if [[ $# -lt 2 ]]; then
  echo "用法: ./run.sh {all|shot|qwen|whisper} 输入文件 [输入文件 ...]" >&2
  exit 2
fi
case "$1" in
  all) stages=(shot qwen whisper);;
  shot|whisper|qwen) stages=("$1");;
  *) echo "未知阶段 $1" >&2; exit 2;;
esac
shift
# 避免两个作业同时加载模型。
exec 9>"$MODEL_PRJ/tmp/gpu.lock"
flock -n 9 || { echo "已有模型任务运行中" >&2; exit 1; }
for s in "${stages[@]}"; do
  backend="${ASR_BACKEND:-transformers}"
  case "$backend" in
    vllm)
      py=envs/speech/bin/python
      export PATH="$MODEL_PRJ/envs/speech/bin:$PATH"
      # 单卡离线任务直接在当前进程运行，关闭需要现场编译的 FlashInfer 采样器。
      export VLLM_USE_FLASHINFER_SAMPLER=0 VLLM_ENABLE_V1_MULTIPROCESSING=0
      ;;
    transformers) py=envs/asr/bin/python;;
    *) echo "ASR_BACKEND 仅支持 vllm 或 transformers" >&2; exit 2;;
  esac
  if [[ $s == shot ]]; then py=envs/shot/bin/python; backend=pytorch; fi
  echo "[$s] $backend"
  "$py" -u stage.py "$s" "$backend" "$@"
done
