"""Run inside a deployed app container: python -m scripts.production_status.
Prints only nonsecret operational metrics. Does not alter records."""
import json,time
from sqlalchemy import select, func
from app.config import Settings
from app.db import Database, Ball, Summary, Match


def run():
    settings=Settings(); db=Database(settings.database_url)
    with db.session() as s:
        match=s.get(Match,'demo')
        assert match is not None
        recent=s.scalars(select(Ball).order_by(Ball.seq.desc()).limit(120)).all()
        pending=s.scalar(select(func.count()).select_from(Ball).where(Ball.ai_status=='pending'))
        oldest=s.scalar(select(Ball).where(Ball.ai_status=='pending').order_by(Ball.seq).limit(1))
        summary_pending=s.scalar(select(func.count()).select_from(Summary).where(Summary.ai_status=='pending'))
        report={'production_mode':settings.production,'postgres_configured':not db.sqlite,'redis_configured':bool(settings.redis_url),'ai_configured':settings.ai_enabled,'push_configured':bool(settings.vapid_public_key and settings.vapid_private_key),'head_seq':match.seq,'simulator_lag_seconds':round(max(0,time.time()-match.next_at),2),'last_120_balls':len(recent),'recent_ai_commentary':sum(b.ai_status=='ai' for b in recent),'pending_commentary':pending,'oldest_pending_seconds':round(time.time()-oldest.data['created_at'],2) if oldest else 0,'pending_summaries':summary_pending}
    db.engine.dispose();print(json.dumps(report,indent=2))

if __name__=='__main__': run()
