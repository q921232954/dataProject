"""Flat media bundles and relative JSONL indexes. Caller holds gpu.lock."""
from pathlib import Path
import json, os, re, tempfile, subprocess

DIM = "内容分类 人物主体 物体 动作 场景 视觉风格 镜头语言 光照 色彩 情绪 天气 物理现象 剧情 音频".split()
MAP = dict(zip("二次元 体育 游戏 影视 自然 动物 美食 汽车 科技 生活 篮球 足球".split(),
    "动漫动画/二次元 体育运动 游戏 影视短剧 自然风光 动物 美食烹饪 交通工具/汽车 科技工业 生活日常 体育运动/篮球 体育运动/足球".split()))
MAP.update({x:"动作/"+x for x in "跳跃 行走 奔跑 飞行".split()})
MAP.update({x:"场景/"+x for x in "室内 室外 海边 城市".split()})
MAP.update({x:"体育运动/篮球/"+x for x in "扣篮 投篮 运球".split()})
MAP.update({x:"体育运动/足球/"+x for x in "射门 传球".split()})

def routes(labels, extra=None):
    groups = {}
    def add(k,v):
        if k=="视频质量" or (isinstance(v,str) and "视频质量" in v.split("/")):
            return
        if k not in DIM or not isinstance(v,str) or not 1 <= len(v.split('/')) <= 8:
            raise ValueError("标签维度或深度不合法")
        for name in v.split('/'):
            if not name.strip() or name.startswith('.') or len(name.encode())>200 or re.search(r'[\\\x00-\x1f]',name):
                raise ValueError("标签路径不合法")
        group=groups.setdefault(k,[])
        if v not in group:
            group.append(v)
    for label in labels:
        path=MAP.get(label,label)
        k,_,tail=path.partition('/')
        if k in DIM and tail:
            add(k,tail)
        else:
            add("内容分类",path)
    for k,vals in (extra or {}).items():
        if not isinstance(vals,list):
            raise ValueError("每个标签维度需要字符串数组")
        for v in vals:
            add(k,v)
    return groups

