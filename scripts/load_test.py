#!/usr/bin/env python3
"""Run against your own deployment only. Uses actual wall-clock delay from committed delivery timestamp.
Clocks must be synchronized across load client and server; local tests share a clock.
"""
import argparse, asyncio, json, time, statistics, pathlib
from urllib.parse import urlsplit
import httpx, websockets

def percentile(values,p):
    return sorted(values)[min(len(values)-1,max(0,int(len(values)*p+.999)-1))] if values else None

async def run(args):
    base=args.url.rstrip('/'); u=urlsplit(base); wsurl=('wss' if u.scheme=='https' else 'ws')+'://'+u.netloc+'/ws?matchId=demo&since='
    async with httpx.AsyncClient(timeout=15) as client:
        head=(await client.get(base+'/api/matches/demo')).json()['seq']
    gate=asyncio.Event(); ready=asyncio.Queue(); clients=[]
    async def fan(i):
        lat=[]; observed=[]; replay=[]; last=head; n=0
        async with websockets.connect(wsurl+str(head),open_timeout=20,max_size=4*1024*1024) as ws:
            await ready.put(i); await gate.wait()
            while n<args.balls:
                obj=json.loads(await asyncio.wait_for(ws.recv(),15))
                if obj.get('type')!='ball':continue
                assert obj['seq']==last+1,(i,last,obj['seq']);last=obj['seq']; observed.append(last);lat.append((time.time()-obj['created_at'])*1000);n+=1
        if i<args.reconnect:
            await asyncio.sleep(args.offline_seconds)
            async with httpx.AsyncClient(timeout=10) as client:
                current=(await client.get(base+'/api/matches/demo')).json()['seq']
            async with websockets.connect(wsurl+str(last),open_timeout=20) as ws:
                while last<current:
                    obj=json.loads(await asyncio.wait_for(ws.recv(),15))
                    if obj.get('type')!='ball':continue
                    assert obj['seq']==last+1;last=obj['seq'];replay.append(last)
        return {'observed':observed,'latencies_ms':lat,'replay':replay}
    tasks=[asyncio.create_task(fan(i)) for i in range(args.clients)]
    try:
        for _ in tasks: await asyncio.wait_for(ready.get(),25)
        gate.set(); results=await asyncio.gather(*tasks)
    finally:
        for t in tasks:
            if not t.done():t.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
    seqs=results[0]['observed']; assert all(x['observed']==seqs for x in results)
    lat=[v for x in results for v in x['latencies_ms']]; report={'target':base,'timestamp_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'clients':args.clients,'balls_per_client':args.balls,'deliveries_received':len(lat),'first_seq':seqs[0],'last_seq':seqs[-1],'missing':0,'out_of_order':0,'duplicates':0,'p50_ms':round(statistics.median(lat),2),'p95_ms':round(percentile(lat,.95),2),'p99_ms':round(percentile(lat,.99),2),'max_ms':round(max(lat),2),'under_1s':all(x<1000 for x in lat),'reconnecting_clients':args.reconnect,'replayed_deliveries':sum(len(x['replay']) for x in results),'replay_order_correct':True,'scope':'HTTP/WebSocket live transport; not a capacity guarantee. Clock skew can affect latency.'}
    print(json.dumps(report,indent=2)); pathlib.Path(args.output).parent.mkdir(parents=True,exist_ok=True);pathlib.Path(args.output).write_text(json.dumps(report,indent=2)+'\n');return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--url',default='http://localhost:8000');p.add_argument('--clients',type=int,default=50);p.add_argument('--balls',type=int,default=5);p.add_argument('--reconnect',type=int,default=10);p.add_argument('--offline-seconds',type=float,default=6);p.add_argument('--output',default='reports/local-load.json');a=p.parse_args();assert 0<=a.reconnect<=a.clients and a.clients>0 and a.balls>0; report=asyncio.run(run(a));raise SystemExit(0 if report['under_1s'] else 1)
