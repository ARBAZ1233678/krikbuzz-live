import random
from app.cricket import *

def delivery(n=0,extra=None,wicket=False): return {'bat_runs':n,'extra':int(extra is not None),'extra_type':extra,'wicket':wicket}

def test_extras_free_hit_and_over():
    s=new_match(); seq=0
    for d in [delivery(0,'wide'),delivery(4,'no_ball'),delivery(wicket=True),delivery(1),delivery(2),delivery(0),delivery(6),delivery(0)]:
        seq+=1;s,e,settled=advance(s,d,seq,0)
        if seq==3: assert e['free_hit'] and not e['wicket']
    i=s['scorecards'][0]; assert i['legal_balls']==6 and i['runs']==15 and i['wickets']==0 and i['extras']==2
    assert settled==(1,1,1,15) and e['overs']=='1.0' and e['run_rate']==15
    assert prediction_target(s)=={'cycle':1,'innings':1,'over':2}

def test_wide_locks_over_before_legal_ball():
    s=new_match(); assert prediction_target(s)['over']==1
    s,e,_=advance(s,delivery(extra='wide'),1,0); assert e['overs']=='0.0' and prediction_target(s)['over']==2

def test_scoring_matrix():
    assert [[points(a,b) for b in BUCKETS] for a in BUCKETS]==[[10,3,0],[3,10,3],[0,3,10]]
    assert [bucket(x) for x in (0,5,6,10,11,45)]==['0-5','0-5','6-10','6-10','11+','11+']

def test_10000_delivery_invariants():
    rng=random.Random(23); s=new_match(); prev_cycle=1; cycles=0
    for seq in range(1,10001):
        s,e,settled=advance(s,random_delivery(rng),seq,0); i=s['scorecards'][-1]
        assert e['seq']==seq and i['runs']==sum(b['runs'] for b in i['batters'])+i['extras']
        assert i['runs']==sum(b['runs'] for b in i['bowlers'])
        assert i['legal_balls']==sum(b['balls'] for b in i['bowlers'])
        assert i['wickets']==sum(b['out'] for b in i['batters'])==sum(b['wickets'] for b in i['bowlers'])
        assert 0<=i['legal_balls']<=120 and 0<=i['wickets']<=10
        if s['cycle']>prev_cycle: cycles+=1;prev_cycle=s['cycle']; assert e['innings']==1
        if e['innings_complete']: assert prediction_target(s)['over']==1
    assert cycles>20
