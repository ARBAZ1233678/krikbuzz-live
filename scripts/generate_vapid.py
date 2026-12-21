#!/usr/bin/env python3
"""Print a new VAPID pair. Run locally; copy output into a PRIVATE .env only."""
import base64
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization

def b64(data):return base64.urlsafe_b64encode(data).rstrip(b'=').decode()
k=ec.generate_private_key(ec.SECP256R1()); public=k.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
print('VAPID_PUBLIC_KEY='+b64(public));print('VAPID_PRIVATE_KEY='+b64(k.private_numbers().private_value.to_bytes(32,'big')))
