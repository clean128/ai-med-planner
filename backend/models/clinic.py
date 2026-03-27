"""
Clinic models for AI Med Planner
"""
from pydantic import BaseModel, Field, EmailStr, ConfigDict
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
import uuid

from .enums import (
    CalendarProvider, SubscriptionStatus, SubscriptionPlan, PlanType
)


class ClinicService(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: Optional[str] = None
    duration_minutes: int = 30
    price: Optional[float] = None
    price_from: bool = False  # "Desde $X"
    is_active: bool = True


class ClinicSchedule(BaseModel):
    day: str  # monday, tuesday, etc.
    is_open: bool = True
    open_time: Optional[str] = "09:00"
    close_time: Optional[str] = "18:00"
    break_start: Optional[str] = None
    break_end: Optional[str] = None


class ClinicLocation(BaseModel):
    address: str
    city: str
    state: Optional[str] = None
    country: str = "México"
    postal_code: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    references: Optional[str] = None
    google_maps_url: Optional[str] = None


class AIAssistantConfig(BaseModel):
    greeting_message: str = "¡Hola! 👋 Soy el asistente de {clinic_name}. ¿En qué puedo ayudarte?"
    personality: str = "professional"  # professional, friendly, formal
    language: str = "es"
    
    # Rules
    can_schedule_appointments: bool = True
    can_provide_prices: bool = True
    can_answer_medical_questions: bool = False
    emergency_message: str = "Esto parece una urgencia. Déjame transferirte con un asesor que pueda ayudarte de inmediato."
    out_of_hours_message: str = "Nuestro horario de atención es {schedule}. Te responderemos en cuanto abramos."
    
    # Custom FAQs
    faqs: List[Dict[str, str]] = []
    
    # Qualification questions
    qualification_questions: List[str] = [
        "¿Es tu primera vez visitándonos?",
        "¿Qué servicio te interesa?",
        "¿Tienes algún padecimiento actual?"
    ]


class CalendarIntegration(BaseModel):
    provider: CalendarProvider = CalendarProvider.INTERNAL
    is_connected: bool = False
    credentials: Optional[Dict[str, Any]] = None
    external_id: Optional[str] = None  # ID in external system
    
    # Doctoralia specific
    doctoralia_facility_id: Optional[str] = None
    doctoralia_doctor_id: Optional[str] = None
    doctoralia_address_id: Optional[str] = None


class WhatsAppIntegration(BaseModel):
    is_connected: bool = False
    phone_number: Optional[str] = None
    phone_number_id: Optional[str] = None
    business_account_id: Optional[str] = None
    access_token: Optional[str] = None
    webhook_verify_token: Optional[str] = None


class Clinic(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    
    # Basic Info
    name: str
    slug: str  # URL-friendly identifier
    specialty: str
    description: Optional[str] = None
    logo_url: Optional[str] = None
    website: Optional[str] = None
    
    # Contact
    email: EmailStr
    phone: str
    phone_secondary: Optional[str] = None
    
    # Location
    location: Optional[ClinicLocation] = None
    
    # Services
    services: List[ClinicService] = []
    
    # Schedule
    schedule: List[ClinicSchedule] = []
    
    # Team
    doctor_name: str
    doctor_title: str = "Dr."
    doctor_license: Optional[str] = None
    doctor_photo_url: Optional[str] = None
    doctor_bio: Optional[str] = None
    
    # AI Assistant
    ai_config: AIAssistantConfig = Field(default_factory=AIAssistantConfig)
    
    # Integrations
    calendar_integration: CalendarIntegration = Field(default_factory=CalendarIntegration)
    whatsapp_integration: WhatsAppIntegration = Field(default_factory=WhatsAppIntegration)
    
    # Subscription & Billing
    subscription_status: SubscriptionStatus = SubscriptionStatus.TRIAL
    subscription_plan: SubscriptionPlan = SubscriptionPlan.STARTER
    trial_ends_at: Optional[datetime] = None
    subscription_id: Optional[str] = None  # Stripe subscription ID
    customer_id: Optional[str] = None  # Stripe customer ID
    
    # Plan & Status
    plan: PlanType = PlanType.BASICO
    is_active: bool = True
    
    # Metadata
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ClinicCreate(BaseModel):
    name: str
    specialty: str
    email: EmailStr
    phone: str
    doctor_name: str
    doctor_title: str = "Dr."
    password: str


class ClinicUpdate(BaseModel):
    name: Optional[str] = None
    specialty: Optional[str] = None
    description: Optional[str] = None
    phone: Optional[str] = None
    phone_secondary: Optional[str] = None
    website: Optional[str] = None
    logo_url: Optional[str] = None
    location: Optional[ClinicLocation] = None
    services: Optional[List[ClinicService]] = None
    schedule: Optional[List[ClinicSchedule]] = None
    doctor_name: Optional[str] = None
    doctor_title: Optional[str] = None
    doctor_license: Optional[str] = None
    doctor_photo_url: Optional[str] = None
    doctor_bio: Optional[str] = None
    ai_config: Optional[AIAssistantConfig] = None
    whatsapp_integration: Optional[WhatsAppIntegration] = None
    calendar_integration: Optional[CalendarIntegration] = None
