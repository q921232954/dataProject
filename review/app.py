import os,sys,json,fcntl,tempfile,io,copy,datetime,re,threading
from pathlib import Path
from functools import lru_cache
from fastapi import FastAPI,HTTPException,Request,Response
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT))
from collector.media_store import DIM,routes
os.umask(0o077)
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost'])
prod=Path('/root/autodl-fs/video-library')
states=['待复核','已通过','需返工','已排除']
def check(x,msg='无效参数',code=400):
    if not x:raise HTTPException(code,msg)

@app.middleware('http')
async def guard(req:Request,next):
    if req.method not in ('GET','HEAD'):
        if req.headers.get('x-review')!='1' or req.headers.get('origin','http://'+req.headers['host'])!='http://'+req.headers['host']:
            return Response(status_code=403)
        if int(req.headers.get('content-length','0'))>32000000:return Response(status_code=413)
    r=await next(req)
    r.headers['X-Frame-Options']='DENY'
    r.headers['X-Content-Type-Options']='nosniff'
    r.headers['Cache-Control']='no-store'
    return r

def library(mode):
    check(mode in ('demo','data'))
    if mode=='demo':return HERE/'demo'
    check(prod.parent.is_mount() and (prod/'youtube').is_dir(),'共享存储未挂载',503)
    return prod

def folder(mode,v):
    check(re.fullmatch('[a-zA-Z0-9_-]{11}',v))
    p=library(mode)/'youtube'/v
    for name in ['original.json','original.mp4']:
        f=p/name
        check(f.resolve()==f and f.is_file(),'素材不存在',404)
    return p

def read(p):
    raw=(p/'original.json').read_bytes()
    doc=json.loads(raw)
    check(doc.get('video_id')==p.name and doc.get('fps')==24 and isinstance(doc.get('shots'),list) and doc['shots'],'需要 24 FPS 时间轴格式',422)
    return doc

def paths(r):
    return sorted({k+'/'+t for k,vs in r.get('tags',{}).items() for t in vs})

def tag_prefixes(tags):
    prefixes=set()
    for path in tags:
        prefixes.add(path)
        while '/' in path:
            path=path.rsplit('/',1)[0]
            prefixes.add(path)
    return prefixes

shot_states=['未复核','已确认','需修正','已跳过']

@lru_cache(2048)
def summary(p, stamp):
    d=read(p)
    def terms(*args):return ' '.join(str(x or '') for x in args).casefold()
    head=terms(d.get('title'),d['video_id'])
    general=paths(d)
    shots=[]
    shot_tags=set()
    for i,s in enumerate(d['shots']):
        tags=paths(s)
        shot_tags.update(tags)
        shots.append(dict(n=i,shot_id=s['shot_id'],start=s['start_frame'],end=s['end_frame'],
                          text=terms(s['shot_id'],s.get('caption_zh'),s.get('caption_en'),s.get('review_note'),*tags),
                          tags=tags,shot_state='已跳过' if s.get('excluded') else s.get('shot_status','未复核')))
    video=dict(id=p.name,title=d.get('title') or p.name,duration=d['duration'],status=status(d),shots=len(shots),mtime=stamp/1e9)
    return (video,head,terms(d.get('description'),d.get('review_note'),*general),
            sorted(shot_tags.union(general)),shots,general,sorted(shot_tags))


