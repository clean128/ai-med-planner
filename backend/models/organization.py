from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

class SubscriptionPlan(str, Enum):
    TRIAL = "trial"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"
    CUSTOM = "custom"

class SubscriptionStatus(str, Enum):
    TRIAL = "trial"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELED = "canceled"
    SUSPENDED = "suspended"

# Límites por plan (seats = usuarios, NO clínicas)
PLAN_LIMITS = {
    "trial": {
        "max_clinics": 1,
        "max_seats": 1,
        "max_messages_month": 100,
        "max_appointments_month": 50,
        "features": ["whatsapp", "calendar"],
        "price_mxn": 0,
        "trial_days": 14
    },
    "starter": {
        "max_clinics": 1,
        "max_seats": 1,
        "max_messages_month": 1000,
        "max_appointments_month": 500,
        "features": ["whatsapp", "calendar", "reminders", "basic_analytics"],
        "price_mxn": 1499
    },
    "professional": {
        "max_clinics": 3,
        "max_seats": 3,
        "max_messages_month": 5000,
        "max_appointments_month": 2000,
        "features": ["whatsapp", "calendar", "reminders", "analytics", "multi_clinic", "team_management", "export_data"],
        "price_mxn": 2499
    },
    "enterprise": {
        "max_clinics": 10,
        "max_seats": 20,
        "max_messages_month": 50000,
        "max_appointments_month": 10000,
        "features": ["whatsapp", "calendar", "reminders", "analytics", "multi_clinic", "team_management", "export_data", "api_access", "white_label", "priority_support", "audit_log"],
        "price_mxn": 4999
    },
    "custom": {
        "max_clinics": -1,
        "max_seats": -1,
        "max_messages_month": -1,
        "max_appointments_month": -1,
        "features": ["all"],
        "price_mxn": 0
    }
}

class Organization(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    
    # Identidad
    name: str
    slug: str
    logo_url: Optional[str] = None
    tax_id: Optional[str] = None
    
    # Contacto fiscal
    billing_email: Optional[str] = None
    billing_name: Optional[str] = None
    billing_address: Optional[str] = None
    
    # Owner
    owner_id: str
    
    # Suscripción
    plan: SubscriptionPlan = SubscriptionPlan.TRIAL
    subscription_status: SubscriptionStatus = SubscriptionStatus.TRIAL
    trial_ends_at: Optional[datetime] = None
    
    # Límites custom (solo para plan CUSTOM)
    custom_max_clinics: Optional[int] = None
    custom_max_seats: Optional[int] = None
    custom_max_messages: Optional[int] = None
    custom_price_mxn: Optional[int] = None
    
    # Stripe
    stripe_customer_id: Optional[str] = None
    stripe_subscription_id: Optional[str] = None
    
    # Usage tracking
    current_period_start: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    current_period_end: Optional[datetime] = None
    messages_used: int = 0
    appointments_used: int = 0
    
    # Metadata
    is_test: bool = False
    notes: Optional[str] = None
    
    # Timestamps
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    
    @property
    def limits(self) -> dict:
        if self.plan == SubscriptionPlan.CUSTOM:
            return {
                "max_clinics": self.custom_max_clinics or -1,
                "max_seats": self.custom_max_seats or -1,
                "max_messages_month": self.custom_max_messages or -1,
            }
        return PLAN_LIMITS[self.plan.value]
    
    def can_add_user(self, current_user_count: int) -> bool:
        max_seats = self.limits["max_seats"]
        if max_seats == -1:
            return True
        return current_user_count < max_seats
    
    def can_add_clinic(self, current_clinic_count: int) -> bool:
        max_clinics = self.limits["max_clinics"]
        if max_clinics == -1:
            return True
        return current_clinic_count < max_clinics


class OrganizationCreate(BaseModel):
    name: str
    slug: Optional[str] = None
    billing_email: Optional[str] = None


class OrganizationUpdate(BaseModel):
    name: Optional[str] = None
    logo_url: Optional[str] = None
    tax_id: Optional[str] = None
    billing_email: Optional[str] = None
    billing_name: Optional[str] = None
    billing_address: Optional[str] = None
    notes: Optional[str] = None
