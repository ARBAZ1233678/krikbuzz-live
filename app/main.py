import asyncio, logging, time, re, ipaddress, socket, json
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse
import jwt
import anyio
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, delete, text
from .config import Settings
from .db import Database, PushJob, Subscription
from .service import Service
from .realtime import Hub
from .ai import AI, ProviderUnavailable
log=logging.getLogger(__name__)
ROOT=Path(__file__).resolve().parents[1]

class Signup(BaseModel):
    email:str=Field(min_length=3,max_length=254); password:str=Field(min_length=8,max_length=128); name:str=Field(min_length=1,max_length=80)
    @field_validator('email')
    @classmethod
    def email_valid(cls,v):
        v=v.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v): raise ValueError('Enter a valid email')
        return v
    @field_validator('name')
    @classmethod
    def clean(cls,v):
        if not v.strip(): raise ValueError('Name is required')
        return v.strip()
class Login(BaseModel): email:str=Field(min_length=3,max_length=254); password:str=Field(min_length=1,max_length=128)
class Predict(BaseModel):
    innings:int=Field(ge=1,le=2); over:int=Field(ge=1,le=20); bucket:str; cycle:int|None=Field(default=None,ge=1)
    @field_validator('bucket')
    @classmethod
    def check(cls,v):
        if v not in ('0-5','6-10','11+'): raise ValueError('Invalid bucket')
        return v
class ChatBody(BaseModel):
    text:str=Field(min_length=1,max_length=500)
    @field_validator('text')
    @classmethod
    def clean(cls,v):
        if not v.strip(): raise ValueError('Message is required')
        return v.strip()
class AskBody(BaseModel): question:str=Field(min_length=1,max_length=500)
class PushBody(BaseModel): endpoint:str=Field(max_length=2048); keys:dict[str,str]
class UnsubscribeBody(BaseModel): endpoint:str=Field(max_length=2048)

# Only known push-service hosts; prevents user-provided URLs from becoming an SSRF primitive.
PUSH_HOSTS={'fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com','notify.windows.com','wns2-db5p.notify.windows.com','wns2-bl2p.notify.windows.com','wns2-par.notify.windows.com'}
def valid_push_endpoint(url):
    p=urlparse(url); host=p.hostname or ''
    return p.scheme=='https' and not p.username and not p.password and p.port in (None,443) and (host in PUSH_HOSTS or host.endswith('.push.apple.com') or host.endswith('.notify.windows.com'))

async def simulator(service,hub,settings):
    while True:
        try:
            result=await asyncio.to_thread(service.tick)
            if result: await hub.notify()
        except asyncio.CancelledError: raise
        except Exception: log.exception('Simulator tick failed')
        await asyncio.sleep(min(.1,settings.ball_interval/4))

async def ai_worker(service,hub,ai,settings):
    mode='ai' if settings.ai_enabled else 'local'
    while True:
        try:
            balls,summaries=await asyncio.to_thread(service.claim_ai)
            if not balls and not summaries:
                await asyncio.sleep(.5); continue
            if balls:
                try:
                    results=await ai.commentary(balls)
                    await asyncio.to_thread(service.finish_ai,results,[],mode)
                    accepted={bid for bid,_ in results}; missing=[i for i,_ in balls if i not in accepted]
                    if missing: await asyncio.to_thread(service.release_ai,missing,[],10)
                    await hub.notify()
                except ProviderUnavailable as exc:
                    log.warning('Commentary provider unavailable; retry in %s seconds',exc.delay)
                    await asyncio.to_thread(service.release_ai,[i for i,_ in balls],[],exc.delay)
                except Exception:
                    log.warning('Commentary failed; will retry pending deliveries')
                    await asyncio.to_thread(service.release_ai,[i for i,_ in balls],[])
            for i,facts in summaries:
                try:
                    highlights=await ai.summary(facts)
                    await asyncio.to_thread(service.finish_ai,[],[(i,highlights)],mode)
                    await hub.notify()
                except ProviderUnavailable as exc:
                    await asyncio.to_thread(service.release_ai,[],[i],exc.delay)
                except Exception:
                    log.warning('Innings summary failed; will retry')
                    await asyncio.to_thread(service.release_ai,[],[i])
        except asyncio.CancelledError: raise
        except Exception:
            log.exception('AI worker storage error; leases will recover'); await asyncio.sleep(2)

