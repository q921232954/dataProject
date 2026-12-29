"""Optional tail prefetch while fetch_weights.py is running. No model loading."""
from concurrent.futures import ThreadPoolExecutor
import subprocess
from fetch_weights import NAME, TARGET

step = 32 * 1024**2
size = 4544143072


def prefetch(i):
    start = i * step
    end = min(start + step, size) - 1
    path = TARGET / f"model.safetensors.partial.{start}"
    tmp = TARGET / f".part-{i}"
    if (TARGET / "model.safetensors").exists() or path.exists() or (TARGET / f"model.safetensors.partial.{(i-8)*step}").exists():
        return
    url = f"https://www.modelscope.cn/models/google/{NAME}/resolve/master/model.safetensors"
    try:
        r = subprocess.run(["curl", "-fsSL", "--max-time", "140", "--max-filesize", str(end-start+1),
                            "--range", f"{start}-{end}", "-o", str(tmp), url])
        if not r.returncode and tmp.stat().st_size == end-start+1 and not path.exists() and not (TARGET / "model.safetensors").exists():
            tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(prefetch, range((size-1)//step, 30, -1)))
