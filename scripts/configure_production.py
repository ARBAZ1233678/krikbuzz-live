"""Interactive, local-only production env generator. Never prints secrets or overwrites files."""
import getpass
import re
import secrets
import base64
import os
from pathlib import Path
from urllib.parse import urlparse
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization


def b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b'=').decode()


def env_value(value):
    # Compose dotenv supports single-quoted literal values; refuse newline/quote injection.
    if any(x in value for x in ('\n', '\r', "'")):
        raise ValueError('Values cannot contain newlines or single quotes')
    return "'"+value+"'"


def main():
    path=Path('.env.production')
    if path.exists():
        raise SystemExit('.env.production already exists. Edit it privately instead of overwriting it.')
    domain=input('Public DNS hostname (e.g. cricket.example.com, no https://): ').strip().lower()
    if not re.fullmatch(r'(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}',domain):
        raise SystemExit('Enter a real DNS hostname pointed at your server.')
    contact=input('Contact email for Web Push: ').strip()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',contact): raise SystemExit('Invalid contact email')
    base=input('OpenAI-compatible AI base URL [https://api.groq.com/openai/v1]: ').strip() or 'https://api.groq.com/openai/v1'
    parsed=urlparse(base)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment: raise SystemExit('Enter a valid HTTPS AI base URL')
    model=input('AI model ID from your provider dashboard: ').strip()
    key=getpass.getpass('AI API key (hidden): ').strip()
    if not model or not key: raise SystemExit('Real model ID and API key required.')
    admin=input('Dedicated admin email (not a fan account): ').strip()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',admin): raise SystemExit('Invalid admin email')
    password=getpass.getpass('Admin password (at least 12 characters, hidden): ')
    if len(password)<12: raise SystemExit('Admin password too short')
    k=ec.generate_private_key(ec.SECP256R1())
    vals={'APP_ENV_FILE':'.env.production','DOMAIN':domain,'PRODUCTION':'true','JWT_SECRET':secrets.token_urlsafe(48),'POSTGRES_PASSWORD':secrets.token_urlsafe(36),'ADMIN_EMAIL':admin,'ADMIN_PASSWORD':password,'SIMULATOR_ENABLED':'true','BALL_INTERVAL':'2.5','AI_BASE_URL':base,'AI_MODEL':model,'AI_API_KEY':key,'AI_BATCH_SIZE':'12','AI_BATCH_WAIT':'8','VAPID_PUBLIC_KEY':b64(k.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)),'VAPID_PRIVATE_KEY':b64(k.private_numbers().private_value.to_bytes(32,'big')),'VAPID_SUBJECT':'mailto:'+contact}
    contents='# Private production configuration. Never commit or share.\n'+''.join(f'{key}={env_value(val)}\n' for key,val in vals.items())
    # O_EXCL avoids even a concurrent accidental overwrite; 0600 on POSIX.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f: f.write(contents)
    print('Created private .env.production. Configure DNS and run the HTTPS Compose command in SUBMISSION.md.')

if __name__=='__main__': main()
