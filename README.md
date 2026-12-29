# dataProject

本项目包含 AutoDL 视频采集、分镜检测、语音转写和帧阅清洗台。模型权重、视频库、虚拟环境和服务凭据由部署环境管理。

| 模块 | 用途 |
| --- | --- |
| [collector](collector/STORAGE.md) | 视频规格校验、转码、时间轴、分类与标签索引 |
| [review](review/) | 帧阅 Web、视频与镜头复核、多级标签筛选、批量编辑 |
| [live](live/) | 推理接口、进程管理和监控配置 |
| [requirements](requirements/) | 分环境的 Python 依赖及锁定版本 |
| [metadata](metadata/) | 原实例的环境快照和下载校验清单 |
| [tests](tests/) | 视频格式及存储检查 |

## 部署位置

所有命令都在仓库根目录执行。AutoDL 上的启动脚本使用 `/root/autodl-tmp/modelPrj` 作为仓库根目录，视频库位于挂载的 `/root/autodl-fs/video-library/youtube/`。

在新实例上，目标目录为空或尚未创建时，可直接克隆到部署位置。

```bash
git clone https://github.com/q921232954/dataProject.git /root/autodl-tmp/modelPrj
cd /root/autodl-tmp/modelPrj
```

## Python 依赖

新部署使用 Linux x86_64、Python 3.12 和 `venv`。按需选择，脚本只准备依赖，不下载权重或运行模型。

| 用途 | Python 依赖 | 安装命令 | 虚拟环境 |
| --- | --- | --- | --- |
| 帧阅、演示数据、CPU 测试 | [review.txt](requirements/review.txt) | `bash setup_deps.sh review` | `envs/speech` |
| OmniShotCut 分镜 | [shot.txt](requirements/shot.txt) | `bash setup_deps.sh shot` | `envs/shot` |
| 默认 Qwen3-ASR、Whisper 转写 | [asr.txt](requirements/asr.txt) | `bash setup_deps.sh asr` | `envs/asr` |
| 采集分类、帧阅、vLLM、live | [speech.txt](requirements/speech.txt) | `bash setup_deps.sh speech` | `envs/speech` |

- 只用帧阅可选 `review`。完整部署依次安装 `shot`、`asr`、`speech`。`speech` 已包含 `review`，开启分镜采集还需要 `shot`。
- `shot` 和 `asr` 用 PyTorch 2.8 / CUDA 12.8，各自依赖不同版本的 Hugging Face Hub。`speech` 用 PyTorch 2.11 / CUDA 13.0。GPU 功能需要对应的 NVIDIA 驱动和单独准备的权重。
- 脚本使用 [锁定版本](requirements/locks/) 安装并执行 `pip check`，只管理自己创建的环境。只需 Python 包时，可在独立环境中执行 `python -m pip install -r requirements.txt` 安装帧阅，其他环境按表选择，例如 `python -m pip install -r requirements/asr.txt -c requirements/locks/asr.lock`。
- `setup_deps.sh` 还会把 `imageio-ffmpeg` 提供的程序链接到 `bin/ffmpeg`。分镜安装需要 Git，脚本通过 `setup_omnishotcut.sh` 获取源码并将其加入分镜环境的 Python 搜索路径。仅用 pip 安装时需自行准备这两项。
- 实例上的启动脚本还会用到 Bash、curl 和 util-linux。语音工具可能需要系统 SoX。使用 live 时把 `envs/speech/bin` 加入 PATH，并单独配置 Prometheus 和 Grafana。

`metadata/requirements-*.txt` 保留原实例的环境快照，其中部分包来自基础镜像。新安装使用上表的清单。维护依赖时在本目录用以下命令更新对应的锁文件。

```bash
profile=review  # 或 shot、asr、speech
uv pip compile "requirements/$profile.txt" --python-version 3.12 \
  --python-platform x86_64-manylinux_2_35 --no-annotate --no-header \
  -o "requirements/locks/$profile.lock"
```

