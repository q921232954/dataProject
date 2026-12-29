import sys,tempfile,subprocess,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from collector import media_store as m
with tempfile.TemporaryDirectory() as td:
 for codec,ext in [('libx264','mp4'),('libx265','mp4'),('libvpx-vp9','webm'),('libaom-av1','mp4')]:
  src=Path(td)/('test.'+ext)
  out=Path(td)/(codec+'.mp4')
  subprocess.run(['bin/ffmpeg','-y','-v','error','-f','lavfi','-i','color=size=960x540:rate=24','-frames:v','6','-c:v',codec,'-threads','2',str(src)],stderr=subprocess.PIPE,check=True)
  before=hashlib.sha256(src.read_bytes()).hexdigest()
  print(m.inspect_input(src))
  result=m.normalize('bin/ffmpeg',src,out)
  assert result['transcoded']==(codec!='libx264')
  assert (before==hashlib.sha256(out.read_bytes()).hexdigest())==(codec=='libx264')
  print(codec,result)
