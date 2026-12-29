"""CPU-only storage test. Synthetic video and fixed model substitutes."""
from pathlib import Path
import av, hashlib, json, os, io, sys, subprocess, tempfile
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from collector import ingest as c

def fixed_shots(video,seconds,fps,shots):
    assert seconds==1 and fps==24
    return [[0,10],[10,24]], [0.25,0.75]

def fixed_labels(images,*args):
    return {},[dict(scores={"篮球":0.9}) for _ in images]

def run(data,vid):
    header=dict(video=vid,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),
                permission='fixture',approved=True,labels=[],threshold=0.5,min_height=1,
                shots_meta={"000001":{"caption_zh":"测试","tags":{"动作":["跳跃"]}}})
    buf=io.BytesIO(json.dumps(header).encode()+b'\n'+data)
    with patch.object(sys,'stdin',SimpleNamespace(buffer=buf)):
        return c.ingest()

def main():
    os.umask(0o077)
    ff=Path('bin/ffmpeg').resolve()
    with tempfile.TemporaryDirectory(dir=c.LIBRARY,prefix='.test-') as tmp:
        root=Path(tmp)
        (root/'tmp').mkdir()
        c.ROOT=root
        c.LIBRARY=root/'youtube'
        c.FF=ff
        c.ready=lambda *a:None
        c.moments=fixed_shots
        c.classify=fixed_labels
        for i,(src,fps,w,h) in enumerate([('1280x720',30,960,540),('720x1280',60,540,960),('360x360',15,540,540)]):
            data=subprocess.check_output([str(ff),'-v','error','-f','lavfi','-i',f'testsrc2=size={src}:rate={fps}:duration=1','-an','-threads','2','-c:v','libx264','-preset','ultrafast','-movflags','frag_keyframe+empty_moov','-f','mp4','pipe:1'])
            vid=f'test{i:07d}'
            r=run(data,vid)
            folder=c.LIBRARY/vid
            assert sorted(x.name for x in folder.iterdir())==['original.json','original.mp4']
            ob=json.loads((folder/'original.json').read_text())
            assert ob['shot_count']==2 and ob['shots'][0]['caption_zh']=='测试'
            assert ob['shots'][0]['end']==ob['shots'][1]['start']==10/24
            assert ob['shots'][1]['end']==ob['duration']==1
            assert ob['sha256']==hashlib.sha256((folder/'original.mp4').read_bytes()).hexdigest()
            assert ob['source_sha256']==hashlib.sha256(data).hexdigest()
            with av.open(str(folder/'original.mp4')) as a:
                st=a.streams.video[0]
                assert (st.codec_context.width,st.codec_context.height,st.average_rate)==(w,h,24)
                assert [f.pts*f.time_base*24 for f in a.decode(video=0)]==list(range(24))
            assert run(data,vid)['status']=='已存在'
            assert run(data,'test9999999')['status']=='重复文件'
            print(src,fps,'->',w,h,24,'OK')
        rows=[json.loads(x) for x in (root/'tags/内容分类/体育运动/篮球.jsonl').read_text().splitlines()]
        assert len(rows)==9 and len({(r['path'],r.get('shot_id')) for r in rows})==9
        assert all((root/r['path']).is_file() for r in rows)
        assert not list(c.LIBRARY.glob('.incoming-*'))
        for invalid in ([[0,8],[9,24]],[[0,25]],[[0,23]]):
            try:c.store.timeline(invalid,24)
            except ValueError:continue
            raise AssertionError(invalid)
        print('timeline, indexes, duplicate detection, cleanup PASS')
if __name__=='__main__':
    main()
