from pathlib import Path
import shutil,time
backup=Path('live')/('before-metrics-'+str(int(time.time())))
backup.mkdir()
print(backup)
def change(file,pairs):
 p=Path(file)
 shutil.copy2(p,backup/p.name)
 s=p.read_text()
 for a,b in pairs:
  assert s.count(a)==1,a
  s=s.replace(a,b)
 if file.endswith('.py'):compile(s,file,'exec')
 tmp=p.with_suffix('.new')
 tmp.write_text(s)
 shutil.copymode(p,tmp)
 tmp.replace(p)
change('stage.py',[('def load_asr(stage, backend, model_dir):','def load_asr(stage, backend, model_dir, *, metrics=False):'),('engine = LLM(**settings)','engine = LLM(disable_log_stats=not metrics, **settings)')])
change('live/worker.py',[(""" predict=stage.load_asr(name,'vllm',d)
 def infer(path): return stage.transcribe(path,predict)""",""" predict=stage.load_asr(name,'vllm',d,metrics=True)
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
  return result""")])
change('live/prom.yml',[('  - job_name: media','''  - job_name: vllm
    scrape_interval: 2s
    scrape_timeout: 1s
    static_configs:
      - targets: ["127.0.0.1:19101"]
        labels: {model: qwen}
      - targets: ["127.0.0.1:19102"]
        labels: {model: whisper}
  - job_name: media''')])
