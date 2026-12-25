"""Pure cricket state transitions. Over and innings numbers are one-based.
A delivery with an extra is recorded but does not increment legal balls.
"""
import copy, random
TEAMS={'IND':['Rohit Sharma','Shubman Gill','Virat Kohli','Suryakumar Yadav','Hardik Pandya','Axar Patel','Ravindra Jadeja','Kuldeep Yadav','Jasprit Bumrah','Mohammed Siraj','Arshdeep Singh'], 'AUS':['Travis Head','David Warner','Mitchell Marsh','Glenn Maxwell','Marcus Stoinis','Tim David','Matthew Wade','Pat Cummins','Mitchell Starc','Adam Zampa','Josh Hazlewood']}
OVERS=20
BUCKETS=('0-5','6-10','11+')

def new_innings(number):
    batting='AUS' if number==1 else 'IND'; bowling='IND' if number==1 else 'AUS'
    return {'innings':number,'batting':batting,'bowling':bowling,'runs':0,'wickets':0,'legal_balls':0,'over_runs':0,'over_started':False,'free_hit':False,'striker':0,'non_striker':1,'next_batter':2,'batters':[{'name':n,'runs':0,'balls':0,'fours':0,'sixes':0,'out':False} for n in TEAMS[batting]],'bowlers':[{'name':n,'balls':0,'runs':0,'wickets':0} for n in TEAMS[bowling]],'extras':0,'finished':False,'recent':[]}

def new_match(cycle=1):
    return {'cycle':cycle,'innings':1,'scorecards':[new_innings(1)],'target':None,'result':None,'max_overs':OVERS}

def over_text(n): return f'{n//6}.{n%6}'
def rr(r,n): return round(r*6/n,2) if n else 0.0

def bucket(r): return BUCKETS[0 if r<=5 else 1 if r<=10 else 2]
def points(guess,actual):
    diff=abs(BUCKETS.index(guess)-BUCKETS.index(actual)); return 10 if diff==0 else 3 if diff==1 else 0

def prediction_target(state):
    inn=state['scorecards'][-1]; over=inn['legal_balls']//6+1
    if inn['finished']:
        return {'cycle':state['cycle']+(state['innings']==2),'innings':1 if state['innings']==2 else 2,'over':1}
    if inn['over_started']: over+=1
    if over>state['max_overs']: return None
    return {'cycle':state['cycle'],'innings':state['innings'],'over':over}

def public_state(state,seq):
    data=copy.deepcopy(state); data['seq']=seq; data['prediction_target']=prediction_target(state)
    for i in data['scorecards']:
        i['overs']=over_text(i['legal_balls']); i['run_rate']=rr(i['runs'],i['legal_balls'])
        for b in i['bowlers']: b['overs']=over_text(b['balls'])
    inn=data['scorecards'][-1]; left=max(0,data['max_overs']*6-inn['legal_balls']); need=max(0,data['target']-inn['runs']) if data['target'] else None
    data.update({'runs':inn['runs'],'wickets':inn['wickets'],'overs':inn['overs'],'run_rate':inn['run_rate'],'balls_left':left,'runs_needed':need,'required_run_rate':rr(need,left) if need is not None else None})
    return data

def random_delivery(rng=random):
    outcome=rng.choices(['0','1','2','3','4','6','W','WD','NB'],weights=[26,30,10,2,15,7,5,3,2])[0]
    if outcome=='WD': return {'bat_runs':0,'extra':1,'extra_type':'wide','wicket':False}
    if outcome=='NB': return {'bat_runs':rng.choice([0,1,2,4,6]),'extra':1,'extra_type':'no_ball','wicket':False}
    return {'bat_runs':0 if outcome=='W' else int(outcome),'extra':0,'extra_type':None,'wicket':outcome=='W'}