@app.get('/browse/{mode}')
def browse(mode:str,request:Request,kind:str='videos',q:str='',state:str='',page:int=1):
    from collections import Counter
    check(kind in ('videos','shots') and page>=1 and len(q)<500)
    selected=set(request.query_params.getlist('tag'))
    prefixes=set(request.query_params.getlist('tag_prefix'))|selected.intersection(DIM)
    exact=selected.difference(DIM)
    check(len(exact)+len(prefixes)<=100)
    query=q.casefold().split()
    videos=[];bad=0;total_shots=0;facets=Counter();prefix_counts=Counter()
    size=24
    for p in (library(mode)/'youtube').iterdir():
        if p.name.startswith('.') or not p.is_dir(): continue
        try:
            f=folder(mode,p.name)
            videos.append(summary(f,(f/'original.json').stat().st_mtime_ns))
        except (OSError,ValueError,KeyError,TypeError,HTTPException,AttributeError):bad+=1
    videos.sort(key=lambda x:-x[0]['mtime'])
    matches=0;results=[]
    def matches_tags(tags):
        available=tag_prefixes(tags)
        facets.update(tags)
        prefix_counts.update(available)
        return exact.issubset(tags) and prefixes.issubset(available)

    for video,head,general,tags,rows,video_tags,shot_tags in videos:
        total_shots+=len(rows)
        if kind=='videos':
            if not matches_tags(tags) or (state and state!=video['status']):continue
            if any(t not in head and t not in general and not any(t in s['text'] for s in rows) for t in query):continue
            matches+=1
            if (page-1)*size<matches<=page*size:
                results.append(dict(video,tags=tags,video_tags=video_tags,shot_tags=shot_tags))
        else:
            for s in rows:
                if not matches_tags(s['tags']) or (state and state!=s['shot_state']):continue
                if any(t not in head and t not in s['text'] for t in query):continue
                matches+=1
                if (page-1)*size<matches<=page*size:
                    results.append(dict(video,**{k:v for k,v in s.items() if k!='text'}))
    return dict(items=results,total=matches,count=len(videos),shot_count=total_shots,invalid=bad,
                dim=DIM,states=states,shot_states=shot_states,facets=facets,
                prefix_counts=prefix_counts,size=size)


def status(doc):
    return doc.get('review_status','待复核')

@app.get('/')
def ui():return FileResponse(HERE/'index.html')

@app.get('/api/{mode}')
def listing(mode:str):
    rows=[];bad=0
    for p in (library(mode)/'youtube').iterdir():
        if p.name.startswith('.') or not p.is_dir():continue
        try:
            d=read(folder(mode,p.name))
            tags={t for r in [d]+d['shots'] for ts in r.get('tags',{}).values() for t in ts}
            rows.append(dict(id=p.name,title=d.get('title') or p.name,duration=d['duration'],status=status(d),
                             shots=len(d['shots']),tags=sorted(tags),mtime=(p/'original.json').stat().st_mtime))
        except (OSError,ValueError,KeyError,TypeError,HTTPException):bad+=1
    return dict(items=sorted(rows,key=lambda x:-x['mtime']),invalid=bad,dim=DIM,states=states)

@app.get('/api/{mode}/{v}/video')
def video(mode:str,v:str):
    return FileResponse(folder(mode,v)/'original.mp4',media_type='video/mp4')

thumb_lock=threading.Semaphore(2)
@lru_cache(384)
def thumbnail(path,stamp,frame):
    import av
    with thumb_lock,av.open(str(path),options={'protocol_whitelist':'file'}) as src:
        st=src.streams.video[0]
        st.codec_context.thread_count=1
        check(0<=frame<st.frames)
        src.seek(int(frame/24/st.time_base),stream=st)
        for fr in src.decode(st):
            if float(fr.pts*fr.time_base)*24>=frame-.1:
                im=fr.to_image()
                im.thumbnail((320,180))
                out=io.BytesIO()
                im.save(out,format='JPEG',quality=82)
                return out.getvalue()
    raise HTTPException(404)
@app.get('/api/{mode}/{v}/thumb/{n}')
def thumb(mode:str,v:str,n:int):
    p=folder(mode,v)/'original.mp4'
    return Response(thumbnail(p,p.stat().st_mtime_ns,n),media_type='image/jpeg')

def history(mode,v):return HERE/'history'/mode/v

def payload(mode,v):
    d=read(folder(mode,v))
    return dict(doc=d,history=sorted((p.stem for p in history(mode,v).glob('*.json')),reverse=True)[:40])

@app.get('/api/{mode}/{v}')
def detail(mode:str,v:str):return payload(mode,v)

def text(value,n=20000):
    check(isinstance(value,str) and len(value)<=n,'文本长度超限')
    return value.strip()

