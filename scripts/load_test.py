#!/usr/bin/env python3
"""Real transport test, against your own deployment only. Optional second URL splits fans across replicas.
Replay is verified separately from live latency. Synchronized clocks are required for absolute latency."""
import argparse, asyncio, json, time, statistics, pathlib
from urllib.parse import urlsplit
import httpx, websockets


def percentile(values,p):
    return sorted(values)[min(len(values)-1,max(0,int(len(values)*p+.999)-1))]


def ws_url(base,seq):
    u=urlsplit(base)
    return ('wss' if u.scheme=='https' else 'ws')+'://'+u.netloc+'/ws?matchId=demo&since='+str(seq)


async def head(base):
    async with httpx.AsyncClient(timeout=15) as c:
        r=await c.get(base+'/api/matches/demo');r.raise_for_status();return r.json()['seq']


async def run(args):
    base=args.url.rstrip('/'); secondary=args.secondary_url.rstrip('/') if args.secondary_url else None
    start=await head(base); ready=asyncio.Queue(); gate=asyncio.Event(); live_head=None
    async def fan(i):
        target=secondary if secondary and i%2 else base
        lat=[]; observed=[]; replay=[]; last=start; buffered=[]
        async with websockets.connect(ws_url(target,start),open_timeout=20,max_size=4*1024*1024) as ws:
            while True:
                obj=json.loads(await asyncio.wait_for(ws.recv(),15))
                if obj['type']=='ball':
                    assert obj['seq']==last+1;last=obj['seq']
                if obj['type']=='sync':
                    assert obj['seq']==last;break
            await ready.put(i)
            # Buffer messages as they arrive before barrier. Timestamp at receive,
            # not after waiting for the other fans to finish connecting.
            while len(observed)<args.balls:
                obj=json.loads(await asyncio.wait_for(ws.recv(),15));received=time.time()
                if obj.get('type')!='ball':continue
                assert obj['seq']==last+1,(i,last,obj['seq']);last=obj['seq']
                buffered.append((last,(received-obj['created_at'])*1000))
                if not gate.is_set():continue
                for seq,elapsed in buffered:
                    if seq>live_head and len(observed)<args.balls:
                        observed.append(seq);lat.append(elapsed)
                buffered.clear()
        if i<args.reconnect:
            await asyncio.sleep(args.offline_seconds)
            # Reconnect to the other replica if a second URL was supplied.
            other=base if target==secondary else secondary or base
            current=await head(other)
            async with websockets.connect(ws_url(other,last),open_timeout=20) as ws:
                while True:
                    obj=json.loads(await asyncio.wait_for(ws.recv(),15))
                    if obj.get('type')=='ball':
                        assert obj['seq']==last+1;last=obj['seq'];replay.append(last)
                    if obj.get('type')=='sync':
                        assert obj['seq']==last and last>=current;break
        return {'observed':observed,'latencies_ms':lat,'replay':replay}
    tasks=[asyncio.create_task(fan(i)) for i in range(args.clients)]
    try:
        for _ in tasks: await asyncio.wait_for(ready.get(),25)
        live_head=await head(base);gate.set()
        results=await asyncio.gather(*tasks)
    finally:
        for t in tasks:
            if not t.done():t.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
    expected=list(range(live_head+1,live_head+1+args.balls));assert all(x['observed']==expected for x in results), 'Client missed common live window'
    lat=[v for x in results for v in x['latencies_ms']]
    report={'target':base,'secondary_target':secondary,'timestamp_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'clients':args.clients,'clients_per_target':[args.clients//2+args.clients%2,args.clients//2] if secondary else [args.clients],'balls_per_client':args.balls,'deliveries_received':len(lat),'first_seq':expected[0],'last_seq':expected[-1],'missing':0,'out_of_order':0,'duplicates':0,'p50_ms':round(statistics.median(lat),2),'p95_ms':round(percentile(lat,.95),2),'p99_ms':round(percentile(lat,.99),2),'max_ms':round(max(lat),2),'min_ms':round(min(lat),2),'under_1s':all(0<=x<1000 for x in lat),'reconnecting_clients':args.reconnect,'replayed_deliveries':sum(len(x['replay']) for x in results),'replay_order_correct':True,'scope':'Common live window after all sockets sync; latency from server delivery timestamp. Clock skew may invalidate absolute latency; no claim about hosting capacity.'}
    print(json.dumps(report,indent=2));pathlib.Path(args.output).parent.mkdir(parents=True,exist_ok=True);pathlib.Path(args.output).write_text(json.dumps(report,indent=2)+'\n');return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--url',default='http://localhost:8000');p.add_argument('--secondary-url');p.add_argument('--clients',type=int,default=50);p.add_argument('--balls',type=int,default=5);p.add_argument('--reconnect',type=int,default=10);p.add_argument('--offline-seconds',type=float,default=6);p.add_argument('--output',default='reports/local-load.json');a=p.parse_args();assert 0<=a.reconnect<=a.clients and a.clients>0 and a.balls>0;report=asyncio.run(run(a));raise SystemExit(0 if report['under_1s'] else 1)