def advance(state,delivery,seq,now):
    state=copy.deepcopy(state)
    if state['scorecards'][-1]['finished']:
        if state['innings']==1:
            state['innings']=2; state['target']=state['scorecards'][0]['runs']+1; state['scorecards'].append(new_innings(2))
        else:
            state=new_match(state['cycle']+1)
    inn=state['scorecards'][-1]; over=inn['legal_balls']//6+1; ball=inn['legal_balls']%6+1
    first_delivery=inn['legal_balls']==0 and not inn['over_started']
    legal=delivery['extra_type'] is None; br=delivery['bat_runs']; ex=delivery['extra']; free_hit=inn.get('free_hit',False); wicket=delivery['wicket'] and not free_hit; total=br+ex
    inn['free_hit']=delivery['extra_type']=='no_ball' or (free_hit and not legal)
    if wicket and (not legal or total): raise ValueError('Simulator wickets must be legal dot balls')
    if br not in (0,1,2,3,4,6) or ex not in (0,1) or (legal != (ex==0)): raise ValueError('Invalid delivery')
    batter=inn['batters'][inn['striker']]; bowler=inn['bowlers'][(over-1)%5+6]
    batter_name=batter['name']; bowler_name=bowler['name']; inn['over_started']=True
    inn['runs']+=total; inn['over_runs']+=total; inn['extras']+=ex; bowler['runs']+=total
    batter['runs']+=br; batter['fours']+=int(br==4); batter['sixes']+=int(br==6)
    # No-ball faced counts to the batter; wide does not.
    if delivery['extra_type']!='wide': batter['balls']+=1
    if legal: inn['legal_balls']+=1; bowler['balls']+=1
    if wicket:
        inn['wickets']+=1; bowler['wickets']+=1; batter['out']=True
        if inn['next_batter']<11: inn['striker']=inn['next_batter']; inn['next_batter']+=1
    if br%2: inn['striker'],inn['non_striker']=inn['non_striker'],inn['striker']
    complete=legal and inn['legal_balls']%6==0
    finished=inn['wickets']==10 or inn['legal_balls']>=state['max_overs']*6 or (state['innings']==2 and inn['runs']>=state['target'])
    label='W' if wicket else ('Wd' if delivery['extra_type']=='wide' else f'Nb+{br}' if delivery['extra_type']=='no_ball' else str(br))
    inn['recent']=(inn['recent']+[label])[-12:]
    event={'type':'ball','matchId':'demo','seq':seq,'cycle':state['cycle'],'innings':state['innings'],'over':over,'ball':ball,'legal':legal,'free_hit':free_hit,'runs':total,'bat_runs':br,'extras':ex,'extra_type':delivery['extra_type'],'wicket':wicket,'batter':batter_name,'bowler':bowler_name,'label':label,'score':inn['runs'],'wickets':inn['wickets'],'overs':over_text(inn['legal_balls']),'run_rate':rr(inn['runs'],inn['legal_balls']),'created_at':now,'over_complete':complete,'innings_complete':finished,'commentary':None,'ai_status':'pending'}
    settled=None
    if complete or finished:
        settled=(state['cycle'],state['innings'],over,inn['over_runs']); inn['over_runs']=0; inn['over_started']=False
        if complete: inn['striker'],inn['non_striker']=inn['non_striker'],inn['striker']
    if finished:
        inn['finished']=True
        if state['innings']==2:
            if inn['runs']>=state['target']: state['result']=f"India won by {10-inn['wickets']} wickets"
            elif inn['runs']==state['target']-1: state['result']='Match tied'
            else: state['result']=f"Australia won by {state['target']-1-inn['runs']} runs"
    pub=public_state(state,seq)
    event.update({k:pub[k] for k in ('prediction_target','target','result','balls_left','runs_needed','required_run_rate')})
    event['batting']=inn['batting']
    event['bowling']=inn['bowling']
    # A compact roster on the first delivery lets reconnecting clients build
    # the next innings scorecard immediately, without waiting for a REST snapshot.
    if first_delivery:
        event['batting_lineup']=TEAMS[inn['batting']]
        event['bowling_lineup']=TEAMS[inn['bowling']]
    return state,event,settled
