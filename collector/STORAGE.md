# 540P 时间轴素材库

采集入口为 envs/speech/bin/python collector/ingest.py。输入仍为一行 JSON 任务头和单路无声 MP4 或 WebM 字节流，min_height 仍校验输入文件。正式采集使用 GPU。

每条素材在 /root/autodl-fs/video-library/youtube/<视频ID>/ 只保留 original.mp4 和 original.json。合规 H.264 MP4 经逐包时间戳检查后原样保留。其他视频由 FFmpeg 在分镜前按显示比例将短边缩放为 540，长边取最近偶数，统一为 H.264、24 FPS 恒定帧率。低分辨率输入会放大，低帧率会重复帧。上传源文件只做临时中转，不永久保存。source_sha256、source_bytes、source_width、source_height、source_fps、source_duration 记录输入信息。sha256 和其他未加前缀的视频参数指向实际保存文件。

original.json 的 shot_count 是镜头数，shots 数组替代布尔值。镜头按 shot_id 从 000001 编号。start_frame 含起始帧，end_frame 不含结束帧，秒数 start、end 等于帧编号除以 24。镜头描述和标签直接嵌入数组。代表画面取镜头中间帧，临时图自动清理。可选 shots_meta 以编号为键传入 caption_zh、caption_en、tags 等，兼容旧 clips_meta。质量信息仅保存在 JSON 中。

tags 下每条 JSONL 的 path 均相对于 video-library，指向 original.mp4。全片记录只有 path，镜头记录还带 shot_id、start、end、start_frame、end_frame。使用 path 和 shot_id 联合去重。单实例写入。

仅测试存储时在项目根目录运行 envs/speech/bin/python -B tests/check_media_store.py。测试生成临时视频并使用固定分镜和分数，不调用模型。

source_codec 记录收到的流编码，transcoded 表示本次 AutoDL 入库是否转码。本机 dataDL 下载端先选 540P 24 FPS，再选 720P，均无时依次尝试其他帧率 540P、1080P。同档优先 H.264。下载端与入库端各自校验，上传仍由调用方完成。
