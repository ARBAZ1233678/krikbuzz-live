import time
from pathlib import Path
from html.parser import HTMLParser
import jwt
import pytest
from fastapi.testclient import TestClient
from app.main import create_app, valid_push_endpoint
from app.config import Settings
from app.cricket import advance, new_match, TEAMS
from scripts.configure_production import env_value


def settings(tmp_path, **kwargs):
    values=dict(database_url=f'sqlite:///{tmp_path / "final.db"}',simulator_enabled=False,production=False,admin_email='',redis_url='',ai_api_key='',ai_model='',vapid_public_key='',vapid_private_key='',ai_batch_wait=0)
    values.update(kwargs)
    return Settings(**values)


def test_roster_sent_at_innings_start_only():
    s=new_match(); delivery=dict(bat_runs=0,extra=1,extra_type='wide',wicket=False)
    s,b,_=advance(s,delivery,1,time.time())
    assert b['batting_lineup']==TEAMS['AUS'] and b['bowling_lineup']==TEAMS['IND']
    s,b,_=advance(s,delivery,2,time.time())
    assert 'batting_lineup' not in b
    for seq in range(3,13):
        s,b,_=advance(s,dict(bat_runs=0,extra=0,extra_type=None,wicket=True),seq,time.time())
    assert b['innings_complete']
    s,b,_=advance(s,delivery,13,time.time())
    assert b['innings']==2 and b['batting_lineup']==TEAMS['IND']


def test_expired_and_wrong_audience_tokens(tmp_path):
    cfg=settings(tmp_path)
    with TestClient(create_app(cfg)) as c:
        user=c.post('/api/auth/signup',json={'email':'test@example.test','name':'Fan','password':'Password123!'}).json()['user']
        now=int(time.time())
        for claims in ({'sub':str(user['id']),'iat':now-200,'exp':now-100,'aud':'krikbuzz'}, {'sub':str(user['id']),'iat':now,'exp':now+200,'aud':'wrong'}):
            token=jwt.encode(claims,cfg.jwt_secret,algorithm='HS256')
            assert c.get('/api/auth/me',headers={'Authorization':'Bearer '+token}).status_code==401


def test_shared_database_replicas_without_redis(tmp_path):
    a=create_app(settings(tmp_path)); b=create_app(settings(tmp_path))
    with TestClient(a) as ca,TestClient(b) as cb:
        with ca.websocket_connect('/ws?matchId=demo&since=0') as wa,cb.websocket_connect('/ws?matchId=demo&since=0') as wb:
            assert wa.receive_json()['type']==wb.receive_json()['type']=='sync'
            for i,app in enumerate((a,b,a),1):
                event=app.state.service.tick(force=True,delivery=dict(bat_runs=1,extra=0,extra_type=None,wicket=False))
                assert event['seq']==i
                for w in (wa,wb):
                    while True:
                        e=w.receive_json()
                        if e['type']=='ball':break
                    assert e['seq']==i
        with cb.websocket_connect('/ws?matchId=demo&since=1') as w:
            assert [w.receive_json()['seq'] for _ in range(2)]==[2,3]


def test_push_url_and_configuration(tmp_path):
    assert valid_push_endpoint('https://fcm.googleapis.com/fcm/send/example')
    assert not valid_push_endpoint('http://fcm.googleapis.com/fcm/send/example')
    assert not valid_push_endpoint('https://fcm.googleapis.com.evil.test/endpoint')
    assert not valid_push_endpoint('https://user@fcm.googleapis.com/endpoint')
    assert not valid_push_endpoint('https://127.0.0.1/private')
    with pytest.raises(ValueError,match='both VAPID'):settings(tmp_path,vapid_public_key='key').validate()
    assert env_value('a$b#c')=="'a$b#c'"
    with pytest.raises(ValueError):env_value('a\nB=bad')


class Shell(HTMLParser):
    def __init__(self):super().__init__();self.ids=[];self.refs=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if 'id' in d:self.ids.append(d['id'])
        for k in ('href','src'):
            if d.get(k,'').startswith('/static/'):self.refs.append(d[k])


def test_static_shell_and_pwa_assets(tmp_path):
    app=create_app(settings(tmp_path))
    with TestClient(app) as c:
        r=c.get('/');assert r.status_code==200
        assert "script-src 'self'" in r.headers['content-security-policy']
        shell=Shell();shell.feed(r.text)
        assert len(shell.ids)==len(set(shell.ids))
        for id in ('match-event','connection','panel-live','panel-scores','panel-predict','panel-chat','panel-ask','leaderboard','notify','voice'):
            assert id in shell.ids
        sw=c.get('/sw.js');assert sw.headers['service-worker-allowed']=='/'
        for ref in shell.refs:
            assert c.get(ref).status_code==200
            if ref.endswith(('.js?v=final1','.css?v=final1')):assert ref in sw.text
        manifest=c.get('/static/manifest.webmanifest').json();assert manifest['start_url']=='/'
        for icon in manifest['icons']:assert c.get(icon['src']).status_code==200
