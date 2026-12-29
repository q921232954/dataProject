import requests,json,pathlib,time
s=requests.Session()
s.auth=('admin',pathlib.Path('live/pass').read_text().strip())
base='http://127.0.0.1:6008/api/'
def get(path):
 r=s.get(base+path,timeout=10)
 r.raise_for_status()
 return r.json()
def prom(expr):
 r=s.get('http://127.0.0.1:19090/api/v1/query',params={'query':expr},timeout=8)
 assert r.ok,r.text
 return r.json()['data']['result']
def reload(kind='alerting'):
 r=s.post(base+'admin/provisioning/'+kind+'/reload',timeout=20)
 print(r.status_code,r.text[:450])
 r.raise_for_status()
