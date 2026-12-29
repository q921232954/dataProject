"""独立阶段的离线推理。一个进程内复用模型，进程退出后释放显存。"""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import time
import numpy as np

ROOT = Path(__file__).resolve().parent
NAMES = dict(shot="OmniShotCut_v1.5", qwen="Qwen3-ASR-1.7B", whisper="whisper-large-v3")
RATE = 16000
LANG = os.environ.get("WHISPER_LANG", "zh")


def audio_blocks(path):
    """用 FFmpeg 提取第一条音轨，按 25 秒输出，限制单次解码的内存占用。"""
    cmd = [str(ROOT / "bin/ffmpeg"), "-nostdin", "-v", "error", "-i", str(path),
           "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            while data := proc.stdout.read(25 * RATE * 4):
                yield np.frombuffer(data, dtype="<f4").copy()
        finally:
            proc.stdout.close()
        if proc.wait():
            raise RuntimeError(f"提取音轨失败，请检查输入文件 {path}")


def load_asr(stage, backend, model_dir, *, metrics=False):
    """返回用于识别单段音频的函数。不同后端都只加载指定目录的模型。"""
    import torch
    if backend == "vllm":
        from vllm import LLM, SamplingParams
        settings = dict(model=str(model_dir), enforce_eager=True, max_num_seqs=1, max_num_batched_tokens=4096,
                        gpu_memory_utilization=0.65, kv_cache_memory_bytes=1024**3, dtype="float16", seed=0)
        if stage == "qwen":
            settings.update(max_model_len=4096, limit_mm_per_prompt={"audio": 1})
        engine = LLM(disable_log_stats=not metrics, **settings)
        params = SamplingParams(temperature=0, max_tokens=400 if stage == "whisper" else 640)

        def predict(wav):
            # 按 vLLM 0.23.0 对应模型 get_generation_prompt 的语音转录格式构造输入。
            audio = {"audio": (wav, RATE)}
            if stage == "whisper":
                prompt = {"encoder_prompt": {"prompt": "", "multi_modal_data": audio},
                          "decoder_prompt": {"prompt": f"<|startoftranscript|><|{LANG}|><|transcribe|><|notimestamps|>"}}
            else:
                text = "<|im_start|>user\n<|audio_start|><|audio_pad|><|audio_end|><|im_end|>\n<|im_start|>assistant\n"
                prompt = {"prompt": text, "multi_modal_data": audio}
            result = engine.generate([prompt], params, use_tqdm=False)[0]
            out = result.outputs[0]
            return dict(text=out.text.rsplit("<asr_text>", 1)[-1].strip(),
                        prompt_tokens=len(result.prompt_token_ids or []),
                        generated_tokens=len(out.token_ids), finish_reason=out.finish_reason)
        return predict
    if stage == "qwen":
        from qwen_asr import Qwen3ASRModel
        model = Qwen3ASRModel.from_pretrained(str(model_dir), dtype=torch.bfloat16,
                                             device_map="cuda:0", max_inference_batch_size=1,
                                             max_new_tokens=640)
        def qwen(wav):
            result = model.transcribe(audio=(wav, RATE))[0]
            return dict(text=result.text.strip(), language=result.language)
        return qwen
    from transformers import WhisperProcessor, WhisperForConditionalGeneration
    proc = WhisperProcessor.from_pretrained(model_dir, local_files_only=True)
    model = WhisperForConditionalGeneration.from_pretrained(
        model_dir, dtype=torch.float16, local_files_only=True).to("cuda").eval()

    @torch.inference_mode()
    def whisper(wav):
        batch = proc(wav, sampling_rate=RATE, return_tensors="pt", return_attention_mask=True)
        ids = model.generate(batch.input_features.to("cuda", dtype=torch.float16),
                             attention_mask=batch.attention_mask.to("cuda"), language=LANG,
                             task="transcribe", do_sample=False, max_new_tokens=400)
        return dict(text=proc.batch_decode(ids, skip_special_tokens=True)[0].strip(), language=LANG)
    return whisper


def transcribe(path, predict):
    segments, pos = [], 0
    for wav in audio_blocks(path):
        data = predict(wav)
        data.update(start_s=pos / RATE, end_s=(pos + len(wav)) / RATE)
        pos += len(wav)
        segments.append(data)
    if not segments:
        raise ValueError("未检测到可识别的音频")
    return dict(segments=segments, text="".join(s["text"] for s in segments))


def main():
    import torch
    stage, backend, *inputs = sys.argv[1:]
    paths = [Path(f).expanduser().resolve(strict=True) for f in inputs]
    if not torch.cuda.is_available():
        raise RuntimeError("未检测到可用的 CUDA 显卡")
    model_dir = ROOT / "weights" / NAMES[stage]
    start = time.monotonic()
    if stage == "shot":
        import omnishotcut
        model = omnishotcut.load(str(model_dir / "OmniShotCut_ckpt.pth"))
        def infer(path):
            # 帧区间为左闭右开，保留转场类型，供后续清洗使用。
            ranges, intra, inter = model.inference(str(path), mode="default")
            return dict(frame_ranges=ranges, intra_labels=intra, inter_labels=inter)
    else:
        predict = load_asr(stage, backend, model_dir)
        def infer(path):
            return transcribe(path, predict)
    loaded = round(time.monotonic() - start, 3)
    for path in paths:
        t = time.monotonic()
        result = infer(path)
        result.update(source=str(path), model=NAMES[stage], backend=backend,
                      gpu=torch.cuda.get_device_name(), load_s=loaded,
                      inference_s=round(time.monotonic() - t, 3))
        key = hashlib.sha256(str(path).encode()).hexdigest()[:10]
        dest = Path(os.environ.get("MODELPRJ_STAGE_OUTPUT", ROOT / "outputs")) / f"{path.stem}-{key}"
        dest.mkdir(exist_ok=True, parents=True)
        file = dest / f"{stage}.{backend}.json"
        tmp = file.with_suffix(".tmp")
        tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        tmp.replace(file)
        print(file, flush=True)


if __name__ == "__main__":
    try:
        main()
    finally:
        # 单进程 vLLM 也会建立 NCCL 通信组，退出前显式释放。
        if len(sys.argv) > 2 and sys.argv[2] == "vllm":
            import torch.distributed as dist
            if dist.is_initialized():
                from vllm.distributed.parallel_state import cleanup_dist_env_and_memory
                cleanup_dist_env_and_memory()
