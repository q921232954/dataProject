"""AutoDL one-shot worker. Receives a bounded JSON line and silent MP4 or WebM via SSH."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
if __package__:
    from . import media_store as store
else:
    import media_store as store

ROOT = Path(__file__).resolve().parents[1]
DISK = Path("/root/autodl-fs")
LIBRARY = DISK / "video-library" / "youtube"
MODEL = ROOT / "weights" / "siglip2-so400m-patch14-384"
FF = ROOT / "bin" / "ffmpeg"
GIB = 1024**3
LABELS = {
    "二次元": "a scene from a 2D anime or Japanese animated cartoon",
    "体育": "a sports competition with athletes playing a sport",
    "游戏": "a screenshot of video game gameplay",
    "影视": "a cinematic live action movie or television drama scene",
    "自然": "a natural landscape with mountains, forests or water",
    "动物": "a close view of an animal or pet",
    "美食": "a close view of food or cooking",
    "汽车": "a car or road vehicle",
    "科技": "a demonstration of electronics, computers or robotics",
    "生活": "everyday real life vlog footage",
    "篮球": "a basketball game on a court",
    "足球": "a soccer match on a field",
}


def ready(size=0):
    if not DISK.is_mount() or shutil.disk_usage(DISK).free < 15 * GIB + size:
        raise ValueError("个人盘未挂载或将低于 15 GiB 预留空间")
    if not (MODEL / "model.safetensors").is_file() or (MODEL / "model.safetensors").stat().st_size != 4544143072:
        raise ValueError("视觉权重未就绪")
    if not Path("/dev/nvidiactl").exists() or not list(Path("/dev").glob("nvidia[0-9]*")):
        raise ValueError("需要挂载 GPU 才能采集")
    if not FF.is_file():
        raise ValueError("缺少 FFmpeg")


def moments(video, seconds, fps, shots):
    count = 10 if seconds <= 15 else 20 if seconds <= 60 else 32 if seconds <= 180 else 64
    times = {(i + .5) * seconds / count for i in range(count)}
    if shots:
        env = dict(os.environ, PATH=str(FF.parent) + ":" + os.environ["PATH"],
                   PYTHONPATH=str(ROOT / "src" / "OmniShotCut-main"))
        env["MODELPRJ_STAGE_OUTPUT"] = str(video.parent)
        output = video.parent / (video.stem + "-" + hashlib.sha256(str(video).encode()).hexdigest()[:10])
        result = output / "shot.pytorch.json"
        try:
            subprocess.run([str(ROOT / "envs/shot/bin/python"), "stage.py", "shot", "pytorch", str(video)],
                           cwd=ROOT, env=env, check=True, stdout=sys.stderr, timeout=1800)
            spans = json.loads(result.read_text())["frame_ranges"]
            step = max(1, (len(spans) + 63) // 64)
            times.update((a + b - 1) / (2 * fps) for a, b in spans[::step])
        finally:
            result.unlink(missing_ok=True)
            if output.is_dir() and not any(output.iterdir()):
                output.rmdir()
    return spans, sorted({round(t, 4) for t in times if 0 <= t < seconds})


def classify(images, custom, folder):
    import torch
    from PIL import Image
    from transformers import AutoModel, AutoProcessor
    import numpy as np

    labels = LABELS | {k: k for k in custom if k not in LABELS}
    proc = AutoProcessor.from_pretrained(str(MODEL), local_files_only=True)
    model = AutoModel.from_pretrained(str(MODEL), local_files_only=True, dtype=torch.float16).eval().to("cuda")
    scores = []
    with torch.inference_mode():
        tokens = proc(text=[f"This is a photo of {v}." for v in labels.values()],
                      padding="max_length", truncation=True, max_length=64, return_tensors="pt")
        text = torch.nn.functional.normalize(model.get_text_features(**tokens.to("cuda")).float())
        for i in range(0, len(images), 4):
            batch = [Image.open(path).convert("RGB") for path, _ in images[i:i+4]]
            pixels = proc(images=batch, return_tensors="pt")["pixel_values"].to("cuda", dtype=torch.float16)
            feats = torch.nn.functional.normalize(model.get_image_features(pixel_values=pixels).float())
            logits = (feats @ text.T) * model.logit_scale.float().exp() + model.logit_bias.float()

            scores.append(logits.sigmoid().cpu().numpy())

    values = np.concatenate(scores)
    def pack(row):
        return {name: round(float(score), 5) for name, score in zip(labels, row)}
    return pack(values.mean(axis=0)), [
        dict(file=p.name, second=t, scores=pack(row)) for (p, t), row in zip(images, values)]



RADAR = json.loads(Path(__file__).with_name("radar.json").read_text(encoding="utf-8"))


def library_items():
    # Skip private staging trees. Also recognize the original flat layout.
    for root, dirs, files in os.walk(LIBRARY):
        dirs[:] = [name for name in dirs if not name.startswith(".")]
        if "original.json" in files:
            dirs.clear()
            yield Path(root) / "original.json"
        elif "metadata.json" in files:
            dirs.clear()
            yield Path(root) / "metadata.json"


def category(meta, hits):
    supplied = meta.get("category_path", [])
    tags = meta.get("radar_tags", [])
    if not all(isinstance(v, list) and all(isinstance(t, str) for t in v)
               for v in (supplied, tags)):
        raise ValueError("分类字段应为字符串数组")
    levels = RADAR["levels"]
    if len(supplied) > len(levels):
        raise ValueError("分类层级超出配置")
    def norm(t):
        return RADAR["aliases"].get(t.strip(), t.strip())
    candidates = list(dict.fromkeys(norm(t) for t in supplied + tags + hits))
    parts = []
    for i, allowed in enumerate(levels):
        explicit = norm(supplied[i]) if i < len(supplied) else ""
        if explicit and explicit not in allowed:
            raise ValueError(f"第{i+1}级分类不在分类表中")
        chosen = explicit or next((t for t in candidates if t in allowed), RADAR["fallback"][i])
        if not chosen or chosen.startswith(".") or "/" in chosen:
            raise ValueError("无效分类目录")
        parts.append(chosen)
    return parts, candidates


def ingest():
    line = sys.stdin.buffer.readline(16385)
    if len(line) > 16384 or not line.endswith(b"\n"):
        raise ValueError("无效任务头")
    meta = json.loads(line)
    vid, size = meta["video"], meta["bytes"]
    if not re.fullmatch("[A-Za-z0-9_-]{11}", vid) or not 0 < size <= 2 * GIB:
        raise ValueError("视频 ID 或大小无效")
    if not meta["approved"] or not meta["permission"].strip():
        raise ValueError("未确认下载和使用许可")
    category(meta, [])
    ready(size*2)
    LIBRARY.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=LIBRARY, prefix=".incoming-") as tmp:
        folder = Path(tmp) / vid
        folder.mkdir(mode=0o700)
        source = Path(tmp) / "source.mp4"
        video = folder / "original.mp4"
        remaining, digest = size, hashlib.sha256()
        with source.open("wb") as output:
            while remaining:
                block = sys.stdin.buffer.read(min(remaining, 1024**2))
                if not block:
                    raise ValueError("视频传输不完整")
                output.write(block)
                digest.update(block)
                remaining -= len(block)
        if digest.hexdigest() != meta["sha256"]:
            raise ValueError("视频传输校验失败")
        with (ROOT / "tmp/gpu.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            for item in library_items():
                old = json.loads(item.read_text())
                if item.parent.name == vid:
                    return dict(status="已存在", path=str(item.parent), scores=old.get("scores", {}))
                if meta["sha256"] in (old.get("source_sha256"), old.get("sha256")):
                    return dict(status="重复文件", path=str(item.parent))
            seconds, width, height, fps, codec = store.inspect_input(source)
            if not 0 < seconds <= 7200 or height < meta["min_height"] or fps <= 0:
                raise ValueError("实际视频参数不符合要求")
            meta.update(source_sha256=meta["sha256"], source_bytes=size,
                        source_width=width, source_height=height, source_fps=fps,
                        source_duration=seconds,source_codec=codec)
            meta.update(store.normalize(FF, source, video))
            source.unlink(missing_ok=True)
            with video.open("rb") as stored:
                meta["sha256"] = hashlib.file_digest(stored,"sha256").hexdigest()
            ready()
            spans, times = moments(video, meta["seconds"], meta["fps"], True)
            records = store.timeline(spans,meta["frame_count"])
            images, reps = store.sample_frames(video,records,times,Path(tmp))
            unique = list(dict.fromkeys(images+reps))
            _, rows = classify(unique,meta["labels"],folder)
            by_frame = dict(zip(unique,rows,strict=True))
            samples = [by_frame[k] for k in images+reps]
            scores = {k: round(sum(row["scores"][k] for row in samples[:len(images)]) / len(images),5)
                      for k in samples[0]["scores"]}
            shot_samples = samples[len(images):]
            ranked = sorted(scores, key=scores.get, reverse=True)
            hit = [k for k in ranked if scores[k] >= meta["threshold"]]
            status = "已入库" if hit else "待复核"
            if meta["labels"] and not set(hit).intersection(meta["labels"]):
                if hit and max(scores[k] for k in meta["labels"]) < meta["threshold"] / 2:
                    return dict(status="未命中", scores={k: scores[k] for k in ranked[:4]})
                status = "待复核"
            parts, all_tags = category(meta, hit)
            labels = list(hit)
            drama = [p for p in parts if p not in RADAR["fallback"]]
            if drama:
                labels.append("/".join(["影视短剧"]+drama))
            for tag in meta.get("radar_tags",[]):
                if tag not in drama:
                    labels.append("剧情/"+tag)
            groups = store.routes(labels,meta.get("tags"))
            meta.update(category_path=drama, category_tags=all_tags,
                        status=status,
                        model=MODEL.name,scores=scores,matched=hit)
            index = store.describe(folder,meta,records,shot_samples,groups)
            ready()
            with video.open("rb") as copied:
                if hashlib.file_digest(copied, "sha256").hexdigest() != meta["sha256"]:
                    raise ValueError("个人盘写入校验失败")
            dest = LIBRARY / vid
            if {x.name for x in folder.iterdir()} != {"original.mp4","original.json"}:
                raise ValueError("入库目录有额外文件")
            store.publish(folder,dest,index)
            return dict(status=status, path=str(dest), category_path=drama, labels=hit, shot_count=len(records),
                        scores={k: scores[k] for k in ranked[:4]}, frames=len(images))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        if sys.argv[1:2] == ["--ready"]:
            vid = sys.argv[2]
            if not re.fullmatch("[A-Za-z0-9_-]{11}", vid):
                raise ValueError("无效 ID")
            if DISK.is_mount() and any(item.parent.name == vid for item in library_items()):
                print("EXISTS")
            else:
                ready()
        else:
            print(json.dumps(ingest(), ensure_ascii=False))
    except Exception as exc:
        print(str(exc)[:300])
        sys.exit(1)
