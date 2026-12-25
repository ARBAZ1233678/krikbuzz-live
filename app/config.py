import os
from urllib.parse import urlparse
from dataclasses import dataclass
from dotenv import load_dotenv
load_dotenv()

def flag(key, default='false'):
    return os.getenv(key, default).lower() in ('1','true','yes')

@dataclass
class Settings:
    database_url: str = os.getenv('DATABASE_URL','sqlite:///./krikbuzz.db')
    jwt_secret: str = os.getenv('JWT_SECRET','local-development-only-secret-change-me')
    admin_email: str = os.getenv('ADMIN_EMAIL','')
    admin_password: str = os.getenv('ADMIN_PASSWORD','')
    simulator_enabled: bool = flag('SIMULATOR_ENABLED','true')
    ball_interval: float = float(os.getenv('BALL_INTERVAL','2.5'))
    production: bool = flag('PRODUCTION')
    redis_url: str = os.getenv('REDIS_URL','')
    ai_base_url: str = os.getenv('AI_BASE_URL','https://api.groq.com/openai/v1')
    ai_model: str = os.getenv('AI_MODEL','')
    ai_api_key: str = os.getenv('AI_API_KEY','')
    ai_batch_size: int = int(os.getenv('AI_BATCH_SIZE','12'))
    ai_batch_wait: float = float(os.getenv('AI_BATCH_WAIT','8'))
    vapid_public_key: str = os.getenv('VAPID_PUBLIC_KEY','')
    vapid_private_key: str = os.getenv('VAPID_PRIVATE_KEY','')
    vapid_subject: str = os.getenv('VAPID_SUBJECT','mailto:operator@example.test')
    @property
    def ai_enabled(self):
        return bool(self.ai_api_key and self.ai_model)
    def validate(self):
        if not 0.1 <= self.ball_interval <= 3:
            raise ValueError('BALL_INTERVAL must be between 0.1 and 3 seconds')
        if self.production:
            if self.ball_interval < 1: raise ValueError('Production interval must be >= 1 second')
            if not self.database_url.startswith(('postgresql','postgres://')): raise ValueError('Production requires PostgreSQL')
            if len(self.jwt_secret)<32 or 'replace' in self.jwt_secret or 'development' in self.jwt_secret: raise ValueError('Set secure JWT_SECRET')
            if not self.ai_enabled: raise ValueError('Production requires AI_MODEL and AI_API_KEY')
            if urlparse(self.ai_base_url).scheme!='https': raise ValueError('Production AI_BASE_URL must use HTTPS')
        if not 1 <= self.ai_batch_size <= 24: raise ValueError('AI_BATCH_SIZE must be between 1 and 24')
        if not 0 <= self.ai_batch_wait <= 60: raise ValueError('AI_BATCH_WAIT must be between 0 and 60 seconds')
        if bool(self.vapid_public_key)!=bool(self.vapid_private_key): raise ValueError('Configure both VAPID keys or neither')
        if self.admin_email and (len(self.admin_password)<12 or 'replace' in self.admin_password):
            raise ValueError('Set a strong ADMIN_PASSWORD or leave ADMIN_EMAIL empty')
