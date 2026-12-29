"""Download only the pinned SigLIP 2 data files. No model imports."""
import concurrent.futures as futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

BASE = Path(__file__).resolve().parent
NAME = "siglip2-so400m-patch14-384"
TARGET = BASE.parent / "weights" / NAME
SHA = "9f4f4a49f908ef0c979bce8ff5a5c0e88882dc6c5dc4304387cbbd152558e2c2"


def valid(path, item):
    if not path.exists() or path.stat().st_size != item["size"]:
        return False
    if "lfs" in item:
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == item["lfs"]["sha256"]
    return hashlib.sha1(b"blob %d\0" % item["size"] + path.read_bytes()).hexdigest() == item["blobId"]


def download(item, rev):
    path = TARGET / item["rfilename"]
    if valid(path, item):
        return
    part = path.with_suffix(path.suffix + ".partial")
    size = item["size"]
    sources = [f"https://www.modelscope.cn/models/google/{NAME}/resolve/master/",
               f"https://hf-mirror.com/google/{NAME}/resolve/{rev}/"]
    step = 32 * 1024**2

    def chunk(start):
        end = min(start + step, size) - 1
        dest = Path(f"{part}.{start}")
        count = end - start + 1
        if dest.exists() and dest.stat().st_size == count:
            return dest
        for attempt in range(6):
            url = sources[attempt % 2] + path.name
            cmd = ["curl", "-fsSL", "--connect-timeout", "15", "--max-time", "180",
                   "--max-filesize", str(count), "-o", str(dest) + ".tmp"]
            if size > step:
                cmd.extend(["--range", f"{start}-{end}"])
            tmp = Path(str(dest) + ".tmp")
            if subprocess.run(cmd + [url]).returncode == 0 and tmp.stat().st_size == count:
                tmp.replace(dest)
                return dest
            time.sleep(attempt + 1)
        raise RuntimeError(f"{path.name} offset {start}")

    with futures.ThreadPoolExecutor(6) as pool:
        pieces = list(pool.map(chunk, range(0, size, step)))
    with part.open("wb") as out:
        for piece in pieces:
            out.write(piece.read_bytes())
    if not valid(part, item):
        for piece in pieces:
            piece.unlink()
        part.unlink()
        raise RuntimeError(f"Invalid hash for {path.name}")
    os.replace(part, path)
    for piece in pieces:
        piece.unlink()
    print("Verified", path.name, size, flush=True)


if __name__ == "__main__":
    TARGET.mkdir(exist_ok=True, parents=True)
    manifest = json.loads((BASE / "model.json").read_text())
    files = {i["rfilename"]: i for i in manifest["siblings"]}
    assert files["model.safetensors"]["lfs"]["sha256"] == SHA
    for filename in ("config.json", "preprocessor_config.json", "special_tokens_map.json",
                     "tokenizer_config.json", "tokenizer.json", "tokenizer.model", "model.safetensors"):
        download(files[filename], manifest["sha"])
    print("COMPLETE")
