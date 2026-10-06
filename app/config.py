from __future__ import annotations
import os
from dataclasses import dataclass

@dataclass(frozen=True)
class Config:
    port: int
    secret_key: str
    password_hash: str

def load_config() -> Config:
    return Config(
        port=int(os.getenv("SG_GATEWAY_PORT", "63443")),
        secret_key=os.getenv("SG_GATEWAY_SECRET_KEY", "change-me"),
        password_hash=os.getenv("SG_GATEWAY_ADMIN_PASSWORD_HASH", ""),
    )
