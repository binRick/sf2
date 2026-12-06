"""Common facts-only local LLM transport. No strategy fallback or reply repair."""
import json
from pathlib import Path
import sys
import urllib.request

BUTTONS = ['up','down','left','right','LP','MP','HP','LK','MK','HK']
DIRECTIONS={'N':[], 'U':['up'], 'D':['down'], 'L':['left'], 'R':['right'], 'UL':['up','left'], 'UR':['up','right'], 'DL':['down','left'], 'DR':['down','right']}

def schema(decision):
    return {'type':'object','properties':{
        'decision':{'type':'integer','enum':[decision]},
        'steps':{'type':'array','minItems':6,'maxItems':6,'items':{
            'type':'object','properties':{'d':{'type':'string','enum':list(DIRECTIONS)},'a':{'type':'array','maxItems':2,'items':{'type':'string','enum':BUTTONS[4:]}}},'required':['d','a'],'additionalProperties':False}},
        'say':{'type':'string','minLength':1,'maxLength':160,'pattern':r'^[^.!?\n]{1,159}\.$'}},
        'required':['decision','steps','say'],'additionalProperties':False}

def wire_answer(raw):
    try:
        value=json.loads(raw)
        steps=value.get('steps')
        if (isinstance(steps,list) and len(steps)==6 and all(isinstance(s,dict) and s.get('d') in DIRECTIONS
            and isinstance(s.get('a'),list) and all(b in BUTTONS[4:] for b in s['a']) for s in steps)):
            value['frames']=[DIRECTIONS[s['d']]+s['a'] for s in steps for _ in range(2)]
            del value['steps']
        return json.dumps(value)
    except (ValueError,AttributeError,TypeError):return raw

def main():
    cfg=json.loads(Path('settings.json').read_text())
    prompt=Path('prompt.txt').read_text()
    history=[]
    for line in sys.stdin:
        m=json.loads(line)
        if m['type']=='bye':break
        if m['type']!='decide':continue
        observation={k:m[k] for k in ('decision','round','side','character','facts')}
        user={'role':'user','content':json.dumps(observation,separators=(',',':'))}
        payload={'model':cfg['model'],'stream':False,'messages':[
            {'role':'system','content':prompt},*history[-4:],user],
            'format':schema(m['decision']),'keep_alive':'30m',
            'options':{'num_ctx':2048,'num_predict':320,'temperature':0.2,'seed':17}}
        if 'think' in cfg:payload['think']=cfg['think']
        try:
            req=urllib.request.Request(cfg['endpoint']+'/api/chat',data=json.dumps(payload).encode(),
                headers={'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=55) as response:result=json.load(response)
            raw=result['message']['content']
            print('[model] '+json.dumps({'raw':raw,'model':result.get('model'),
                'eval_count':result.get('eval_count'),'eval_duration':result.get('eval_duration')}),file=sys.stderr,flush=True)
            print(wire_answer(raw),flush=True)
            history.extend([user,{'role':'assistant','content':raw}])
        except Exception as e:
            print(json.dumps({'decision':m['decision'],'error':'unavailable'}),flush=True)
            print(type(e).__name__+': '+str(e),file=sys.stderr,flush=True)

if __name__=='__main__':main()
