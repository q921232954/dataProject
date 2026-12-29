"""核对下载时保存的 HF 文件树。大文件按 LFS SHA-256，小文件按 Git blob ID 对照。"""
from hashlib import file_digest, sha1
from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parent
repos = ["uva-cv-lab/OmniShotCut_v1.5", "Qwen/Qwen3-ASR-1.7B", "openai/whisper-large-v3"]
sources = ["hf-mirror.com", "modelscope.cn/Qwen/Qwen3-ASR-1.7B", "www.modelscope.cn/openai-mirror/whisper-large-v3"]
failed = []
report = []
for repo, source in zip(repos, sources):
    key = repo.split("/")[-1]
    directory = root / "weights" / key
    ref = root / "metadata" / key
    record = dict(repo=repo, revision=json.loads(ref.with_suffix(ref.suffix + ".json").read_text())["sha"], files=[])
    for item in json.loads(Path(str(ref) + ".tree").read_text()):
        name = item["path"]
        if not name.endswith((".json", ".txt", ".pth", ".safetensors")) or ".fp32" in name:
            continue
        f = directory / name
        if not f.is_file() or f.stat().st_size != item["size"]:
            failed.append(str(f))
            continue
        if "lfs" in item:
            with f.open("rb") as data:
                digest = file_digest(data, "sha256").hexdigest()
            ok = item["lfs"]["oid"] == digest
        else:
            raw = f.read_bytes()
            digest = sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
            ok = item["oid"] == digest
        if not ok:
            failed.append(str(f))
            continue
        location = source if name.endswith((".pth", ".safetensors")) else "hf-mirror.com"
        record["files"].append(dict(name=name, bytes=item["size"], hash=digest, source=location))
    print(repo, len(record["files"]), "files verified")
    report.append(record)
if failed:
    print("Missing or invalid:", *failed, sep="\n")
    sys.exit(1)
(root / "metadata" / "verified.json").write_text(json.dumps(report, indent=2) + "\n")
