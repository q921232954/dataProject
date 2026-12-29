import asyncio,os,subprocess,json,tempfile,secrets,time,threading,shutil
from pathlib import Path
import psutil,uvicorn
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import JSONResponse
from prometheus_client import Counter,Histogram,Gauge,start_http_server
D=Path(__file__).parent.resolve()
key='Bearer '+(D/'key').read_text().strip()
names=dict(qwen='Qwen3-ASR-1.7B',whisper='whisper-large-v3',shot='OmniShotCut_v1.5')
locks={n:asyncio.Lock() for n in names}
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
count=Counter('media_requests','Recognition requests',['model','status'])
lat=Histogram('media_duration_seconds','Request duration',['model'],buckets=(.1,.25,.5,1,2,5,10,20,30,60,120,300,600))
ready=Gauge('media_ready','Worker responding or serving',['model'])
busy=Gauge('media_busy','Active request',['model'])
gpu=[Gauge('media_'+x,x) for x in ['gpu_percent','gpu_mib','gpu_total_mib','gpu_celsius','cpu_percent','ram_percent','disk_percent']]
for n in names:
 for status in ['ok','error']:count.labels(n,status)
 lat.labels(n)
 busy.labels(n)
async def call(n,msg,timeout):
 async with asyncio.timeout(timeout):
  r,w=await asyncio.open_unix_connection(str(D/(n+'.sock')),limit=8388608)
  try:
   w.write((msg+'\n').encode())
   await w.drain()
   return json.loads(await r.readline())
  finally:w.close()
async def health(n):
 if locks[n].locked():return ready.labels(n)._value.get()
 try:return int((await call(n,'ping',1)).get('ready',False))
 except Exception:return 0
async def monitor():
 while True:
  for n in names:ready.labels(n).set(await health(n))
  await asyncio.sleep(5)
def collect():
 while True:
  try:
   data=subprocess.check_output(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu','--format=csv,noheader,nounits'],timeout=4).decode().strip().split(',')
   for g,v in zip(gpu,data+[psutil.cpu_percent(),psutil.virtual_memory().percent,psutil.disk_usage(D).percent]):g.set(float(v))
  except Exception:
   for g in gpu:g.set(float('nan'))
  time.sleep(5)
@app.on_event('startup')
async def start():
 start_http_server(19100,addr='127.0.0.1')
 threading.Thread(target=collect,daemon=True).start()
 app.monitor=asyncio.create_task(monitor())
@app.middleware('http')
async def auth(req:Request,next_handler):
 if not secrets.compare_digest(req.headers.get('authorization','').encode(),key.encode()):return JSONResponse({'error':'unauthorized'},401)
 if req.method=='POST':
  length=req.headers.get('content-length','')
  if not length.isdigit():return JSONResponse({'error':'Content-Length required'},411)
  if int(length)>100*1024**2:return JSONResponse({'error':'100 MiB max'},413)
 return await next_handler(req)
@app.get('/v1/models')
@app.get('/health')
async def models():
 return dict(object='list',data=[dict(id=v,alias=n,backend='pytorch' if n=='shot' else 'vllm',ready=bool(await health(n)),busy=locks[n].locked()) for n,v in names.items()])
def decode(f,path,video):
 opts=['-an','-vf','scale=640:360:force_original_aspect_ratio=decrease:force_divisible_by=2','-c:v','libx264','-preset','ultrafast','-fps_mode','passthrough'] if video else ['-vn','-ar','16000','-ac','1']
 with tempfile.TemporaryFile() as src:
  shutil.copyfileobj(f,src)
  src.seek(0)
  cmd=['bin/ffmpeg','-nostdin','-v','error','-protocol_whitelist','fd,pipe','-format_whitelist','wav,mp3,flac,ogg,aac,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi','-threads','3','-i','fd:','-t','301' if video else '1801',*opts,str(path)]
  subprocess.run(cmd,stdin=src,check=True,timeout=90,stderr=subprocess.DEVNULL)
 if video:
  import av
  with av.open(str(path)) as c:
   if not c.duration or c.duration>300*av.time_base:raise HTTPException(422,'video limit 300s')
 elif path.stat().st_size>1800*32000+200:raise HTTPException(422,'audio limit 1800s')
@app.post('/v1/audio/transcriptions')
@app.post('/v1/video/shots')
async def recognize(request:Request):
 video=request.url.path.endswith('shots')
 async with request.form(max_files=1,max_fields=5) as form:
  model=form.get('model','shot' if video else 'qwen')
  n=next((k for k,v in names.items() if model in (v,k)),None)
  f=form.get('file')
  if not n or (n=='shot')!=video or not hasattr(f,'file'):raise HTTPException(400,'check model and file')
  status='error'
  t=time.monotonic()
  try:
   if locks[n].locked():raise HTTPException(429,'model busy')
   async with locks[n]:
    with busy.labels(n).track_inprogress(),tempfile.TemporaryDirectory(dir=D,prefix='job_') as tmp:
     path=Path(tmp)/('clip.mp4' if video else 'clip.wav')
     await asyncio.to_thread(decode,f.file,path,video)
     result=await call(n,path.parent.name,600)
     if 'error' in result:raise HTTPException(502,'model failed')
     status='ok'
     return result
  except subprocess.CalledProcessError:raise HTTPException(422,'invalid or unsupported media')
  except (TimeoutError,subprocess.TimeoutExpired):raise HTTPException(504,'timeout')
  except (OSError,ValueError):raise HTTPException(503,'worker unavailable or invalid media')
  finally:
   count.labels(n,status).inc()
   lat.labels(n).observe(time.monotonic()-t)
uvicorn.run(app,host='0.0.0.0',port=6006,access_log=False,limit_concurrency=12,proxy_headers=False)
