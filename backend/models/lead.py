"""
Lead and Message models for AI Med Planner
"""
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from datetime import datetime, timezone
import uuid

from .enums import LeadSource, LeadStatus


class Lead(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    clinic_id: str
    
    # Contact Info
    name: Optional[str] = None
    phone: str
    email: Optional[str] = None
    
    # Source & Tracking
    source: LeadSource = LeadSource.WHATSAPP
    campaign_id: Optional[str] = None
    ad_id: Optional[str] = None
    utm_source: Optional[str] = None
    utm_medium: Optional[str] = None
    utm_campaign: Optional[str] = None
    
    # Qualification
    status: LeadStatus = LeadStatus.NEW
    score: int = 0  # 1-10
    interested_service: Optional[str] = None
    notes: Optional[str] = None
    ai_summary: Optional[str] = None
    
    # Conversation
    conversation_id: Optional[str] = None
    last_message_at: Optional[datetime] = None
    
    # Metadata
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Message(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    clinic_id: str
    conversation_id: str
    lead_id: Optional[str] = None
    
    # Content
    content: str
    is_from_patient: bool = True
    is_ai_response: bool = False
    
    # WhatsApp specific
    wa_message_id: Optional[str] = None
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
