"""
Appointment models for AI Med Planner
"""
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from datetime import datetime, timezone
import uuid

from .enums import AppointmentStatus, CalendarProvider, LeadSource


class Appointment(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    clinic_id: str
    lead_id: Optional[str] = None
    
    # Patient Info
    patient_name: str
    patient_phone: str
    patient_email: Optional[str] = None
    
    # Appointment Details
    service_id: Optional[str] = None
    service_name: str
    appointment_date: datetime
    duration_minutes: int = 30
    
    # Status
    status: AppointmentStatus = AppointmentStatus.PENDING
    notes: Optional[str] = None
    
    # External System
    external_id: Optional[str] = None  # ID in Doctoralia/Google/etc
    external_provider: Optional[CalendarProvider] = None
    
    # Source
    source: LeadSource = LeadSource.ORGANIC
    booked_via_ai: bool = False
    
    # Transport (Uber integration)
    requires_transport: bool = False
    transport_requested: bool = False
    transport_pickup_address: Optional[str] = None
    transport_dropoff_address: Optional[str] = None
    uber_voucher_code: Optional[str] = None
    uber_voucher_sent: bool = False
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