def write(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf8")

FPS = 24
SHORT = 540


def inspect_input(path):
    import av
    with av.open(str(path), options={"protocol_whitelist":"file","format_whitelist":"mov,matroska,webm"}) as src:
        if len(src.streams)!=1 or len(src.streams.video)!=1:
            raise ValueError("仅接收单路无声视频")
        st=src.streams.video[0]
        ctx=st.codec_context
        seconds=float(st.duration*st.time_base) if st.duration else (src.duration or 0)/av.time_base
        return seconds,ctx.width,ctx.height,float(st.average_rate or st.guessed_rate or 0),ctx.name


def passthrough(path):
    import av
    with av.open(str(path),options={"protocol_whitelist":"file","format_whitelist":"mov,matroska,webm"}) as src:
        if len(src.streams)!=1 or not src.streams.video or "mp4" not in src.format.name.split(","):
            return None
        st=src.streams.video[0]
        ctx=st.codec_context
        if (ctx.name!="h264" or min(ctx.width,ctx.height)!=SHORT or
                st.average_rate!=FPS or st.start_time!=0 or st.sample_aspect_ratio not in (None,1)
                or src.metadata.get("major_brand","").strip()=="qt"):
            return None
        if any("displaymatrix" in str(side.data_type).lower() for side in getattr(st,"side_data",())):
            return None
        # Packet PTS check detects VFR without decoding or encoding the video.
        if not 0 < st.frames <= 7200*FPS:
            return None
        seen=bytearray(st.frames)
        tick=st.time_base*FPS
        for packet in src.demux(st):
            if not packet.size:
                continue
            if packet.pts is None:
                return None
            n,rem=divmod(packet.pts*tick.numerator,tick.denominator)
            if rem or not 0<=n<len(seen) or seen[n]:
                return None
            seen[n]=1
        if not all(seen):
            return None
        return dict(width=ctx.width,height=ctx.height,fps=FPS,codec=ctx.name,
                    frame_count=st.frames,seconds=st.frames/FPS,bytes=path.stat().st_size)


def normalize(ff, source, target):
    """Normalize the display aspect ratio after FFmpeg autorotation."""
    import av
    info=passthrough(source)
    if info is not None:
        os.replace(source,target)
        return dict(info,transcoded=False)
    scale = ("scale=w='if(gte(dar,1),2*round(270*dar),540)':"
             "h='if(gte(dar,1),540,2*round(270/dar))':flags=bicubic")
    subprocess.run([str(ff), "-nostdin", "-v", "error", "-n", "-protocol_whitelist", "file",
                    "-format_whitelist", "mov,matroska,webm", "-i", str(source), "-map", "0:v:0", "-an", "-sn", "-dn",
                    "-vf", "setpts=PTS-STARTPTS,fps=24," + scale + ",setsar=1",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-pix_fmt", "yuv420p", "-threads", "3", "-fps_mode", "cfr",
                    "-movflags", "+faststart", str(target)], check=True, timeout=14400)
    info=passthrough(target)
    if info is None:
        raise ValueError("转码输出未通过校验")
    return dict(info,transcoded=True)


def timeline(spans, count):
    records = []
    pos = 0
    for i, (a, b) in enumerate(spans, 1):
        if type(a) is not int or type(b) is not int or a != pos or not a < b <= count:
            raise ValueError("镜头帧范围无效")
        records.append(dict(shot_id=f"{i:06d}", start_frame=a, end_frame=b,
                            start=a/FPS, end=b/FPS, duration=(b-a)/FPS))
        pos = b
    if not records or pos != count:
        raise ValueError("分镜没有覆盖全部帧")
    return records


def sample_frames(video, records, times, scratch):
    """Decode once, sharing a temporary sample when several requests use one frame."""
    import av
    from PIL import ImageStat
    total = records[-1]["end_frame"]
    candidates = {min(total-1, int(t*FPS)) for t in times if t >= 0}
    mids = [(r["start_frame"]+r["end_frame"])//2 for r in records]
    needed = candidates.union(mids)
    images, seen, paths = [], set(), {}
    with av.open(str(video)) as src:
        for n, frame in enumerate(src.decode(video=0)):
            if n not in needed:
                continue
            if frame.pts * frame.time_base * FPS != n:
                raise ValueError("帧时间戳与时间轴不一致")
            im = frame.to_image()
            im.thumbnail((768, 768))
            path = scratch / f"{n}.jpg"
            im.save(path, quality=92)
            paths[n] = (path, n/FPS)
            if n in candidates:
                gray = im.convert("L")
                stats = ImageStat.Stat(gray)
                key = bytes(v > stats.mean[0] for v in gray.resize((16,16)).tobytes())
                if stats.stddev[0] >= 5 and key not in seen:
                    seen.add(key)
                    images.append(paths[n])
            if len(paths) == len(needed):
                break
    if len(paths) != len(needed) or not images:
        raise ValueError("未抽取到有效画面")
    return images, [paths[n] for n in mids]


def describe(folder,meta,records,samples,original_tags):
    vids={}
    def save(record,groups,source):
        quality=source.get("tags",{}).get("视频质量")
        if quality:
            record["quality_notes"]=quality
        for key in ("quality_score","watermark","quality_notes"):
            if key in source:
                record[key]=source[key]
        record['tags']=groups
        record['tag_paths']=[k+'/'+v for k,values in groups.items() for v in values]
        row = {"path": f"youtube/{folder.name}/original.mp4"}
        if "shot_id" in record:
            row.update({k: record[k] for k in ("shot_id","start","end","start_frame","end_frame")})
        for tag in record['tag_paths']:
            vids.setdefault(tag,[]).append(row)
    for rec,sample in zip(records,samples,strict=True):
        scores=sample['scores']
        hits=[k for k,v in scores.items() if v>=meta['threshold']]
        extra=meta.get('shots_meta',meta.get('clips_meta',{})).get(rec['shot_id'],{})
        groups=routes(hits,extra.get('tags'))
        names=[v.split('/')[-1] for vs in groups.values() for v in vs]
        detail='、'.join(names) or '待复核'
        rec.update(video_id=folder.name,scores=scores,
                   caption_zh=extra.get('caption_zh') or f"第{int(rec['shot_id'])}个镜头，时长{rec['duration']:.2f}秒，标签为{detail}。",
                   caption_en=extra.get('caption_en') or f"Shot {int(rec['shot_id'])}, duration {rec['duration']:.2f} seconds.",
                   caption_source='provided_or_template')
        save(rec,groups,extra)
    meta.update(video_id=folder.name,file='original.mp4',source='youtube',
                duration=meta['seconds'],shot_count=len(records),shots=records)
    if not meta.get('description'):
        meta['description']=f"视频时长{meta['seconds']:.2f}秒，共{len(records)}个镜头。"+'、'.join(meta['matched'])
    meta.pop("clips_meta",None)
    meta.pop("shots_meta",None)
    meta.pop("clip_count",None)
    save(meta,original_tags,meta)
    write(folder/"original.json",meta)
    return vids

def publish(folder,dest,index):
    base=dest.parent.parent/'tags'
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    updates=[]
    with tempfile.TemporaryDirectory(dir=folder.parent) as d:
        for i,(tag,paths) in enumerate(index.items()):
            f=base/(tag+'.jsonl')
            if f.resolve()!=f:
                raise ValueError("标签路径不能包含软链接")
            f.parent.mkdir(parents=True,exist_ok=True)
            old=f.read_bytes() if f.exists() else None
            lines=(old or b'').splitlines()
            def key(row):
                return (row["path"],row.get("shot_id"))
            seen = {key(json.loads(line)) for line in lines if line.strip()}
            for row in paths:
                if key(row) not in seen:
                    lines.append(json.dumps(row,ensure_ascii=False).encode())
                    seen.add(key(row))
            tmp=Path(d)/str(i)
            tmp.write_bytes(b'\n'.join(lines)+b'\n')
            updates.append((tmp,f,old))
        folder.rename(dest)
        done=[]
        try:
            for tmp,f,old in updates:
                tmp.replace(f)
                done.append((tmp,f,old))
        except Exception:
            for tmp,f,old in reversed(done):
                if old is None:
                    f.unlink()
                else:
                    tmp.write_bytes(old)
                    tmp.replace(f)
            dest.rename(folder)
            raise
