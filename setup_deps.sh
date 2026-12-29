#!/usr/bin/env bash
# 在新实例按用途准备依赖。仅 shot 获取固定版本的上游源码。
set -euo pipefail
cd "$(dirname "$0")"
profile=${1:-review}
case "$profile" in
  review|speech) target=speech ;;
  shot|asr) target=$profile ;;
  *) echo '用法: bash setup_deps.sh [review|shot|asr|speech]' >&2; exit 2 ;;
esac
python3 -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else "请使用 Python 3.12")'
mkdir -p tmp bin outputs envs
venv="envs/$target"
if [[ ! -e "$venv" ]]; then
    python3 -m venv "$venv"
    touch "$venv/.modelprj-setup"
elif [[ ! -f "$venv/.modelprj-setup" ]]; then
    echo "保留已有环境 $venv。请在新目录部署，或在核对依赖后手动安装。" >&2
    exit 1
fi
py="$venv/bin/python"
"$py" -m pip install -r "requirements/$profile.txt" -c "requirements/locks/$profile.lock"
"$py" -m pip check
if [[ ! -e bin/ffmpeg ]]; then
    ffmpeg=$("$py" -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')
    ln -sfn "$ffmpeg" bin/ffmpeg
fi
test -x bin/ffmpeg
if [[ "$profile" == shot ]]; then
    bash setup_omnishotcut.sh
    site=$("$py" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    printf '%s\n' "$PWD/src/OmniShotCut-main" > "$site/modelprj_omnishotcut.pth"
    "$py" -c 'import importlib.util; assert importlib.util.find_spec("omnishotcut")'
    if [[ ! -e bin/hf ]]; then ln -sfn ../envs/shot/bin/hf bin/hf; fi
elif [[ "$profile" == speech && ! -e bin/ninja ]]; then
    ln -sfn ../envs/speech/bin/ninja bin/ninja
fi
echo "依赖检查通过，$profile 使用 $venv"
