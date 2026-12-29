from alarm_lib import *
from copy import deepcopy
def read(n):
 return json.loads(pathlib.Path('live/backup-alerts/'+n+'.json').read_text())
media=read('media')
v=read('vllm')
def panel(b,i):return next(p for p in b['panels'] if p['id']==i)
def add(i,title,expr):
 p=deepcopy(panel(media,8))
 p.update(id=i,title=title,gridPos=dict(x=(i-13)%2*12,y=36+(i-13)//2*8,w=12,h=8))
 p['targets'][0].update(expr=expr,legendFormat=title)
 media['panels'].append(p)
add(13,'GPU \u663e\u5b58\u4f7f\u7528\u7387','100 * media_gpu_mib / media_gpu_total_mib')
add(14,'CPU \u4f7f\u7528\u7387','media_cpu_percent')
add(15,'\u5185\u5b58\u4f7f\u7528\u7387','media_ram_percent')
add(16,'\u6570\u636e\u76d8\u4f7f\u7528\u7387','media_disk_percent')
def color(p,steps):
 d=p['fieldConfig']['defaults']
 d['thresholds']=dict(mode='absolute',steps=[dict(color=c,value=x) for c,x in steps])
 d['color']=dict(mode='thresholds')
 if p['type']=='timeseries':
  d.setdefault('custom',{}).update(thresholdsStyle=dict(mode='dashed'))
 else:p['options']['colorMode']='background'
def high(p,w,c):
 color(p,[('green',None),('yellow',w),('red',c)])
for b,i,n in [(media,1,3),(media,5,1),(v,1,2)]:
 color(panel(b,i),[('red',None),('green',n)])
high(panel(v,3),.5,1)
panel(v,3)['description']+=' \u5355\u6b21\u503c\u53ea\u4f5c\u63d0\u793a\uff0c\u544a\u8b66\u4f7f\u7528 5 \u5206\u949f\u52a0\u6743 RTF\u3002'
for b,other in [(media,v),(v,media)]:
 if b==media:b['links']=[dict(type='link',title=other['title'],url='/d/'+other['uid'],keepTime=True)]
 b['links'].append(dict(type='link',title='\u81ea\u52a8\u544a\u8b66\u89c4\u5219',url='/alerting/list'))
rules=[]
def observed(metric):
 return f'((max_over_time({metric}[5m]) - min_over_time({metric}[5m])) unless (resets({metric}[5m]) > 0))'
def pair(b,i,code,title,w,c,dur,metric=None,mincount=0):
 p=panel(b,i)
 high(p,w,c)
 q=p['targets'][0]['expr']
 text=f'{title} \u2265 {w} \u8b66\u544a\uff0c\u2265 {c} \u4e25\u91cd\uff0c\u6301\u7eed {dur}\u3002'
 if metric:
  sample=observed(metric)
  if code=='api-error':sample=f'sum by(model) ({sample})'
  q=f'(({q}) and on(model) ({sample} >= {mincount})) or on(model) (0 * up{{job="vllm"}})' if b==v else f'(({q}) and on(model) ({sample} >= {mincount})) or on(model) (0 * media_ready)'
  text+=f' \u6bcf\u4e2a\u6a21\u578b\u6700\u8fd1 5 \u5206\u949f\u81f3\u5c11 {mincount} \u4e2a\u6709\u6548\u6837\u672c\u3002'
 p['description']=(p.get('description','')+' '+text).strip()
 for level,limit in [('warning',w),('critical',c)]:
  r=rule('media-'+code+'-'+level,title+' \u00b7 '+level,q,limit,dur,level,b['uid'],i,text)
  if not metric and b==media:r['annotations']['summary']=r['title']
  rules.append(r)
pair(media,13,'gpu-mem','GPU \u663e\u5b58\u4f7f\u7528\u7387 (%)',85,95,'2m')
pair(media,4,'gpu-temp','GPU \u6e29\u5ea6 (\u00b0C)',80,85,'2m')
pair(media,14,'cpu','CPU \u4f7f\u7528\u7387 (%)',80,95,'5m')
pair(media,15,'ram','\u5185\u5b58\u4f7f\u7528\u7387 (%)',80,90,'5m')
pair(media,16,'disk','\u6570\u636e\u76d8\u4f7f\u7528\u7387 (%)',80,90,'5m')
pair(media,8,'api-error','API \u9519\u8bef\u7387 (%)',1,5,'2m','media_requests_total',20)
pair(v,17,'kv','KV \u7f13\u5b58\u5360\u7528\u6bd4\u4f8b',.8,.95,'2m')
pair(v,7,'rtf','\u52a0\u6743 RTF',.5,1,'2m','asr_recordings_total',5)
pair(v,11,'ttft','\u5e73\u5747 TTFT (\u79d2)',1,3,'2m','vllm:time_to_first_token_seconds_count',10)
pair(v,12,'tpot','\u5e73\u5747 TPOT (\u79d2)',.05,.1,'2m','vllm:request_time_per_output_token_seconds_count',10)
offline='min by(model) (media_ready) or '+ ' or '.join('label_replace(vector(0),"model","'+n+'","","")' for n in ['qwen','whisper','shot'])
for level,dur in [('warning','15s'),('critical','60s')]:
 rules.append(rule('media-offline-'+level,'\u6a21\u578b\u79bb\u7ebf \u00b7 '+level,offline,1,dur,level,'media-live',5,'\u6a21\u578b\u6301\u7eed\u79bb\u7ebf '+dur+'\uff0c\u68c0\u67e5\u5bf9\u5e94\u8fdb\u7a0b\u548c API \u91c7\u96c6\u7aef\u3002','<'))
panel(media,5)['description']='0 \u8868\u793a\u79bb\u7ebf\uff0c\u6301\u7eed 15 \u79d2\u8b66\u544a\uff0c60 \u79d2\u4e25\u91cd\u3002'
r=rule('media-scrape-down','\u76d1\u63a7\u91c7\u96c6\u7aef\u4e0d\u53ef\u8fbe','up{job=~"media|vllm"}',1,'60s','critical','vllm-asr',1,'\u6301\u7eed 60 \u79d2\u65e0\u6cd5\u6293\u53d6\u6307\u6807\uff0c\u68c0\u67e5\u91c7\u96c6\u7aef\u548c Prometheus\u3002','<')
r['annotations']['summary']='\u91c7\u96c6\u5f02\u5e38 {{ $labels.instance }}'
r['noDataState']='Alerting'
rules.append(r)
for r in rules[::2]:
 values=prom(r['data'][0]['model']['expr'])
 print(r['uid'],[x['value'][1] for x in values])
 assert values
for b,name in [(media,'media'),(v,'vllm')]:
 save('live/boards/'+name+'.json',b)
save('live/provision/alerting/media.yaml',dict(apiVersion=1,groups=[group('Media health',rules)]))
reload('dashboards')
reload()
