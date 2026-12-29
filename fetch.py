import json,hashlib,subprocess,concurrent.futures,pathlib,time
repos=['uva-cv-lab/OmniShotCut_v1.5','Qwen/Qwen3-ASR-1.7B','openai/whisper-large-v3']
def download(entry):
    repo,x=entry
    name=x['path']
    file=pathlib.Path('weights')/repo.split('/')[-1]/name
    file.parent.mkdir(exist_ok=True)
    if file.exists(): return
    tmp=file.with_suffix(file.suffix+'.part')
    print('START',name,flush=True)
    for rev in ['main',json.load(open('metadata/'+repo.split('/')[-1]+'.json'))['sha']]:
        u='https://hf-mirror.com/'+repo+'/resolve/'+rev+'/'+name
        p=subprocess.run(['curl','--retry','2','-C','-','-fsSL','--speed-time','45','--speed-limit','200','--connect-timeout','10',u,'-o',str(tmp)])
        if tmp.exists() and tmp.stat().st_size==x['size']:
            if 'lfs' in x:
                with tmp.open('rb') as f:
                    assert hashlib.file_digest(f,'sha256').hexdigest()==x['lfs']['oid'],name
            tmp.replace(file)
            print('OK',name,flush=True)
            return
    print('FAILED',name,flush=True)
items=[(r,x) for r in repos for x in json.load(open('metadata/'+r.split('/')[-1]+'.tree')) if x['path'].endswith(('.json','.pth','.safetensors','.txt')) and '.fp32' not in x['path']]
with concurrent.futures.ThreadPoolExecutor(7) as pool:
    list(pool.map(download,sorted(items,key=lambda item:-item[1]['size'])))
