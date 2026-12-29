import os,sys,json,socketserver,time,traceback
from pathlib import Path
import stage
name=sys.argv[1]
model=stage.NAMES[name]
d=stage.ROOT/'weights'/model
if name=='shot':
 import omnishotcut
 engine=omnishotcut.load(str(d/'OmniShotCut_ckpt.pth'))
 def infer(path):
  a,b,c=engine.inference(str(path),mode='default')
  return dict(frame_ranges=a,intra_labels=b,inter_labels=c)
else:
 predict=stage.load_asr(name,'vllm',d,metrics=True)
 from prometheus_client import Counter,Gauge,start_http_server
 audio=Counter('asr_audio_seconds','Successfully transcribed audio in seconds')
 elapsed=Counter('asr_processing_seconds','Worker wall time for successful recordings')
 files=Counter('asr_recordings','Successfully transcribed recordings')
 recent=Gauge('asr_last_audio_seconds','Most recent recording duration')
 rtf=Gauge('asr_last_rtf','Most recent worker time divided by audio duration')
 recent.set(float('nan'))
 rtf.set(float('nan'))
 start_http_server({'qwen':19101,'whisper':19102}[name],addr='127.0.0.1')
 def infer(path):
  start=time.monotonic()
  result=stage.transcribe(path,predict)
  seconds=time.monotonic()-start
  duration=result['segments'][-1]['end_s']
  audio.inc(duration)
  elapsed.inc(seconds)
  files.inc()
  recent.set(duration)
  rtf.set(seconds/duration)
  return result
class Handler(socketserver.StreamRequestHandler):
 def handle(self):
  req=self.rfile.readline(200).strip().decode()
  if not req:return
  try:
   if req=='ping': result={'ready':True}
   else:
    import re
    assert re.fullmatch('[a-z0-9_]{8,32}',req)
    t=time.monotonic()
    result=infer(stage.ROOT/'live'/req/('clip.mp4' if name=='shot' else 'clip.wav'))
    result.update(model=model,backend='pytorch' if name=='shot' else 'vllm',inference_s=round(time.monotonic()-t,3))
   data=json.dumps(result,ensure_ascii=False).encode()
  except Exception:
   traceback.print_exc()
   data=b'{"error":"inference failed"}'
  self.wfile.write(data+b'\n')
sock='live/'+name+'.sock'
Path(sock).unlink(missing_ok=True)
with socketserver.UnixStreamServer(sock,Handler) as srv:
 print('READY',name,flush=True)
 srv.serve_forever()
