from app.main import create_app
from app.config import Settings
from fastapi.testclient import TestClient

def test_chat_broadcast_and_summary(tmp_path):
    settings=Settings(database_url='sqlite:///'+str(tmp_path/'summary.db'),simulator_enabled=False,admin_email='',ai_api_key='',ai_model='',redis_url='',ai_batch_wait=0,production=False)
    app=create_app(settings)
    with TestClient(app) as c:
        r=c.post('/api/auth/signup',json={'email':'chat@example.test','password':'Password123!','name':'Fan'}).json(); h={'Authorization':'Bearer '+r['token']}
        with c.websocket_connect('/ws?matchId=demo&since=0') as ws:
            assert ws.receive_json()['type']=='sync'
            c.post('/api/matches/demo/chat',json={'text':'Great cricket'},headers=h)
            assert ws.receive_json()['message']['text']=='Great cricket'
        # 10 legal wickets end innings; next ball enters innings two.
        for _ in range(10): app.state.service.tick(force=True,delivery={'bat_runs':0,'extra':0,'extra_type':None,'wicket':True})
        assert c.get('/api/matches/demo').json()['scorecards'][0]['finished']
        import time
        for _ in range(50):
            summaries=c.get('/api/matches/demo').json()['summaries']
            if summaries and summaries[0]['highlights']: break
            time.sleep(.1)
        assert len(summaries[0]['highlights'])==3
        b=app.state.service.tick(force=True,delivery={'bat_runs':1,'extra':0,'extra_type':None,'wicket':False})
        assert b['innings']==2 and b['seq']==11
