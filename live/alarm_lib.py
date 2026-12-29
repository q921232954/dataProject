from greq import *
def rule(uid,title,expr,limit,duration,severity,board,panel,description,op='>='):
 def query(ref,ds,model):
  return dict(refId=ref,relativeTimeRange={'from':600 if ref=='A' else 0,'to':0},datasourceUid=ds,model=dict(refId=ref,intervalMs=1000,maxDataPoints=43200,**model))
 a=query('A','media',dict(expr=expr,instant=True,range=False,datasource=dict(type='prometheus',uid='media')))
 b=query('B','__expr__',dict(type='math',expression=f'$A {op} {limit}',datasource=dict(type='__expr__',uid='__expr__')))
 return dict(uid=uid,title=title,condition='B',data=[a,b],noDataState='OK',execErrState='Error',**{'for':duration},labels=dict(severity=severity,service='media-asr'),annotations=dict(__dashboardUid__=board,__panelId__=str(panel),summary=title+' {{ $labels.model }}',description=description+' | {{ $values.A.Value }}'))
def group(name,rules):
 return dict(orgId=1,name=name,folder='Media alerts',interval='10s',rules=rules)
def save(path,obj):
 p=pathlib.Path(path)
 t=p.with_suffix('.pending')
 t.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
 t.replace(p)
def status():
 for g in get('prometheus/grafana/api/v1/rules')['data']['groups']:
  print(g['name'],len(g['rules']),[(r['name'],r['state'],r['health'],r.get('lastError','')[:100]) for r in g['rules'] if r['health']!='ok' or r['state']!='inactive'][:4])
if __name__=='__main__':
 status()