# Push runs off the score path. A crashed worker can retry after its lease expires.
def process_push(service,settings):
    from pywebpush import webpush, WebPushException
    db=service.db
    with db.session(True) as s:
        service.require_match(s,'demo',True)
        job=s.scalar(select(PushJob).where(PushJob.done==False,PushJob.claim_until<=time.time()).order_by(PushJob.id).limit(1))
        if not job: return False
        job.claim_until=time.time()+300; jid=job.id; payload=job.payload
        subs=[(sub.id,sub.data) for sub in s.scalars(select(Subscription))]
    retry=False
    for sid,data in subs:
        try:
            if not valid_push_endpoint(data['endpoint']): continue
            webpush(subscription_info=data,data=json.dumps(payload),vapid_private_key=settings.vapid_private_key,vapid_claims={'sub':settings.vapid_subject},ttl=90,timeout=8)
        except WebPushException as e:
            status=e.response.status_code if e.response is not None else 0
            if status in (404,410):
                with db.session(True) as s: s.execute(delete(Subscription).where(Subscription.id==sid))
            elif status==429 or status>=500 or not status: retry=True
            else: log.warning('Push delivery rejected: %s',status)
        except Exception: retry=True
    with db.session(True) as s:
        job=s.get(PushJob,jid); job.done=not retry; job.claim_until=time.time()+60 if retry else 0
    return True
async def push_worker(service,settings):
    while True:
        try:
            if not await asyncio.to_thread(process_push,service,settings): await asyncio.sleep(1)
        except asyncio.CancelledError: raise
        except Exception: log.warning('Push worker failed'); await asyncio.sleep(5)

