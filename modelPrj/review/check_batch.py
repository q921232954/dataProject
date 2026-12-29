"""CPU-only checks on a private two-video library."""
import tempfile,json,shutil,copy
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
import app

with tempfile.TemporaryDirectory() as t:
    base=Path(t)
    src=app.HERE/'demo/youtube/lake-demo01'
    app.ROOT=app.HERE=base
    (base/'tmp').mkdir()
    lib=base/'demo'
    vids=['firstdemo01','seconddemo2']
    original={}
    picked=[]
    for vid in vids:
        p=lib/'youtube'/vid
        shutil.copytree(src,p)
        obj=json.loads((p/'original.json').read_bytes())
        obj['video_id']=vid
        for s in obj['shots']:s['tags']={'动作':['跳跃','跑步']}
        (p/'original.json').write_bytes(app.encode(obj))
        original[vid]=obj
        one=obj['shots'][0]
        picked.append(dict(id=vid,shot_id=one['shot_id'],start=one['start_frame'],end=one['end_frame']))
    req=dict(shots=picked,state='已跳过',remove=['动作/跳跃'],add=['内容分类/体育运动/篮球'])
    def snapshot():
        return {p:p.read_bytes() for p in lib.rglob('*') if p.is_file()}
    before=snapshot()
    for invalid in [dict(req,shots=[picked[0],dict(picked[1],end=9999)]),
                    dict(req,shots=picked+[picked[1]]),dict(req,add=['动作/../../bad']),
                    dict(req,state='invalid')]:
        try:app.batch('demo',invalid)
        except HTTPException:pass
        else:raise AssertionError(invalid)
        assert before==snapshot()
    real=app.write_atomic
    def fail(path,blob):
        if path.name=='original.json' and path.parent.name==vids[1]:
            raise OSError('simulate write failure')
        real(path,blob)
    with patch.object(app,'write_atomic',side_effect=fail):
        try:app.batch('demo',req)
        except HTTPException as e:assert e.status_code==500
        else:raise AssertionError('expected failure')
    assert before==snapshot()
    assert app.batch('demo',req)['changed']==2
    assert app.batch('demo',req)['changed']==0
    assert len((lib/'tags/内容分类/体育运动/篮球.jsonl').read_text().splitlines())==2
    assert len((lib/'tags/动作/跳跃.jsonl').read_text().splitlines())==4
    for vid in vids:
        d=app.detail('demo',vid)['doc']
        assert d['shots'][1:]==original[vid]['shots'][1:]
        assert d['shots'][0]['excluded'] and d['shots'][0]['tags']['动作']==['跑步']
        assert d['shots'][0]['caption_zh']==original[vid]['shots'][0]['caption_zh']
    assert app.batch('demo',dict(shots=picked,state='已确认'))['changed']==2
    d=app.detail('demo',vids[0])
    assert not d['doc']['shots'][0]['excluded']
    restored=app.save('demo',vids[0],dict(restore=d['history'][-1]))
    assert restored['doc']['shots']==original[vids[0]]['shots']
    assert len((lib/'tags/内容分类/体育运动/篮球.jsonl').read_text().splitlines())==1
    print('PASS scope, rollback, duplicate handling, labels, status, history and indexes')
