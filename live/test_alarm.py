from alarm_lib import *
p='live/provision/alerting/self-test.yaml'
uid='media-auto-selftest'
r=rule(uid,'TEST - automatic recovery',f'vector(time() < bool {int(time.time())+50})',1,'15s','test','media-live',1,'Synthetic validation')
save(p,dict(apiVersion=1,groups=[group('Self-test',[r])]))
reload()
try:
 for i in range(17):
  time.sleep(5)
  for g in get('prometheus/grafana/api/v1/rules')['data']['groups']:
   if g['name']=='Self-test':
    t=g['rules'][0]
    print(i,t['state'],t['health'],t.get('lastError','')[:180])
finally:
 save(p,dict(apiVersion=1,deleteRules=[dict(orgId=1,uid=uid)]))
 reload()
 pathlib.Path(p).unlink()
