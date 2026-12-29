import json
panels=[]
def panel(title,expr,unit='short',legend='{{model}}',stat=False):
 i=len(panels)
 y,x=divmod(i-4,2)
 panels.append(dict(id=i+1,title=title,type='stat' if stat else 'timeseries',datasource=dict(type='prometheus',uid='media'),
 gridPos=dict(x=6*i,y=0,w=6,h=4) if stat else dict(x=x*12,y=4+y*8,w=12,h=8),
 targets=[dict(refId='A',expr=expr,legendFormat=legend,instant=stat,range=not stat)],
 fieldConfig=dict(defaults=dict(unit=unit,min=0),overrides=[]),options=dict(colorMode='value',graphMode='none',reduceOptions=dict(calcs=['lastNotNull'],values=False)) if stat else {}))
for title,expr,unit in [('Ready / 3','sum(media_ready)','short'),('In flight','sum(media_busy)','short'),('GPU load','media_gpu_percent','percent'),('GPU temperature','media_gpu_celsius','celsius')]:panel(title,expr,unit,title,True)
panel('Worker availability','media_ready')
panel('Requests / minute','sum by(model)(rate(media_requests_total[1m])) * 60')
panel('Mean latency / 5 min','rate(media_duration_seconds_sum[5m]) / rate(media_duration_seconds_count[5m])','s')
panel('Failure rate / 5 min','100 * rate(media_requests_total{status="error"}[5m]) / clamp_min(sum by(model)(rate(media_requests_total[5m])),0.000001) on(model)' .replace(' / clamp',' / on(model) clamp').removesuffix(' on(model)'),'percent')
panel('GPU memory','{__name__=~"media_gpu_(total_)?mib"}','mbytes','{{__name__}}')
panel('Host and GPU utilization','{__name__=~"media_(cpu|ram|disk|gpu)_percent"}','percent','{{__name__}}')
panel('Requests since API start','media_requests_total','short','{{model}} / {{status}}')
panel('P95 latency / 5 min','histogram_quantile(0.95,sum by(le,model)(rate(media_duration_seconds_bucket[5m])))','s')
json.dump(dict(uid='media-live',title='Media inference | RTX 3090',schemaVersion=39,refresh='5s',time={'from':'now-15m','to':'now'},panels=panels),open('live/boards/media.json','w'))