def annotate(dest,item):
    raw=item.get('tags',{})
    check(isinstance(raw,dict) and all(k in DIM and isinstance(v,list) and all(isinstance(x,str) for x in v) for k,v in raw.items()),'标签格式不正确')
    try:groups=routes([],raw)
    except ValueError as e:raise HTTPException(400,str(e))
    dest['tags']=groups
    dest['tag_paths']=[k+'/'+v for k,vs in groups.items() for v in vs]
    dest['review_note']=text(item.get('review_note',''))

def edited(old,src):
    d=copy.deepcopy(old)
    for k in ['title','description']:d[k]=text(src.get(k,''))
    annotate(d,src)
    check(src.get('review_status') in states,'请指定复核状态')
    d['review_status']=src['review_status']
    refs={r['shot_id']:r for r in old['shots']}
    rows=[];pos=0
    check(isinstance(src.get('shots'),list) and src['shots'],'至少需要一个镜头')
    for i,s in enumerate(src['shots'],1):
        a,b=s['start_frame'],s['end_frame']
        check(type(a)==type(b)==int and pos==a<b<=d['frame_count'],'镜头必须连续且至少包含一帧')
        r=copy.deepcopy(refs.get(s.get('shot_id'),{}))
        if (a,b)!=(r.get('start_frame'),r.get('end_frame')):
            r.pop('scores',None)
        r.update(shot_id=f'{i:06d}',video_id=d['video_id'],start_frame=a,end_frame=b,start=a/24,end=b/24,duration=(b-a)/24)
        for key in ('caption_zh','caption_en'):
            value=text(s.get(key,''))
            if value!=r.get(key):r['caption_source']='human'
            r[key]=value
        r["shot_status"]=s.get("shot_status","未复核")
        check(r["shot_status"] in shot_states,"镜头状态无效")
        r["excluded"]=s.get("excluded") is True or r["shot_status"]=="已跳过"
        if r["excluded"]:r["shot_status"]="已跳过"
        annotate(r,s)
        rows.append(r);pos=b
    check(pos==d['frame_count'],'最后一个镜头必须覆盖视频结尾')
    d.update(shots=rows,shot_count=len(rows))
    return d

def write_atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(data)
    try:os.replace(tmp.name,path)
    finally:Path(tmp.name).unlink(missing_ok=True)

def encode(d):return json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False).encode()

def persist(mode, changes):
    """One backup per video; prepare all metadata and shared indexes before writing."""
    base=library(mode)/'tags'
    now=datetime.datetime.now(datetime.timezone.utc)
    indexes={}
    documents=[]
    backups=[]
    for p,old,d in changes:
        v=p.name
        rel=f'youtube/{v}/original.mp4'
        def entries(obj):
            data={}
            for r in [obj]+obj['shots']:
                row={'path':rel}
                if 'shot_id' in r:
                    row.update({k:r[k] for k in ['shot_id','start','end','start_frame','end_frame']})
                for tag in paths(r):
                    data.setdefault(tag,[]).append(row)
            return data
        prior,new=entries(old),entries(d)
        for tag in prior.keys()|new.keys():
            if prior.get(tag)==new.get(tag):
                continue
            f=base/(tag+'.jsonl')
            check(f.resolve()==f and f.is_relative_to(base),'标签路径异常')
            remove,rows=indexes.setdefault(f,(set(),[]))
            remove.add(rel)
            rows.extend(new.get(tag,[]))
        raw=(p/'original.json').read_bytes()
        backups.append((history(mode,v)/(now.strftime('%Y-%m-%dT%H-%M-%S-%f')+'.json'),raw))
        documents.append((p/'original.json',raw,encode(d)))
    updates=[]
    for f,(remove,rows) in indexes.items():
        before=f.read_bytes() if f.exists() else None
        keep=[line for line in (before or b'').splitlines() if line.strip() and json.loads(line)['path'] not in remove]
        keep.extend(json.dumps(r,ensure_ascii=False).encode() for r in rows)
        updates.append((f,before,b''.join(x+b'\n' for x in keep)))
    done=[]
    try:
        for path,data in backups:
            write_atomic(path,data)
        for path,prev,data in updates+documents:
            write_atomic(path,data)
            done.append((path,prev))
    except Exception:
        for path,prev in reversed(done):
            if prev is None:path.unlink(missing_ok=True)
            else:write_atomic(path,prev)
        raise
    summary.cache_clear()


