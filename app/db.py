from contextlib import contextmanager
from sqlalchemy import create_engine, event, select, text, String, Integer, Float, Boolean, JSON, ForeignKey, UniqueConstraint, Index
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
import time

class Base(DeclarativeBase): pass
class User(Base):
    __tablename__='users'
    id: Mapped[int]=mapped_column(primary_key=True)
    email: Mapped[str]=mapped_column(String(254), unique=True)
    name: Mapped[str]=mapped_column(String(80))
    password_hash: Mapped[str]=mapped_column(String(300))
    role: Mapped[str]=mapped_column(String(12), default='fan')
class Match(Base):
    __tablename__='matches'
    id: Mapped[str]=mapped_column(String(32), primary_key=True)
    state: Mapped[dict]=mapped_column(JSON)
    seq: Mapped[int]=mapped_column(Integer, default=0)
    next_at: Mapped[float]=mapped_column(Float, default=0)
class Ball(Base):
    __tablename__='balls'
    id: Mapped[int]=mapped_column(primary_key=True)
    match_id: Mapped[str]=mapped_column(ForeignKey('matches.id'))
    seq: Mapped[int]=mapped_column(Integer)
    data: Mapped[dict]=mapped_column(JSON)
    commentary: Mapped[str|None]=mapped_column(String(500),nullable=True)
    ai_status: Mapped[str]=mapped_column(String(16),default='pending')
    claim_until: Mapped[float]=mapped_column(Float,default=0)
    __table_args__=(UniqueConstraint('match_id','seq'),Index('ix_balls_ai','ai_status','claim_until','id'))
class Prediction(Base):
    __tablename__='predictions'
    id: Mapped[int]=mapped_column(primary_key=True)
    match_id: Mapped[str]=mapped_column(ForeignKey('matches.id'))
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    cycle: Mapped[int]=mapped_column(Integer)
    innings: Mapped[int]=mapped_column(Integer)
    over: Mapped[int]=mapped_column(Integer)
    bucket: Mapped[str]=mapped_column(String(5))
    points: Mapped[int|None]=mapped_column(Integer,nullable=True)
    voided: Mapped[bool]=mapped_column(Boolean,default=False)
    __table_args__=(UniqueConstraint('match_id','user_id','cycle','innings','over'),Index('ix_prediction_settle','match_id','cycle','innings','over'))
class Chat(Base):
    __tablename__='chat'
    id: Mapped[int]=mapped_column(primary_key=True)
    match_id: Mapped[str]=mapped_column(ForeignKey('matches.id'))
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    text: Mapped[str]=mapped_column(String(500))
    created_at: Mapped[float]=mapped_column(Float)
    __table_args__=(Index('ix_chat_match','match_id','id'),)
class ChatAttempt(Base):
    __tablename__='chat_attempts'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    created_at: Mapped[float]=mapped_column(Float)
    __table_args__=(Index('ix_attempt_user_time','user_id','created_at'),)
class StreamEvent(Base):
    __tablename__='stream_events'
    id: Mapped[int]=mapped_column(primary_key=True)
    match_id: Mapped[str]=mapped_column(ForeignKey('matches.id'))
    payload: Mapped[dict]=mapped_column(JSON)
    created_at: Mapped[float]=mapped_column(Float,default=time.time)
class Summary(Base):
    __tablename__='summaries'
    id: Mapped[int]=mapped_column(primary_key=True)
    match_id: Mapped[str]=mapped_column(ForeignKey('matches.id'))
    cycle: Mapped[int]=mapped_column(Integer)
    innings: Mapped[int]=mapped_column(Integer)
    facts: Mapped[dict]=mapped_column(JSON)
    highlights: Mapped[list|None]=mapped_column(JSON,nullable=True)
    ai_status: Mapped[str]=mapped_column(String(16),default='pending')
    claim_until: Mapped[float]=mapped_column(Float,default=0)
    __table_args__=(UniqueConstraint('match_id','cycle','innings'),)
class Subscription(Base):
    __tablename__='subscriptions'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    endpoint: Mapped[str]=mapped_column(String(2048),unique=True)
    data: Mapped[dict]=mapped_column(JSON)
class PushJob(Base):
    __tablename__='push_jobs'
    id: Mapped[int]=mapped_column(primary_key=True)
    seq: Mapped[int]=mapped_column(Integer,unique=True)
    payload: Mapped[dict]=mapped_column(JSON)
    done: Mapped[bool]=mapped_column(Boolean,default=False)
    claim_until: Mapped[float]=mapped_column(Float,default=0)
    __table_args__=(Index('ix_push_pending','done','claim_until'),)

class Database:
    def __init__(self,url):
        if url.startswith('postgres://'): url='postgresql+psycopg://'+url[len('postgres://'):]
        elif url.startswith('postgresql://'): url='postgresql+psycopg://'+url[len('postgresql://'):]
        self.sqlite=url.startswith('sqlite')
        self.engine=create_engine(url, pool_pre_ping=True, connect_args={'check_same_thread':False,'timeout':15} if self.sqlite else {})
        if self.sqlite:
            @event.listens_for(self.engine,'connect')
            def configure(conn,_):
                cur=conn.cursor(); cur.execute('PRAGMA journal_mode=WAL'); cur.execute('PRAGMA foreign_keys=ON'); cur.execute('PRAGMA busy_timeout=15000'); cur.close()
        self.Session=sessionmaker(self.engine,expire_on_commit=False)
    def initialize(self):
        # Serialize schema creation during concurrent replica startup.
        if not self.sqlite:
            with self.engine.begin() as conn:
                conn.execute(text('SELECT pg_advisory_xact_lock(82741623)')); Base.metadata.create_all(conn)
        else: Base.metadata.create_all(self.engine)
    @contextmanager
    def session(self,write=False):
        with self.Session() as s:
            try:
                if write and self.sqlite: s.execute(text('BEGIN IMMEDIATE'))
                yield s
                if write: s.commit()
            except BaseException:
                s.rollback(); raise
    def match(self,s,mid='demo',lock=False):
        q=select(Match).where(Match.id==mid)
        return s.scalar(q.with_for_update() if lock and not self.sqlite else q)
    def emit(self,s,mid,payload):
        # All event writers hold the match row lock (or SQLite write lock).
        s.add(StreamEvent(match_id=mid,payload=payload))
