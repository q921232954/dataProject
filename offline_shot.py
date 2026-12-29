"""只修改本项目的 OmniShotCut 源码副本，避免推理初始化再次下载 ResNet。"""
from pathlib import Path
file = Path("src/OmniShotCut-main/omnishotcut/architecture/backbone.py")
old = "pretrained = is_main_process()"
new = "weights=None"
code = file.read_text()
if old in code:
    assert code.count(old) == 1
    file.write_text(code.replace(old, new))
else:
    assert new in code

# FFmpeg 9 移除了 vsync。离线批处理还需禁止从终端读取按键。
file = Path("src/OmniShotCut-main/omnishotcut/datasets/utils.py")
code = file.read_text().replace('vsync="passthrough"', 'fps_mode="passthrough"')
if '.global_args("-nostdin")' not in code:
    code = code.replace(".run(capture_stdout=True, capture_stderr=True)",
                        '.global_args("-nostdin").run(capture_stdout=True, capture_stderr=True)', 1)
assert 'fps_mode="passthrough"' in code and '.global_args("-nostdin")' in code
file.write_text(code)
