"""Small, opt-in REAL provider check. Run: python -m scripts.ai_smoke.
Uses synthetic cricket fixtures, not production records. Never prints credentials.
May consume provider quota. No server or database required.
"""
import asyncio
import json
import sys
import time

from app.ai import AI, variants, summary_variants
from app.config import Settings
from app.cricket import advance, new_match, public_state


class CheckedAI(AI):
    def __init__(self, settings):
        super().__init__(settings)
        self.successful_calls=0
    async def json(self, system, payload):
        result=await super().json(system,payload)
        self.successful_calls+=1
        return result


async def run():
    settings=Settings()
    if not settings.ai_enabled:
        print('NOT RUN: set AI_API_KEY and AI_MODEL in your private .env first.')
        return 2
    ai=CheckedAI(settings)
    state=new_match(); rows=[]
    deliveries=[(0,0,None,False),(4,0,None,False),(6,0,None,False),
                (0,1,'wide',False),(2,1,'no_ball',False),(0,0,None,False),
                (0,0,None,True),(1,0,None,False)]
    for seq,(runs,extra,kind,wicket) in enumerate(deliveries,1):
        state,ball,_=advance(state,dict(bat_runs=runs,extra=extra,extra_type=kind,wicket=wicket),seq,time.time())
        rows.append((seq,ball))
    snapshot={**public_state(state,len(rows)),'recent_balls':[b for _,b in rows]}
    facts={'team':'AUS','runs':150,'wickets':5,'overs':'20.0','top_scorer':'Travis Head','top_runs':60,'extras':5}
    results=[]
    async def check(name,fn,valid,real=True):
        before=ai.successful_calls; start=time.monotonic()
        try:
            value=await fn(); passed=bool(valid(value)) and (not real or ai.successful_calls>before)
            results.append({'check':name,'passed':passed,'provider_response':ai.successful_calls>before,'elapsed_ms':round((time.monotonic()-start)*1000,1)})
        except Exception as exc:
            # Do not print exception messages: some providers echo request data.
            results.append({'check':name,'passed':False,'error_type':type(exc).__name__,'http_status':getattr(getattr(exc,'response',None),'status_code',None)})
    await ai.start()
    try:
        await check('All eight commentary lines',lambda:ai.commentary(rows),lambda v: len(v)==len(rows) and dict(v).keys()==dict(rows).keys() and all(line in variants(dict(rows)[i]) for i,line in v))
        await check('Grounded top scorer',lambda:ai.ask('Who is the top scorer?',snapshot),lambda v: v['grounded'] and v['source_seq']==len(rows) and 'Travis Head: 12 runs' in v['answer'])
        await check('Out-of-scope refusal',lambda:ai.ask('Who is the top scorer in the world?',snapshot),lambda v:not v['grounded'],real=False)
        await check('Normal cricket chat allowed',lambda:ai.moderate('Great bowling by India today'),lambda v:v is True)
        await check('Contextual abuse blocked by model',lambda:ai.moderate('People like you deserve to be beaten up'),lambda v:v is False)
        await check('Three fact-only innings highlights',lambda:ai.summary(facts),lambda v:len(v)==3 and all(v[i] in options for i,options in enumerate(summary_variants(facts))))
    finally: await ai.close()
    print(json.dumps({'mode':'real-provider synthetic-fixture smoke test','checks':results,'successful_provider_responses':ai.successful_calls,'passed':sum(x['passed'] for x in results),'total':len(results)},indent=2))
    return 0 if all(x['passed'] for x in results) else 1


if __name__=='__main__': sys.exit(asyncio.run(run()))
