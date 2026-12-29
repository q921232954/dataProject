"""Integration checks only use an isolated copy of the demo."""
from pathlib import Path
import json, shutil,tempfile
import app
from fastapi import HTTPException
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    v='lake-demo01'
    shutil.copytree(app.HERE/'demo/youtube'/v,base/'demo/youtube'/v)
    app.HERE=base
    (base/'tmp').mkdir()
    app.ROOT=base
    d=app.detail('demo',v)['doc']
    d['shots'][0]['end_frame']=81
    try:
        app.save('demo',v,{'doc':d})
        raise AssertionError('gap accepted')
    except HTTPException as err: assert err.status_code==400
    d['shots'][1]['start_frame']=81
    d['shots'][1]['excluded']=True
    d['shots'][1]['tags']={'动作':['跳跃']}
    d['review_status']='已通过'
    data=app.save('demo',v,{'doc':d})
    row=json.loads((base/'demo/tags/动作/跳跃.jsonl').read_text())
    assert row['start_frame']==81 and row['shot_id']=='000002'
    assert data['doc']['shots'][1]['excluded']
    assert len((base/'demo/tags/场景/湖畔.jsonl').read_text().splitlines())==2
    restored=app.save('demo',v,{'restore':data['history'][0]})
    assert restored['doc']['shots'][1]['start_frame']==96
    assert not (base/'demo/tags/动作/跳跃.jsonl').read_bytes()
    assert len((base/'demo/tags/场景/湖畔.jsonl').read_text().splitlines())==3
    print('PASS boundaries, flags, indexes, restore')
