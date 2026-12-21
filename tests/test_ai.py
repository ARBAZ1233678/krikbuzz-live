from unittest.mock import AsyncMock
import pytest
from app.ai import AI,commentary_facts,variants,summary_variants,abusive
from app.config import Settings
from app.cricket import new_match,advance,public_state

@pytest.fixture
def sample():
    s,b,_=advance(new_match(),{'bat_runs':4,'extra':0,'extra_type':None,'wicket':False},1,0)
    return b,{**public_state(s,1),'recent_balls':[b]}

@pytest.fixture
def ai(): return AI(Settings(ai_api_key='test-only-not-real',ai_model='mock-model'))

async def test_model_generated_commentary_validated(ai,sample):
    b,_=sample
    ai.json=AsyncMock(return_value={'lines':{'1':variants(b)[1],'2':'Travis Head hit 999 runs.'}})
    assert await ai.commentary([(1,b),(2,b)])==[(1,variants(b)[1])]
    assert 'deliveries' in ai.json.call_args.args[1]

async def test_model_tool_route_and_guard(ai,sample):
    b,s=sample
    ai.json=AsyncMock(return_value={'intent':'top_scorer','player':None,'team':None})
    r=await ai.ask('Who is the top scorer?',s);assert r['grounded'] and 'Travis Head: 4 runs' in r['answer']
    ai.json=AsyncMock(return_value={'intent':'score','player':'Made up player','team':None})
    assert not (await ai.ask('What is the current score?',s))['grounded']
    ai.json=AsyncMock(return_value={'intent':'score','player':None,'team':None})
    assert not (await ai.ask('What is the weather?',s))['grounded']
    assert ai.json.await_count==0
    ai.json=AsyncMock(side_effect=RuntimeError('provider outage'))
    assert (await ai.ask('What is the current score?',s))['grounded']

async def test_model_moderation(ai):
    ai.json=AsyncMock(return_value={'allowed':False});assert not await ai.moderate('You deserve to be harmed')
    ai.json=AsyncMock(return_value={'allowed':True});assert await ai.moderate('Poor bowling this over')
    ai.json=AsyncMock(return_value={'allowed':'yes'})
    with pytest.raises(ValueError): await ai.moderate('Test')
    assert abusive('you are an 1d1ot')

async def test_three_highlights(ai):
    f={'team':'AUS','runs':100,'wickets':4,'overs':'20.0','top_scorer':'Travis Head','top_runs':50,'extras':4};h=[x[0] for x in summary_variants(f)];ai.json=AsyncMock(return_value={'highlights':h});assert await ai.summary(f)==h
    ai.json=AsyncMock(return_value={'highlights':[h[0],h[1],'Fake 500 runs']})
    with pytest.raises(ValueError): await ai.summary(f)
