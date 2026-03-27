"""
Helper utilities for AI Med Planner
"""
import hashlib
import secrets
import uuid
import re
from datetime import datetime, timezone
from typing import List, Dict
from pydantic import BaseModel


def hash_password(password: str) -> str:
    """Hash a password using SHA-256"""
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against its hash"""
    return hash_password(password) == password_hash


def generate_token() -> str:
    """Generate a secure random token"""
    return secrets.token_urlsafe(32)


def generate_slug(name: str) -> str:
    """Generate a URL-friendly slug from a name"""
    slug = name.lower()
    slug = re.sub(r'[^a-z0-9\s-]', '', slug)
    slug = re.sub(r'[\s_-]+', '-', slug)
    slug = slug.strip('-')
    return f"{slug}-{str(uuid.uuid4())[:8]}"


def serialize_doc(obj) -> dict:
    """Serialize a Pydantic model or dict for MongoDB storage"""
    if hasattr(obj, 'model_dump'):
        doc = obj.model_dump()
    else:
        doc = dict(obj)
    
    for key, value in doc.items():
        if isinstance(value, datetime):
            doc[key] = value.isoformat()
        elif isinstance(value, dict):
            doc[key] = serialize_doc(value)
        elif isinstance(value, list):
            doc[key] = [serialize_doc(item) if isinstance(item, (dict, BaseModel)) else item for item in value]
    return doc


def deserialize_datetime(doc: dict, fields: List[str]) -> dict:
    """Convert ISO date strings back to datetime objects"""
    for field in fields:
        if field in doc and isinstance(doc[field], str):
            try:
                dt = datetime.fromisoformat(doc[field].replace('Z', '+00:00'))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                doc[field] = dt
            except:
                pass
    return doc


# Token management cache (backed by MongoDB)
token_cache: Dict[str, str] = {}  # token -> clinic_id


async def store_token(db, token: str, clinic_id: str):
    """Store token in both cache and MongoDB"""
    token_cache[token] = clinic_id
    await db.auth_tokens.update_one(
        {"token": token},
        {"$set": {
            "token": token,
            "clinic_id": clinic_id,
            "created_at": datetime.now(timezone.utc).isoformat()
        }},
        upsert=True
    )


async def verify_token_async(db, token: str) -> str:
    """Verify token and return clinic_id. Check cache first, then MongoDB."""
    # Check cache first
    if token in token_cache:
        return token_cache[token]
    
    # Check MongoDB
    token_doc = await db.auth_tokens.find_one({"token": token})
    if token_doc:
        # Update cache
        token_cache[token] = token_doc["clinic_id"]
        return token_doc["clinic_id"]
    
    return None


async def invalidate_token(db, token: str):
    """Remove token from cache and MongoDB"""
    if token in token_cache:
        del token_cache[token]
    await db.auth_tokens.delete_one({"token": token})
