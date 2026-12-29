"""使用自带样片验证三阶段，并记录每个进程运行期间整卡显存用量的采样峰值。"""
import json
import os
import subprocess
import time
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)
backend = os.environ.get("ASR_BACKEND", "transformers")
report = []
for stage in ("shot", "qwen", "whisper"):
    name = "pytorch" if stage == "shot" else backend
    log = root / "logs" / f"smoke-{stage}-{name}.log"
    started = time.monotonic()
    with log.open("w") as f:
        p = subprocess.Popen(["./run.sh", stage, "tests/demo.mp4"], stdin=subprocess.DEVNULL,
                             stdout=f, stderr=subprocess.STDOUT)
        samples = []
        while p.poll() is None:
            reading = subprocess.check_output(["nvidia-smi", "-i", "0", "--query-gpu=memory.used",
                                               "--format=csv,noheader,nounits"], text=True)
            samples.append(int(reading.strip()))
            time.sleep(0.2)
    if p.returncode:
        print(log.read_text()[-1800:], file=sys.stderr)
        raise SystemExit(p.returncode)
    file = next(path for path in sorted(root.glob(f"outputs/demo-*/{stage}.{name}.json"))
                if json.loads(path.read_text())["source"] == str(root / "tests/demo.mp4"))
    data = json.loads(file.read_text())
    if stage == "shot":
        assert data["frame_ranges"] == [[0, 50], [50, 105]], data
    else:
        assert "交易" in data["text"] and "情况" in data["text"], data
    data.update(sampled_gpu_peak_mib=max(samples), process_wall_s=round(time.monotonic()-started, 2))
    print(json.dumps(data, ensure_ascii=False), flush=True)
    report.append(data)
(root / "outputs" / f"smoke-{backend}.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
