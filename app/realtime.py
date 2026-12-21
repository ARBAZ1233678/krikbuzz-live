import asyncio, logging
from collections import defaultdict
log=logging.getLogger(__name__)

class Hub:
    """Each replica reads the durable outbox; Redis only wakes the reader sooner.
    A single reader per replica broadcasts to bounded, independent client queues.
    """
    def __init__(self,service,redis_url):
        self.service=service; self.redis_url=redis_url; self.redis=None; self.cursor=0; self.clients=defaultdict(set); self.wake=asyncio.Event(); self.tasks=[]
    async def start(self):
        self.cursor=await asyncio.to_thread(self.service.event_head)
        self.tasks=[asyncio.create_task(self.reader())]
        if self.redis_url: self.tasks.append(asyncio.create_task(self.redis_listener()))
    async def close(self):
        for t in self.tasks: t.cancel()
        await asyncio.gather(*self.tasks,return_exceptions=True)
        if self.redis: await self.redis.aclose()
    def subscribe(self,mid):
        q=asyncio.Queue(maxsize=512); self.clients[mid].add(q); return q
    def unsubscribe(self,mid,q): self.clients[mid].discard(q)
    async def notify(self):
        self.wake.set()
        if self.redis:
            try: await asyncio.wait_for(self.redis.publish('krikbuzz.events','changed'),.25)
            except Exception: pass # periodic outbox polling remains authoritative
    async def reader(self):
        while True:
            try:
                self.wake.clear()
                events=await asyncio.to_thread(self.service.events,self.cursor)
                for eid,mid,payload in events:
                    self.cursor=eid
                    for q in tuple(self.clients[mid]):
                        try: q.put_nowait(payload)
                        except asyncio.QueueFull:
                            self.clients[mid].discard(q)
                            while not q.empty(): q.get_nowait()
                            q.put_nowait(None) # reconnect from last acknowledged seq
                if len(events)==500: continue
                try: await asyncio.wait_for(self.wake.wait(),.12)
                except asyncio.TimeoutError: pass
            except asyncio.CancelledError: raise
            except Exception: log.exception('Outbox read failed'); await asyncio.sleep(.5)
    async def redis_listener(self):
        import redis.asyncio as redis
        self.redis=redis.from_url(self.redis_url,socket_connect_timeout=2,socket_timeout=3)
        while True:
            try:
                async with self.redis.pubsub() as ps:
                    await ps.subscribe('krikbuzz.events')
                    while True:
                        msg=await ps.get_message(ignore_subscribe_messages=True,timeout=1)
                        if msg: self.wake.set()
                        await asyncio.sleep(.01)
            except asyncio.CancelledError: raise
            except Exception: log.warning('Redis unavailable; database polling active'); await asyncio.sleep(1)
