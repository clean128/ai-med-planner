"""
Enum definitions for AI Med Planner
"""
from enum import Enum


class PlanType(str, Enum):
    BASICO = "basico"
    PROFESIONAL = "profesional"
    EMPRESARIAL = "empresarial"


class CalendarProvider(str, Enum):
    INTERNAL = "internal"
    GOOGLE = "google"
    DOCTORALIA = "doctoralia"
    CALENDLY = "calendly"


class LeadSource(str, Enum):
    WHATSAPP = "whatsapp"
    WHATSAPP_TWILIO = "whatsapp_twilio"
    META_ADS = "meta_ads"
    TIKTOK = "tiktok"
    GOOGLE_ADS = "google_ads"
    ORGANIC = "organic"
    WEBSITE = "website"


class LeadStatus(str, Enum):
    NEW = "new"
    CONTACTED = "contacted"
    QUALIFIED = "qualified"
    APPOINTMENT_SCHEDULED = "appointment_scheduled"
    NOT_INTERESTED = "not_interested"
    NO_RESPONSE = "no_response"


class AppointmentStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class SubscriptionStatus(str, Enum):
    TRIAL = "trial"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class SubscriptionPlan(str, Enum):
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"
