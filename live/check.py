import requests,json
from pathlib import Path
s=requests.Session()
s.auth=('admin',Path('live/pass').read_text().strip())
base='http://127.0.0.1:6008/api/'
r=s.get(base+'dashboards/uid/media-live')
print('board',r.status_code)
for p in r.json()['dashboard']['panels']:
 q=p['targets'][0]['expr']
 res=s.get(base+'datasources/proxy/uid/media/api/v1/query',params={'query':q})
 print(p['title'],res.status_code,[x['value'][1] for x in res.json().get('data',{}).get('result',[])],res.json().get('error',''))