def create_app(settings=None):
    settings=settings or Settings(); db=Database(settings.database_url); svc=Service(db,settings); hub=Hub(svc,settings.redis_url); ai=AI(settings)
    @asynccontextmanager
    async def lifespan(app):
        settings.validate(); await asyncio.to_thread(svc.initialize); await ai.start(); await hub.start()
        tasks=[asyncio.create_task(ai_worker(svc,hub,ai,settings))]
        if settings.simulator_enabled: tasks.append(asyncio.create_task(simulator(svc,hub,settings)))
        if settings.vapid_private_key and settings.vapid_public_key: tasks.append(asyncio.create_task(push_worker(svc,settings)))
        try: yield
        finally:
            for t in tasks: t.cancel()
            await asyncio.gather(*tasks,return_exceptions=True); await hub.close(); await ai.close(); db.engine.dispose()
    app=FastAPI(title='Krikbuzz Live',version='1.0.2',lifespan=lifespan); app.state.service=svc; app.state.settings=settings
    bearer=HTTPBearer(auto_error=False)
    def auth(creds:HTTPAuthorizationCredentials|None=Depends(bearer)):
        if not creds: raise HTTPException(401,'Bearer token required',headers={'WWW-Authenticate':'Bearer'})
        try: uid=int(jwt.decode(creds.credentials,settings.jwt_secret,algorithms=['HS256'],options={'require':['sub','exp','iat']},audience='krikbuzz')['sub'])
        except (jwt.PyJWTError,ValueError,KeyError): raise HTTPException(401,'Invalid or expired token')
        return svc.user(uid) # role checked against DB, not client claims
    def auth_result(u):
        now=int(time.time()); token=jwt.encode({'sub':str(u['id']),'iat':now,'exp':now+86400*7,'aud':'krikbuzz'},settings.jwt_secret,algorithm='HS256'); return {'token':token,'user':u}
    @app.middleware('http')
    async def headers(request,call_next):
        response=await call_next(request)
        response.headers['X-Content-Type-Options']='nosniff'; response.headers['Referrer-Policy']='same-origin'; response.headers['X-Frame-Options']='DENY'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self' ws: wss:; worker-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        if request.url.path.startswith('/api/'): response.headers['Cache-Control']='no-store'
        return response
    @app.get('/api/health')
    def health():
        # Preserve the required success contract, but do not report a broken database as healthy.
        try:
            with db.session() as session:
                session.execute(text('SELECT 1'))
                match=svc.require_match(session,'demo')
                if settings.simulator_enabled and time.time()-match.next_at>15:
                    raise RuntimeError('Simulator has stopped advancing')
        except Exception:
            log.warning('Readiness probe failed')
            raise HTTPException(503,'Service temporarily unavailable')
        return {'status':'ok'}
    @app.get('/api/config')
    def config(): return {'ai_enabled':settings.ai_enabled,'vapid_public_key':settings.vapid_public_key,'simulated':True}
    @app.post('/api/auth/signup')
    def signup(body:Signup): return auth_result(svc.signup(body.email,body.password,body.name))
    @app.post('/api/auth/login')
    def login(body:Login): return auth_result(svc.login(body.email.strip(),body.password))
    @app.get('/api/auth/me')
    def me(u=Depends(auth)): return u
    @app.get('/api/matches')
    def matches(): return {'matches':svc.matches()}
    @app.get('/api/matches/{mid}')
    def match(mid:str): return svc.snapshot(mid)
    @app.get('/api/matches/{mid}/balls')
    def balls(mid:str,since:int=Query(0,ge=0)):
        head=svc.highwater(mid)
        def stream():
            # Fixed high-water snapshot; keep response shape while bounding memory.
            yield '{"balls":['
            cursor=since; first=True
            while cursor<head:
                rows=svc.balls(mid,cursor,head,500)
                if not rows: break
                for b in rows:
                    yield ('' if first else ',')+json.dumps(b,separators=(',',':'),ensure_ascii=False)
                    first=False; cursor=b['seq']
            yield ']}'
        return StreamingResponse(stream(),media_type='application/json')
    @app.post('/api/matches/{mid}/predictions')
    def prediction(mid:str,body:Predict,u=Depends(auth)): return svc.predict(mid,u['id'],body.innings,body.over,body.bucket,body.cycle)
    @app.get('/api/matches/{mid}/predictions/me')
    def predictions(mid:str,u=Depends(auth)): return {'predictions':svc.my_predictions(mid,u['id'])}
    @app.get('/api/matches/{mid}/leaderboard')
    def leaderboard(mid:str): return {'leaderboard':svc.leaderboard(mid)}
    @app.get('/api/matches/{mid}/chat')
    def chat_history(mid:str): return {'messages':svc.chat_history(mid)}
    @app.post('/api/matches/{mid}/chat')
    async def chat(mid:str,body:ChatBody,u=Depends(auth)):
        await asyncio.to_thread(svc.reserve_chat,mid,u['id'])
        try: allowed=await ai.moderate(body.text)
        except Exception: raise HTTPException(503,'Moderation temporarily unavailable. Please retry later.')
        if not allowed: raise HTTPException(422,'Message blocked by moderation')
        data=await asyncio.to_thread(svc.add_chat,mid,u['id'],body.text); await hub.notify(); return {'message':data}
    @app.post('/api/matches/{mid}/ask')
    async def ask(mid:str,body:AskBody):
        if not body.question.strip(): raise HTTPException(422,'Question is required')
        s=await asyncio.to_thread(svc.snapshot,mid); return await ai.ask(body.question,s)
    @app.post('/api/matches/{mid}/simulate')
    async def simulate(mid:str,u=Depends(auth)):
        if u['role']!='admin': raise HTTPException(403,'Admin role required')
        b=await asyncio.to_thread(svc.tick,mid,True); await hub.notify(); return {'ball':b}
    @app.post('/api/push/subscribe')
    def subscribe(body:PushBody,u=Depends(auth)):
        if not settings.vapid_public_key or not settings.vapid_private_key: raise HTTPException(503,'Push is not configured')
        try: ok=valid_push_endpoint(body.endpoint)
        except ValueError: ok=False
        if not ok or not all(re.fullmatch(r'[A-Za-z0-9_-]{15,200}',body.keys.get(k,'')) for k in ('p256dh','auth')): raise HTTPException(422,'Invalid push subscription')
        svc.subscribe_push(u['id'],body.model_dump()); return {'status':'subscribed'}
    @app.post('/api/push/unsubscribe')
    def unsubscribe(body:UnsubscribeBody,u=Depends(auth)): svc.unsubscribe_push(u['id'],body.endpoint); return {'status':'unsubscribed'}
    @app.websocket('/ws')
    async def ws(websocket:WebSocket,matchId:str='demo',since:int=0):
        if since<0: await websocket.close(1008); return
        # Subscribe before capturing high-water; replay and buffered events overlap safely.
        q=hub.subscribe(matchId); receiver=None; take=None
        try:
            try: head=await asyncio.to_thread(svc.highwater,matchId)
            except HTTPException: await websocket.close(1008); return
            if since>head: await websocket.close(1008); return
            await websocket.accept()
            async def read_disconnect():
                while True:
                    msg=await websocket.receive()
                    if msg['type']=='websocket.disconnect': return
            receiver=asyncio.create_task(read_disconnect())
            last=since
            async def send(event): await asyncio.wait_for(websocket.send_json(event),5)
            while last<head:
                batch=await asyncio.to_thread(svc.balls,matchId,last,head,250)
                if not batch: raise RuntimeError('Missing persisted sequence')
                for event in batch:
                    if event['seq']!=last+1: raise RuntimeError('Replay sequence gap')
                    await send(event); last=event['seq']
            await send({'type':'sync','seq':last})
            while True:
                take=asyncio.create_task(q.get())
                done,_=await asyncio.wait({take,receiver},timeout=20,return_when=asyncio.FIRST_COMPLETED)
                if receiver in done:
                    take.cancel(); await asyncio.gather(take,return_exceptions=True); return
                if take not in done:
                    take.cancel(); await asyncio.gather(take,return_exceptions=True); await send({'type':'ping','seq':last}); continue
                event=take.result()
                if event is None: await websocket.close(1013); return
                if event['type']=='ball':
                    if event['seq']<=last: continue
                    if event['seq']!=last+1:
                        # Rare missed wake/overflow boundary: reconnect replay is authoritative.
                        await websocket.close(1013); return
                    last=event['seq']
                await send(event)
        except asyncio.CancelledError:
            # Client disconnect/server shutdown can cancel an in-flight send.
            return
        except (WebSocketDisconnect,RuntimeError,asyncio.TimeoutError):
            try: await websocket.close(1013)
            except Exception: pass
        finally:
            hub.unsubscribe(matchId,q)
            # Cancel both helper tasks, including an outstanding queue read.
            helpers=[task for task in (receiver,take) if task is not None]
            for task in helpers: task.cancel()
            with anyio.CancelScope(shield=True):
                await asyncio.gather(*helpers,return_exceptions=True)
    @app.get('/')
    def index(): return FileResponse(ROOT/'static/index.html',headers={'Cache-Control':'no-cache'})
    @app.get('/sw.js')
    def sw(): return FileResponse(ROOT/'static/sw.js',media_type='application/javascript',headers={'Cache-Control':'no-cache','Service-Worker-Allowed':'/'})
    app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
    return app
app=create_app()
