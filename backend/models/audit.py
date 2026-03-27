from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

class AuditAction(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    LOGIN = "login"
    LOGOUT = "logout"
    EXPORT = "export"
    INVITE = "invite"
    PERMISSION_CHANGE = "permission_change"
    SUBSCRIPTION_CHANGE = "subscription_change"
    IMPERSONATE = "impersonate"

class AuditLog(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    
    organization_id: Optional[str] = None
    user_id: str
    user_email: str
    
    action: AuditAction
    resource_type: str
    resource_id: Optional[str] = None
    
    # Detalles
    changes: Optional[dict] = None
    metadata: Optional[dict] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AuditLogCreate(BaseModel):
    action: AuditAction
    resource_type: str
    resource_id: Optional[str] = None
    changes: Optional[dict] = None
    metadata: Optional[dict] = None
