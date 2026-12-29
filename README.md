# dataProject

[modelPrj](modelPrj/) 包含 AutoDL 视频采集、分镜检测、语音转写和帧阅清洗台。模型权重、视频库、虚拟环境和服务凭据由部署环境管理。

| 模块 | 用途 |
| --- | --- |
| [collector](modelPrj/collector/STORAGE.md) | 视频规格校验、转码、时间轴、分类与标签索引 |
| [review](modelPrj/review/) | 帧阅 Web、视频与镜头复核、多级标签筛选、批量编辑 |
| [live](modelPrj/live/) | 推理接口、进程管理和监控配置 |
| [requirements](modelPrj/requirements/) | 分环境的 Python 依赖及锁定版本 |
| [metadata](modelPrj/metadata/) | 原实例的环境快照和下载校验清单 |
| [tests](modelPrj/tests/) | 视频格式及存储检查 |

## Python 依赖

在仓库根目录用 Python 3.12 的独立虚拟环境执行 `python -m pip install -r requirements.txt`，默认只安装帧阅 Web、演示工具及测试所需的 [Python 包](modelPrj/requirements/review.txt)，无需 GPU。

部署到 AutoDL 时，按用途选择 [分镜](modelPrj/requirements/shot.txt)、[语音转写](modelPrj/requirements/asr.txt) 或 [采集与 vLLM](modelPrj/requirements/speech.txt)。这些环境使用不同版本的 PyTorch 和 Hugging Face Hub，请按 [安装说明](modelPrj/README.md#python-依赖) 分开安装。

## 部署位置

进入仓库的 `modelPrj/` 目录执行下列命令。现有 AutoDL 启动脚本按 `/root/autodl-tmp/modelPrj` 部署，视频库位于挂载的 `/root/autodl-fs/video-library/youtube/`。在新实例上先按 [部署说明](modelPrj/README.md) 配置对应的 Python 环境和 FFmpeg。

```bash
bash setup_deps.sh review
```

安装分镜依赖时，`bash setup_deps.sh shot` 会按固定提交获取 [OmniShotCut](https://github.com/UVA-Computer-Vision-Lab/OmniShotCut/tree/390338d035beb32b5879f14dc10b46d076696098) 的代码，并应用本项目的离线兼容修改。上游许可见其 LICENSE。权重下载与校验入口为 `fetch.py`、`collector/fetch_weights.py` 和 `verify.py`。样例音视频需单独准备。

## 帧阅

在已配置的 AutoDL 实例上执行 `bash review/start.sh`，通过 SSH 将本机 18760 端口转发到实例的 127.0.0.1:18760。演示素材可用 `envs/speech/bin/python review/demo.py` 生成。YouTube 下载页需要本机另行运行 dataDL 服务，监听 127.0.0.1:18765。

监控服务单独部署。Grafana 和 Prometheus 的程序目录为 `live/graf/` 和 `live/prom/`。运行前在实例上配置仅当前账户可读的 `live/key` 与 `live/pass`。