def validated_tags(values):
    check(isinstance(values,list),'标签格式应为列表')
    out={}
    for t in values:
        dim,sep,label=text(t,500).partition('/')
        check(dim in DIM and sep and label and '视频质量' not in label.split('/'),'标签路径无效')
        check(all(a.strip()==a for a in label.split('/')),'标签名称前后不能包含空格')
        out.setdefault(dim,[]).append(label)
    try:return routes([],out)
    except ValueError as e:raise HTTPException(400,str(e))


@app.put('/batch/{mode}')
def batch(mode:str,req:dict):
    chosen=req.get('shots')
    check(isinstance(chosen,list) and chosen,'请选择镜头')
    state=req.get('state','')
    check(not state or state in shot_states,'镜头复核状态无效')
    add=validated_tags(req.get('add',[]))
    remove=validated_tags(req.get('remove',[]))
    check(state or add or remove,'请选择要修改的内容')
    for k,vs in add.items():
        check(not set(vs).intersection(remove.get(k,[])),'同一标签不能同时添加和移除')
    groups={}
    for item in chosen:
        check(isinstance(item,dict))
        vid=item.get('id')
        sid=item.get('shot_id')
        check(isinstance(vid,str) and isinstance(sid,str) and sid.isdigit())
        check(type(item.get('start')) is int and type(item.get('end')) is int)
        group=groups.setdefault(vid,{})
        check(sid not in group,'镜头选择重复')
        group[sid]=(item['start'],item['end'])
    with (ROOT/'tmp/gpu.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise HTTPException(423,'采集程序正在写入，请稍后重试')
        changes=[]
        count=0
        for vid,selected in groups.items():
            p=folder(mode,vid)
            old=read(p)
            d=copy.deepcopy(old)
            found=set()
            for s in d['shots']:
                sid=s['shot_id']
                if sid not in selected:continue
                check(sid not in found and (s['start_frame'],s['end_frame'])==selected[sid],
                      '镜头边界已变化，请刷新后重新选择',409)
                found.add(sid)
                original=copy.deepcopy(s)
                tags=copy.deepcopy(s.get('tags',{}))
                for k,values in remove.items():
                    if k not in tags:continue
                    tags[k]=[v for v in tags[k] if v not in values]
                    if not tags[k]:del tags[k]
                for k,values in add.items():
                    tags[k]=list(dict.fromkeys(tags.get(k,[])+values))
                if tags!=s.get('tags',{}):
                    s['tags']=tags
                    s['tag_paths']=paths(s)
                if state:
                    s['shot_status']=state
                    s['excluded']=state=='已跳过'
                if s!=original:count+=1
            check(found==set(selected),'有镜头已拆分或合并，请刷新后重新选择',409)
            if d!=old:changes.append((p,old,d))
        if changes:
            try:persist(mode,changes)
            except (ValueError,OSError,KeyError) as err:
                raise HTTPException(500,'保存失败，请检查文件和标签索引') from err
    return {'changed':count,'videos':len(changes),'selected':len(chosen)}


def save(mode,v,req):
    p=folder(mode,v)
    with (ROOT/'tmp/gpu.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise HTTPException(423,'采集程序正在写入，请稍后再保存')
        old=read(p)
        if 'restore' in req:
            name=text(req['restore'])
            check(re.fullmatch(r'[0-9T-]+',name))
            f=history(mode,v)/(name+'.json')
            check(f.is_file(),'找不到该版本')
            d=json.loads(f.read_bytes())
            check(d.get('sha256')==old.get('sha256'),'素材已更换，无法还原')
        else:
            d=edited(old,req['doc'])
        d['reviewed_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        persist(mode,[(p,old,d)])
        return payload(mode,v)
@app.put('/api/{mode}/{v}')
def update(mode:str,v:str,req:dict):
    try:return save(mode,v,req)
    except (ValueError,TypeError,KeyError,AttributeError):raise HTTPException(400,'无法保存，请检查标签、镜头与元数据格式')

if __name__=='__main__':
    uvicorn.run(app,host='127.0.0.1',port=18760,proxy_headers=False,access_log=False)
