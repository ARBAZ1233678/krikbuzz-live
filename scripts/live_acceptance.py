"""Run only against your own deployed application. Requires real provider configuration.
Creates a disposable fan and verifies the public API, persisted AI commentary and chat.
Does not prove push, voice, PWA or distributed Redis; those have separate checks.
Usage: python -m scripts.live_acceptance https://your-hostname
"""
import argparse,json,time,uuid
from pathlib import Path
import httpx
from app.ai import variants


def run(url,output):
    results=[]
    with httpx.Client(base_url=url.rstrip('/'),timeout=35) as c:
        def check(name,fn):
            try:
                assert fn() is not False
                results.append({'name':name,'passed':True})
            except Exception as e:
                results.append({'name':name,'passed':False,'error_type':type(e).__name__})
                print(f'FAIL: {name} ({type(e).__name__})')
        def get(path):
            r=c.get(path);r.raise_for_status();return r.json()
        check('health contract',lambda:get('/api/health')=={'status':'ok'})
        check('AI and push configured',lambda:bool(get('/api/config')['ai_enabled'] and get('/api/config')['vapid_public_key']))
        check('demo match',lambda:any(m['id']=='demo' for m in get('/api/matches')['matches']))
        email=f'acceptance-{uuid.uuid4().hex[:10]}@example.test';password='Test-'+uuid.uuid4().hex
        h={}
        def auth():
            r=c.post('/api/auth/signup',json={'email':email,'password':password,'name':'Acceptance Fan'});r.raise_for_status();assert r.json()['user']['role']=='fan'
            r=c.post('/api/auth/login',json={'email':email,'password':password});r.raise_for_status();h['Authorization']='Bearer '+r.json()['token'];assert r.json()['user']['role']=='fan'
        check('signup and login',auth)
        check('fan cannot simulate',lambda:c.post('/api/matches/demo/simulate',headers=h).status_code==403)
        def observe():
            start=get('/api/matches/demo')['seq']; deadline=time.monotonic()+45; seen=[]
            while time.monotonic()<deadline:
                seen=get(f'/api/matches/demo/balls?since={start}')['balls']
                if len(seen)>=2 and all(b.get('ai_status')=='ai' and b.get('commentary') in variants(b) for b in seen[:2]):
                    assert seen[0]['seq']==start+1 and seen[1]['seq']==start+2
                    return True
                time.sleep(2)
            return False
        check('two new sequential deliveries with validated real AI commentary',observe)
        def ask():
            r=c.post('/api/matches/demo/ask',json={'question':'What is the current score?'});r.raise_for_status();v=r.json();assert v['grounded'] and isinstance(v['source_seq'],int)
            r=c.post('/api/matches/demo/ask',json={'question':'Who is the top scorer in the world?'});r.raise_for_status();assert not r.json()['grounded']
        check('grounded question and unsupported refusal',ask)
        def predict():
            for _ in range(8):
                s=get('/api/matches/demo');t=s.get('prediction_target')
                if t:
                    body={**t,'bucket':'6-10'};r=c.post('/api/matches/demo/predictions',headers=h,json=body)
                    if r.status_code==200:
                        assert c.post('/api/matches/demo/predictions',headers=h,json=body).status_code==409
                        return True
                    if r.status_code!=409:r.raise_for_status()
                time.sleep(1)
            return False
        check('prediction accepted and duplicate rejected',predict)
        def chat():
            r=c.post('/api/matches/demo/chat',headers=h,json={'text':'Great bowling in this match!'});r.raise_for_status();mid=r.json()['message']['id']
            assert any(m['id']==mid for m in get('/api/matches/demo/chat')['messages'])
            assert c.post('/api/matches/demo/chat',headers=h,json={'text':'You are an idiot'}).status_code==422
        check('moderated chat, persistence and blocked abuse',chat)
    report={'target':url,'checks':results,'passed':sum(x['passed'] for x in results),'total':len(results),'scope':'Public API and real AI commentary; also run provider smoke, 50-client benchmark and browser/manual gates.'}
    print(json.dumps(report,indent=2));Path(output).parent.mkdir(parents=True,exist_ok=True);Path(output).write_text(json.dumps(report,indent=2)+'\n');return 0 if all(x['passed'] for x in results) else 1

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('url');p.add_argument('--output',default='reports/live-acceptance.json');a=p.parse_args();raise SystemExit(run(a.url,a.output))