安装分镜依赖时，`bash setup_deps.sh shot` 会按固定提交获取 [OmniShotCut](https://github.com/UVA-Computer-Vision-Lab/OmniShotCut/tree/390338d035beb32b5879f14dc10b46d076696098) 的代码，并应用本项目的离线兼容修改。上游许可见其 LICENSE。权重下载与校验入口为 `fetch.py`、`collector/fetch_weights.py` 和 `verify.py`。样例音视频需单独准备。

## 帧阅

在已配置的 AutoDL 实例上执行 `bash review/start.sh`，通过 SSH 将本机 18760 端口转发到实例的 127.0.0.1:18760。演示素材可用 `envs/speech/bin/python review/demo.py` 生成。YouTube 下载页需要本机另行运行 dataDL 服务，监听 127.0.0.1:18765。

监控服务单独部署。Grafana 和 Prometheus 的程序目录为 `live/graf/` 和 `live/prom/`。运行前在实例上配置仅当前账户可读的 `live/key` 与 `live/pass`。

## 在实例终端分阶段运行三个模型

```bash
cd /root/autodl-tmp/modelPrj
source ./env.sh
echo "$HF_ENDPOINT"
./run.sh all tests/demo.mp4
```

脚本自动加载 `env.sh`，平时推理可省略第二、三行。运行时只读取实例磁盘上的权重，不需要云端模型 API 密钥。任务启动时占用 GPU，运行结束即释放。此目录的运行环境依赖当前实例的系统镜像及基础 PyTorch 环境。

### 一批文件分三轮处理

```bash
cd /root/autodl-tmp/modelPrj
./run.sh all /root/autodl-tmp/videos/*.mp4
```

1. OmniShotCut v1.5 先跑完全部视频，输出镜头起止帧和转场标签。
2. Qwen3-ASR-1.7B 对整批视频的第一条音轨做转写。
3. Whisper large-v3 独立再转写一遍同一批音轨，便于对照。默认语言为中文。

三个阶段各自使用独立进程。脚本持有文件锁，避免同时运行多个任务。输出按输入文件名和绝对路径摘要分目录保存在 `outputs/` 下。重复运行同一输入、同一阶段和后端会覆盖对应的 JSON。

### 单阶段与音频输入

```bash
cd /root/autodl-tmp/modelPrj
./run.sh shot tests/demo.mp4
./run.sh qwen tests/asr_zh.wav
WHISPER_LANG=zh ./run.sh whisper tests/asr_zh.wav
find outputs -type f -name '*.json'
```

纯音频只适用于两个语音阶段。英文转写可将 `WHISPER_LANG` 设为 `en`。输入文件可使用绝对路径。相对路径以模型工程目录为基准。

### 输出解释

- 镜头的 `frame_ranges` 从第 0 帧开始，包含起始帧，不包含结束帧。长视频由官方实现解码到主机内存，建议先用短视频验证，长片按片段处理。
- 语音用 FFmpeg 提取为单声道 16 kHz，按 25 秒切块。时间字段代表音频块边界，不代表逐字时间戳。跨块词句可能截断或重复。两套模型的结果分别保存，未做自动仲裁。
- 当前采用本地批处理，不启动常驻服务，不开公网端口。实例计费由 AutoDL 决定。任务完成后实例仍会保持开机。
- 本次部署与 Windows 端 dataPrj 分开，结果没有自动写入本地业务数据库。

## 下载与校验

这台实例的 `source /etc/network_turbo` 只显示学术加速已经停止维护的提示。在本工程中执行 `source ./env.sh` 后，Hugging Face 客户端读取 `HF_ENDPOINT=https://hf-mirror.com`，缓存存放在数据盘。配置仅对当前终端及其子进程生效。公共模型下载关闭了隐式令牌发送。

| 组件 | 来源 |
|---|---|
| OmniShotCut v1.5 源码 | [官方 GitHub 版本](https://github.com/UVA-Computer-Vision-Lab/OmniShotCut/tree/390338d035beb32b5879f14dc10b46d076696098) |
| OmniShotCut v1.5 权重 | [HF 镜像](https://hf-mirror.com/uva-cv-lab/OmniShotCut_v1.5) |
| Qwen3-ASR-1.7B 权重 | [ModelScope](https://modelscope.cn/models/Qwen/Qwen3-ASR-1.7B) |
| Whisper large-v3 权重 | [ModelScope](https://www.modelscope.cn/models/openai-mirror/whisper-large-v3) |
| 测试语音 | [Qwen 中文示例](https://qianwen-res.oss-cn-beijing.aliyuncs.com/Qwen3-ASR-Repo/asr_zh.wav) |

配置和词表来自对应 HF 镜像。执行下列命令可按下载时保存的仓库文件树重做校验。对 LFS 文件比对 SHA-256，其他文件比对 Git blob ID。基准元数据也来自镜像。

```bash
cd /root/autodl-tmp/modelPrj
python verify.py
cat metadata/verified.json
```

## 实例环境和验收

在 AutoDL 单张 RTX 3090 24 GB 实例上，项目使用 Python 3.12.3。基础环境的 PyTorch 2.8.0+cu128 由 `envs/shot` 和 `envs/asr` 复用，分别运行镜头检测和 Transformers 转写。运行脚本默认使用这组配置。三个阶段由单独的进程运行，语音阶段共用同一个语音环境。

```bash
cd /root/autodl-tmp/modelPrj
source ./env.sh
hf --version
hf download Qwen/Qwen3-ASR-1.7B config.json --dry-run
ASR_BACKEND=transformers python smoke.py
```

官方仓库源码保存在 `src/OmniShotCut-main`。离线兼容改动记录在 `offline_shot.py`。它关闭初始化时多余的 ResNet 下载，保留完整检查点严格加载，并将 FFmpeg 9 的帧同步参数改成 `fps_mode=passthrough`，避免后台任务读取终端。

### 短样例结果

样片长约 4.2 秒，25 fps，共 105 帧。切换点为第 50 帧。采样间隔约 0.2 秒，读数是整张卡的显存占用。进程总时长包含解释器、框架初始化、模型加载、解码、推理和退出。短样片结果不能直接用于估计长视频或批量吞吐。

| 阶段 | 结果 | 采样峰值 MiB | 推理耗时 秒 | 进程总耗时 秒 |
|---|---|---:|---:|---:|
| OmniShotCut | [0, 50)、[50, 105)，硬切 | 872 | 0.740 | 5.67 |
| Qwen3-ASR，Transformers | 甚至出现交易几乎停滞的情况。 | 4824 | 1.151 | 13.03 |
| Whisper，Transformers | 甚至出现交易几乎停滞的情况 | 3818 | 1.284 | 9.55 |

原始验收报告保存在 `outputs/smoke-transformers.json`。测试中两套语音模型使用相同音频。单条样本只验证模型是否能运行，不能据此判断两套模型的准确率。

### vLLM 0.23.0 语音后端

`envs/speech` 为独立环境，使用 PyTorch 2.11.0+cu130、Transformers 4.57.6 和 vLLM 0.23.0。vLLM 运行 Qwen3-ASR 和 Whisper，OmniShotCut 继续使用官方 PyTorch 实现。两个后端复用同一份语音权重。

```bash
cd /root/autodl-tmp/modelPrj
ASR_BACKEND=vllm ./run.sh all tests/demo.mp4
ASR_BACKEND=vllm python smoke.py
```

单卡、单并发、离线运行。两个模型都用 FP16，分别预留 1 GiB 的 KV 缓存。每轮批次上限为 4096 tokens。为避免冷启动时编译额外的采样内核，关闭了 FlashInfer 采样器。首轮仍可能触发 Triton 内核编译。

vLLM 结果额外保留生成结束原因及模型返回的提示、输出 token 数。Whisper 的提示计数只覆盖解码器提示，不能代表音频编码计算量。Qwen 与 Whisper 使用不同的分词和声学编码方式，token 数不能直接换算成 API 费用。做成本对比时还应记录实际租机时间、每小时价格、有效音频时长及 API 账单。

该版本的 vLLM 运行时会提示 Transformers 4 版本弃用，Qwen 分词器也有正则表达式兼容警告。两套后端已在该中文样例上核对，后续升级依赖或处理多语言样本时应复测。项目中保留 `metadata/requirements-*.txt` 版本清单和 `metadata/verified.json` 权重校验记录。

| 阶段 | 采样峰值 MiB | 推理耗时 秒 | 进程总耗时 秒 |
|---|---:|---:|---:|
| OmniShotCut，PyTorch | 872 | 0.710 | 5.61 |
| Qwen3-ASR，vLLM | 5594 | 0.41 | 39.52 |
| Whisper，vLLM | 4712 | 1.946 | 24.92 |

vLLM 的两份转写和 Transformers 对应模型的文字一致，报告位于 `outputs/smoke-vllm.json`。两次验收的模型加载、推理和退出时间均依赖缓存和系统状态。批处理可以把启动耗时分摊到多条样本，生产选型需要用真实业务批次复测。

## 备份内容

本地 ZIP 保存运行脚本、兼容补丁、依赖版本、模型文件清单、校验记录和样例结果。模型权重、官方源码、虚拟环境、FFmpeg 和测试音视频保留在 AutoDL 实例上。ZIP 用于查阅和恢复项目脚本，单独解压无法在新机器上运行。
