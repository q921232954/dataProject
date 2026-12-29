import json
from pathlib import Path
panels=[]
def panel(title,q,unit='short',desc='',stat=False):
 i=len(panels)
 pos=dict(x=i*6,y=0,w=6,h=5) if stat else dict(x=(i%2)*12,y=5+(i-4)//2*8,w=12,h=8)
 options=dict(colorMode='value',graphMode='none',reduceOptions=dict(calcs=['lastNotNull'],values=False)) if stat else dict(legend=dict(displayMode='table',placement='bottom',calcs=['lastNotNull']),tooltip=dict(mode='multi'))
 panels.append(dict(id=i+1,title=title,description=desc,type='stat' if stat else 'timeseries',datasource=dict(type='prometheus',uid='media'),gridPos=pos,options=options,
 fieldConfig=dict(defaults=dict(unit=unit,min=0,noValue='\u6682\u65e0\u6837\u672c',color=dict(mode='palette-classic')),overrides=[]),
 targets=[dict(refId='A',expr=q,legendFormat='{{model}}',instant=stat,range=not stat)]))
panel('\u5f15\u64ce\u91c7\u96c6\u5728\u7ebf\u6570 / 2','sum(up{job="vllm"})',stat=True)
panel('\u6700\u8fd1\u4e00\u6b21\u97f3\u9891\u65f6\u957f','asr_last_audio_seconds','s',stat=True)
panel('\u6700\u8fd1\u4e00\u6b21 RTF','asr_last_rtf','short','\u5de5\u4f5c\u8fdb\u7a0b\u8017\u65f6\u9664\u4ee5\u97f3\u9891\u65f6\u957f\uff0c\u8d8a\u5c0f\u8d8a\u5feb\u3002\u5305\u542b\u5206\u6bb5\u4e0e\u89e3\u7801\uff0c\u4e0d\u542b\u4e0a\u4f20\u548c\u63a5\u53e3\u8f6c\u7801\u3002',True)
panel('\u8fd1 1 \u5c0f\u65f6\u5904\u7406\u91cf \u00b7 \u5206\u949f','increase(asr_audio_seconds_total[1h])/60','short','\u6309\u6a21\u578b\u7edf\u8ba1\u6210\u529f\u5904\u7406\u7684\u97f3\u9891\u5206\u949f\u6570\uff0c\u4f7f\u7528 Prometheus \u6eda\u52a8\u7a97\u53e3\u4f30\u7b97\u3002',True)
panel('\u7d2f\u8ba1\u97f3\u9891\u65f6\u957f \u00b7 \u81ea\u8fdb\u7a0b\u542f\u52a8','asr_audio_seconds_total','s')
panel('\u5904\u7406\u91cf \u00b7 \u6eda\u52a8 1 \u5c0f\u65f6\uff08\u97f3\u9891\u5206\u949f\uff09','increase(asr_audio_seconds_total[1h])/60')
panel('\u52a0\u6743 RTF \u00b7 \u8fd1 5 \u5206\u949f','rate(asr_processing_seconds_total[5m])/rate(asr_audio_seconds_total[5m])','short','\u6210\u529f\u5904\u7406\u603b\u8017\u65f6\u9664\u4ee5\u97f3\u9891\u603b\u65f6\u957f\u3002\u7a7a\u95f2\u65f6\u65e0\u6837\u672c\u3002')
panel('\u5e73\u5747\u97f3\u9891\u65f6\u957f \u00b7 \u8fd1 5 \u5206\u949f','rate(asr_audio_seconds_total[5m])/rate(asr_recordings_total[5m])','s')
panel('\u8f93\u5165\u541e\u5410 \u00b7 Token/s','rate(vllm:prompt_tokens_total[1m])','short','Whisper \u7684\u8f93\u5165 Token \u4ec5\u8986\u76d6\u89e3\u7801\u5668\u63d0\u793a\uff0c\u4e0d\u80fd\u8868\u793a\u97f3\u9891\u7f16\u7801\u91cf\u3002')
panel('\u8f93\u51fa\u541e\u5410 \u00b7 Token/s','rate(vllm:generation_tokens_total[1m])')
def mean(title,key):
 m='vllm:'+key+'_seconds'
 panel(title+' \u00b7 \u8fd1 5 \u5206\u949f\u5747\u503c',f'rate({m}_sum[5m])/rate({m}_count[5m])','s','\u6309\u5f15\u64ce\u8bf7\u6c42\u5206\u6bb5\u7edf\u8ba1\u3002\u957f\u97f3\u9891\u6bcf 25 \u79d2\u5207\u5206\u4e00\u6b21\u3002')
mean('\u9996 Token \u5ef6\u8fdf TTFT','time_to_first_token')
mean('\u6bcf\u8f93\u51fa Token \u8017\u65f6 TPOT','request_time_per_output_token')
mean('\u5f15\u64ce\u5206\u6bb5\u5ef6\u8fdf','e2e_request_latency')
mean('\u8c03\u5ea6\u6392\u961f\u65f6\u95f4','request_queue_time')
panel('\u6267\u884c\u4e2d\u8bf7\u6c42','vllm:num_requests_running')
panel('\u7b49\u5f85\u8bf7\u6c42','vllm:num_requests_waiting')
panel('KV \u7f13\u5b58\u5360\u7528','vllm:kv_cache_usage_perc','percentunit','\u91c7\u96c6\u95f4\u9694 2 \u79d2\uff0c\u77ed\u4efb\u52a1\u53ef\u80fd\u5728\u4e24\u6b21\u91c7\u6837\u4e4b\u95f4\u5b8c\u6210\u3002')
panel('\u7d2f\u8ba1\u8f93\u51fa Token','vllm:generation_tokens_total')
panel('\u7d2f\u8ba1\u6210\u529f\u5f55\u97f3\u6570','asr_recordings_total')
panel('\u7d2f\u8ba1\u5f15\u64ce\u5206\u6bb5\u6570','sum by(model)(vllm:request_success_total)')
board=dict(uid='vllm-asr',title='vLLM | \u8bed\u97f3\u8bc6\u522b\u6027\u80fd',tags=['vLLM','ASR'],schemaVersion=39,refresh='5s',time={'from':'now-30m','to':'now'},panels=panels,links=[dict(type='link',title='\u539f\u6709\u76d1\u63a7\u603b\u89c8',url='/d/media-live',keepTime=True)])
dest=Path('live/boards/vllm.json')
tmp=Path('live/board.tmp')
tmp.write_text(json.dumps(board))
tmp.replace(dest)
