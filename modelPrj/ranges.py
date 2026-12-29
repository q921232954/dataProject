import subprocess as sp,os,hashlib,pathlib,json,concurrent.futures,time
P=pathlib.Path
def part(x):
    url,dst,start,end=x
    piece=P(str(dst)+'.%011d'%start)
    if piece.exists() and piece.stat().st_size==end-start+1:return piece
    for _ in range(4):
        r=sp.run(['curl','-sSfL','-r',f'{start}-{end}','--max-time','180','--connect-timeout','12',url,'-o',str(piece)])
        if r.returncode==0 and piece.stat().st_size==end-start+1:return piece
        time.sleep(3)
    raise RuntimeError(piece)
def run(url,dst,size,sha,n=12):
    if dst.exists():return
    step=min(64*1024**2,max(4*1024**2,(size+n-1)//n))
    seqlist=[(url,dst,s,min(s+step,size)-1) for s in range(0,size,step)]
    print('START',dst,size,flush=True)
    h=hashlib.sha256()
    with concurrent.futures.ThreadPoolExecutor(n) as pool,open(str(dst)+'.merging','wb') as out:
        for p in pool.map(part,seqlist):
            b=p.read_bytes()
            out.write(b);h.update(b);p.unlink()
    assert h.hexdigest()==sha,(dst,h.hexdigest(),sha)
    os.replace(str(dst)+'.merging',dst)
    print('Verified',dst,flush=True)
if __name__=='__main__':
    for repo in ['openai-mirror/whisper-large-v3','Qwen/Qwen3-ASR-1.7B']:
        m=repo.split('/')[-1]
        for x in json.load(open(f'tmp/{m}.tree')):
            f=x['path']
            if not f.endswith('.safetensors') or 'fp32' in f:continue
            url='https://www.modelscope.cn/models/'+repo+'/resolve/master/'+f
            run(url,P('weights')/m/f,x['size'],x['lfs']['oid'],12)
