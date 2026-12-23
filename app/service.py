import time, random, logging
from sqlalchemy import select, func, delete, update
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from .db import *
from .cricket import *
log=logging.getLogger(__name__)
passwords=PasswordHasher(time_cost=2,memory_cost=19456,parallelism=1)

def fail(code,detail): raise HTTPException(code,detail)
def user_data(u): return {'id':u.id,'email':u.email,'name':u.name,'role':u.role}
def ball_data(b): return {**b.data,'commentary':b.commentary,'ai_status':b.ai_status}
def chat_data(c,u): return {'id':c.id,'user_id':u.id,'name':u.name,'text':c.text,'created_at':c.created_at}

class Service:
    def __init__(self,db,settings): self.db=db; self.settings=settings
    def initialize(self):
        self.db.initialize()
        try:
            with self.db.session(True) as s:
                if not self.db.match(s): s.add(Match(id='demo',state=new_match(),seq=0,next_at=time.time()+self.settings.ball_interval))
        except IntegrityError: pass # another replica initialized demo
        if self.settings.admin_email:
            email=self.settings.admin_email.strip().lower()
            with self.db.session() as s: existing=s.scalar(select(User).where(User.email==email))
            if not existing:
                try:
                    with self.db.session(True) as s: s.add(User(email=email,name='Match administrator',password_hash=passwords.hash(self.settings.admin_password),role='admin'))
                except IntegrityError: pass
            elif existing.role!='admin': raise RuntimeError('Configured admin email is already a fan; use a dedicated address')
    def signup(self,email,password,name):
        # Argon2 is intentionally expensive; never hold a database write lock while hashing.
        password_hash=passwords.hash(password)
        try:
            with self.db.session(True) as s:
                u=User(email=email.lower(),name=name,password_hash=password_hash,role='fan'); s.add(u); s.flush(); return user_data(u)
        except IntegrityError: fail(409,'Email already registered')
    def login(self,email,password):
        with self.db.session() as s:
            u=s.scalar(select(User).where(User.email==email.lower()))
            if not u: fail(401,'Invalid email or password')
            try: passwords.verify(u.password_hash,password)
            except VerificationError: fail(401,'Invalid email or password')
            return user_data(u)
    def user(self,uid):
        with self.db.session() as s:
            u=s.get(User,uid)
            if not u: fail(401,'Unknown user')
            return user_data(u)
    def require_match(self,s,mid,lock=False):
        m=self.db.match(s,mid,lock)
        if not m: fail(404,'Match not found')
        return m
    def matches(self):
        with self.db.session() as s:
            return [{'id':m.id,'name':'India vs Australia','format':'T20','status':'live','simulated':True,**public_state(m.state,m.seq)} for m in s.scalars(select(Match))]
    def snapshot(self,mid):
        with self.db.session() as s:
            m=self.require_match(s,mid); snapshot=public_state(m.state,m.seq)
            recent=s.scalars(select(Ball).where(Ball.match_id==mid,Ball.seq<=m.seq).order_by(Ball.seq.desc()).limit(40)).all()
            summaries=s.scalars(select(Summary).where(Summary.match_id==mid,Summary.cycle==m.state['cycle']).order_by(Summary.innings)).all()
            return {'id':mid,**snapshot,'recent_balls':[ball_data(b) for b in reversed(recent)],'summaries':[{'cycle':r.cycle,'innings':r.innings,'highlights':r.highlights,'ai_status':r.ai_status} for r in summaries]}
    def balls(self,mid,since,until=None,limit=None):
        with self.db.session() as s:
            self.require_match(s,mid); q=select(Ball).where(Ball.match_id==mid,Ball.seq>since).order_by(Ball.seq)
            if until is not None: q=q.where(Ball.seq<=until)
            if limit is not None: q=q.limit(limit)
            return [ball_data(b) for b in s.scalars(q)]
    def highwater(self,mid):
        with self.db.session() as s: return self.require_match(s,mid).seq
    def leaderboard_session(self,s,mid):
        total=func.sum(Prediction.points).label('points'); count=func.count(Prediction.id).label('predictions')
        rows=s.execute(select(User.id,User.name,total,count).join(Prediction,Prediction.user_id==User.id).where(Prediction.match_id==mid,Prediction.points.is_not(None)).group_by(User.id,User.name).order_by(total.desc(),User.id).limit(100)).all()
        return [{'rank':i+1,'user_id':r.id,'name':r.name,'points':r.points,'predictions':r.predictions} for i,r in enumerate(rows)]
    def leaderboard(self,mid):
        with self.db.session() as s: self.require_match(s,mid); return self.leaderboard_session(s,mid)
    def tick(self,mid='demo',force=False,delivery=None):
        now=time.time()
        with self.db.session(True) as s:
            m=self.require_match(s,mid,True)
            now=time.time()
            if not force and m.next_at>now: return None
            state,event,settled=advance(m.state,delivery or random_delivery(),m.seq+1,now)
            m.state=state; m.seq=event['seq']; m.next_at=now+self.settings.ball_interval
            s.add(Ball(match_id=mid,seq=m.seq,data=event,ai_status='pending'))
            self.db.emit(s,mid,event)
            if settled:
                cycle,innings,over,runs=settled
                preds=s.scalars(select(Prediction).where(Prediction.match_id==mid,Prediction.cycle==cycle,Prediction.innings==innings,Prediction.over==over,Prediction.points.is_(None))).all()
                for p in preds: p.points=points(p.bucket,bucket(runs))
                s.flush()
                self.db.emit(s,mid,{'type':'prediction_result','cycle':cycle,'innings':innings,'over':over,'runs':runs,'bucket':bucket(runs)})
                if preds: self.db.emit(s,mid,{'type':'leaderboard','leaderboard':self.leaderboard_session(s,mid)})
            if event['innings_complete']:
                inn=state['scorecards'][-1]; top=max(inn['batters'],key=lambda b:b['runs'])
                facts={'team':inn['batting'],'runs':inn['runs'],'wickets':inn['wickets'],'overs':over_text(inn['legal_balls']),'top_scorer':top['name'],'top_runs':top['runs'],'extras':inn['extras']}
                s.add(Summary(match_id=mid,cycle=state['cycle'],innings=state['innings'],facts=facts))
                # Future overs predicted before a shortened innings are void (no score).
                s.execute(update(Prediction).where(Prediction.match_id==mid,Prediction.cycle==state['cycle'],Prediction.innings==state['innings'],Prediction.over>event['over'],Prediction.points.is_(None)).values(voided=True))
            if event['wicket'] and self.settings.vapid_private_key:
                s.add(PushJob(seq=m.seq,payload={'title':'WICKET • Krikbuzz Live','body':f"{event['batter']} is out. {event['batting']} {event['score']}/{event['wickets']}",'seq':m.seq}))
            return event
    def predict(self,mid,uid,innings,over,guess,cycle=None):
        try:
            with self.db.session(True) as s:
                m=self.require_match(s,mid,True); target=prediction_target(m.state)
                if not target or target['innings']!=innings or target['over']!=over or (cycle is not None and cycle!=target['cycle']): fail(409,'Prediction window is closed or does not match the upcoming over')
                p=Prediction(match_id=mid,user_id=uid,cycle=target['cycle'],innings=innings,over=over,bucket=guess); s.add(p); s.flush()
                return {'id':p.id,**target,'bucket':guess,'points':None,'status':'accepted'}
        except IntegrityError: fail(409,'You already predicted this over')
    def my_predictions(self,mid,uid):
        with self.db.session() as s:
            self.require_match(s,mid); rows=s.scalars(select(Prediction).where(Prediction.match_id==mid,Prediction.user_id==uid).order_by(Prediction.id.desc()).limit(40))
            return [{'cycle':p.cycle,'innings':p.innings,'over':p.over,'bucket':p.bucket,'points':p.points,'status':'void' if p.voided else 'scored' if p.points is not None else 'pending'} for p in rows]
    def reserve_chat(self,mid,uid):
        with self.db.session(True) as s:
            self.require_match(s,mid,True); now=time.time()
            s.execute(delete(ChatAttempt).where(ChatAttempt.user_id==uid,ChatAttempt.created_at<=now-10))
            count=s.scalar(select(func.count()).select_from(ChatAttempt).where(ChatAttempt.user_id==uid,ChatAttempt.created_at>now-10))
            if count>=5: fail(429,'Rate limit: 5 messages per 10 seconds')
            s.add(ChatAttempt(user_id=uid,created_at=now))
    def add_chat(self,mid,uid,msg):
        with self.db.session(True) as s:
            self.require_match(s,mid,True); u=s.get(User,uid); c=Chat(match_id=mid,user_id=uid,text=msg,created_at=time.time()); s.add(c); s.flush(); data=chat_data(c,u)
            self.db.emit(s,mid,{'type':'chat','message':data}); return data
    def chat_history(self,mid):
        with self.db.session() as s:
            self.require_match(s,mid); rows=s.execute(select(Chat,User).join(User,User.id==Chat.user_id).where(Chat.match_id==mid).order_by(Chat.id.desc()).limit(100)).all()
            return [chat_data(c,u) for c,u in reversed(rows)]
    def event_head(self):
        with self.db.session() as s: return s.scalar(select(func.max(StreamEvent.id))) or 0
    def events(self,after):
        with self.db.session() as s: return [(e.id,e.match_id,e.payload) for e in s.scalars(select(StreamEvent).where(StreamEvent.id>after).order_by(StreamEvent.id).limit(500))]
    def claim_ai(self):
        with self.db.session(True) as s:
            self.require_match(s,'demo',True); now=time.time()
            q=select(Ball).where(Ball.ai_status=='pending',Ball.claim_until<=now).order_by(Ball.id).limit(self.settings.ai_batch_size)
            balls=s.scalars(q).all()
            if balls and len(balls)<self.settings.ai_batch_size and now-balls[0].data['created_at']<self.settings.ai_batch_wait: balls=[]
            for b in balls: b.claim_until=now+120
            summaries=s.scalars(select(Summary).where(Summary.ai_status=='pending',Summary.claim_until<=now).order_by(Summary.id).limit(2)).all()
            for a in summaries: a.claim_until=now+120
            return [(b.id,b.data) for b in balls],[(a.id,a.facts) for a in summaries]
    def finish_ai(self,ball_results,summary_results,mode):
        with self.db.session(True) as s:
            self.require_match(s,'demo',True)
            for bid,line in ball_results:
                b=s.get(Ball,bid)
                if b and b.ai_status=='pending':
                    b.commentary=line; b.ai_status=mode; self.db.emit(s,b.match_id,{'type':'commentary','seq':b.seq,'commentary':line,'ai_status':mode})
            for sid,highlights in summary_results:
                a=s.get(Summary,sid)
                if a and a.ai_status=='pending':
                    a.highlights=highlights; a.ai_status=mode; self.db.emit(s,a.match_id,{'type':'innings_summary','cycle':a.cycle,'innings':a.innings,'highlights':highlights,'ai_status':mode})
    def release_ai(self,ball_ids,summary_ids,delay=30):
        with self.db.session(True) as s:
            for cls,ids in ((Ball,ball_ids),(Summary,summary_ids)):
                if ids: s.execute(update(cls).where(cls.id.in_(ids),cls.ai_status=='pending').values(claim_until=time.time()+delay))
    def subscribe_push(self,uid,subscription):
        with self.db.session(True) as s:
            self.require_match(s,'demo',True); existing=s.scalar(select(Subscription).where(Subscription.endpoint==subscription['endpoint']))
            if existing: existing.user_id=uid; existing.data=subscription
            else: s.add(Subscription(user_id=uid,endpoint=subscription['endpoint'],data=subscription))
    def unsubscribe_push(self,uid,endpoint):
        with self.db.session(True) as s: s.execute(delete(Subscription).where(Subscription.user_id==uid,Subscription.endpoint==endpoint))
