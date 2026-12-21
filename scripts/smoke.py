#!/usr/bin/env python3
"""Run basic contract checks against YOUR live deployment. Creates a unique test fan."""
import argparse, uuid, httpx
p=argparse.ArgumentParser();p.add_argument('url');a=p.parse_args();root=a.url.rstrip('/');c=httpx.Client(base_url=root,timeout=30)
assert c.get('/api/health').json()=={'status':'ok'}
r=c.get('/api/matches');r.raise_for_status();assert any(m['id']=='demo' for m in r.json()['matches'])
email=f'test-{uuid.uuid4().hex[:10]}@example.test';password='Smoke-'+uuid.uuid4().hex
signup=c.post('/api/auth/signup',json={'email':email,'password':password,'name':'Smoke test'});signup.raise_for_status();assert signup.json()['user']['role']=='fan'
login=c.post('/api/auth/login',json={'email':email,'password':password});login.raise_for_status();h={'Authorization':'Bearer '+login.json()['token']}
assert c.post('/api/matches/demo/simulate',headers=h).status_code==403
s=c.get('/api/matches/demo').json();assert isinstance(s['seq'],int)
r=c.get('/api/matches/demo/balls',params={'since':max(0,s['seq']-2)});r.raise_for_status();assert all(b['seq']>max(0,s['seq']-2) for b in r.json()['balls'])
q=c.post('/api/matches/demo/ask',json={'question':'What is the weather?'});q.raise_for_status();assert not q.json()['grounded']
print('Basic live smoke contract checks passed. Run load_test.py and manual browser checklist separately.')
