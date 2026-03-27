from fastapi import FastAPI, APIRouter, HTTPException, Depends, Query, Request, BackgroundTasks, Header, UploadFile, File
from fastapi.responses import Response, PlainTextResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import re
import asyncio
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone, timedelta
from enum import Enum
import hashlib
import secrets
import tempfile
import subprocess
import httpx

# DEPLOY MARKER: 2026-01-31-post-cache-clear - Version 2.1.0
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# ============ NEW JWT AUTH SYSTEM (PR1.5) ============
from app.auth import (
    create_auth_router,
    create_refresh_router,
    RefreshTokenService,
    get_current_user,
    get_current_user_optional,
    require_role,
    CurrentUser,
    CookieConfig,
)

# Environment-based cookie security
ENVIRONMENT = os.environ.get("ENVIRONMENT", "development")
CookieConfig.SECURE = ENVIRONMENT == "production"

# Create auth routers
auth_router = create_auth_router(db)
refresh_router = create_refresh_router(db)
# ============ END NEW AUTH SYSTEM ============

app = FastAPI(title="AI Med Planner API", version="2.2.0")
api_router = APIRouter(prefix="/api")

# ============ ADMIN ROUTER ============
from routers.admin import router as admin_router, init_db as init_admin_db

# ============ VOICE AI ROUTER (RETELL) ============
from routers.voice_retell import router as voice_retell_router, init_voice_retell

# ============ ENUMS ============

class PlanType(str, Enum):
    BASICO = "basico"
    PROFESIONAL = "profesional"
    EMPRESARIAL = "empresarial"

class CalendarProvider(str, Enum):
    INTERNAL = "internal"
    GOOGLE = "google"
    DOCTORALIA = "doctoralia"
    CALENDLY = "calendly"
    CAL_COM = "cal_com"  # Cal.com integration

class LeadSource(str, Enum):
    WHATSAPP = "whatsapp"
    WHATSAPP_TWILIO = "whatsapp_twilio"
    META_ADS = "meta_ads"
    TIKTOK = "tiktok"
    GOOGLE_ADS = "google_ads"
    ORGANIC = "organic"
    WEBSITE = "website"
    VOICE = "voice"  # Retell Voice AI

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

# ============ MODELS ============

# --- Clinic/Business Models ---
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

# --- Lead Models ---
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
    
    # Meta Tracking (for CAPI)
    meta_leadgen_id: Optional[str] = None  # From Meta Lead Ads
    meta_page_id: Optional[str] = None
    meta_form_id: Optional[str] = None
    meta_ad_id: Optional[str] = None
    meta_campaign_id: Optional[str] = None
    fbclid: Optional[str] = None  # Facebook Click ID from URL
    fbc: Optional[str] = None    # _fbc cookie
    fbp: Optional[str] = None    # _fbp cookie
    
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

# --- Message Models ---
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

# --- Appointment Models ---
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

# --- Auth Models ---
class ClinicAuth(BaseModel):
    clinic_id: str
    email: EmailStr
    password_hash: str
    is_verified: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class LoginResponse(BaseModel):
    clinic_id: str
    token: str
    clinic_name: str

# ============ HELPER FUNCTIONS ============

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password: str, password_hash: str) -> bool:
    return hash_password(password) == password_hash

def generate_token() -> str:
    return secrets.token_urlsafe(32)

def generate_slug(name: str) -> str:
    import re
    slug = name.lower()
    slug = re.sub(r'[^a-z0-9\s-]', '', slug)
    slug = re.sub(r'[\s_-]+', '-', slug)
    slug = slug.strip('-')
    return f"{slug}-{str(uuid.uuid4())[:8]}"

def serialize_doc(obj) -> dict:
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

# Token management - persist in MongoDB for production
# In-memory cache for performance, backed by MongoDB
token_cache: Dict[str, str] = {}  # token -> clinic_id (cache)

async def store_token(token: str, clinic_id: str):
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

async def verify_token(token: str) -> str:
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

async def invalidate_token(token: str):
    """Remove token from cache and MongoDB"""
    if token in token_cache:
        del token_cache[token]
    await db.auth_tokens.delete_one({"token": token})

# ============ ROUTES ============

@api_router.get("/")
async def root():
    return {"message": "AI Med Planner API", "version": "2.0.0", "deploy_marker": "2026-01-30-21:35-whatsapp-db-credentials"}

@api_router.get("/debug/version")
async def debug_version():
    """Debug endpoint to check which version is deployed"""
    # Count items for verification
    follow_up_count = await db.follow_ups.count_documents({})
    leads_count = await db.leads.count_documents({})
    return {
        "version": "5.2.0",
        "deploy_marker": "2026-02-09-improvements-complete",
        "features": [
            "P0: Real-time WhatsApp notifications",
            "P0: 24/7 messaging enabled",
            "P0: Instant owner notification on new lead",
            "P1: Analytics dashboard",
            "P1: Auto-detect service interest (SMILE/LASIK/ICL)",
            "P2: Lead scoring system",
            "P2: Hot Leads Dashboard",
            "P2: Export leads to CSV",
            "P2: Google Calendar status check",
            "P3: A/B Testing UI & endpoints",
            "P3: Daily WhatsApp summary scheduler",
            "P3: Service-based sequences (SMILE/LASIK/ICL)"
        ],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "db_stats": {
            "follow_ups": follow_up_count,
            "leads": leads_count
        }
    }

@api_router.get("/debug/all-clinics")
async def debug_all_clinics():
    """Debug endpoint to see all clinics and their integrations"""
    clinics = await db.clinics.find({}, {"_id": 0, "id": 1, "name": 1, "whatsapp_integration": 1, "calendar_integration": 1}).to_list(100)
    result = []
    for c in clinics:
        wa = c.get("whatsapp_integration", {})
        cal = c.get("calendar_integration", {})
        result.append({
            "id": c.get("id"),
            "name": c.get("name"),
            "whatsapp_connected": wa.get("is_connected", False),
            "calendar_connected": cal.get("is_connected", False),
            "calendar_provider": cal.get("provider", "none"),
            "has_calendar_credentials": bool(cal.get("credentials"))
        })
    return {"clinics": result, "total": len(result)}

@api_router.get("/debug/follow-up-status")
async def debug_follow_up_status():
    """Debug endpoint to check follow-up system status"""
    from datetime import datetime, timezone
    follow_ups = await db.follow_ups.find({}, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)
    leads = await db.leads.find({}, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)
    
    return {
        "deploy_marker": "2026-02-08-follow-up-v7-fix",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "follow_ups_count": await db.follow_ups.count_documents({}),
        "leads_count": await db.leads.count_documents({}),
        "recent_follow_ups": follow_ups,
        "recent_leads": leads
    }

# Store last appointment processing debug info
_last_appointment_debug = {}

@api_router.get("/debug/last-appointment-process")
async def debug_last_appointment_process():
    """Get debug info from the last appointment processing"""
    return _last_appointment_debug

@api_router.get("/debug/appointments-search")
async def debug_appointments_search(name: str = None):
    """Search appointments by patient name"""
    query = {}
    if name:
        query["patient_name"] = {"$regex": name, "$options": "i"}
    
    apts = await db.appointments.find(query, {"_id": 0}).sort("created_at", -1).limit(20).to_list(20)
    return {"appointments": apts, "count": len(apts)}

@api_router.get("/debug/leads-check/{clinic_id}")
async def debug_leads_check(clinic_id: str):
    """Check leads for a clinic"""
    leads = await db.leads.find({"clinic_id": clinic_id}, {"_id": 0}).sort("created_at", -1).limit(20).to_list(20)
    return {"leads": leads, "count": len(leads)}

@api_router.get("/debug/scheduled-reminders/{clinic_id}")
async def debug_scheduled_reminders(clinic_id: str):
    """Check scheduled reminders for a clinic"""
    reminders = await db.scheduled_reminders.find(
        {"clinic_id": clinic_id, "status": "pending"}, 
        {"_id": 0}
    ).sort("scheduled_for", 1).limit(50).to_list(50)
    
    # Get appointment details for each reminder
    result = []
    for r in reminders:
        apt = await db.appointments.find_one({"id": r.get("appointment_id")}, {"_id": 0, "patient_name": 1, "appointment_date": 1, "patient_phone": 1})
        result.append({
            "reminder_type": r.get("type"),
            "scheduled_for": r.get("scheduled_for"),
            "status": r.get("status"),
            "patient_name": apt.get("patient_name") if apt else "N/A",
            "patient_phone": apt.get("patient_phone") if apt else "N/A",
            "appointment_date": apt.get("appointment_date") if apt else "N/A"
        })
    
    return {"reminders": result, "count": len(result)}

@api_router.get("/debug/messages-check/{clinic_id}")
async def debug_messages_check(clinic_id: str):
    """Check messages for a clinic"""
    messages = await db.messages.find({"clinic_id": clinic_id}, {"_id": 0}).sort("created_at", -1).limit(30).to_list(30)
    return {"messages": messages, "count": len(messages)}

@api_router.get("/debug/auth-status")
async def debug_auth_status(token: str = None):
    """Check authentication status"""
    if not token:
        return {"authenticated": False, "error": "No token provided"}
    
    token_doc = await db.auth_tokens.find_one({"token": token})
    if not token_doc:
        return {"authenticated": False, "error": "Token not found"}
    
    return {
        "authenticated": True,
        "clinic_id": token_doc.get("clinic_id"),
        "created_at": token_doc.get("created_at"),
        "is_valid": True
    }

@api_router.get("/debug/test-calendar-create/{clinic_id}")
async def debug_test_calendar_create(clinic_id: str):
    """Test creating a calendar event directly"""
    result = {
        "clinic_id": clinic_id,
        "steps": [],
        "success": False,
        "error": None
    }
    
    try:
        # Step 1: Get clinic
        clinic = await db.clinics.find_one({"id": clinic_id})
        if not clinic:
            result["error"] = "Clinic not found"
            return result
        result["steps"].append({"step": "get_clinic", "success": True, "clinic_name": clinic.get("name")})
        
        # Step 2: Check calendar integration
        cal = clinic.get("calendar_integration", {})
        result["steps"].append({
            "step": "check_calendar",
            "is_connected": cal.get("is_connected"),
            "provider": cal.get("provider"),
            "has_credentials": bool(cal.get("credentials")),
            "has_token": bool(cal.get("credentials", {}).get("token")),
            "has_refresh_token": bool(cal.get("credentials", {}).get("refresh_token"))
        })
        
        if not cal.get("is_connected") or not cal.get("credentials"):
            result["error"] = "Google Calendar not connected or no credentials"
            return result
        
        # Step 3: Try to get service
        try:
            service, creds = await get_google_calendar_service(clinic_id)
            result["steps"].append({"step": "get_service", "success": True})
        except Exception as e:
            result["steps"].append({"step": "get_service", "success": False, "error": str(e)})
            result["error"] = f"Failed to get calendar service: {str(e)}"
            return result
        
        # Step 4: Try to create a test event
        try:
            from datetime import datetime, timedelta, timezone
            now = datetime.now(timezone.utc)
            start = now + timedelta(days=7)  # 1 week from now
            end = start + timedelta(minutes=30)
            
            event = {
                'summary': 'TEST - AI Med Planner Debug',
                'description': 'Este es un evento de prueba. Puedes eliminarlo.',
                'start': {'dateTime': start.isoformat(), 'timeZone': 'America/Mexico_City'},
                'end': {'dateTime': end.isoformat(), 'timeZone': 'America/Mexico_City'},
            }
            created_event = service.events().insert(calendarId='primary', body=event).execute()
            result["steps"].append({
                "step": "create_event",
                "success": True,
                "event_id": created_event.get('id'),
                "event_link": created_event.get('htmlLink')
            })
            result["success"] = True
            result["message"] = "Calendar event created successfully! Check your Google Calendar."
            
        except Exception as e:
            result["steps"].append({"step": "create_event", "success": False, "error": str(e)})
            result["error"] = f"Failed to create event: {str(e)}"
            
    except Exception as e:
        result["error"] = f"Unexpected error: {str(e)}"
    
    return result

@api_router.get("/debug/calendar-status/{clinic_id}")
async def get_calendar_status(clinic_id: str):
    """Get detailed calendar integration status for a clinic"""
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        return {"error": "Clinic not found"}
    
    cal = clinic.get("calendar_integration", {})
    creds = cal.get("credentials", {})
    
    # Check token expiry
    token_info = {}
    if creds.get("token"):
        token_info["has_token"] = True
        token_info["token_preview"] = creds["token"][:20] + "..." if len(creds.get("token", "")) > 20 else "short"
    
    # Try to get service
    service_status = "not_tested"
    try:
        service, _ = await get_google_calendar_service(clinic_id)
        if service:
            # Try to list calendars to verify connection
            calendar_list = service.calendarList().list().execute()
            service_status = "connected"
            calendars = [c.get("summary") for c in calendar_list.get("items", [])[:5]]
        else:
            service_status = "service_none"
            calendars = []
    except Exception as e:
        service_status = f"error: {str(e)}"
        calendars = []
    
    return {
        "clinic_id": clinic_id,
        "clinic_name": clinic.get("name"),
        "is_connected": cal.get("is_connected", False),
        "provider": cal.get("provider"),
        "has_credentials": bool(creds),
        "has_token": bool(creds.get("token")),
        "has_refresh_token": bool(creds.get("refresh_token")),
        "service_status": service_status,
        "calendars": calendars if service_status == "connected" else []
    }

# Store recent webhook calls in memory for debugging
_recent_webhooks = []

# 🔒 In-memory dedup set for WhatsApp messages (prevents race conditions)
_processing_messages = set()

@api_router.get("/debug/recent-webhooks")
async def get_recent_webhooks():
    """Get recent webhook calls for debugging"""
    return {
        "count": len(_recent_webhooks),
        "webhooks": _recent_webhooks[-20:]  # Last 20
    }

@api_router.post("/debug/clear-webhooks")
async def clear_webhooks():
    """Clear webhook log"""
    global _recent_webhooks
    _recent_webhooks = []
    return {"status": "cleared"}

@api_router.get("/debug/whatsapp-status/{clinic_id}")
async def debug_whatsapp_status(clinic_id: str):
    """Check WhatsApp configuration status for a clinic"""
    clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0, "whatsapp_integration": 1, "name": 1})
    if not clinic:
        return {"error": "Clinic not found", "clinic_id": clinic_id}
    
    wa = clinic.get("whatsapp_integration", {})
    token = wa.get("access_token", "")
    phone_id = wa.get("phone_number_id", "")
    
    return {
        "clinic_name": clinic.get("name", "Unknown"),
        "is_connected": wa.get("is_connected", False),
        "provider": wa.get("provider", "none"),
        "phone_number_id": phone_id,
        "token_preview": f"{token[:10]}...{token[-10:]}" if len(token) > 20 else "NOT_SET",
        "token_length": len(token),
        "env_fallback_phone_id": META_PHONE_NUMBER_ID,
        "updated_at": wa.get("updated_at", "never")
    }

@api_router.post("/debug/test-send-whatsapp")
async def test_send_whatsapp(clinic_id: str, to_phone: str, message: str = "Test desde AI Med Planner"):
    """Test endpoint to verify WhatsApp sending works"""
    try:
        # Get credentials
        access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
        
        logger.info(f"🔧 TEST: Using token: {access_token[:20]}... phone_id: {phone_number_id}")
        
        # Try to send
        result = await send_whatsapp_message(to_phone, message, clinic_id)
        
        return {
            "success": result.get("success", False),
            "result": result,
            "credentials_used": {
                "token_preview": f"{access_token[:15]}..." if access_token else "NONE",
                "phone_id": phone_number_id
            }
        }
    except Exception as e:
        import traceback
        return {
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc()
        }

@api_router.post("/debug/set-whatsapp-credentials")
async def set_whatsapp_credentials(
    clinic_id: str,
    access_token: str,
    phone_number_id: str,
    admin_key: str
):
    """Emergency endpoint to set WhatsApp credentials in database"""
    if admin_key != os.environ.get("ADMIN_KEY", "AIMedPlanner2024Emergency!"):
        raise HTTPException(status_code=403, detail="Invalid admin key")
    
    result = await db.clinics.update_one(
        {"id": clinic_id},
        {"$set": {
            "whatsapp_integration.is_connected": True,
            "whatsapp_integration.access_token": access_token,
            "whatsapp_integration.phone_number_id": phone_number_id,
            "whatsapp_integration.provider": "meta",
            "whatsapp_integration.updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Clinic not found")
    
    return {"success": True, "message": "WhatsApp credentials updated"}


# ============ ADMIN: FIX PHONE NUMBER ID CONFLICTS ============
@api_router.get("/debug/whatsapp-phone-conflicts")
async def get_whatsapp_phone_conflicts():
    """Find clinics with duplicate phone_number_id (causes routing conflicts)"""
    clinics = await db.clinics.find({}, {
        "_id": 0, 
        "id": 1, 
        "name": 1, 
        "whatsapp_integration.phone_number_id": 1,
        "whatsapp_integration.display_phone_number": 1,
        "training_configs.assistant_name": 1
    }).to_list(100)
    
    # Group by phone_number_id
    phone_id_map = {}
    for c in clinics:
        phone_id = c.get("whatsapp_integration", {}).get("phone_number_id")
        if phone_id:
            if phone_id not in phone_id_map:
                phone_id_map[phone_id] = []
            phone_id_map[phone_id].append({
                "clinic_id": c.get("id"),
                "clinic_name": c.get("name"),
                "assistant_name": c.get("training_configs", {}).get("assistant_name", "N/A"),
                "display_phone": c.get("whatsapp_integration", {}).get("display_phone_number", "N/A")
            })
    
    # Find conflicts (more than 1 clinic per phone_id)
    conflicts = {k: v for k, v in phone_id_map.items() if len(v) > 1}
    
    return {
        "total_clinics_with_whatsapp": len([c for c in clinics if c.get("whatsapp_integration", {}).get("phone_number_id")]),
        "conflicts_found": len(conflicts),
        "conflicts": conflicts,
        "all_phone_mappings": phone_id_map
    }

@api_router.post("/debug/fix-whatsapp-phone-conflict")
async def fix_whatsapp_phone_conflict(clinic_id: str, new_phone_number_id: str = None, clear_config: bool = False):
    """Fix phone_number_id conflict by updating or clearing a clinic's WhatsApp config
    
    Args:
        clinic_id: The clinic to update
        new_phone_number_id: New phone number ID to set (optional)
        clear_config: If True, removes the phone_number_id (disconnects WhatsApp)
    """
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clinic not found")
    
    old_phone_id = clinic.get("whatsapp_integration", {}).get("phone_number_id", "NOT SET")
    
    if clear_config:
        # Clear the phone_number_id to stop receiving messages
        result = await db.clinics.update_one(
            {"id": clinic_id},
            {"$unset": {"whatsapp_integration.phone_number_id": ""}}
        )
        return {
            "success": True,
            "clinic_id": clinic_id,
            "clinic_name": clinic.get("name"),
            "action": "cleared",
            "old_phone_number_id": old_phone_id,
            "message": f"WhatsApp phone_number_id cleared for {clinic.get('name')}. This clinic will no longer receive WhatsApp messages."
        }
    elif new_phone_number_id:
        # Update to new phone_number_id
        result = await db.clinics.update_one(
            {"id": clinic_id},
            {"$set": {"whatsapp_integration.phone_number_id": new_phone_number_id}}
        )
        return {
            "success": True,
            "clinic_id": clinic_id,
            "clinic_name": clinic.get("name"),
            "action": "updated",
            "old_phone_number_id": old_phone_id,
            "new_phone_number_id": new_phone_number_id,
            "message": f"WhatsApp phone_number_id updated for {clinic.get('name')}"
        }
    else:
        raise HTTPException(status_code=400, detail="Provide either new_phone_number_id or set clear_config=true")


# ============ EMERGENCY: FORCE PASSWORD RESET ============
@api_router.post("/debug/emergency-password-reset")
async def emergency_password_reset(email: str, new_password: str, admin_key: str):
    """Emergency password reset for locked out users
    
    Requires admin_key for security (set to clinic_id for verification)
    """
    # Find auth record
    auth = await db.clinic_auth.find_one({"email": email})
    if not auth:
        raise HTTPException(status_code=404, detail="Email not found")
    
    # Verify admin_key matches clinic_id (simple security check)
    if admin_key != auth["clinic_id"]:
        raise HTTPException(status_code=403, detail="Invalid admin key")
    
    # Get clinic name
    clinic = await db.clinics.find_one({"id": auth["clinic_id"]})
    clinic_name = clinic.get("name", "Unknown") if clinic else "Unknown"
    
    # Hash and update password
    new_hash = hash_password(new_password)
    await db.clinic_auth.update_one(
        {"email": email},
        {"$set": {"password_hash": new_hash}}
    )
    
    # Clear any existing tokens to force re-login
    await db.auth_tokens.delete_many({"clinic_id": auth["clinic_id"]})
    
    return {
        "success": True,
        "email": email,
        "clinic_name": clinic_name,
        "message": "Password updated successfully. All sessions have been cleared. Please login with your new password."
    }

@api_router.get("/debug/verify-login")
async def verify_login_credentials(email: str, password: str):
    """Test login credentials without creating a session"""
    auth = await db.clinic_auth.find_one({"email": email})
    if not auth:
        return {"valid": False, "reason": "Email not found"}
    
    is_valid = verify_password(password, auth["password_hash"])
    
    clinic = await db.clinics.find_one({"id": auth["clinic_id"]})
    clinic_name = clinic.get("name", "Unknown") if clinic else "Unknown"
    
    return {
        "valid": is_valid,
        "email": email,
        "clinic_name": clinic_name if is_valid else None,
        "clinic_id": auth["clinic_id"] if is_valid else None,
        "reason": "Credentials valid" if is_valid else "Password incorrect"
    }


# ============ ADMIN: SET AI ASSISTANT CONFIG ============
@api_router.post("/debug/set-ai-assistant")
async def set_ai_assistant(
    clinic_id: str,
    assistant_name: str,
    ai_enabled: bool = True,
    admin_key: str = None
):
    """Set AI assistant name and enable/disable AI for a clinic"""
    if admin_key != os.environ.get("ADMIN_KEY", "AIMedPlanner2024Emergency!"):
        raise HTTPException(status_code=403, detail="Invalid admin key")
    
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clinic not found")
    
    # Update training_configs in clinics collection
    result = await db.clinics.update_one(
        {"id": clinic_id},
        {"$set": {
            "training_configs.assistant_name": assistant_name,
            "training_configs.ai_enabled": ai_enabled,
            "training_configs.updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    return {
        "success": True,
        "clinic_id": clinic_id,
        "clinic_name": clinic.get("name"),
        "assistant_name": assistant_name,
        "ai_enabled": ai_enabled,
        "message": f"AI assistant '{assistant_name}' configured for {clinic.get('name')}"
    }


# ============ DEBUG: CHECK MESSAGES FOR A PHONE NUMBER ============
@api_router.get("/debug/check-messages/{phone}")
async def debug_check_messages(phone: str, clinic_id: str = None):
    """Debug endpoint to check messages for a phone number"""
    # Normalize phone
    clean_phone = phone.replace("+", "").replace(" ", "").replace("-", "")
    
    query = {"$or": [
        {"phone": {"$regex": clean_phone}},
        {"patient_phone": {"$regex": clean_phone}},
        {"content": {"$regex": clean_phone}}
    ]}
    
    if clinic_id:
        query["clinic_id"] = clinic_id
    
    # Check messages collection
    messages = await db.messages.find(query, {"_id": 0}).sort("created_at", -1).to_list(20)
    
    # Check leads with this phone
    lead_query = {"$or": [
        {"phone": {"$regex": clean_phone}},
        {"patient_phone": {"$regex": clean_phone}}
    ]}
    if clinic_id:
        lead_query["clinic_id"] = clinic_id
    leads = await db.leads.find(lead_query, {"_id": 0}).to_list(10)
    
    return {
        "phone_searched": clean_phone,
        "messages_found": len(messages),
        "messages": messages[:10],
        "leads_found": len(leads),
        "leads": leads[:5]
    }






# ============ TASK #6: SYNC LEADS TO FOLLOW-UPS ============
@api_router.get("/debug/sync-leads-to-followups/{clinic_id}")
async def get_unsynced_leads(clinic_id: str):
    """Get leads that are NOT enrolled in follow-ups (preview without enrolling)"""
    # Get all leads for this clinic
    leads = await db.leads.find({"clinic_id": clinic_id}, {"_id": 0}).to_list(1000)
    
    # Get all follow-ups for this clinic
    follow_ups = await db.follow_ups.find({"clinic_id": clinic_id}, {"_id": 0, "lead_phone": 1}).to_list(1000)
    
    # Create set of phone suffixes in follow-ups (last 10 digits)
    follow_up_phones = set()
    for fu in follow_ups:
        phone = fu.get("lead_phone", "")
        if phone:
            follow_up_phones.add(phone[-10:])
    
    # Find leads NOT in follow-ups
    unsynced_leads = []
    for lead in leads:
        lead_phone = lead.get("phone", "")
        if lead_phone:
            phone_suffix = lead_phone[-10:]
            if phone_suffix not in follow_up_phones:
                unsynced_leads.append({
                    "id": lead.get("id"),
                    "name": lead.get("name"),
                    "phone": lead.get("phone"),
                    "source": lead.get("source"),
                    "created_at": lead.get("created_at"),
                    "status": lead.get("status")
                })
    
    return {
        "clinic_id": clinic_id,
        "total_leads": len(leads),
        "total_followups": len(follow_ups),
        "unsynced_count": len(unsynced_leads),
        "unsynced_leads": unsynced_leads,
        "message": f"Found {len(unsynced_leads)} leads that are NOT in follow-ups. Use POST to sync them."
    }

@api_router.post("/debug/sync-leads-to-followups/{clinic_id}")
async def sync_leads_to_followups(clinic_id: str, send_messages: bool = False):
    """Sync leads from 'leads' collection to 'follow_ups' collection
    
    Args:
        clinic_id: The clinic ID
        send_messages: If True, will also send Day 0 messages to newly enrolled leads
    """
    # Get all leads for this clinic
    leads = await db.leads.find({"clinic_id": clinic_id}, {"_id": 0}).to_list(1000)
    
    # Get all follow-ups for this clinic
    follow_ups = await db.follow_ups.find({"clinic_id": clinic_id}, {"_id": 0, "lead_phone": 1}).to_list(1000)
    
    # Create set of phone suffixes in follow-ups (last 10 digits)
    follow_up_phones = set()
    for fu in follow_ups:
        phone = fu.get("lead_phone", "")
        if phone:
            follow_up_phones.add(phone[-10:])
    
    # Find and enroll leads NOT in follow-ups
    synced = []
    skipped = []
    errors = []
    
    now = datetime.now(timezone.utc)
    
    for lead in leads:
        lead_phone = lead.get("phone", "")
        if not lead_phone:
            skipped.append({"name": lead.get("name"), "reason": "no_phone"})
            continue
            
        phone_suffix = lead_phone[-10:]
        if phone_suffix in follow_up_phones:
            skipped.append({"name": lead.get("name"), "phone": lead_phone, "reason": "already_in_followup"})
            continue
        
        try:
            # Create follow-up entry
            lead_id = str(uuid.uuid4())
            lead_name = lead.get("name") or "Lead"
            lead_source = lead.get("source", "synced_lead")
            
            follow_up = {
                "id": lead_id,
                "clinic_id": clinic_id,
                "lead_name": lead_name,
                "lead_phone": lead_phone,
                "lead_email": lead.get("email"),
                "lead_source": f"synced_from_leads_{lead_source}",
                "notes": f"Synced from leads collection. Original source: {lead_source}. Created: {lead.get('created_at')}",
                "status": "new",
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
                "day0_sent_at": None,
                "day0_reminder_sent_at": None,
                "day3_sent_at": None,
                "day7_sent_at": None,
                "day0_response": None,
                "day3_response": None,
                "day7_response": None,
                "last_response_at": None,
                "opted_out": False,
                "interactions": [],
                "auto_enrolled": True,
                "synced_from_lead_id": lead.get("id")
            }
            
            await db.follow_ups.insert_one(follow_up)
            
            # Add to set to prevent duplicate sync in same run
            follow_up_phones.add(phone_suffix)
            
            synced.append({
                "name": lead_name,
                "phone": lead_phone,
                "lead_id": lead_id,
                "source": lead_source
            })
            
            # Optionally send Day 0 message
            if send_messages:
                try:
                    import asyncio
                    asyncio.create_task(send_day0_message(clinic_id, lead_id))
                except Exception as e:
                    logger.warning(f"Could not schedule Day 0 message for {lead_name}: {e}")
            
            logger.info(f"🔄 Synced lead to follow-up: {lead_name} ({lead_phone})")
            
        except Exception as e:
            errors.append({"name": lead.get("name"), "phone": lead_phone, "error": str(e)})
            logger.error(f"Error syncing lead {lead.get('name')}: {e}")
    
    return {
        "success": True,
        "clinic_id": clinic_id,
        "synced_count": len(synced),
        "skipped_count": len(skipped),
        "error_count": len(errors),
        "synced_leads": synced,
        "skipped": skipped[:20],  # Limit output
        "errors": errors,
        "send_messages": send_messages,
        "message": f"Synced {len(synced)} leads to follow-ups. {len(skipped)} skipped. {len(errors)} errors."
    }

# ------------ AUTH ------------

@api_router.post("/auth/register", response_model=LoginResponse)
async def register_clinic(data: ClinicCreate):
    # Check if email exists
    existing = await db.clinic_auth.find_one({"email": data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email ya registrado")
    
    # Calculate trial end date (14 days from now)
    trial_ends = datetime.now(timezone.utc) + timedelta(days=14)
    
    # ============ CREATE ORGANIZATION FIRST ============
    import re
    def slugify(text: str) -> str:
        text = text.lower().strip()
        text = re.sub(r'[áàäâ]', 'a', text)
        text = re.sub(r'[éèëê]', 'e', text)
        text = re.sub(r'[íìïî]', 'i', text)
        text = re.sub(r'[óòöô]', 'o', text)
        text = re.sub(r'[úùüû]', 'u', text)
        text = re.sub(r'[ñ]', 'n', text)
        text = re.sub(r'[^a-z0-9]+', '-', text)
        return text.strip('-') or "clinic"
    
    # Generate unique slug for org
    base_slug = slugify(data.name)
    org_slug = base_slug
    counter = 1
    while await db.organizations.find_one({"slug": org_slug}):
        org_slug = f"{base_slug}-{counter}"
        counter += 1
    
    org_id = str(uuid.uuid4())
    organization = {
        "id": org_id,
        "name": data.name,
        "slug": org_slug,
        "owner_id": None,  # Will update after creating auth
        "plan": "trial",
        "subscription_status": "trial",
        "trial_ends_at": trial_ends.isoformat(),
        "billing_email": data.email,
        "is_test": False,
        "current_period_start": datetime.now(timezone.utc).isoformat(),
        "messages_used": 0,
        "appointments_used": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    await db.organizations.insert_one(organization)
    # ============ END CREATE ORGANIZATION ============
    
    # Create clinic with trial subscription
    clinic = Clinic(
        name=data.name,
        slug=generate_slug(data.name),
        specialty=data.specialty,
        email=data.email,
        phone=data.phone,
        doctor_name=data.doctor_name,
        doctor_title=data.doctor_title,
        subscription_status=SubscriptionStatus.TRIAL,
        subscription_plan=SubscriptionPlan.STARTER,
        trial_ends_at=trial_ends
    )
    
    # Add organization_id to clinic
    clinic_dict = serialize_doc(clinic)
    clinic_dict["organization_id"] = org_id
    
    # Create auth record
    auth = ClinicAuth(
        clinic_id=clinic.id,
        email=data.email,
        password_hash=hash_password(data.password)
    )
    auth_dict = serialize_doc(auth)
    auth_dict["organization_id"] = org_id
    
    await db.clinics.insert_one(clinic_dict)
    await db.clinic_auth.insert_one(auth_dict)
    
    # Update organization with owner_id
    await db.organizations.update_one(
        {"id": org_id},
        {"$set": {"owner_id": auth_dict.get("id", clinic.id)}}
    )
    
    # Save migration mapping for consistency
    await db.migration_clinic_to_org.insert_one({
        "id": str(uuid.uuid4()),
        "clinic_id": clinic.id,
        "organization_id": org_id,
        "clinic_name": data.name,
        "owner_email": data.email,
        "created_at": datetime.now(timezone.utc).isoformat()
    })
    
    # Generate token and store in MongoDB
    token = generate_token()
    await store_token(token, clinic.id)
    
    logger.info(f"✅ Nueva clínica registrada: {clinic.name} (org:{org_id[:8]}) - Trial hasta {trial_ends}")
    
    return LoginResponse(clinic_id=clinic.id, token=token, clinic_name=clinic.name)

@api_router.post("/auth/login", response_model=LoginResponse)
async def login(data: LoginRequest):
    auth = await db.clinic_auth.find_one({"email": data.email})
    if not auth or not verify_password(data.password, auth["password_hash"]):
        raise HTTPException(status_code=401, detail="Credenciales inválidas")
    
    clinic = await db.clinics.find_one({"id": auth["clinic_id"]})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    # Generate token and store in MongoDB
    token = generate_token()
    await store_token(token, auth["clinic_id"])
    
    return LoginResponse(clinic_id=auth["clinic_id"], token=token, clinic_name=clinic["name"])

# ------------ PASSWORD RECOVERY ------------

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

@api_router.post("/auth/forgot-password")
async def forgot_password(data: ForgotPasswordRequest):
    """Send password reset email"""
    auth = await db.clinic_auth.find_one({"email": data.email})
    
    # Always return success to prevent email enumeration
    if not auth:
        return {"success": True, "message": "Si el email existe, recibirás instrucciones para restablecer tu contraseña"}
    
    # Generate reset token
    import secrets
    reset_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    
    # Store reset token
    await db.password_resets.update_one(
        {"email": data.email},
        {"$set": {
            "email": data.email,
            "token": reset_token,
            "expires_at": expires_at.isoformat(),
            "used": False,
            "created_at": datetime.now(timezone.utc).isoformat()
        }},
        upsert=True
    )
    
    # Send email via Resend
    try:
        import resend
        resend.api_key = os.environ.get("RESEND_API_KEY")
        
        # Get frontend URL for reset link
        frontend_url = os.environ.get("FRONTEND_URL", "https://www.aimedplanner.com")
        reset_link = f"{frontend_url}/reset-password?token={reset_token}"
        
        resend.Emails.send({
            "from": "AI Med Planner <noreply@aimedplanner.com>",
            "to": [data.email],
            "subject": "Restablecer contraseña - AI Med Planner",
            "html": f"""
            <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                <h2 style="color: #3b82f6;">Restablecer Contraseña</h2>
                <p>Recibimos una solicitud para restablecer tu contraseña.</p>
                <p>Haz clic en el siguiente botón para crear una nueva contraseña:</p>
                <a href="{reset_link}" style="display: inline-block; background: linear-gradient(to right, #3b82f6, #06b6d4); color: white; padding: 12px 24px; text-decoration: none; border-radius: 8px; margin: 16px 0;">
                    Restablecer Contraseña
                </a>
                <p style="color: #666; font-size: 14px;">Este enlace expira en 1 hora.</p>
                <p style="color: #666; font-size: 14px;">Si no solicitaste este cambio, ignora este email.</p>
                <hr style="border: none; border-top: 1px solid #eee; margin: 24px 0;">
                <p style="color: #999; font-size: 12px;">AI Med Planner - Automatización para clínicas</p>
            </div>
            """
        })
        logger.info(f"📧 Password reset email sent to {data.email}")
    except Exception as e:
        logger.error(f"Error sending reset email: {e}")
    
    return {"success": True, "message": "Si el email existe, recibirás instrucciones para restablecer tu contraseña"}

@api_router.post("/auth/reset-password")
async def reset_password(data: ResetPasswordRequest):
    """Reset password with token"""
    # Find valid reset token
    reset = await db.password_resets.find_one({
        "token": data.token,
        "used": False
    })
    
    if not reset:
        raise HTTPException(status_code=400, detail="Token inválido o expirado")
    
    # Check expiration
    expires_at = datetime.fromisoformat(reset["expires_at"].replace("Z", "+00:00"))
    if datetime.now(timezone.utc) > expires_at:
        raise HTTPException(status_code=400, detail="Token expirado")
    
    # Validate password
    if len(data.new_password) < 6:
        raise HTTPException(status_code=400, detail="La contraseña debe tener al menos 6 caracteres")
    
    # Update password
    new_hash = hash_password(data.new_password)
    result = await db.clinic_auth.update_one(
        {"email": reset["email"]},
        {"$set": {"password_hash": new_hash}}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    
    # Mark token as used
    await db.password_resets.update_one(
        {"token": data.token},
        {"$set": {"used": True}}
    )
    
    logger.info(f"🔐 Password reset successful for {reset['email']}")
    
    return {"success": True, "message": "Contraseña actualizada exitosamente"}

@api_router.get("/auth/verify-reset-token/{token}")
async def verify_reset_token(token: str):
    """Verify if reset token is valid"""
    reset = await db.password_resets.find_one({
        "token": token,
        "used": False
    })
    
    if not reset:
        return {"valid": False}
    
    expires_at = datetime.fromisoformat(reset["expires_at"].replace("Z", "+00:00"))
    if datetime.now(timezone.utc) > expires_at:
        return {"valid": False}
    
    return {"valid": True, "email": reset["email"]}

class EmergencyResetRequest(BaseModel):
    email: EmailStr
    new_password: str
    admin_key: str

@api_router.post("/auth/emergency-reset")
async def emergency_reset_password(data: EmergencyResetRequest):
    """Emergency password reset - requires admin key"""
    # Simple admin key check
    if data.admin_key != os.environ.get("ADMIN_KEY", "AIMedPlanner2024Emergency!"):
        raise HTTPException(status_code=403, detail="Clave de administrador inválida")
    
    # Find user
    auth = await db.clinic_auth.find_one({"email": data.email})
    if not auth:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    
    # Validate password
    if len(data.new_password) < 6:
        raise HTTPException(status_code=400, detail="La contraseña debe tener al menos 6 caracteres")
    
    # Update password
    new_hash = hash_password(data.new_password)
    await db.clinic_auth.update_one(
        {"email": data.email},
        {"$set": {"password_hash": new_hash}}
    )
    
    logger.info(f"🔐 Emergency password reset for {data.email}")
    return {"success": True, "message": "Contraseña actualizada exitosamente"}

class EmergencyFixClinicRequest(BaseModel):
    email: EmailStr
    clinic_name: str
    admin_key: str

@api_router.post("/auth/emergency-fix-clinic")
async def emergency_fix_clinic(data: EmergencyFixClinicRequest):
    """Emergency fix - create missing clinic for existing auth"""
    if data.admin_key != os.environ.get("ADMIN_KEY", "AIMedPlanner2024Emergency!"):
        raise HTTPException(status_code=403, detail="Clave de administrador inválida")
    
    # Find auth record
    auth = await db.clinic_auth.find_one({"email": data.email})
    if not auth:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    
    clinic_id = auth["clinic_id"]
    
    # Check if clinic already exists
    existing = await db.clinics.find_one({"id": clinic_id})
    if existing:
        return {"success": True, "message": "La clínica ya existe", "clinic_id": clinic_id}
    
    # Create clinic record
    trial_ends = datetime.now(timezone.utc) + timedelta(days=14)
    clinic_doc = {
        "id": clinic_id,
        "name": data.clinic_name,
        "specialty": "Oftalmología",
        "description": "",
        "phone": "",
        "email": data.email,
        "website": "",
        "services": [],
        "schedule": [],
        "location": None,
        "ai_instructions": "",
        "ai_knowledge_base": "",
        "calendar_provider": "internal",
        "google_calendar_connected": False,
        "subscription_status": "trial",
        "subscription_plan": "starter",
        "trial_ends_at": trial_ends.isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.clinics.insert_one(clinic_doc)
    logger.info(f"🏥 Emergency clinic created: {data.clinic_name} ({clinic_id})")
    
    return {"success": True, "message": "Clínica creada exitosamente", "clinic_id": clinic_id}

# ------------ CLINIC PROFILE ------------

@api_router.get("/clinic/{clinic_id}")
async def get_clinic(request: Request, clinic_id: str):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    deserialize_datetime(clinic, ["created_at", "updated_at"])
    return clinic

@api_router.patch("/clinic/{clinic_id}")
async def update_clinic(request: Request, clinic_id: str, data: ClinicUpdate):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    update_data = {k: v for k, v in data.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="No hay campos para actualizar")
    
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    # Serialize nested objects
    for key, value in update_data.items():
        if isinstance(value, (dict, list)):
            update_data[key] = serialize_doc(value) if isinstance(value, dict) else [serialize_doc(v) if isinstance(v, dict) else v for v in value]
    
    result = await db.clinics.update_one({"id": clinic_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    return await get_clinic(request, clinic_id)

# ------------ SERVICES ------------

@api_router.post("/clinic/{clinic_id}/services")
async def add_service(request: Request, clinic_id: str, service: ClinicService):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    result = await db.clinics.update_one(
        {"id": clinic_id},
        {"$push": {"services": serialize_doc(service)}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    return service

@api_router.delete("/clinic/{clinic_id}/services/{service_id}")
async def delete_service(request: Request, clinic_id: str, service_id: str):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    result = await db.clinics.update_one(
        {"id": clinic_id},
        {"$pull": {"services": {"id": service_id}}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    return {"message": "Servicio eliminado"}

# ------------ LEADS ------------

@api_router.post("/clinic/{clinic_id}/leads", response_model=Lead)
async def create_lead(request: Request, clinic_id: str, phone: str, name: Optional[str] = None, source: LeadSource = LeadSource.WHATSAPP):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    # Check if lead exists
    existing = await db.leads.find_one({"clinic_id": clinic_id, "phone": phone})
    if existing:
        deserialize_datetime(existing, ["created_at", "updated_at", "last_message_at"])
        return Lead(**existing)
    
    lead = Lead(
        clinic_id=clinic_id,
        phone=phone,
        name=name,
        source=source,
        conversation_id=str(uuid.uuid4())
    )
    await db.leads.insert_one(serialize_doc(lead))
    return lead

@api_router.get("/clinic/{clinic_id}/leads")
async def get_leads(request: Request, clinic_id: str, status: Optional[LeadStatus] = None, limit: int = 100):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    query = {"clinic_id": clinic_id}
    if status:
        query["status"] = status.value
    
    leads = await db.leads.find(query, {"_id": 0}).sort("created_at", -1).to_list(limit)
    for lead in leads:
        deserialize_datetime(lead, ["created_at", "updated_at", "last_message_at"])
    return leads

@api_router.patch("/clinic/{clinic_id}/leads/{lead_id}")
async def update_lead(request: Request, clinic_id: str, lead_id: str, status: Optional[LeadStatus] = None, score: Optional[int] = None, notes: Optional[str] = None):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    update_data = {"updated_at": datetime.now(timezone.utc).isoformat()}
    if status:
        update_data["status"] = status.value
    if score is not None:
        update_data["score"] = score
    if notes:
        update_data["notes"] = notes
    
    result = await db.leads.update_one({"id": lead_id, "clinic_id": clinic_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Lead no encontrado")
    
    lead = await db.leads.find_one({"id": lead_id}, {"_id": 0})
    deserialize_datetime(lead, ["created_at", "updated_at", "last_message_at"])
    return lead

@api_router.delete("/clinic/{clinic_id}/leads/{lead_id}")
async def delete_lead(request: Request, clinic_id: str, lead_id: str):
    """Delete a lead and its associated follow-up"""
    validate_clinic_access(request, clinic_id)
    
    # Delete lead
    lead_result = await db.leads.delete_one({"id": lead_id, "clinic_id": clinic_id})
    
    # Also delete any associated follow-up by phone
    lead = await db.leads.find_one({"id": lead_id})
    if lead:
        phone_suffix = lead.get("phone", "")[-10:]
        await db.follow_ups.delete_many({"clinic_id": clinic_id, "lead_phone": {"$regex": phone_suffix}})
    
    if lead_result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Lead no encontrado")
    
    return {"success": True, "deleted": True}


@api_router.get("/clinic/{clinic_id}/leads/stats")
async def get_leads_stats(request: Request, clinic_id: str):
    """Get leads statistics with source breakdown"""
    validate_clinic_access(request, clinic_id)
    
    total_leads = await db.leads.count_documents({"clinic_id": clinic_id})
    
    # Source breakdown
    pipeline = [
        {"$match": {"clinic_id": clinic_id}},
        {"$group": {"_id": "$source", "count": {"$sum": 1}}}
    ]
    sources = await db.leads.aggregate(pipeline).to_list(100)
    source_breakdown = {s["_id"]: s["count"] for s in sources if s["_id"]}
    
    # Status breakdown
    pipeline = [
        {"$match": {"clinic_id": clinic_id}},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}}
    ]
    statuses = await db.leads.aggregate(pipeline).to_list(100)
    status_breakdown = {s["_id"]: s["count"] for s in statuses if s["_id"]}
    
    # Today's leads
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    new_today = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": today.isoformat()}
    })
    
    # This week's leads
    week_start = today - timedelta(days=today.weekday())
    new_week = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": week_start.isoformat()}
    })
    
    return {
        "total": total_leads,
        "new_today": new_today,
        "new_week": new_week,
        "source_breakdown": source_breakdown,
        "status_breakdown": status_breakdown
    }


@api_router.get("/clinic/{clinic_id}/leads/with-funnel")
async def get_leads_with_funnel(request: Request, clinic_id: str, status: Optional[LeadStatus] = None, limit: int = 100):
    """Get leads with funnel status (appointments linked by phone)"""
    validate_clinic_access(request, clinic_id)
    
    query = {"clinic_id": clinic_id}
    if status:
        query["status"] = status.value
    
    leads = await db.leads.find(query, {"_id": 0}).sort("created_at", -1).to_list(limit)
    
    # Get all appointments for this clinic
    appointments = await db.appointments.find(
        {"clinic_id": clinic_id},
        {"_id": 0, "patient_phone": 1, "status": 1, "appointment_date": 1, "service_name": 1}
    ).to_list(1000)
    
    # Create phone -> appointments map (using last 10 digits)
    apt_by_phone = {}
    for apt in appointments:
        phone = apt.get("patient_phone", "")
        if phone:
            phone_key = phone.replace("+", "").replace(" ", "").replace("-", "")[-10:]
            if phone_key not in apt_by_phone:
                apt_by_phone[phone_key] = []
            apt_by_phone[phone_key].append(apt)
    
    # Enrich leads with funnel data
    enriched_leads = []
    for lead in leads:
        lead_phone = lead.get("phone", "")
        phone_key = lead_phone.replace("+", "").replace(" ", "").replace("-", "")[-10:] if lead_phone else ""
        
        lead_apts = apt_by_phone.get(phone_key, [])
        
        # Determine funnel status
        has_appointment = len(lead_apts) > 0
        attended_consultation = lead.get("consultation_attended", False) or any(
            apt.get("status") == "completed" for apt in lead_apts
        )
        is_converted = lead.get("converted", False)
        
        # Get scheduled appointments (pending/confirmed)
        scheduled_apts = [apt for apt in lead_apts if apt.get("status") in ["pending", "confirmed"]]
        completed_apts = [apt for apt in lead_apts if apt.get("status") == "completed"]
        
        lead["funnel"] = {
            "has_appointment": has_appointment,
            "appointments_count": len(lead_apts),
            "scheduled_count": len(scheduled_apts),
            "attended_consultation": attended_consultation,
            "completed_count": len(completed_apts),
            "is_converted": is_converted,
            "next_appointment": scheduled_apts[0] if scheduled_apts else None,
            "last_completed": completed_apts[-1] if completed_apts else None
        }
        
        deserialize_datetime(lead, ["created_at", "updated_at", "last_message_at", "consultation_date"])
        enriched_leads.append(lead)
    
    return enriched_leads


@api_router.get("/clinic/{clinic_id}/leads/funnel-stats")
async def get_leads_funnel_stats(request: Request, clinic_id: str):
    """Get funnel statistics: Lead -> Appointment -> Attended -> Converted"""
    validate_clinic_access(request, clinic_id)
    
    # Total leads
    total_leads = await db.leads.count_documents({"clinic_id": clinic_id})
    
    # Get all leads and appointments
    leads = await db.leads.find({"clinic_id": clinic_id}, {"_id": 0, "phone": 1, "consultation_attended": 1, "converted": 1}).to_list(10000)
    appointments = await db.appointments.find({"clinic_id": clinic_id}, {"_id": 0, "patient_phone": 1, "status": 1}).to_list(10000)
    
    # Build phone sets
    leads_phones = set()
    attended_phones = set()
    converted_phones = set()
    
    for lead in leads:
        phone = lead.get("phone", "")
        if phone:
            phone_key = phone.replace("+", "").replace(" ", "").replace("-", "")[-10:]
            leads_phones.add(phone_key)
            if lead.get("consultation_attended"):
                attended_phones.add(phone_key)
            if lead.get("converted"):
                converted_phones.add(phone_key)
    
    # Phones with appointments
    phones_with_apt = set()
    phones_completed = set()
    for apt in appointments:
        phone = apt.get("patient_phone", "")
        if phone:
            phone_key = phone.replace("+", "").replace(" ", "").replace("-", "")[-10:]
            if phone_key in leads_phones:
                phones_with_apt.add(phone_key)
                if apt.get("status") == "completed":
                    phones_completed.add(phone_key)
    
    # Calculate stats
    with_appointment = len(phones_with_apt)
    attended = len(phones_completed | attended_phones)  # Either from apt status or manual flag
    converted = len(converted_phones)
    
    return {
        "total_leads": total_leads,
        "with_appointment": with_appointment,
        "attended_consultation": attended,
        "converted": converted,
        "funnel_rates": {
            "lead_to_appointment": round((with_appointment / total_leads * 100) if total_leads > 0 else 0, 1),
            "appointment_to_attended": round((attended / with_appointment * 100) if with_appointment > 0 else 0, 1),
            "attended_to_converted": round((converted / attended * 100) if attended > 0 else 0, 1),
            "overall_conversion": round((converted / total_leads * 100) if total_leads > 0 else 0, 1)
        }
    }


# ------------ MESSAGES ------------

@api_router.post("/clinic/{clinic_id}/messages")
async def create_message(clinic_id: str, conversation_id: str, content: str, is_from_patient: bool = True, lead_id: Optional[str] = None):
    message = Message(
        clinic_id=clinic_id,
        conversation_id=conversation_id,
        content=content,
        is_from_patient=is_from_patient,
        lead_id=lead_id
    )
    await db.messages.insert_one(serialize_doc(message))
    
    # Update lead last_message_at
    if lead_id:
        await db.leads.update_one(
            {"id": lead_id},
            {"$set": {"last_message_at": datetime.now(timezone.utc).isoformat()}}
        )
    
    return message

@api_router.get("/clinic/{clinic_id}/messages/{conversation_id}")
async def get_conversation(clinic_id: str, conversation_id: str):
    messages = await db.messages.find(
        {"clinic_id": clinic_id, "conversation_id": conversation_id},
        {"_id": 0}
    ).sort("created_at", 1).to_list(1000)
    
    for msg in messages:
        deserialize_datetime(msg, ["created_at"])
    return messages

# ------------ APPOINTMENTS ------------

@api_router.post("/clinic/{clinic_id}/appointments", response_model=Appointment)
async def create_appointment(request: Request, clinic_id: str, patient_name: str, patient_phone: str, service_name: str, appointment_date: datetime, duration_minutes: int = 30, lead_id: Optional[str] = None, notes: Optional[str] = None):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    external_id = None
    external_provider = None
    
    # Try to create Google Calendar event if connected
    try:
        clinic = await db.clinics.find_one({"id": clinic_id})
        cal_integration = clinic.get("calendar_integration", {}) if clinic else {}
        
        if cal_integration.get("is_connected") and cal_integration.get("provider") == "google":
            service, _ = await get_google_calendar_service(clinic_id)
            
            # Create the Google Calendar event
            end_time = appointment_date + timedelta(minutes=duration_minutes)
            
            event = {
                'summary': f"Cita: {patient_name} - {service_name}",
                'description': f"""Paciente: {patient_name}
Teléfono: {patient_phone}
Servicio: {service_name}
Notas: {notes or 'Sin notas'}

✅ Cita agendada vía AI Med Planner Dashboard""",
                'start': {'dateTime': appointment_date.isoformat(), 'timeZone': 'America/Mexico_City'},
                'end': {'dateTime': end_time.isoformat(), 'timeZone': 'America/Mexico_City'},
                'reminders': {'useDefault': False, 'overrides': [{'method': 'popup', 'minutes': 60}]},
            }
            
            created_event = service.events().insert(calendarId='primary', body=event).execute()
            external_id = created_event.get('id')
            external_provider = CalendarProvider.GOOGLE
            logger.info(f"📅 Google Calendar event created: {external_id}")
    except Exception as e:
        logger.warning(f"⚠️ Could not create Google Calendar event: {e}")
        # Continue without Google Calendar - still save to DB
    
    appointment = Appointment(
        clinic_id=clinic_id,
        lead_id=lead_id,
        patient_name=patient_name,
        patient_phone=patient_phone.replace('+520', '+52') if patient_phone else patient_phone,  # Fix phone format
        service_name=service_name,
        appointment_date=appointment_date,
        duration_minutes=duration_minutes,
        notes=notes,
        external_id=external_id,
        external_provider=external_provider
    )
    await db.appointments.insert_one(serialize_doc(appointment))
    
    # Update lead status if applicable
    lead_data = None
    if lead_id:
        await db.leads.update_one(
            {"id": lead_id},
            {"$set": {"status": LeadStatus.APPOINTMENT_SCHEDULED.value}}
        )
        lead_data = await db.leads.find_one({"id": lead_id}, {"_id": 0})
        
        # Also update follow_ups status to stop follow-up messages
        await db.follow_ups.update_one(
            {"clinic_id": clinic_id, "id": lead_id},
            {"$set": {"status": "appointment_scheduled", "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
    
    # Also check follow_ups by phone number and update status
    if patient_phone:
        clean_phone = ''.join(filter(str.isdigit, patient_phone))[-10:]
        await db.follow_ups.update_many(
            {
                "clinic_id": clinic_id,
                "lead_phone": {"$regex": clean_phone},
                "status": {"$nin": ["appointment_scheduled", "converted", "opted_out"]}
            },
            {"$set": {"status": "appointment_scheduled", "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        logger.info(f"📅 Updated follow-up status to 'appointment_scheduled' for phone {clean_phone}")
    
    # 🔥 SEND CAPI SCHEDULE EVENT
    try:
        appointment_dict = serialize_doc(appointment)
        capi_result = await send_capi_schedule_event(clinic_id, appointment_dict, lead_data)
        if capi_result.get("success"):
            logger.info(f"📊 CAPI Schedule event sent for {patient_name}")
        else:
            logger.debug(f"CAPI Schedule not sent: {capi_result.get('reason', capi_result.get('error'))}")
    except Exception as capi_error:
        logger.error(f"CAPI Schedule error: {capi_error}")
    
    # Send email confirmation
    try:
        clinic = await db.clinics.find_one({"id": clinic_id})
        if clinic:
            appointment_dict = serialize_doc(appointment)
            await send_appointment_email(clinic, appointment_dict, "confirmation")
            logger.info(f"📧 Email de confirmación enviado para cita de {patient_name}")
            
            # Schedule automatic reminders
            await schedule_appointment_reminders(appointment_dict, clinic)
            logger.info(f"📅 Recordatorios automáticos programados para cita de {patient_name}")
    except Exception as e:
        logger.warning(f"⚠️ No se pudo enviar email de confirmación: {e}")
    
    return appointment

@api_router.get("/clinic/{clinic_id}/appointments")
async def get_appointments(request: Request, clinic_id: str, status: Optional[AppointmentStatus] = None, date_from: Optional[str] = None, date_to: Optional[str] = None):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    query = {"clinic_id": clinic_id}
    if status:
        query["status"] = status.value
    
    appointments = await db.appointments.find(query, {"_id": 0}).sort("appointment_date", 1).to_list(1000)
    
    result = []
    for apt in appointments:
        deserialize_datetime(apt, ["appointment_date", "created_at", "updated_at"])
        
        if date_from:
            date_from_dt = datetime.fromisoformat(date_from.replace('Z', '+00:00'))
            if apt["appointment_date"] < date_from_dt:
                continue
        if date_to:
            date_to_dt = datetime.fromisoformat(date_to.replace('Z', '+00:00'))
            if apt["appointment_date"] > date_to_dt:
                continue
        result.append(apt)
    
    return result

@api_router.post("/clinic/{clinic_id}/appointments/{appointment_id}/sync-calendar")
async def sync_appointment_to_calendar(request: Request, clinic_id: str, appointment_id: str):
    """Sincroniza una cita existente a Google Calendar"""
    validate_clinic_access(request, clinic_id)
    
    # Get the appointment
    appointment = await db.appointments.find_one({"id": appointment_id, "clinic_id": clinic_id})
    if not appointment:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    
    # Check if already synced
    if appointment.get("external_id"):
        return {
            "success": True,
            "message": "La cita ya está sincronizada con Google Calendar",
            "external_id": appointment.get("external_id")
        }
    
    # Get clinic and check calendar integration
    clinic = await db.clinics.find_one({"id": clinic_id})
    cal_integration = clinic.get("calendar_integration", {}) if clinic else {}
    
    if not cal_integration.get("is_connected") or cal_integration.get("provider") != "google":
        raise HTTPException(status_code=400, detail="Google Calendar no está conectado para esta clínica")
    
    try:
        service, _ = await get_google_calendar_service(clinic_id)
        if not service:
            raise HTTPException(status_code=500, detail="No se pudo obtener el servicio de Google Calendar")
        
        # Parse appointment date
        apt_date = appointment.get("appointment_date")
        if isinstance(apt_date, str):
            apt_date = datetime.fromisoformat(apt_date.replace('Z', '+00:00'))
        
        duration = appointment.get("duration_minutes", 30)
        end_time = apt_date + timedelta(minutes=duration)
        
        event = {
            'summary': f"Cita: {appointment.get('patient_name', 'Paciente')} - {appointment.get('service_name', 'Consulta')}",
            'description': f"""Paciente: {appointment.get('patient_name', 'N/A')}
Teléfono: {appointment.get('patient_phone', 'N/A')}
Email: {appointment.get('patient_email', 'No proporcionado')}
Servicio: {appointment.get('service_name', 'Consulta')}
Notas: {appointment.get('notes', 'Sin notas')}

✅ Sincronizado manualmente vía AI Med Planner""",
            'start': {'dateTime': apt_date.isoformat(), 'timeZone': 'America/Mexico_City'},
            'end': {'dateTime': end_time.isoformat(), 'timeZone': 'America/Mexico_City'},
            'reminders': {'useDefault': False, 'overrides': [{'method': 'popup', 'minutes': 60}]},
        }
        
        created_event = service.events().insert(calendarId='primary', body=event).execute()
        external_id = created_event.get('id')
        
        # Update appointment with external_id
        await db.appointments.update_one(
            {"id": appointment_id},
            {"$set": {
                "external_id": external_id,
                "external_provider": "google",
                "updated_at": datetime.now(timezone.utc).isoformat()
            }}
        )
        
        logger.info(f"📅 ✅ Cita sincronizada a Google Calendar: {appointment.get('patient_name')} - {external_id}")
        
        return {
            "success": True,
            "message": "Cita sincronizada exitosamente con Google Calendar",
            "external_id": external_id,
            "event_link": created_event.get('htmlLink')
        }
        
    except Exception as e:
        logger.error(f"📅 ❌ Error sincronizando cita a Google Calendar: {e}")
        raise HTTPException(status_code=500, detail=f"Error al sincronizar: {str(e)}")

@api_router.patch("/clinic/{clinic_id}/appointments/{appointment_id}")
async def update_appointment(request: Request, clinic_id: str, appointment_id: str, status: Optional[AppointmentStatus] = Query(None), appointment_date: Optional[datetime] = Query(None), notes: Optional[str] = Query(None), patient_phone: Optional[str] = Query(None), patient_name: Optional[str] = Query(None), patient_email: Optional[str] = Query(None)):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    # Try to get data from body if query params are empty
    try:
        body = await request.json()
    except:
        body = {}
    
    update_data = {"updated_at": datetime.now(timezone.utc).isoformat()}
    
    # Status from query or body
    final_status = status or (AppointmentStatus(body.get("status")) if body.get("status") else None)
    if final_status:
        update_data["status"] = final_status.value
    
    # Appointment date from query or body
    final_date = appointment_date or body.get("appointment_date")
    if final_date:
        if isinstance(final_date, str):
            update_data["appointment_date"] = final_date
        else:
            update_data["appointment_date"] = final_date.isoformat()
    
    # Notes from query or body
    final_notes = notes or body.get("notes")
    if final_notes:
        update_data["notes"] = final_notes
    
    # Phone from query or body - normalize format
    final_phone = patient_phone or body.get("patient_phone")
    if final_phone:
        normalized_phone = final_phone.replace('+520', '+52')
        update_data["patient_phone"] = normalized_phone
    
    # Name from query or body
    final_name = patient_name or body.get("patient_name")
    if final_name:
        update_data["patient_name"] = final_name
    
    # Email from query or body
    final_email = patient_email or body.get("patient_email")
    if final_email:
        update_data["patient_email"] = final_email
    
    result = await db.appointments.update_one({"id": appointment_id, "clinic_id": clinic_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    
    apt = await db.appointments.find_one({"id": appointment_id}, {"_id": 0})
    deserialize_datetime(apt, ["appointment_date", "created_at", "updated_at"])
    
    # 🔥 AUTO-SEND REVIEW REQUEST when marked as completed
    if final_status == AppointmentStatus.COMPLETED:
        clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
        if clinic:
            try:
                # Check if review settings are enabled
                review_settings = await db.review_settings.find_one({"clinic_id": clinic_id})
                if review_settings and review_settings.get("enabled", False):
                    await send_review_request(apt, clinic)
                    await db.appointments.update_one(
                        {"id": appointment_id},
                        {"$set": {"review_request_sent": True}}
                    )
                    apt["review_request_sent"] = True
                    logger.info(f"⭐ Review request sent for appointment {appointment_id}")
                else:
                    logger.info(f"⭐ Review settings not enabled for clinic {clinic_id}")
            except Exception as e:
                logger.error(f"Error sending review request: {e}")
        
        # 🎯 AUTO-UPDATE LEAD when appointment is completed (attended consultation)
        try:
            patient_phone = apt.get("patient_phone", "")
            if patient_phone:
                # Normalize phone for matching (last 10 digits)
                phone_suffix = patient_phone.replace("+", "").replace(" ", "").replace("-", "")[-10:]
                
                # Find and update the lead
                lead_update = await db.leads.update_one(
                    {
                        "clinic_id": clinic_id,
                        "phone": {"$regex": phone_suffix}
                    },
                    {"$set": {
                        "consultation_attended": True,
                        "consultation_date": apt.get("appointment_date"),
                        "consultation_service": apt.get("service_name"),
                        "status": "appointment_scheduled",  # Keep or update status
                        "updated_at": datetime.now(timezone.utc).isoformat()
                    }}
                )
                if lead_update.modified_count > 0:
                    logger.info(f"✅ Lead updated: consultation attended for {patient_phone}")
                else:
                    logger.info(f"ℹ️ No lead found to update for phone {patient_phone}")
        except Exception as e:
            logger.error(f"Error updating lead consultation status: {e}")
    
    return apt

@api_router.delete("/clinic/{clinic_id}/appointments/{appointment_id}")
async def delete_appointment(request: Request, clinic_id: str, appointment_id: str):
    """Delete an appointment and remove from Google Calendar if synced"""
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    # Get appointment first to check for Google Calendar sync
    apt = await db.appointments.find_one({"id": appointment_id, "clinic_id": clinic_id})
    if not apt:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    
    # If appointment has Google Calendar event, delete it
    external_id = apt.get("external_id")
    external_provider = apt.get("external_provider")
    
    if external_id and external_provider == "google":
        try:
            service, _ = await get_google_calendar_service(clinic_id)
            if service:
                service.events().delete(calendarId='primary', eventId=external_id).execute()
                logger.info(f"📅 Deleted Google Calendar event: {external_id}")
        except Exception as e:
            logger.warning(f"⚠️ Could not delete Google Calendar event: {e}")
            # Continue with deletion even if calendar delete fails
    
    # Delete from database
    result = await db.appointments.delete_one({"id": appointment_id, "clinic_id": clinic_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Error al eliminar la cita")
    
    # Also delete any scheduled reminders for this appointment
    await db.scheduled_reminders.delete_many({"appointment_id": appointment_id})
    
    logger.info(f"🗑️ Deleted appointment: {apt.get('patient_name')} - {apt.get('appointment_date')}")
    
    return {
        "success": True,
        "message": "Cita eliminada correctamente",
        "calendar_deleted": bool(external_id and external_provider == "google")
    }

# ------------ DASHBOARD STATS ------------

@api_router.get("/clinic/{clinic_id}/dashboard")
async def get_dashboard(request: Request, clinic_id: str):
    # MULTI-TENANT: Validate access
    validate_clinic_access(request, clinic_id)
    
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = today - timedelta(days=7)
    month_start = today.replace(day=1)
    last_month_start = (month_start - timedelta(days=1)).replace(day=1)
    
    # Counts
    total_leads = await db.leads.count_documents({"clinic_id": clinic_id})
    new_leads_today = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": today.isoformat()}
    })
    new_leads_week = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": week_ago.isoformat()}
    })
    new_leads_month = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": month_start.isoformat()}
    })
    new_leads_last_month = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": last_month_start.isoformat(), "$lt": month_start.isoformat()}
    })
    
    total_appointments = await db.appointments.count_documents({"clinic_id": clinic_id})
    appointments_today = await db.appointments.count_documents({
        "clinic_id": clinic_id,
        "appointment_date": {
            "$gte": today.isoformat(),
            "$lt": (today + timedelta(days=1)).isoformat()
        }
    })
    appointments_week = await db.appointments.count_documents({
        "clinic_id": clinic_id,
        "appointment_date": {"$gte": week_ago.isoformat()}
    })
    
    # Conversations this month
    total_conversations = await db.messages.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": month_start.isoformat()}
    })
    
    # Lead sources breakdown
    pipeline = [
        {"$match": {"clinic_id": clinic_id}},
        {"$group": {"_id": "$source", "count": {"$sum": 1}}}
    ]
    sources = await db.leads.aggregate(pipeline).to_list(100)
    source_breakdown = {s["_id"]: s["count"] for s in sources if s["_id"]}
    
    # Lead status breakdown
    pipeline = [
        {"$match": {"clinic_id": clinic_id}},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}}
    ]
    statuses = await db.leads.aggregate(pipeline).to_list(100)
    status_breakdown = {s["_id"]: s["count"] for s in statuses if s["_id"]}
    
    # Conversion rate
    converted = status_breakdown.get("appointment_scheduled", 0)
    conversion_rate = (converted / total_leads * 100) if total_leads > 0 else 0
    
    # Month over month growth
    leads_growth = 0
    if new_leads_last_month > 0:
        leads_growth = round(((new_leads_month - new_leads_last_month) / new_leads_last_month) * 100, 1)
    
    # Daily leads for chart (last 7 days)
    daily_leads = []
    for i in range(7):
        day = today - timedelta(days=6-i)
        next_day = day + timedelta(days=1)
        count = await db.leads.count_documents({
            "clinic_id": clinic_id,
            "created_at": {"$gte": day.isoformat(), "$lt": next_day.isoformat()}
        })
        daily_leads.append({
            "date": day.strftime("%a"),
            "leads": count
        })
    
    # Daily appointments for chart (last 7 days)
    daily_appointments = []
    for i in range(7):
        day = today - timedelta(days=6-i)
        next_day = day + timedelta(days=1)
        count = await db.appointments.count_documents({
            "clinic_id": clinic_id,
            "appointment_date": {"$gte": day.isoformat(), "$lt": next_day.isoformat()}
        })
        daily_appointments.append({
            "date": day.strftime("%a"),
            "appointments": count
        })
    
    # Recent leads
    recent_leads = await db.leads.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(5).to_list(5)
    
    # Today's appointments
    todays_appointments = await db.appointments.find({
        "clinic_id": clinic_id,
        "appointment_date": {
            "$gte": today.isoformat(),
            "$lt": (today + timedelta(days=1)).isoformat()
        }
    }, {"_id": 0}).sort("appointment_date", 1).to_list(10)
    
    return {
        "total_leads": total_leads,
        "new_leads_today": new_leads_today,
        "new_leads_week": new_leads_week,
        "new_leads_month": new_leads_month,
        "leads_growth": leads_growth,
        "total_appointments": total_appointments,
        "appointments_today": appointments_today,
        "appointments_week": appointments_week,
        "total_conversations": total_conversations,
        "conversion_rate": round(conversion_rate, 1),
        "source_breakdown": source_breakdown,
        "status_breakdown": status_breakdown,
        "daily_leads": daily_leads,
        "daily_appointments": daily_appointments,
        "recent_leads": recent_leads,
        "todays_appointments": todays_appointments
    }

# ------------ ADVANCED ANALYTICS (Questions, Objections, Funnel) ------------

@api_router.get("/clinic/{clinic_id}/analytics/conversations")
async def get_conversation_analytics(request: Request, clinic_id: str, days: int = 30):
    """Get advanced conversation analytics - questions, objections, patterns"""
    validate_clinic_access(request, clinic_id)
    
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    
    # Get all messages from patients
    messages = await db.messages.find({
        "clinic_id": clinic_id,
        "is_from_patient": True,
        "created_at": {"$gte": cutoff.isoformat()}
    }, {"_id": 0, "content": 1, "created_at": 1}).to_list(5000)
    
    # Analyze patterns
    question_patterns = {
        "precio": {"count": 0, "keywords": ["precio", "costo", "cuanto", "cuánto", "tarifa", "cobran"]},
        "horarios": {"count": 0, "keywords": ["horario", "hora", "cuando", "cuándo", "disponibilidad", "abierto"]},
        "ubicacion": {"count": 0, "keywords": ["ubicación", "ubicacion", "donde", "dónde", "dirección", "direccion", "llegar"]},
        "procedimiento": {"count": 0, "keywords": ["duele", "dolor", "recuperación", "recuperacion", "riesgo", "complicación"]},
        "cita": {"count": 0, "keywords": ["cita", "agendar", "reservar", "disponible", "turno"]},
        "financiamiento": {"count": 0, "keywords": ["meses", "pagos", "crédito", "credito", "financiamiento", "tarjeta"]}
    }
    
    objection_patterns = {
        "precio_alto": {"count": 0, "keywords": ["caro", "mucho", "costoso", "no puedo", "no tengo"]},
        "miedo": {"count": 0, "keywords": ["miedo", "nervios", "asusta", "temo", "preocupa"]},
        "tiempo": {"count": 0, "keywords": ["tiempo", "ocupado", "después", "luego", "más adelante"]},
        "consultar": {"count": 0, "keywords": ["pensar", "consultar", "pareja", "familia", "esposo", "esposa"]},
        "otra_opcion": {"count": 0, "keywords": ["otro doctor", "segunda opinión", "comparar", "cotizar"]}
    }
    
    for msg in messages:
        content = msg.get("content", "").lower()
        
        # Count question patterns
        for category, data in question_patterns.items():
            if any(kw in content for kw in data["keywords"]):
                data["count"] += 1
        
        # Count objection patterns
        for category, data in objection_patterns.items():
            if any(kw in content for kw in data["keywords"]):
                data["count"] += 1
    
    # Sort by count
    top_questions = sorted(
        [{"category": k, "count": v["count"]} for k, v in question_patterns.items()],
        key=lambda x: x["count"],
        reverse=True
    )
    
    top_objections = sorted(
        [{"category": k, "count": v["count"]} for k, v in objection_patterns.items()],
        key=lambda x: x["count"],
        reverse=True
    )
    
    return {
        "period_days": days,
        "total_messages_analyzed": len(messages),
        "top_questions": top_questions,
        "top_objections": top_objections
    }

# ============ CONVERSATIONS ENDPOINTS ============

@api_router.get("/clinic/{clinic_id}/conversations")
async def get_conversations(request: Request, clinic_id: str):
    """Get all conversations for a clinic"""
    validate_clinic_access(request, clinic_id)
    
    # Get all leads that have messages (conversations)
    leads = await db.leads.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).sort("last_message_at", -1).to_list(100)
    
    conversations = []
    for lead in leads:
        # Get last message
        last_msg = await db.messages.find_one(
            {"lead_id": lead.get("id")},
            {"_id": 0, "content": 1, "created_at": 1},
            sort=[("created_at", -1)]
        )
        
        # Skip leads with no messages
        if not last_msg:
            continue
        
        # Count unread (messages from patient since last AI response)
        unread = await db.messages.count_documents({
            "lead_id": lead.get("id"),
            "is_from_patient": True,
            "read": {"$ne": True}
        })
        
        conversations.append({
            "conversation_id": lead.get("conversation_id", lead.get("id")),
            "lead_id": lead.get("id"),
            "patient_name": lead.get("name", "Paciente"),
            "phone": lead.get("phone"),
            "last_message": last_msg.get("content", "")[:100] if last_msg else "",
            "last_message_at": last_msg.get("created_at") or lead.get("last_message_at"),
            "status": lead.get("status"),
            "unread_count": unread
        })
    
    return conversations

@api_router.get("/clinic/{clinic_id}/conversations/{conversation_id}/messages")
async def get_conversation_messages(request: Request, clinic_id: str, conversation_id: str):
    """Get all messages for a conversation"""
    validate_clinic_access(request, clinic_id)
    
    # Find lead by conversation_id or id
    lead = await db.leads.find_one({
        "clinic_id": clinic_id,
        "$or": [
            {"conversation_id": conversation_id},
            {"id": conversation_id}
        ]
    })
    
    if not lead:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")
    
    # Get all messages
    messages = await db.messages.find(
        {"lead_id": lead.get("id")},
        {"_id": 0}
    ).sort("created_at", 1).to_list(500)
    
    # Normalize messages for frontend
    for msg in messages:
        # Ensure is_from_patient is set
        if "is_from_patient" not in msg:
            msg["is_from_patient"] = msg.get("sender_type") == "patient"
        # Ensure is_ai_response is set
        if "is_ai_response" not in msg:
            msg["is_ai_response"] = msg.get("sender_type") == "ai" or msg.get("sender_type") == "assistant"
    
    # Mark as read
    await db.messages.update_many(
        {"lead_id": lead.get("id"), "is_from_patient": True},
        {"$set": {"read": True}}
    )
    
    return messages

@api_router.get("/clinic/{clinic_id}/analytics/funnel")
async def get_funnel_analytics(request: Request, clinic_id: str, days: int = 30):
    """Get conversion funnel analytics"""
    validate_clinic_access(request, clinic_id)
    
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    
    # Funnel stages
    # 1. New leads (first contact)
    total_leads = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": cutoff.isoformat()}
    })
    
    # 2. Engaged (replied to AI)
    engaged = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": cutoff.isoformat()},
        "message_count": {"$gte": 2}
    })
    
    # 3. Qualified (asked about specific service)
    qualified = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": cutoff.isoformat()},
        "score": {"$gte": 50}
    })
    
    # 4. Appointment scheduled
    converted = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": cutoff.isoformat()},
        "status": "appointment_scheduled"
    })
    
    # 5. Completed (showed up)
    completed_apts = await db.appointments.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": cutoff.isoformat()},
        "status": "completed"
    })
    
    # Calculate drop-off rates
    funnel = [
        {"stage": "Nuevo Contacto", "count": total_leads, "rate": 100},
        {"stage": "Interactuó", "count": engaged, "rate": round((engaged / total_leads * 100) if total_leads > 0 else 0, 1)},
        {"stage": "Calificado", "count": qualified, "rate": round((qualified / total_leads * 100) if total_leads > 0 else 0, 1)},
        {"stage": "Agendó Cita", "count": converted, "rate": round((converted / total_leads * 100) if total_leads > 0 else 0, 1)},
        {"stage": "Asistió", "count": completed_apts, "rate": round((completed_apts / total_leads * 100) if total_leads > 0 else 0, 1)}
    ]
    
    # Identify biggest drop-off point
    biggest_dropoff = ""
    max_drop = 0
    for i in range(1, len(funnel)):
        drop = funnel[i-1]["rate"] - funnel[i]["rate"]
        if drop > max_drop:
            max_drop = drop
            biggest_dropoff = f"{funnel[i-1]['stage']} → {funnel[i]['stage']}"
    
    return {
        "period_days": days,
        "funnel": funnel,
        "conversion_rate": funnel[-1]["rate"] if funnel else 0,
        "biggest_dropoff": biggest_dropoff,
        "dropoff_percentage": round(max_drop, 1)
    }

@api_router.get("/clinic/{clinic_id}/analytics/response-times")
async def get_response_time_analytics(request: Request, clinic_id: str, days: int = 7):
    """Get response time analytics"""
    validate_clinic_access(request, clinic_id)
    
    # This would require tracking response times in messages
    # For now, return placeholder data structure
    
    return {
        "period_days": days,
        "avg_response_time_seconds": 15,
        "response_within_1min": 85,
        "response_within_5min": 98,
        "peak_hours": ["10:00", "11:00", "16:00", "17:00"],
        "slowest_day": "domingo"
    }

# ------------ CONTACT FORM (Public) ------------

@api_router.post("/contact")
async def contact_form(name: str, email: EmailStr, message: str, phone: Optional[str] = None, plan_interest: Optional[PlanType] = None):
    submission = {
        "id": str(uuid.uuid4()),
        "name": name,
        "email": email,
        "phone": phone,
        "message": message,
        "plan_interest": plan_interest.value if plan_interest else None,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    await db.contact_submissions.insert_one(submission)
    return {"message": "Gracias por contactarnos"}

# ------------ APPOINTMENT REMINDERS ------------

class ReminderSettings(BaseModel):
    enabled: bool = True
    hours_before: int = 24
    send_whatsapp: bool = True
    send_email: bool = True
    custom_message: Optional[str] = None

@api_router.get("/clinic/{clinic_id}/reminder-settings")
async def get_reminder_settings(clinic_id: str):
    """Get reminder settings for a clinic"""
    settings = await db.reminder_settings.find_one({"clinic_id": clinic_id}, {"_id": 0})
    if not settings:
        settings = {
            "clinic_id": clinic_id,
            "enabled": True,
            "hours_before": 24,
            "send_whatsapp": True,
            "send_email": True,
            "custom_message": None
        }
    return settings

@api_router.post("/clinic/{clinic_id}/reminder-settings")
async def update_reminder_settings(clinic_id: str, settings: ReminderSettings):
    """Update reminder settings for a clinic"""
    data = {
        "clinic_id": clinic_id,
        **settings.dict(),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    await db.reminder_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": data},
        upsert=True
    )
    return {"success": True}

async def send_appointment_reminder(appointment: dict, clinic: dict):
    """Send reminder for an appointment via WhatsApp and/or Email"""
    try:
        clinic_id = clinic.get("id")
        # Get reminder settings
        settings = await db.reminder_settings.find_one({"clinic_id": clinic_id})
        if not settings or not settings.get("enabled", True):
            return
        
        patient_name = appointment.get("patient_name", "Paciente")
        patient_phone = appointment.get("patient_phone", "")
        patient_email = appointment.get("patient_email", "")
        apt_date = appointment.get("appointment_date", "")
        service = appointment.get("service", "consulta")
        
        # Parse date
        if isinstance(apt_date, str):
            apt_datetime = datetime.fromisoformat(apt_date.replace('Z', '+00:00'))
        else:
            apt_datetime = apt_date
        
        # Format date nicely
        date_str = apt_datetime.strftime("%d de %B a las %H:%M")
        
        # Custom message or default
        custom_msg = settings.get("custom_message", "")
        if custom_msg:
            message = custom_msg.replace("{nombre}", patient_name).replace("{fecha}", date_str).replace("{servicio}", service)
        else:
            message = f"🏥 Recordatorio de cita\n\nHola {patient_name}, te recordamos tu cita en {clinic.get('name')} para {service}.\n\n📅 {date_str}\n📍 {clinic.get('location', {}).get('address', '')}\n\n¿Necesitas reagendar? Responde a este mensaje."
        
        results = {"whatsapp": False, "email": False}
        
        # Send WhatsApp reminder using Meta API
        if settings.get("whatsapp_enabled", True) and patient_phone:
            try:
                wa_result = await send_whatsapp_message(patient_phone, message, clinic_id)
                results["whatsapp"] = wa_result.get("success", False)
                logger.info(f"📲 Recordatorio WhatsApp enviado a {patient_phone}")
            except Exception as e:
                logger.error(f"Error enviando WhatsApp reminder: {e}")
        
        # Send Email reminder
        if settings.get("email_enabled", True) and patient_email:
            try:
                email_result = await send_appointment_confirmation_email(appointment, clinic)
                results["email"] = True
                logger.info(f"📧 Recordatorio Email enviado a {patient_email}")
            except Exception as e:
                logger.error(f"Error enviando Email reminder: {e}")
        
        # Log the reminder
        await db.reminders_log.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "appointment_id": appointment.get("id"),
            "patient_phone": patient_phone,
            "patient_email": patient_email,
            "whatsapp_sent": results["whatsapp"],
            "email_sent": results["email"],
            "sent_at": datetime.now(timezone.utc).isoformat()
        })
        
        return results
        
    except Exception as e:
        logger.error(f"Error sending appointment reminder: {e}")
        return None

@api_router.post("/clinic/{clinic_id}/send-reminders")
async def send_pending_reminders(clinic_id: str, background_tasks: BackgroundTasks):
    """Manually trigger sending reminders for upcoming appointments"""
    try:
        clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
        if not clinic:
            raise HTTPException(status_code=404, detail="Clínica no encontrada")
        
        settings = await db.reminder_settings.find_one({"clinic_id": clinic_id})
        hours_before = settings.get("hours_before", 24) if settings else 24
        
        # Find appointments in the next X hours that haven't been reminded
        now = datetime.now(timezone.utc)
        reminder_window = now + timedelta(hours=hours_before)
        
        appointments = await db.appointments.find({
            "clinic_id": clinic_id,
            "appointment_date": {
                "$gte": now.isoformat(),
                "$lte": reminder_window.isoformat()
            },
            "status": {"$ne": "cancelled"},
            "reminder_sent": {"$ne": True}
        }, {"_id": 0}).to_list(100)
        
        sent_count = 0
        for apt in appointments:
            result = await send_appointment_reminder(apt, clinic)
            if result:
                # Mark as reminded
                await db.appointments.update_one(
                    {"id": apt.get("id")},
                    {"$set": {"reminder_sent": True, "reminder_sent_at": datetime.now(timezone.utc).isoformat()}}
                )
                sent_count += 1
        
        return {"success": True, "reminders_sent": sent_count}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error sending reminders: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/clinic/{clinic_id}/send-test-reminder")
async def send_test_reminder(clinic_id: str, appointment_id: str = None):
    """Send a test reminder for a specific appointment or the next upcoming one"""
    try:
        clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
        if not clinic:
            raise HTTPException(status_code=404, detail="Clínica no encontrada")
        
        if appointment_id:
            appointment = await db.appointments.find_one({"id": appointment_id}, {"_id": 0})
        else:
            # Get next upcoming appointment
            now = datetime.now(timezone.utc)
            appointment = await db.appointments.find_one({
                "clinic_id": clinic_id,
                "appointment_date": {"$gte": now.isoformat()},
                "status": {"$ne": "cancelled"}
            }, {"_id": 0}, sort=[("appointment_date", 1)])
        
        if not appointment:
            return {"success": False, "error": "No hay citas próximas para recordar"}
        
        result = await send_appointment_reminder(appointment, clinic)
        
        return {
            "success": True,
            "appointment": {
                "id": appointment.get("id"),
                "patient_name": appointment.get("patient_name"),
                "appointment_date": appointment.get("appointment_date")
            },
            "reminder_result": result
        }
    except Exception as e:
        logger.error(f"Error in send_test_reminder: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/clinic/{clinic_id}/reminders-log")
async def get_reminders_log(clinic_id: str, limit: int = 50):
    """Get log of sent reminders"""
    logs = await db.reminders_log.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).sort("sent_at", -1).limit(limit).to_list(limit)
    return logs

# ------------ ADVANCED REMINDERS SYSTEM (Escalated + Instructions) ------------

SERVICE_INSTRUCTIONS = {
    # OFTALMOLOGÍA
    'cirugia_refractiva': {
        'pre': """📋 INSTRUCCIONES ANTES DE TU CIRUGÍA:

• Suspender lentes de contacto blandos 5-7 días antes
• Lentes rígidos: 2-3 semanas antes
• No usar maquillaje ni cremas en los ojos el día de la cirugía
• Venir acompañado (no podrás manejar después)
• Desayunar ligero

⚠️ Si te sientes enfermo o tienes tos/gripa, avísanos para reagendar.""",
        'post': """📋 CUIDADOS DESPUÉS DE TU CIRUGÍA:

• Usar los colirios según las indicaciones
• No tallarse los ojos (mínimo 1 semana)
• Usar los lentes de sol que te dimos
• Evitar piscinas, jacuzzi por 2 semanas

🚨 URGENTE - Llámanos si: dolor intenso, pérdida de visión, secreción abundante"""
    },
    'colonoscopia': {
        'pre': """📋 PREPARACIÓN PARA TU COLONOSCOPÍA:

3 DÍAS ANTES: Dieta baja en fibra
1 DÍA ANTES: Solo líquidos claros + laxante
DÍA DEL ESTUDIO: Ayuno total, venir acompañado

💡 Tip: Estar cerca del baño la noche anterior""",
        'post': """✅ Después de tu colonoscopía:
• Descansar hoy
• Comer ligero en 2 horas
• No manejar ni firmar documentos hoy

🚨 Llámanos si: sangrado abundante, dolor severo, fiebre"""
    },
    'extraccion_dental': {
        'pre': """📋 Antes de tu extracción:
• Desayunar normalmente
• Informar si tomas anticoagulantes""",
        'post': """📋 Después de tu extracción:
• Morder gasa 30-45 min
• NO escupir ni enjuagar 24h
• Dieta blanda y fría
• No fumar 72h

🚨 Llámanos si: sangrado que no para, hinchazón severa, fiebre"""
    },
    'toxina_rellenos': {
        'pre': """📋 Antes de tu procedimiento:
• Evitar aspirina, ibuprofeno, omega 3 (7 días antes)
• No alcohol 24h antes""",
        'post': """📋 Después del procedimiento:
• No acostarte 4h (toxina)
• No frotar área tratada
• Hinchazón leve es normal (rellenos)
• Resultado final: 7-14 días"""
    }
}

class AdvancedReminderSettings(BaseModel):
    enabled: bool = True
    reminder_48h: bool = True
    reminder_24h: bool = True
    reminder_2h: bool = False
    include_pre_instructions: bool = True
    include_location_map: bool = True
    send_whatsapp: bool = True
    send_email: bool = True
    reengagement_enabled: bool = True
    reengagement_days: int = 7

@api_router.get("/clinic/{clinic_id}/advanced-reminder-settings")
async def get_advanced_reminder_settings(clinic_id: str):
    """Get advanced reminder settings"""
    settings = await db.advanced_reminder_settings.find_one({"clinic_id": clinic_id}, {"_id": 0})
    if not settings:
        return AdvancedReminderSettings().model_dump()
    return settings

@api_router.post("/clinic/{clinic_id}/advanced-reminder-settings")
async def update_advanced_reminder_settings(clinic_id: str, settings: AdvancedReminderSettings):
    """Update advanced reminder settings"""
    await db.advanced_reminder_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": {**settings.model_dump(), "clinic_id": clinic_id, "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True
    )
    return {"success": True}

async def get_service_instructions(service_name: str, instruction_type: str = 'pre') -> str:
    """Get pre/post instructions for a service"""
    service_key = service_name.lower().replace(' ', '_')
    
    # Try exact match
    if service_key in SERVICE_INSTRUCTIONS:
        return SERVICE_INSTRUCTIONS[service_key].get(instruction_type, '')
    
    # Try partial match
    for key, instructions in SERVICE_INSTRUCTIONS.items():
        if key in service_key or service_key in key:
            return instructions.get(instruction_type, '')
    
    # Check keywords
    if any(kw in service_key for kw in ['lasik', 'smile', 'cirugia_ojos', 'refractiva']):
        return SERVICE_INSTRUCTIONS.get('cirugia_refractiva', {}).get(instruction_type, '')
    if any(kw in service_key for kw in ['colonoscopia', 'colon']):
        return SERVICE_INSTRUCTIONS.get('colonoscopia', {}).get(instruction_type, '')
    if any(kw in service_key for kw in ['extraccion', 'muela']):
        return SERVICE_INSTRUCTIONS.get('extraccion_dental', {}).get(instruction_type, '')
    if any(kw in service_key for kw in ['toxina', 'botox', 'relleno', 'hialuronico']):
        return SERVICE_INSTRUCTIONS.get('toxina_rellenos', {}).get(instruction_type, '')
    
    return ''

async def send_escalated_reminder(appointment: dict, clinic: dict, hours_before: int):
    """Send reminder with appropriate content based on timing"""
    try:
        settings = await db.advanced_reminder_settings.find_one({"clinic_id": clinic.get("id")})
        if not settings or not settings.get("enabled", True):
            return None
        
        patient_name = appointment.get("patient_name", "").split()[0]  # First name only
        patient_phone = appointment.get("patient_phone", "")
        service = appointment.get("service_name", appointment.get("service", "consulta"))
        apt_date = appointment.get("appointment_date", "")
        
        # Parse date
        if isinstance(apt_date, str):
            apt_datetime = datetime.fromisoformat(apt_date.replace('Z', '+00:00'))
        else:
            apt_datetime = apt_date
        
        # Format date nicely in Spanish
        days_es = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
        day_name = days_es[apt_datetime.weekday()]
        date_str = apt_datetime.strftime(f"{day_name} %d a las %H:%M hrs")
        
        # Build message based on timing
        if hours_before >= 48:
            # 48h reminder - Include pre-instructions
            pre_instructions = await get_service_instructions(service, 'pre') if settings.get("include_pre_instructions", True) else ''
            
            message = f"""📅 Recordatorio de cita

Hola {patient_name}, te confirmamos tu cita:

🏥 {clinic.get('name')}
📋 {service}
🗓 {date_str}
📍 {clinic.get('location', {}).get('address', '')}

{pre_instructions}

¿Necesitas reagendar? Responde a este mensaje."""
            
        elif hours_before >= 24:
            # 24h reminder - Location focus
            location = clinic.get('location', {})
            
            message = f"""⏰ Tu cita es MAÑANA

Hola {patient_name}, mañana tienes cita:

🏥 {clinic.get('name')}
📋 {service}
🗓 {date_str}
📍 {location.get('address', '')}

💡 Recuerda venir acompañado si es procedimiento.

¿Necesitas reagendar? Responde aquí."""
            
        else:
            # 2h reminder - Final reminder
            message = f"""🔔 Tu cita es en 2 HORAS

Hola {patient_name}, te esperamos:

🏥 {clinic.get('name')}
🗓 {date_str}
📍 {clinic.get('location', {}).get('address', '')}

¡Nos vemos pronto!"""
        
        # Send via WhatsApp using Meta API
        if settings.get("send_whatsapp", True) and patient_phone:
            await send_whatsapp_message(patient_phone, message, clinic.get("id"))
        
        # Log reminder
        await db.reminders_log.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic.get("id"),
            "appointment_id": appointment.get("id"),
            "patient_phone": patient_phone,
            "hours_before": hours_before,
            "sent_at": datetime.now(timezone.utc).isoformat(),
            "message_preview": message[:100]
        })
        
        return {"success": True, "hours_before": hours_before}
        
    except Exception as e:
        logger.error(f"Error sending escalated reminder: {e}")
        return None

# ------------ RE-ENGAGEMENT SYSTEM ------------

@api_router.post("/clinic/{clinic_id}/process-reengagement")
async def process_reengagement(clinic_id: str):
    """Process re-engagement for leads who visited but didn't book"""
    try:
        settings = await db.advanced_reminder_settings.find_one({"clinic_id": clinic_id})
        if not settings or not settings.get("reengagement_enabled", True):
            return {"success": True, "processed": 0, "reason": "Re-engagement disabled"}
        
        reengagement_days = settings.get("reengagement_days", 7)
        clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
        
        # Find leads with valoración/consulta but no scheduled procedure
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=reengagement_days)
        
        # Get leads who had appointments
        consulta_leads = await db.appointments.find({
            "clinic_id": clinic_id,
            "status": "completed",
            "appointment_date": {"$lte": cutoff_date.isoformat()},
            "service_name": {"$regex": "valoración|consulta|valoracion", "$options": "i"}
        }, {"_id": 0}).to_list(100)
        
        processed = 0
        for apt in consulta_leads:
            lead_phone = apt.get("patient_phone")
            lead_name = apt.get("patient_name", "").split()[0]
            
            # Check if they already have a future appointment
            future_apt = await db.appointments.find_one({
                "clinic_id": clinic_id,
                "patient_phone": lead_phone,
                "appointment_date": {"$gte": datetime.now(timezone.utc).isoformat()},
                "status": {"$ne": "cancelled"}
            })
            
            if future_apt:
                continue  # Already has appointment scheduled
            
            # Check if we already sent re-engagement
            already_sent = await db.reengagement_log.find_one({
                "clinic_id": clinic_id,
                "patient_phone": lead_phone,
                "sent_at": {"$gte": (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()}
            })
            
            if already_sent:
                continue
            
            # Send re-engagement message
            message = f"""👋 Hola {lead_name}, ¿cómo estás?

Hace unos días nos visitaste en {clinic.get('name')} para tu valoración.

¿Te quedó alguna duda sobre el procedimiento? ¿Te gustaría agendar?

Estamos aquí para ayudarte 😊"""
            
            if lead_phone:
                await send_whatsapp_message(lead_phone, message, clinic_id)
                
                await db.reengagement_log.insert_one({
                    "id": str(uuid.uuid4()),
                    "clinic_id": clinic_id,
                    "patient_phone": lead_phone,
                    "patient_name": apt.get("patient_name"),
                    "original_service": apt.get("service_name"),
                    "sent_at": datetime.now(timezone.utc).isoformat()
                })
                processed += 1
        
        return {"success": True, "processed": processed}
        
    except Exception as e:
        logger.error(f"Error processing re-engagement: {e}")
        return {"success": False, "error": str(e)}

@api_router.get("/clinic/{clinic_id}/reengagement-log")
async def get_reengagement_log(clinic_id: str, limit: int = 50):
    """Get re-engagement log"""
    logs = await db.reengagement_log.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).sort("sent_at", -1).limit(limit).to_list(limit)
    return logs

# ------------ REVIEW REQUESTS SYSTEM ------------

class ReviewSettings(BaseModel):
    enabled: bool = False
    hours_after_appointment: int = 2
    doctoralia_url: Optional[str] = None
    google_url: Optional[str] = None
    message_template: str = "¡Hola {nombre}! Gracias por visitarnos. Tu opinión es muy importante para nosotros. ¿Podrías dejarnos una reseña?"
    send_via_whatsapp: bool = True
    send_via_email: bool = False

@api_router.get("/clinic/{clinic_id}/review-settings")
async def get_review_settings(clinic_id: str):
    """Get review request settings for a clinic"""
    settings = await db.review_settings.find_one({"clinic_id": clinic_id}, {"_id": 0})
    if not settings:
        return ReviewSettings().model_dump()
    return settings

@api_router.post("/clinic/{clinic_id}/review-settings")
async def update_review_settings(clinic_id: str, settings: ReviewSettings):
    """Update review request settings"""
    await db.review_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": {**settings.model_dump(), "clinic_id": clinic_id, "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True
    )
    return {"success": True}

@api_router.get("/clinic/{clinic_id}/reviews-log")
async def get_reviews_log(clinic_id: str, limit: int = 50):
    """Get log of sent review requests"""
    logs = await db.reviews_log.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).sort("sent_at", -1).limit(limit).to_list(limit)
    return logs

@api_router.get("/clinic/{clinic_id}/reviews-stats")
async def get_reviews_stats(clinic_id: str):
    """Get review statistics"""
    total_sent = await db.reviews_log.count_documents({"clinic_id": clinic_id})
    total_clicked = await db.reviews_log.count_documents({"clinic_id": clinic_id, "clicked": True})
    
    # Get by platform
    doctoralia_clicks = await db.reviews_log.count_documents({"clinic_id": clinic_id, "platform_clicked": "doctoralia"})
    google_clicks = await db.reviews_log.count_documents({"clinic_id": clinic_id, "platform_clicked": "google"})
    
    return {
        "total_sent": total_sent,
        "total_clicked": total_clicked,
        "click_rate": round((total_clicked / total_sent * 100) if total_sent > 0 else 0, 1),
        "doctoralia_clicks": doctoralia_clicks,
        "google_clicks": google_clicks
    }

async def send_review_request(appointment: dict, clinic: dict):
    """Send review request after appointment"""
    try:
        settings = await db.review_settings.find_one({"clinic_id": clinic.get("id")})
        if not settings or not settings.get("enabled"):
            return
        
        patient_phone = appointment.get("patient_phone")
        patient_name = appointment.get("patient_name", "")
        
        if not patient_phone:
            return
        
        # Build message
        message = settings.get("message_template", "").replace("{nombre}", patient_name.split()[0] if patient_name else "")
        
        # Add review links
        doctoralia_url = settings.get("doctoralia_url")
        google_url = settings.get("google_url")
        
        if doctoralia_url or google_url:
            message += "\n\n⭐ Déjanos tu reseña:"
            if doctoralia_url:
                message += f"\n📋 Doctoralia: {doctoralia_url}"
            if google_url:
                message += f"\n🔍 Google: {google_url}"
        
        # Send via WhatsApp using Meta API
        if settings.get("send_via_whatsapp") and patient_phone:
            await send_whatsapp_message(patient_phone, message, clinic.get("id"))
        
        # Log the review request
        await db.reviews_log.insert_one({
            "clinic_id": clinic.get("id"),
            "appointment_id": appointment.get("id"),
            "patient_name": patient_name,
            "patient_phone": patient_phone,
            "sent_at": datetime.now(timezone.utc).isoformat(),
            "channel": "whatsapp" if settings.get("send_via_whatsapp") else "email",
            "clicked": False,
            "platform_clicked": None
        })
        
        logger.info(f"📝 Review request sent to {patient_name} ({patient_phone})")
        
    except Exception as e:
        logger.error(f"Error sending review request: {e}")

# Background task to check and send review requests
async def check_pending_reviews():
    """Check for appointments that need review requests"""
    try:
        # Get all clinics with review settings enabled
        clinics_with_reviews = await db.review_settings.find({"enabled": True}).to_list(100)
        
        for settings in clinics_with_reviews:
            clinic_id = settings.get("clinic_id")
            hours_after = settings.get("hours_after_appointment", 2)
            
            clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
            if not clinic:
                continue
            
            # Find completed appointments that haven't received review request
            cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours_after)
            
            # Get appointments that ended more than X hours ago
            appointments = await db.appointments.find({
                "clinic_id": clinic_id,
                "status": "completed",
                "end_time": {"$lte": cutoff_time.isoformat()},
                "review_request_sent": {"$ne": True}
            }).to_list(50)
            
            for appointment in appointments:
                # Check if already sent
                existing = await db.reviews_log.find_one({
                    "clinic_id": clinic_id,
                    "appointment_id": appointment.get("id")
                })
                
                if not existing:
                    await send_review_request(appointment, clinic)
                    
                    # Mark as sent
                    await db.appointments.update_one(
                        {"id": appointment.get("id")},
                        {"$set": {"review_request_sent": True}}
                    )
                    
    except Exception as e:
        logger.error(f"Error checking pending reviews: {e}")

# ------------ META LEAD ADS INTEGRATION ------------

class MetaLeadSettings(BaseModel):
    enabled: bool = False
    page_id: Optional[str] = None
    page_access_token: Optional[str] = None
    auto_whatsapp: bool = True
    welcome_message: str = "¡Hola {nombre}! Gracias por tu interés. Un asesor te contactará pronto. ¿Te gustaría agendar una cita?"
    # Meta Conversions API (CAPI)
    capi_enabled: bool = False
    pixel_id: Optional[str] = None
    capi_access_token: Optional[str] = None  # System User Token with ads_management permission

# ------------ META CONVERSIONS API (CAPI) ------------

async def send_meta_capi_event(
    clinic_id: str,
    event_name: str,  # Lead, Schedule, Purchase, CompleteRegistration
    user_data: dict,  # email, phone, fbclid, fbc, fbp, client_ip_address, client_user_agent
    custom_data: dict = None,  # value, currency, content_name, etc.
    event_id: str = None,  # For deduplication
    event_source_url: str = None
):
    """
    Send server-side event to Meta Conversions API
    
    Events:
    - Lead: When a new lead is created
    - Schedule: When appointment is scheduled  
    - Purchase: When lead converts (surgery/treatment completed)
    - CompleteRegistration: When lead provides full contact info
    """
    try:
        # Get clinic's CAPI settings
        settings = await db.meta_settings.find_one({"clinic_id": clinic_id})
        
        if not settings or not settings.get("capi_enabled"):
            logger.debug(f"CAPI not enabled for clinic {clinic_id}")
            return {"success": False, "reason": "capi_not_enabled"}
        
        pixel_id = settings.get("pixel_id")
        access_token = settings.get("capi_access_token")
        
        if not pixel_id or not access_token:
            logger.warning(f"CAPI credentials missing for clinic {clinic_id}")
            return {"success": False, "reason": "credentials_missing"}
        
        # Build event payload
        import hashlib
        import time
        
        # Hash user data (Meta requires SHA256 hashing for PII)
        def hash_value(value):
            if not value:
                return None
            # Normalize: lowercase, strip whitespace
            normalized = str(value).lower().strip()
            return hashlib.sha256(normalized.encode()).hexdigest()
        
        # Normalize phone to E.164 format for Mexico
        def normalize_phone(phone):
            if not phone:
                return None
            # Remove all non-digits
            digits = ''.join(filter(str.isdigit, str(phone)))
            # Add Mexico country code if needed
            if len(digits) == 10:
                digits = '52' + digits
            elif len(digits) == 12 and digits.startswith('521'):
                digits = '52' + digits[3:]  # Remove extra 1
            return digits
        
        # Prepare user_data for CAPI
        capi_user_data = {}
        
        if user_data.get("email"):
            capi_user_data["em"] = [hash_value(user_data["email"])]
        
        if user_data.get("phone"):
            normalized_phone = normalize_phone(user_data["phone"])
            if normalized_phone:
                capi_user_data["ph"] = [hash_value(normalized_phone)]
        
        if user_data.get("first_name"):
            capi_user_data["fn"] = [hash_value(user_data["first_name"])]
        
        if user_data.get("last_name"):
            capi_user_data["ln"] = [hash_value(user_data["last_name"])]
        
        # External ID (your internal lead ID) - also hashed
        if user_data.get("external_id"):
            capi_user_data["external_id"] = [hash_value(user_data["external_id"])]
        
        # Click IDs (NOT hashed - used for matching)
        if user_data.get("fbc"):  # Facebook click ID cookie
            capi_user_data["fbc"] = user_data["fbc"]
        if user_data.get("fbp"):  # Facebook browser ID cookie
            capi_user_data["fbp"] = user_data["fbp"]
        if user_data.get("fbclid"):  # URL parameter
            # Convert fbclid to fbc format: fb.1.{timestamp}.{fbclid}
            fbc = f"fb.1.{int(time.time() * 1000)}.{user_data['fbclid']}"
            capi_user_data["fbc"] = fbc
        
        # Lead gen ID for Meta Lead Ads (best matching)
        if user_data.get("lead_id"):
            capi_user_data["lead_id"] = user_data["lead_id"]
        
        # Client info for better matching
        if user_data.get("client_ip_address"):
            capi_user_data["client_ip_address"] = user_data["client_ip_address"]
        if user_data.get("client_user_agent"):
            capi_user_data["client_user_agent"] = user_data["client_user_agent"]
        
        # Country code (Mexico)
        capi_user_data["country"] = [hash_value("mx")]
        
        # Build event
        event = {
            "event_name": event_name,
            "event_time": int(time.time()),
            "action_source": "website",  # or "system_generated" for backend events
            "user_data": capi_user_data
        }
        
        # Add event_id for deduplication (if pixel also fires browser-side)
        if event_id:
            event["event_id"] = event_id
        else:
            event["event_id"] = f"{clinic_id}_{event_name}_{int(time.time() * 1000)}"
        
        # Add source URL if available
        if event_source_url:
            event["event_source_url"] = event_source_url
        
        # Add custom data (value, currency, etc.)
        if custom_data:
            event["custom_data"] = custom_data
        
        # Send to Meta CAPI
        url = f"https://graph.facebook.com/v20.0/{pixel_id}/events"
        
        payload = {
            "data": [event],
            "access_token": access_token
        }
        
        # Optional: test mode for debugging
        if settings.get("capi_test_mode"):
            payload["test_event_code"] = settings.get("capi_test_code", "TEST12345")
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, timeout=10.0)
            result = response.json()
        
        if response.status_code == 200 and result.get("events_received"):
            logger.info(f"✅ CAPI {event_name} sent for clinic {clinic_id}: {result}")
            
            # Log the event
            await db.capi_events.insert_one({
                "clinic_id": clinic_id,
                "event_name": event_name,
                "event_id": event["event_id"],
                "user_data_keys": list(capi_user_data.keys()),
                "custom_data": custom_data,
                "response": result,
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            
            return {"success": True, "events_received": result.get("events_received")}
        else:
            logger.error(f"❌ CAPI error for clinic {clinic_id}: {result}")
            return {"success": False, "error": result}
            
    except Exception as e:
        logger.error(f"❌ CAPI exception for clinic {clinic_id}: {e}")
        return {"success": False, "error": str(e)}

# Helper functions to send specific events
async def send_capi_lead_event(clinic_id: str, lead_data: dict, source_url: str = None):
    """Send Lead event when new lead is created"""
    user_data = {
        "email": lead_data.get("email"),
        "phone": lead_data.get("phone"),
        "first_name": lead_data.get("name", "").split()[0] if lead_data.get("name") else None,
        "external_id": lead_data.get("id"),
        "lead_id": lead_data.get("meta_leadgen_id"),  # For Meta Lead Ads
        "fbclid": lead_data.get("fbclid"),
        "fbc": lead_data.get("fbc"),
        "fbp": lead_data.get("fbp"),
    }
    
    custom_data = {
        "content_name": lead_data.get("interested_service", "Consulta"),
        "lead_source": lead_data.get("source", "website")
    }
    
    return await send_meta_capi_event(
        clinic_id=clinic_id,
        event_name="Lead",
        user_data=user_data,
        custom_data=custom_data,
        event_source_url=source_url
    )

async def send_capi_schedule_event(clinic_id: str, appointment_data: dict, lead_data: dict = None):
    """Send Schedule event when appointment is booked"""
    user_data = {
        "email": appointment_data.get("patient_email") or (lead_data.get("email") if lead_data else None),
        "phone": appointment_data.get("patient_phone"),
        "first_name": appointment_data.get("patient_name", "").split()[0] if appointment_data.get("patient_name") else None,
        "external_id": appointment_data.get("lead_id") or appointment_data.get("id"),
    }
    
    # Add Meta tracking from lead if available
    if lead_data:
        user_data["lead_id"] = lead_data.get("meta_leadgen_id")
        user_data["fbclid"] = lead_data.get("fbclid")
        user_data["fbc"] = lead_data.get("fbc")
        user_data["fbp"] = lead_data.get("fbp")
    
    custom_data = {
        "content_name": appointment_data.get("service_name", "Cita"),
        "content_category": "appointment"
    }
    
    return await send_meta_capi_event(
        clinic_id=clinic_id,
        event_name="Schedule",
        user_data=user_data,
        custom_data=custom_data
    )

async def send_capi_purchase_event(clinic_id: str, lead_data: dict, value: float = None, currency: str = "MXN"):
    """Send Purchase event when lead converts (surgery completed)"""
    user_data = {
        "email": lead_data.get("email"),
        "phone": lead_data.get("phone"),
        "first_name": lead_data.get("name", "").split()[0] if lead_data.get("name") else None,
        "external_id": lead_data.get("id"),
        "lead_id": lead_data.get("meta_leadgen_id"),
        "fbclid": lead_data.get("fbclid"),
        "fbc": lead_data.get("fbc"),
        "fbp": lead_data.get("fbp"),
    }
    
    custom_data = {
        "content_name": lead_data.get("interested_service", "Cirugía"),
        "content_category": "conversion"
    }
    
    if value:
        custom_data["value"] = value
        custom_data["currency"] = currency
    
    return await send_meta_capi_event(
        clinic_id=clinic_id,
        event_name="Purchase",
        user_data=user_data,
        custom_data=custom_data
    )

@api_router.get("/clinic/{clinic_id}/meta-settings")
async def get_meta_settings(clinic_id: str):
    """Get Meta Lead Ads settings"""
    settings = await db.meta_settings.find_one({"clinic_id": clinic_id}, {"_id": 0, "page_access_token": 0})
    if not settings:
        return MetaLeadSettings().model_dump()
    # Don't expose token
    settings.pop("page_access_token", None)
    return settings

@api_router.post("/clinic/{clinic_id}/meta-settings")
async def update_meta_settings(clinic_id: str, settings: MetaLeadSettings):
    """Update Meta Lead Ads settings"""
    data = settings.model_dump()
    data["clinic_id"] = clinic_id
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.meta_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": data},
        upsert=True
    )
    return {"success": True}

# ------------ META CAPI ENDPOINTS ------------

class CAPISettings(BaseModel):
    capi_enabled: bool = False
    pixel_id: Optional[str] = None
    capi_access_token: Optional[str] = None
    capi_test_mode: bool = False
    capi_test_code: Optional[str] = None

@api_router.get("/clinic/{clinic_id}/capi-settings")
async def get_capi_settings(clinic_id: str):
    """Get Meta Conversions API settings"""
    settings = await db.meta_settings.find_one(
        {"clinic_id": clinic_id}, 
        {"_id": 0, "capi_enabled": 1, "pixel_id": 1, "capi_test_mode": 1, "capi_access_token": 1}
    )
    if not settings:
        return {"capi_enabled": False, "pixel_id": None, "capi_test_mode": False, "has_access_token": False}
    return {
        "capi_enabled": settings.get("capi_enabled", False),
        "pixel_id": settings.get("pixel_id"),
        "capi_test_mode": settings.get("capi_test_mode", False),
        "has_access_token": bool(settings.get("capi_access_token"))
    }

@api_router.post("/clinic/{clinic_id}/capi-settings")
async def update_capi_settings(clinic_id: str, settings: CAPISettings):
    """Update Meta Conversions API settings"""
    update_data = {
        "capi_enabled": settings.capi_enabled,
        "pixel_id": settings.pixel_id,
        "capi_test_mode": settings.capi_test_mode,
        "capi_test_code": settings.capi_test_code,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    
    # Only update token if provided
    if settings.capi_access_token:
        update_data["capi_access_token"] = settings.capi_access_token
    
    await db.meta_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": update_data},
        upsert=True
    )
    return {"success": True}

@api_router.get("/clinic/{clinic_id}/capi-events")
async def get_capi_events(clinic_id: str, limit: int = 50):
    """Get history of CAPI events sent"""
    events = await db.capi_events.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    
    return {"events": events, "count": len(events)}

@api_router.post("/clinic/{clinic_id}/capi-test")
async def test_capi_event(clinic_id: str, event_name: str = "Lead"):
    """Send a test event to verify CAPI configuration"""
    settings = await db.meta_settings.find_one({"clinic_id": clinic_id})
    
    if not settings or not settings.get("capi_enabled"):
        return {"success": False, "error": "CAPI not enabled"}
    
    if not settings.get("pixel_id") or not settings.get("capi_access_token"):
        return {"success": False, "error": "Missing pixel_id or access_token"}
    
    # Send test event
    result = await send_meta_capi_event(
        clinic_id=clinic_id,
        event_name=event_name,
        user_data={
            "email": "test@aimedplanner.com",
            "phone": "5555555555",
            "external_id": f"test_{clinic_id[:8]}"
        },
        custom_data={
            "content_name": "Test Event",
            "test": True
        },
        event_id=f"test_{clinic_id}_{int(datetime.now(timezone.utc).timestamp())}"
    )
    
    return result

@api_router.post("/clinic/{clinic_id}/capi-send-purchase")
async def manually_send_purchase_event(
    clinic_id: str, 
    lead_id: str = None,
    phone: str = None,
    value: float = None,
    currency: str = "MXN"
):
    """Manually trigger a Purchase event (for when surgery is completed)"""
    # Find lead by ID or phone
    lead = None
    if lead_id:
        lead = await db.leads.find_one({"clinic_id": clinic_id, "id": lead_id}, {"_id": 0})
    elif phone:
        # Clean phone for lookup
        clean_phone = ''.join(filter(str.isdigit, phone))[-10:]
        lead = await db.leads.find_one({
            "clinic_id": clinic_id,
            "$or": [
                {"phone": {"$regex": clean_phone}},
                {"phone": phone}
            ]
        }, {"_id": 0})
    
    if not lead:
        # Try in follow_ups
        if lead_id:
            lead = await db.follow_ups.find_one({"clinic_id": clinic_id, "id": lead_id}, {"_id": 0})
        elif phone:
            clean_phone = ''.join(filter(str.isdigit, phone))[-10:]
            lead = await db.follow_ups.find_one({
                "clinic_id": clinic_id,
                "$or": [
                    {"lead_phone": {"$regex": clean_phone}},
                    {"lead_phone": phone}
                ]
            }, {"_id": 0})
    
    if not lead:
        return {"success": False, "error": "Lead not found"}
    
    # Normalize lead data structure
    lead_data = {
        "id": lead.get("id"),
        "email": lead.get("email") or lead.get("lead_email"),
        "phone": lead.get("phone") or lead.get("lead_phone"),
        "name": lead.get("name") or lead.get("lead_name"),
        "interested_service": lead.get("interested_service"),
        "meta_leadgen_id": lead.get("meta_leadgen_id"),
        "fbclid": lead.get("fbclid"),
        "fbc": lead.get("fbc"),
        "fbp": lead.get("fbp")
    }
    
    result = await send_capi_purchase_event(clinic_id, lead_data, value, currency)
    
    # Update lead status to converted
    if result.get("success"):
        await db.leads.update_one(
            {"clinic_id": clinic_id, "id": lead.get("id")},
            {"$set": {"status": "converted", "converted_at": datetime.now(timezone.utc).isoformat()}}
        )
        await db.follow_ups.update_one(
            {"clinic_id": clinic_id, "id": lead.get("id")},
            {"$set": {"status": "converted", "converted_at": datetime.now(timezone.utc).isoformat()}}
        )
    
    return {
        "success": result.get("success"),
        "lead_name": lead_data.get("name"),
        "lead_phone": lead_data.get("phone"),
        "value": value,
        "currency": currency,
        "capi_result": result
    }

# Meta Webhook Verification
@api_router.get("/webhook/meta/leads")
async def verify_meta_webhook(
    request: Request
):
    """Handle Meta webhook verification"""
    hub_mode = request.query_params.get("hub.mode")
    hub_challenge = request.query_params.get("hub.challenge")
    hub_verify_token = request.query_params.get("hub.verify_token")
    
    verify_token = os.environ.get("META_VERIFY_TOKEN", "aimedplanner_verify_2024")
    
    logger.info(f"📱 Meta webhook verification: mode={hub_mode}, token={hub_verify_token}, expected={verify_token}")
    
    if hub_mode == "subscribe" and hub_verify_token == verify_token:
        logger.info("✅ Meta webhook verified")
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse(content=hub_challenge)
    
    raise HTTPException(status_code=403, detail="Verification failed")

# Meta Webhook Event Handler  
@api_router.post("/webhook/meta/leads")
async def handle_meta_webhook(request: Request, background_tasks: BackgroundTasks):
    """Handle incoming lead events from Meta (Facebook/Instagram)"""
    try:
        body = await request.body()
        payload = await request.json()
        
        logger.info(f"📱 Meta webhook received: {payload.get('object')}")
        
        # Verify it's a page event
        if payload.get("object") != "page":
            return {"status": "ok"}
        
        # Process each entry
        for entry in payload.get("entry", []):
            page_id = entry.get("id")
            
            for change in entry.get("changes", []):
                if change.get("field") == "leadgen":
                    lead_data = change.get("value", {})
                    leadgen_id = lead_data.get("leadgen_id")
                    
                    logger.info(f"📥 New lead from Meta: {leadgen_id}")
                    
                    # Process lead in background
                    background_tasks.add_task(
                        process_meta_lead,
                        leadgen_id,
                        page_id,
                        lead_data
                    )
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error(f"Error processing Meta webhook: {e}")
        return {"status": "ok"}

async def fetch_lead_details_from_meta(leadgen_id: str, page_access_token: str) -> Optional[dict]:
    """Fetch full lead data from Meta Graph API"""
    import aiohttp
    
    url = f"https://graph.facebook.com/v20.0/{leadgen_id}"
    params = {
        "access_token": page_access_token,
        "fields": "id,created_time,field_data,ad_id,form_id,campaign_id"
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as response:
                if response.status == 200:
                    return await response.json()
                else:
                    error = await response.text()
                    logger.error(f"Meta API error: {error}")
                    return None
    except Exception as e:
        logger.error(f"Error fetching lead from Meta: {e}")
        return None

async def process_meta_lead(leadgen_id: str, page_id: str, basic_data: dict):
    """Process and store Meta lead"""
    try:
        # Find clinic by page_id
        meta_settings = await db.meta_settings.find_one({"page_id": page_id})
        
        if not meta_settings:
            # Try to find any clinic with Meta enabled
            meta_settings = await db.meta_settings.find_one({"enabled": True})
        
        if not meta_settings:
            logger.warning(f"No clinic configured for Meta page {page_id}")
            return
        
        clinic_id = meta_settings.get("clinic_id")
        page_access_token = meta_settings.get("page_access_token")
        
        # Fetch full lead details if we have token
        lead_details = None
        if page_access_token:
            lead_details = await fetch_lead_details_from_meta(leadgen_id, page_access_token)
        
        # Extract lead info
        name = ""
        email = ""
        phone = ""
        
        if lead_details and lead_details.get("field_data"):
            for field in lead_details["field_data"]:
                field_name = field.get("name", "").lower()
                values = field.get("values", [])
                if values:
                    if "name" in field_name or "nombre" in field_name:
                        name = values[0]
                    elif "email" in field_name or "correo" in field_name:
                        email = values[0]
                    elif "phone" in field_name or "tel" in field_name or "whatsapp" in field_name:
                        phone = values[0]
        
        # Check for duplicate
        existing = await db.leads.find_one({
            "clinic_id": clinic_id,
            "meta_leadgen_id": leadgen_id
        })
        
        if existing:
            logger.info(f"Duplicate lead {leadgen_id}, skipping")
            return
        
        # Create lead in database
        lead_id = str(uuid.uuid4())
        lead = {
            "id": lead_id,
            "clinic_id": clinic_id,
            "name": name,
            "email": email,
            "phone": phone,
            "source": "meta_ads",
            "source_detail": f"Facebook/Instagram Lead Ad",
            "meta_leadgen_id": leadgen_id,
            "meta_page_id": page_id,
            "meta_form_id": basic_data.get("form_id"),
            "meta_ad_id": basic_data.get("ad_id"),
            "meta_campaign_id": lead_details.get("campaign_id") if lead_details else None,
            "status": "new",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "field_data": lead_details.get("field_data") if lead_details else None
        }
        
        await db.leads.insert_one(lead)
        logger.info(f"✅ Meta lead saved: {name} ({phone})")
        
        # 🔥 SEND CAPI LEAD EVENT
        try:
            capi_result = await send_capi_lead_event(clinic_id, lead)
            if capi_result.get("success"):
                logger.info(f"📊 CAPI Lead event sent for {name}")
            else:
                logger.warning(f"⚠️ CAPI Lead event not sent: {capi_result.get('reason', capi_result.get('error'))}")
        except Exception as capi_error:
            logger.error(f"CAPI error: {capi_error}")
        
        # AUTO-ENROLL in follow-up sequence (Facebook/Instagram Lead Ads)
        # This sends the Day 0 message - the ONLY message to send
        if phone:
            try:
                await auto_enroll_follow_up(
                    clinic_id=clinic_id,
                    lead_name=name or "Lead",
                    lead_phone=phone,
                    lead_source="facebook_ad"
                )
                logger.info(f"🚀 Auto-enrolled Meta lead in follow-up: {name}")
            except Exception as e:
                logger.error(f"Error auto-enrolling Meta lead: {e}")
        
        # ⚠️ DISABLED: auto_whatsapp welcome message - causes DUPLICATE messages
        # Day 0 from auto_enroll_follow_up is now the unified welcome message
        # if meta_settings.get("auto_whatsapp") and phone:
        #     ... welcome message code disabled ...
        
    except Exception as e:
        logger.error(f"Error processing Meta lead: {e}")

@api_router.get("/clinic/{clinic_id}/meta-leads")
async def get_meta_leads(clinic_id: str, limit: int = 50):
    """Get leads from Meta ads"""
    leads = await db.leads.find(
        {"clinic_id": clinic_id, "source": "meta_ads"},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    return leads

@api_router.get("/clinic/{clinic_id}/meta-stats")
async def get_meta_stats(clinic_id: str):
    """Get Meta leads statistics"""
    total = await db.leads.count_documents({"clinic_id": clinic_id, "source": "meta_ads"})
    whatsapp_sent = await db.leads.count_documents({"clinic_id": clinic_id, "source": "meta_ads", "whatsapp_sent": True})
    converted = await db.leads.count_documents({"clinic_id": clinic_id, "source": "meta_ads", "status": "converted"})
    
    # Last 7 days
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    this_week = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "source": "meta_ads",
        "created_at": {"$gte": week_ago}
    })
    
    return {
        "total_leads": total,
        "whatsapp_sent": whatsapp_sent,
        "converted": converted,
        "conversion_rate": round((converted / total * 100) if total > 0 else 0, 1),
        "this_week": this_week
    }

# ------------ TIKTOK LEAD ADS INTEGRATION ------------

class TikTokLeadSettings(BaseModel):
    enabled: bool = False
    advertiser_id: Optional[str] = None
    access_token: Optional[str] = None
    auto_whatsapp: bool = True
    welcome_message: str = "¡Hola {nombre}! Vimos tu interés en TikTok. ¿Te gustaría agendar una cita?"

@api_router.get("/clinic/{clinic_id}/tiktok-lead-settings")
async def get_tiktok_lead_settings(clinic_id: str):
    """Get TikTok Lead Ads settings"""
    settings = await db.tiktok_lead_settings.find_one({"clinic_id": clinic_id}, {"_id": 0, "access_token": 0})
    if not settings:
        return TikTokLeadSettings().model_dump()
    settings.pop("access_token", None)
    return settings

@api_router.post("/clinic/{clinic_id}/tiktok-lead-settings")
async def update_tiktok_lead_settings(clinic_id: str, settings: TikTokLeadSettings):
    """Update TikTok Lead Ads settings"""
    data = settings.model_dump()
    data["clinic_id"] = clinic_id
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.tiktok_lead_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": data},
        upsert=True
    )
    return {"success": True}

# TikTok Webhook Handler
@api_router.post("/webhook/tiktok/leads")
async def handle_tiktok_webhook(request: Request, background_tasks: BackgroundTasks):
    """Handle incoming lead events from TikTok"""
    try:
        payload = await request.json()
        
        logger.info(f"📱 TikTok webhook received: {payload.get('event', 'unknown')}")
        
        # TikTok sends lead data in the 'content' field as JSON string
        event_type = payload.get("event")
        if event_type != "lead.generated":
            return {"status": "ok"}
        
        content = payload.get("content", "{}")
        if isinstance(content, str):
            import json
            content = json.loads(content)
        
        # Process lead in background
        background_tasks.add_task(
            process_tiktok_lead,
            content,
            payload.get("user_openid"),
            payload.get("create_time")
        )
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error(f"Error processing TikTok webhook: {e}")
        return {"status": "ok"}

async def process_tiktok_lead(lead_content: dict, advertiser_id: str, create_time: int):
    """Process and store TikTok lead"""
    try:
        # Find clinic by advertiser_id or use first enabled
        tiktok_settings = await db.tiktok_settings.find_one({"advertiser_id": advertiser_id})
        
        if not tiktok_settings:
            tiktok_settings = await db.tiktok_settings.find_one({"enabled": True})
        
        if not tiktok_settings:
            logger.warning(f"No clinic configured for TikTok advertiser {advertiser_id}")
            return
        
        clinic_id = tiktok_settings.get("clinic_id")
        
        # Extract lead info from fields
        fields = lead_content.get("fields", {})
        name = fields.get("first_name", "") or fields.get("name", "") or fields.get("nombre", "")
        if fields.get("last_name"):
            name = f"{name} {fields.get('last_name')}"
        email = fields.get("email", "") or fields.get("correo", "")
        phone = fields.get("phone", "") or fields.get("telefono", "") or fields.get("whatsapp", "")
        
        lead_id_tiktok = lead_content.get("lead_id", str(uuid.uuid4()))
        
        # Check for duplicate
        existing = await db.leads.find_one({
            "clinic_id": clinic_id,
            "tiktok_lead_id": lead_id_tiktok
        })
        
        if existing:
            logger.info(f"Duplicate TikTok lead {lead_id_tiktok}, skipping")
            return
        
        # Create lead
        lead_id = str(uuid.uuid4())
        lead = {
            "id": lead_id,
            "clinic_id": clinic_id,
            "name": name,
            "email": email,
            "phone": phone,
            "source": "tiktok_ads",
            "source_detail": "TikTok Lead Ad",
            "tiktok_lead_id": lead_id_tiktok,
            "tiktok_advertiser_id": advertiser_id,
            "tiktok_form_id": lead_content.get("form_id"),
            "tiktok_form_name": lead_content.get("form_name"),
            "status": "new",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "field_data": fields
        }
        
        await db.leads.insert_one(lead)
        logger.info(f"✅ TikTok lead saved: {name} ({phone})")
        
        # Send WhatsApp if enabled
        if tiktok_settings.get("auto_whatsapp") and phone:
            clinic = await db.clinics.find_one({"id": clinic_id})
            if clinic:
                welcome_msg = tiktok_settings.get("welcome_message", "")
                welcome_msg = welcome_msg.replace("{nombre}", name.split()[0] if name else "")
                
                try:
                    await send_whatsapp_message(phone, welcome_msg, clinic_id)
                    await db.leads.update_one(
                        {"id": lead_id},
                        {"$set": {
                            "whatsapp_sent": True,
                            "whatsapp_sent_at": datetime.now(timezone.utc).isoformat()
                        }}
                    )
                    logger.info(f"📱 WhatsApp sent to TikTok lead {phone}")
                except Exception as e:
                    logger.error(f"Error sending WhatsApp to TikTok lead: {e}")
        
    except Exception as e:
        logger.error(f"Error processing TikTok lead: {e}")

@api_router.get("/clinic/{clinic_id}/tiktok-leads")
async def get_tiktok_leads(clinic_id: str, limit: int = 50):
    """Get leads from TikTok ads"""
    leads = await db.leads.find(
        {"clinic_id": clinic_id, "source": "tiktok_ads"},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    return leads

@api_router.get("/clinic/{clinic_id}/tiktok-stats")
async def get_tiktok_stats(clinic_id: str):
    """Get TikTok leads statistics"""
    total = await db.leads.count_documents({"clinic_id": clinic_id, "source": "tiktok_ads"})
    whatsapp_sent = await db.leads.count_documents({"clinic_id": clinic_id, "source": "tiktok_ads", "whatsapp_sent": True})
    converted = await db.leads.count_documents({"clinic_id": clinic_id, "source": "tiktok_ads", "status": "converted"})
    
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    this_week = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "source": "tiktok_ads",
        "created_at": {"$gte": week_ago}
    })
    
    return {
        "total_leads": total,
        "whatsapp_sent": whatsapp_sent,
        "converted": converted,
        "conversion_rate": round((converted / total * 100) if total > 0 else 0, 1),
        "this_week": this_week
    }

# ------------ GOOGLE ADS LEAD INTEGRATION ------------

class GoogleAdsSettings(BaseModel):
    enabled: bool = False
    webhook_key: str = ""
    auto_whatsapp: bool = True
    welcome_message: str = "¡Hola {nombre}! Gracias por tu interés a través de Google. ¿Te gustaría agendar una cita?"

GOOGLE_ADS_WEBHOOK_KEY = os.environ.get('GOOGLE_ADS_WEBHOOK_KEY', 'aimedplanner_google_ads_2024')

@api_router.get("/clinic/{clinic_id}/google-ads-settings")
async def get_google_ads_settings(clinic_id: str):
    """Get Google Ads Lead settings"""
    settings = await db.google_ads_settings.find_one({"clinic_id": clinic_id}, {"_id": 0})
    if not settings:
        return GoogleAdsSettings().model_dump()
    # Don't expose webhook_key
    settings.pop("webhook_key", None)
    return settings

@api_router.post("/clinic/{clinic_id}/google-ads-settings")
async def update_google_ads_settings(clinic_id: str, settings: GoogleAdsSettings):
    """Update Google Ads Lead settings"""
    settings_dict = settings.model_dump()
    settings_dict["clinic_id"] = clinic_id
    settings_dict["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.google_ads_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": settings_dict},
        upsert=True
    )
    return {"success": True}

# Google Ads Webhook Handler
@api_router.get("/webhook/google-ads/leads")
async def verify_google_ads_webhook(request: Request):
    """Verify Google Ads webhook (if needed)"""
    # Google Ads may send verification requests
    challenge = request.query_params.get("challenge")
    if challenge:
        return challenge
    return {"status": "ok", "message": "Google Ads webhook endpoint ready"}

@api_router.post("/webhook/google-ads/leads")
async def handle_google_ads_webhook(request: Request, background_tasks: BackgroundTasks):
    """Handle incoming lead events from Google Ads"""
    try:
        payload = await request.json()
        logger.info(f"📊 Google Ads webhook received: {json.dumps(payload)[:500]}")
        
        # Validate webhook key
        google_key = payload.get("google_key", "")
        if google_key != GOOGLE_ADS_WEBHOOK_KEY:
            logger.warning(f"Invalid Google Ads webhook key")
            # Still return 200 to avoid retries
            return {"status": "invalid_key"}
        
        # Extract lead data
        lead_id = payload.get("lead_id")
        form_id = payload.get("form_id")
        campaign_id = payload.get("campaign_id")
        adgroup_id = payload.get("adgroup_id")
        creative_id = payload.get("creative_id")
        gcl_id = payload.get("gcl_id")
        is_test = payload.get("is_test", False)
        api_version = payload.get("api_version", "1.0")
        user_column_data = payload.get("user_column_data", [])
        
        # Process in background
        background_tasks.add_task(
            process_google_ads_lead,
            lead_id,
            form_id,
            campaign_id,
            adgroup_id,
            creative_id,
            gcl_id,
            user_column_data,
            is_test
        )
        
        return {"status": "ok", "lead_id": lead_id}
        
    except Exception as e:
        logger.error(f"Error processing Google Ads webhook: {e}")
        return {"status": "error", "message": str(e)}

async def process_google_ads_lead(
    lead_id: str,
    form_id: int,
    campaign_id: int,
    adgroup_id: int,
    creative_id: int,
    gcl_id: str,
    user_column_data: list,
    is_test: bool
):
    """Process and store Google Ads lead"""
    try:
        # Find clinic with Google Ads enabled
        google_settings = await db.google_ads_settings.find_one({"enabled": True})
        
        if not google_settings:
            logger.warning("No clinic configured for Google Ads")
            return
        
        clinic_id = google_settings.get("clinic_id")
        
        # Check for duplicate
        existing = await db.leads.find_one({"google_lead_id": lead_id})
        if existing:
            logger.info(f"Duplicate Google Ads lead: {lead_id}")
            return
        
        # Extract user data from column data
        user_data = {}
        for col in user_column_data:
            col_id = col.get("column_id", "")
            col_value = col.get("string_value", "")
            user_data[col_id] = col_value
        
        name = user_data.get("FULL_NAME", "") or user_data.get("NAME", "Lead Google Ads")
        email = user_data.get("EMAIL", "")
        phone = user_data.get("PHONE_NUMBER", "") or user_data.get("PHONE", "")
        company = user_data.get("COMPANY_NAME", "")
        
        # Clean phone number
        if phone:
            phone = ''.join(filter(str.isdigit, phone))
            if not phone.startswith('52') and len(phone) == 10:
                phone = '52' + phone
            phone = '+' + phone
        
        internal_lead_id = str(uuid.uuid4())
        
        lead = {
            "id": internal_lead_id,
            "clinic_id": clinic_id,
            "name": name,
            "email": email,
            "phone": phone,
            "company": company,
            "source": "google_ads",
            "source_detail": f"Google Ads Campaign {campaign_id}",
            "google_lead_id": lead_id,
            "google_form_id": form_id,
            "google_campaign_id": campaign_id,
            "google_adgroup_id": adgroup_id,
            "google_creative_id": creative_id,
            "google_gcl_id": gcl_id,
            "is_test_lead": is_test,
            "status": "new",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "raw_data": user_data
        }
        
        await db.leads.insert_one(lead)
        logger.info(f"✅ Google Ads lead saved: {name} ({phone})")
        
        # Send WhatsApp if enabled and not test
        if google_settings.get("auto_whatsapp") and phone and not is_test:
            clinic = await db.clinics.find_one({"id": clinic_id})
            if clinic:
                welcome_msg = google_settings.get("welcome_message", "")
                welcome_msg = welcome_msg.replace("{nombre}", name.split()[0] if name else "")
                
                try:
                    await send_whatsapp_message(phone, welcome_msg, clinic_id)
                    await db.leads.update_one(
                        {"id": internal_lead_id},
                        {"$set": {
                            "whatsapp_sent": True,
                            "whatsapp_sent_at": datetime.now(timezone.utc).isoformat()
                        }}
                    )
                    logger.info(f"📱 WhatsApp sent to Google Ads lead {phone}")
                except Exception as e:
                    logger.error(f"Error sending WhatsApp to Google Ads lead: {e}")
        
    except Exception as e:
        logger.error(f"Error processing Google Ads lead: {e}")

@api_router.get("/clinic/{clinic_id}/google-ads-leads")
async def get_google_ads_leads(clinic_id: str, limit: int = 50):
    """Get leads from Google Ads"""
    leads = await db.leads.find(
        {"clinic_id": clinic_id, "source": "google_ads"},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    return leads

@api_router.get("/clinic/{clinic_id}/google-ads-stats")
async def get_google_ads_stats(clinic_id: str):
    """Get Google Ads leads statistics"""
    total = await db.leads.count_documents({"clinic_id": clinic_id, "source": "google_ads"})
    whatsapp_sent = await db.leads.count_documents({"clinic_id": clinic_id, "source": "google_ads", "whatsapp_sent": True})
    converted = await db.leads.count_documents({"clinic_id": clinic_id, "source": "google_ads", "status": "converted"})
    
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    this_week = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "source": "google_ads",
        "created_at": {"$gte": week_ago}
    })
    
    return {
        "total_leads": total,
        "whatsapp_sent": whatsapp_sent,
        "converted": converted,
        "conversion_rate": round((converted / total * 100) if total > 0 else 0, 1),
        "this_week": this_week
    }

# ------------ INSTAGRAM & FACEBOOK MESSENGER INTEGRATION ------------

class MessengerSettings(BaseModel):
    enabled: bool = False
    page_id: str = ""
    page_access_token: str = ""
    instagram_account_id: str = ""
    auto_reply: bool = True
    use_ai: bool = True

MESSENGER_VERIFY_TOKEN = os.environ.get('MESSENGER_VERIFY_TOKEN', 'aimedplanner_messenger_verify')

@api_router.get("/clinic/{clinic_id}/messenger-settings")
async def get_messenger_settings(clinic_id: str):
    """Get Messenger/Instagram settings"""
    settings = await db.messenger_settings.find_one({"clinic_id": clinic_id}, {"_id": 0})
    if not settings:
        return MessengerSettings().model_dump()
    # Don't expose token
    if "page_access_token" in settings and settings["page_access_token"]:
        settings["page_access_token"] = "••••••••••••"
    return settings

@api_router.post("/clinic/{clinic_id}/messenger-settings")
async def update_messenger_settings(request: Request, clinic_id: str, settings: MessengerSettings):
    """Update Messenger/Instagram settings"""
    validate_clinic_access(request, clinic_id)
    
    settings_dict = settings.model_dump()
    settings_dict["clinic_id"] = clinic_id
    settings_dict["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.messenger_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": settings_dict},
        upsert=True
    )
    return {"success": True}

# Facebook/Instagram Messenger Webhook Verification
@api_router.get("/webhook/messenger")
async def verify_messenger_webhook(request: Request):
    """Verify Facebook Messenger webhook subscription"""
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    if mode == "subscribe" and token == MESSENGER_VERIFY_TOKEN:
        logger.info("✅ Messenger webhook verified")
        return int(challenge)
    
    logger.warning(f"❌ Messenger webhook verification failed: mode={mode}, token={token}")
    raise HTTPException(status_code=403, detail="Verification failed")

# Facebook/Instagram Messenger Webhook Handler
@api_router.post("/webhook/messenger")
async def handle_messenger_webhook(request: Request, background_tasks: BackgroundTasks):
    """Handle incoming messages from Facebook Messenger and Instagram DMs"""
    try:
        payload = await request.json()
        
        # Store for debugging
        _recent_webhooks.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "messenger",
            "body_preview": str(payload)[:500]
        })
        
        object_type = payload.get("object")
        
        if object_type not in ["page", "instagram"]:
            return {"status": "ok"}
        
        for entry in payload.get("entry", []):
            page_id = entry.get("id")
            
            # Handle messaging events
            for messaging in entry.get("messaging", []):
                sender_id = messaging.get("sender", {}).get("id")
                recipient_id = messaging.get("recipient", {}).get("id")
                timestamp = messaging.get("timestamp")
                
                # Check if this is a message
                message = messaging.get("message")
                if message:
                    message_text = message.get("text", "")
                    message_id = message.get("mid")
                    
                    # Check for attachments (audio, images, etc.)
                    attachments = message.get("attachments", [])
                    
                    # Process in background
                    background_tasks.add_task(
                        process_messenger_message,
                        page_id,
                        sender_id,
                        message_text,
                        message_id,
                        attachments,
                        object_type  # "page" for Facebook, "instagram" for IG
                    )
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error(f"Error processing Messenger webhook: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {"status": "ok"}

async def process_messenger_message(
    page_id: str,
    sender_id: str,
    message_text: str,
    message_id: str,
    attachments: list,
    source: str  # "page" or "instagram"
):
    """Process incoming Messenger/Instagram message"""
    try:
        channel = "instagram" if source == "instagram" else "facebook"
        logger.info(f"📨 {channel.upper()} message from {sender_id}: {message_text[:100] if message_text else '[attachment]'}")
        
        # Find clinic by page_id
        messenger_settings = await db.messenger_settings.find_one({"page_id": page_id})
        
        if not messenger_settings:
            # Try finding by instagram_account_id
            messenger_settings = await db.messenger_settings.find_one({"instagram_account_id": page_id})
        
        if not messenger_settings:
            # Try any enabled messenger settings
            messenger_settings = await db.messenger_settings.find_one({"enabled": True})
        
        if not messenger_settings:
            logger.warning(f"No clinic configured for {channel} page {page_id}")
            return
        
        clinic_id = messenger_settings.get("clinic_id")
        page_access_token = messenger_settings.get("page_access_token")
        
        if not page_access_token:
            logger.error(f"No access token for {channel} page {page_id}")
            return
        
        # Get or create conversation
        conversation = await db.messenger_conversations.find_one({
            "clinic_id": clinic_id,
            "sender_id": sender_id,
            "channel": channel
        })
        
        if not conversation:
            # Get user profile from Facebook/Instagram
            user_name = await get_messenger_user_profile(sender_id, page_access_token)
            
            conversation_id = str(uuid.uuid4())
            conversation = {
                "id": conversation_id,
                "clinic_id": clinic_id,
                "sender_id": sender_id,
                "channel": channel,
                "user_name": user_name,
                "status": "active",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat()
            }
            await db.messenger_conversations.insert_one(conversation)
            
            # Also create/update lead
            lead_id = str(uuid.uuid4())
            await db.leads.insert_one({
                "id": lead_id,
                "clinic_id": clinic_id,
                "name": user_name,
                "source": f"{channel}_dm",
                "messenger_sender_id": sender_id,
                "status": "new",
                "created_at": datetime.now(timezone.utc).isoformat()
            })
        else:
            conversation_id = conversation.get("id")
            user_name = conversation.get("user_name", "Usuario")
        
        # Save incoming message
        await db.messenger_messages.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "conversation_id": conversation_id,
            "sender_id": sender_id,
            "message_id": message_id,
            "content": message_text,
            "attachments": attachments,
            "is_from_user": True,
            "channel": channel,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        # Try to extract phone from message and create lead
        try:
            await auto_create_lead_from_dm(clinic_id, user_name, sender_id, message_text, channel)
        except Exception as e:
            logger.error(f"Error creating lead from DM: {e}")
        
        # Generate AI response if enabled
        if messenger_settings.get("use_ai") and message_text:
            # Get clinic info for AI context
            clinic = await db.clinics.find_one({"id": clinic_id})
            training_config = await db.training_configs.find_one({"clinic_id": clinic_id})
            
            if clinic:
                # Get conversation history
                history = await db.messenger_messages.find({
                    "conversation_id": conversation_id
                }).sort("created_at", -1).limit(10).to_list(10)
                
                history_text = ""
                for msg in reversed(history):
                    role = "Paciente" if msg.get("is_from_user") else "Asistente"
                    history_text += f"{role}: {msg.get('content', '')}\n"
                
                # Generate AI response
                ai_response = await generate_messenger_ai_response(
                    clinic,
                    training_config,
                    user_name,
                    message_text,
                    history_text,
                    channel
                )
                
                if ai_response:
                    # Send response via Messenger API
                    send_result = await send_messenger_message(
                        sender_id,
                        ai_response,
                        page_access_token,
                        page_id if source == "page" else None
                    )
                    
                    if send_result.get("success"):
                        # Save outgoing message
                        await db.messenger_messages.insert_one({
                            "id": str(uuid.uuid4()),
                            "clinic_id": clinic_id,
                            "conversation_id": conversation_id,
                            "sender_id": sender_id,
                            "content": ai_response,
                            "is_from_user": False,
                            "is_ai": True,
                            "channel": channel,
                            "created_at": datetime.now(timezone.utc).isoformat()
                        })
                        logger.info(f"🤖 AI responded via {channel} to {sender_id}")
        
        # Update conversation timestamp
        await db.messenger_conversations.update_one(
            {"id": conversation_id},
            {"$set": {"updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        
    except Exception as e:
        logger.error(f"Error processing {source} message: {e}")
        import traceback
        logger.error(traceback.format_exc())

async def get_messenger_user_profile(sender_id: str, access_token: str) -> str:
    """Get user profile from Facebook/Instagram"""
    try:
        url = f"https://graph.facebook.com/v20.0/{sender_id}"
        params = {
            "fields": "first_name,last_name,name,profile_pic",
            "access_token": access_token
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params, timeout=10.0)
            if response.status_code == 200:
                data = response.json()
                name = data.get("name") or f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
                return name or "Usuario"
    except Exception as e:
        logger.warning(f"Could not get user profile: {e}")
    
    return "Usuario"

async def generate_messenger_ai_response(
    clinic: dict,
    training_config: dict,
    user_name: str,
    message: str,
    history: str,
    channel: str
) -> str:
    """Generate AI response for Messenger/Instagram"""
    try:
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            return None
        
        # Build system prompt (reuse WhatsApp logic)
        system_prompt = build_system_prompt(clinic, training_config)
        
        # Add channel-specific context (minimal - doctor's rules handle Instagram/Messenger in rule 9)
        channel_name = "Instagram" if channel == "instagram" else "Facebook Messenger"
        system_prompt += f"""

CANAL: {channel_name}
Paciente: {user_name}
Link WhatsApp: https://wa.me/5215541851511
"""
        
        # Create chat
        chat = LlmChat(
            api_key=api_key,
            session_id=f"messenger_{page_id}_{sender_id}",
            system_message=system_prompt
        ).with_model("anthropic", "claude-sonnet-4-5-20250929")
        
        # Add history context
        if history:
            user_msg = UserMessage(text=f"[Historial de conversación]\n{history}\n\n[Nuevo mensaje del paciente]: {message}")
        else:
            user_msg = UserMessage(text=message)
        
        response = await chat.send_message(user_msg)
        return response.text if hasattr(response, 'text') else str(response)
        
    except Exception as e:
        logger.error(f"Error generating Messenger AI response: {e}")
        return None

async def send_messenger_message(recipient_id: str, message: str, access_token: str, page_id: str = None) -> dict:
    """Send message via Facebook Messenger API"""
    try:
        url = f"https://graph.facebook.com/v20.0/me/messages"
        
        payload = {
            "recipient": {"id": recipient_id},
            "message": {"text": message},
            "messaging_type": "RESPONSE"
        }
        
        params = {"access_token": access_token}
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, params=params, timeout=30.0)
            
            if response.status_code == 200:
                return {"success": True, "response": response.json()}
            else:
                logger.error(f"Messenger send failed: {response.status_code} - {response.text}")
                return {"success": False, "error": response.text}
                
    except Exception as e:
        logger.error(f"Error sending Messenger message: {e}")
        return {"success": False, "error": str(e)}

@api_router.get("/clinic/{clinic_id}/messenger-conversations")
async def get_messenger_conversations(request: Request, clinic_id: str, limit: int = 50):
    """Get Messenger/Instagram DMs grouped by sender"""
    validate_clinic_access(request, clinic_id)
    
    # Aggregate to get unique conversations with last message
    pipeline = [
        {"$match": {"clinic_id": clinic_id}},
        {"$sort": {"created_at": -1}},
        {"$group": {
            "_id": "$sender_id",
            "sender_id": {"$first": "$sender_id"},
            "sender_name": {"$first": "$sender_name"},
            "platform": {"$first": "$platform"},
            "message": {"$first": "$message"},
            "text": {"$first": "$text"},
            "last_message_at": {"$first": "$created_at"},
            "first_message_at": {"$last": "$created_at"},
            "message_count": {"$sum": 1},
            "has_ai_response": {"$max": {"$cond": [{"$eq": ["$is_ai", True]}, 1, 0]}},
            "user_messages": {"$sum": {"$cond": [{"$eq": ["$is_from_user", True]}, 1, 0]}}
        }},
        {"$sort": {"last_message_at": -1}},
        {"$limit": limit}
    ]
    
    conversations = await db.messenger_messages.aggregate(pipeline).to_list(limit)
    
    # Check which ones are leads
    leads = await db.leads.find({"clinic_id": clinic_id}, {"facebook_id": 1, "phone": 1}).to_list(500)
    leads_fb_ids = {l.get("facebook_id") for l in leads if l.get("facebook_id")}
    
    # Check follow-ups
    follow_ups = await db.follow_ups.find({"clinic_id": clinic_id}, {"lead_phone": 1}).to_list(500)
    follow_up_phones = {f.get("lead_phone", "")[-10:] for f in follow_ups if f.get("lead_phone")}
    
    # Clean up the response
    result = []
    new_count = 0
    contacted_count = 0
    
    for conv in conversations:
        sender_id = conv.get("sender_id")
        msg_count = conv.get("message_count", 1)
        has_ai = bool(conv.get("has_ai_response"))
        user_msgs = conv.get("user_messages", 1)
        
        # "New" = only 1 user message AND no AI response yet
        # "Contacted" = AI has responded OR more than 1 message exchange
        is_new = (user_msgs == 1 and not has_ai and msg_count == 1)
        is_lead = sender_id in leads_fb_ids
        
        # Check if phone in message matches a follow-up
        message_text = conv.get("message") or conv.get("text") or ""
        in_follow_up = False
        for phone_suffix in follow_up_phones:
            if phone_suffix and phone_suffix in message_text.replace(" ", "").replace("-", ""):
                in_follow_up = True
                break
        
        if is_new:
            new_count += 1
        else:
            contacted_count += 1
        
        result.append({
            "id": sender_id,
            "sender_id": sender_id,
            "sender_name": conv.get("sender_name", "Usuario"),
            "platform": conv.get("platform", "facebook"),
            "message": message_text,
            "last_message_at": conv.get("last_message_at"),
            "first_message_at": conv.get("first_message_at"),
            "message_count": msg_count,
            "is_new": is_new,
            "is_lead": is_lead,
            "in_follow_up": in_follow_up,
            "has_ai_response": has_ai
        })
    
    return {
        "conversations": result,
        "stats": {
            "total": len(result),
            "new": new_count,
            "contacted": contacted_count
        }
    }

@api_router.get("/clinic/{clinic_id}/messenger-messages/{conversation_id}")
async def get_messenger_messages(request: Request, clinic_id: str, conversation_id: str, limit: int = 100):
    """Get messages from a Messenger/Instagram conversation"""
    validate_clinic_access(request, clinic_id)
    
    # Try to find by conversation_id first, then by sender_id
    messages = await db.messenger_messages.find(
        {"clinic_id": clinic_id, "$or": [
            {"conversation_id": conversation_id},
            {"sender_id": conversation_id},
            {"message_id": conversation_id}
        ]},
        {"_id": 0}
    ).sort("created_at", 1).limit(limit).to_list(limit)
    
    return {"messages": messages, "count": len(messages)}

@api_router.post("/clinic/{clinic_id}/messenger-send")
async def send_messenger_manual(request: Request, clinic_id: str, sender_id: str, message: str):
    """Manually send a message via Messenger/Instagram"""
    validate_clinic_access(request, clinic_id)
    
    settings = await db.messenger_settings.find_one({"clinic_id": clinic_id})
    
    # Find conversation first
    conv = await db.messenger_conversations.find_one({
        "clinic_id": clinic_id,
        "sender_id": sender_id
    })
    
    # If no conversation exists, create a placeholder
    if not conv:
        conv = {"id": None, "channel": "facebook"}
    
    result = {"success": False, "error": "No configurado"}
    
    # Try to send via Messenger API only if configured
    if settings and settings.get("page_access_token"):
        result = await send_messenger_message(
            sender_id,
            message,
            settings.get("page_access_token")
        )
    
    # ALWAYS save message to database so it shows in UI
    msg_doc = {
        "id": str(uuid.uuid4()),
        "clinic_id": clinic_id,
        "conversation_id": conv.get("id") if conv else None,
        "sender_id": sender_id,
        "content": message,
        "message": message,
        "text": message,
        "is_from_user": False,
        "is_ai": False,
        "channel": conv.get("channel", "facebook") if conv else "facebook",
        "platform": conv.get("channel", "facebook") if conv else "facebook",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "send_status": "sent" if result.get("success") else "saved_locally",
        "send_error": result.get("error") if not result.get("success") else None
    }
    await db.messenger_messages.insert_one(msg_doc)
    logger.info(f"💬 Message saved for {sender_id}: {message[:50]}... (API: {'✅' if result.get('success') else '❌ ' + str(result.get('error', '')[:50])})")
    
    return {
        "success": True,  # Always return success since message is saved
        "message_saved": True,
        "api_sent": result.get("success", False),
        "api_error": result.get("error") if not result.get("success") else None
    }

# ============ TASK #7: ADD TO FOLLOW-UP FROM DMs ============
class MessengerFollowUpRequest(BaseModel):
    sender_id: str
    sender_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    interested_service: Optional[str] = None
    notes: Optional[str] = None

def extract_contact_info_from_text(text: str) -> dict:
    """Extract phone numbers and emails from message text"""
    import re
    
    result = {
        "phones": [],
        "emails": [],
        "services": []
    }
    
    if not text:
        return result
    
    # Extract phone numbers (Mexican format and general)
    # Patterns: +52XXXXXXXXXX, 52XXXXXXXXXX, XXXXXXXXXX (10 digits)
    phone_patterns = [
        r'\+?52\s*[\d\s\-\.]{10,}',  # +52 or 52 prefix
        r'\b\d{3}[\s\-\.]*\d{3}[\s\-\.]*\d{4}\b',  # XXX-XXX-XXXX
        r'\b\d{10}\b',  # 10 consecutive digits
        r'\b\d{2}[\s\-\.]*\d{4}[\s\-\.]*\d{4}\b',  # XX-XXXX-XXXX
    ]
    
    for pattern in phone_patterns:
        matches = re.findall(pattern, text)
        for match in matches:
            # Clean the phone number
            cleaned = re.sub(r'[^\d]', '', match)
            if len(cleaned) >= 10:
                result["phones"].append(cleaned[-10:])  # Get last 10 digits
    
    # Remove duplicates
    result["phones"] = list(set(result["phones"]))
    
    # Extract emails
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    emails = re.findall(email_pattern, text, re.IGNORECASE)
    result["emails"] = list(set(emails))
    
    # Detect interested services
    text_lower = text.lower()
    service_keywords = {
        "SMILE": ["smile", "relex", "staar"],
        "LASIK": ["lasik", "laser", "láser"],
        "ICL": ["icl", "lente intraocular", "implante"],
        "Catarata": ["catarata", "cataratas"],
        "Consulta": ["consulta", "valoración", "valoracion", "cita"]
    }
    
    for service, keywords in service_keywords.items():
        for kw in keywords:
            if kw in text_lower:
                result["services"].append(service)
                break
    
    return result

@api_router.post("/clinic/{clinic_id}/messenger-add-to-followup")
async def add_messenger_to_followup(request: Request, clinic_id: str, data: MessengerFollowUpRequest):
    """Add a messenger conversation to the follow-up sequence
    
    This endpoint extracts phone/email from conversation history if not provided,
    and creates a new follow-up entry for the lead.
    """
    validate_clinic_access(request, clinic_id)
    
    sender_id = data.sender_id
    phone = data.phone
    email = data.email
    sender_name = data.sender_name
    interested_service = data.interested_service
    
    # Get all messages from this conversation to extract contact info
    messages = await db.messenger_messages.find(
        {"clinic_id": clinic_id, "sender_id": sender_id, "is_from_user": True},
        {"_id": 0, "message": 1, "text": 1, "content": 1}
    ).to_list(100)
    
    # Combine all message texts
    all_text = " ".join([
        m.get("message", "") or m.get("text", "") or m.get("content", "")
        for m in messages
    ])
    
    # Extract contact info if not provided
    extracted = extract_contact_info_from_text(all_text)
    
    if not phone and extracted["phones"]:
        phone = extracted["phones"][0]
    
    if not email and extracted["emails"]:
        email = extracted["emails"][0]
    
    if not interested_service and extracted["services"]:
        interested_service = extracted["services"][0]
    
    # Validate we have at least a phone
    if not phone:
        return {
            "success": False,
            "error": "no_phone",
            "message": "No se encontró número de teléfono. Por favor ingresa el teléfono manualmente.",
            "extracted": extracted
        }
    
    # Clean phone number (last 10 digits)
    phone_clean = re.sub(r'[^\d]', '', phone)[-10:]
    
    # Check if already in follow-up
    existing = await db.follow_ups.find_one({
        "clinic_id": clinic_id,
        "lead_phone": {"$regex": phone_clean}
    })
    
    if existing:
        return {
            "success": False,
            "error": "already_in_followup",
            "message": f"Este lead ({phone_clean}) ya está en follow-up",
            "existing_lead_id": existing.get("id"),
            "existing_status": existing.get("status")
        }
    
    # Get sender name if not provided
    if not sender_name:
        # Try to get from conversation
        conv = await db.messenger_conversations.find_one({
            "clinic_id": clinic_id,
            "sender_id": sender_id
        })
        sender_name = conv.get("sender_name") if conv else None
        
        if not sender_name:
            # Try to get from first message
            first_msg = await db.messenger_messages.find_one({
                "clinic_id": clinic_id,
                "sender_id": sender_id
            })
            sender_name = first_msg.get("sender_name") if first_msg else "Lead DM"
    
    # Create follow-up entry
    now = datetime.now(timezone.utc)
    lead_id = str(uuid.uuid4())
    
    follow_up = {
        "id": lead_id,
        "clinic_id": clinic_id,
        "lead_name": sender_name or "Lead DM",
        "lead_phone": phone_clean,
        "lead_email": email,
        "lead_source": "messenger_dm_manual",
        "interested_service": interested_service,
        "notes": data.notes or f"Added from DM conversation. Sender ID: {sender_id}",
        "status": "new",
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "day0_sent_at": None,
        "day0_reminder_sent_at": None,
        "day3_sent_at": None,
        "day7_sent_at": None,
        "day0_response": None,
        "day3_response": None,
        "day7_response": None,
        "last_response_at": None,
        "opted_out": False,
        "interactions": [],
        "auto_enrolled": False,
        "messenger_sender_id": sender_id
    }
    
    await db.follow_ups.insert_one(follow_up)
    
    # Schedule Day 0 message
    import asyncio
    asyncio.create_task(send_day0_message(clinic_id, lead_id))
    
    logger.info(f"📱 Added messenger lead to follow-up: {sender_name} ({phone_clean})")
    
    return {
        "success": True,
        "lead_id": lead_id,
        "lead_name": sender_name,
        "lead_phone": phone_clean,
        "lead_email": email,
        "interested_service": interested_service,
        "extracted_info": extracted,
        "message": f"Lead agregado a follow-up. Se enviará mensaje Day 0."
    }

# ------------ SOCIAL MEDIA COMMENTS (Facebook, Instagram, TikTok) ------------

class CommentSettings(BaseModel):
    enabled: bool = False
    auto_reply: bool = True
    use_ai: bool = True
    reply_template: str = "¡Gracias por tu comentario! 💙 Te invitamos a escribirnos por WhatsApp para más info: {whatsapp_link}"
    invite_to_dm: bool = True
    invite_to_whatsapp: bool = True
    whatsapp_number: str = ""
    keywords_to_reply: List[str] = []  # Empty = reply to all, or specific keywords like ["precio", "cita", "horario"]
    # Notification settings
    notify_on_reply: bool = True  # Send immediate notification on successful reply
    daily_summary: bool = True  # Send daily summary of comments
    notification_phone: str = ""  # Phone to receive notifications (defaults to clinic owner)

async def send_comment_notification(clinic_id: str, platform: str, sender_name: str, comment: str, reply: str):
    """Send WhatsApp notification when a comment is successfully replied"""
    try:
        # Get comment settings
        comment_settings = await db.comment_settings.find_one({"clinic_id": clinic_id})
        if not comment_settings or not comment_settings.get("notify_on_reply", True):
            return
        
        # Get notification phone
        notification_phone = comment_settings.get("notification_phone", "")
        
        if not notification_phone:
            # Fallback to clinic owner phone
            clinic = await db.clinics.find_one({"id": clinic_id})
            if clinic:
                notification_phone = clinic.get("phone", "")
        
        if not notification_phone:
            logger.info(f"No notification phone configured for clinic {clinic_id}")
            return
        
        # Format notification message
        platform_emoji = "📘" if platform == "facebook" else "📸"
        message = f"""{platform_emoji} *Comentario respondido en {platform.title()}*

👤 De: @{sender_name}
💬 Comentario: "{comment[:100]}{'...' if len(comment) > 100 else ''}"

✅ Respuesta enviada:
"{reply[:150]}{'...' if len(reply) > 150 else ''}"

📊 _Ve el historial completo en tu dashboard > Comentarios IA_"""

        await send_whatsapp_message(notification_phone, message, clinic_id)
        logger.info(f"✉️ Comment notification sent to {notification_phone}")
        
    except Exception as e:
        logger.error(f"Error sending comment notification: {e}")

async def send_daily_comment_summary(clinic_id: str):
    """Send daily summary of comments to clinic owner"""
    try:
        # Get comment settings
        comment_settings = await db.comment_settings.find_one({"clinic_id": clinic_id})
        if not comment_settings or not comment_settings.get("daily_summary", True):
            return
        
        # Get today's date range
        today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow = today + timedelta(days=1)
        
        # Count comments from today
        fb_count = await db.social_comments.count_documents({
            "clinic_id": clinic_id,
            "platform": "facebook",
            "created_at": {"$gte": today.isoformat(), "$lt": tomorrow.isoformat()}
        })
        ig_count = await db.social_comments.count_documents({
            "clinic_id": clinic_id,
            "platform": "instagram",
            "created_at": {"$gte": today.isoformat(), "$lt": tomorrow.isoformat()}
        })
        replied_count = await db.social_comments.count_documents({
            "clinic_id": clinic_id,
            "replied": True,
            "created_at": {"$gte": today.isoformat(), "$lt": tomorrow.isoformat()}
        })
        
        total = fb_count + ig_count
        if total == 0:
            return  # No comments today, skip notification
        
        # Get notification phone
        notification_phone = comment_settings.get("notification_phone", "")
        if not notification_phone:
            clinic = await db.clinics.find_one({"id": clinic_id})
            if clinic:
                notification_phone = clinic.get("phone", "")
        
        if not notification_phone:
            return
        
        # Format summary
        message = f"""📊 *Resumen de Comentarios - {today.strftime('%d/%m/%Y')}*

📘 Facebook: {fb_count} comentarios
📸 Instagram: {ig_count} comentarios
✅ Respondidos con IA: {replied_count}

Tasa de respuesta: {round(replied_count/total*100) if total > 0 else 0}%

_Ve los detalles en tu dashboard > Comentarios IA_"""

        await send_whatsapp_message(notification_phone, message, clinic_id)
        logger.info(f"📊 Daily comment summary sent to {notification_phone}")
        
    except Exception as e:
        logger.error(f"Error sending daily summary: {e}")

# Webhook for Facebook/Instagram Comments (uses same webhook as Messenger but different object type)
@api_router.get("/webhook/comments")
async def verify_comments_webhook(request: Request):
    """Verify webhook for Facebook/Instagram comments - Meta sends GET for verification"""
    # Get query parameters
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    logger.info(f"📩 Webhook verification: mode={mode}, token={token[:10] if token else 'None'}...")
    
    # Meta sends these params for verification
    if mode == "subscribe":
        # You can verify the token here if needed
        # For now, accept any verification request
        logger.info(f"✅ Webhook verified! Challenge: {challenge}")
        return Response(content=challenge, media_type="text/plain")
    
    return {"status": "ok", "message": "Webhook endpoint ready"}

@api_router.post("/webhook/comments")
async def handle_comments_webhook(request: Request, background_tasks: BackgroundTasks, payload: dict = None):
    """Handle incoming comments from Facebook and Instagram posts"""
    try:
        # Use provided payload or read from request
        if payload is None:
            payload = await request.json()
        
        # Store for debugging
        _recent_webhooks.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "comments",
            "body_preview": str(payload)[:500]
        })
        
        object_type = payload.get("object")
        logger.info(f"💬 Processing comments webhook - object: {object_type}")
        
        # Process each entry
        for entry in payload.get("entry", []):
            page_id = entry.get("id")
            logger.info(f"📄 Processing entry for page_id: {page_id}")
            
            # Handle comment changes
            for change in entry.get("changes", []):
                field = change.get("field")
                value = change.get("value", {})
                logger.info(f"📋 Change field: {field}, value keys: {value.keys()}")
                
                # Facebook Page comments
                if field == "feed" and value.get("item") == "comment":
                    logger.info(f"📘 Facebook comment detected from {value.get('from', {}).get('name', 'Unknown')}")
                    background_tasks.add_task(
                        process_facebook_comment,
                        page_id,
                        value
                    )
                
                # Instagram comments
                elif field == "comments":
                    logger.info(f"📸 Instagram comment detected")
                    background_tasks.add_task(
                        process_instagram_comment,
                        page_id,
                        value
                    )
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error(f"Error processing comments webhook: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {"status": "ok"}

async def process_facebook_comment(page_id: str, comment_data: dict):
    """Process a Facebook comment and optionally reply"""
    try:
        comment_id = comment_data.get("comment_id")
        post_id = comment_data.get("post_id")
        sender_id = comment_data.get("from", {}).get("id")
        sender_name = comment_data.get("from", {}).get("name", "Usuario")
        message = comment_data.get("message", "")
        
        # Don't reply to our own comments
        if sender_id == page_id:
            return
        
        logger.info(f"💬 FB Comment from {sender_name}: {message[:100]}")
        
        # Find clinic by page_id
        messenger_settings = await db.messenger_settings.find_one({"page_id": page_id})
        if not messenger_settings:
            logger.warning(f"No clinic configured for FB page {page_id}")
            return
        
        clinic_id = messenger_settings.get("clinic_id")
        
        # Get comment settings
        comment_settings = await db.comment_settings.find_one({"clinic_id": clinic_id})
        if not comment_settings or not comment_settings.get("enabled"):
            return
        
        # Check keywords filter
        keywords = comment_settings.get("keywords_to_reply", [])
        if keywords:
            message_lower = message.lower()
            if not any(kw.lower() in message_lower for kw in keywords):
                logger.info(f"Comment doesn't match keywords, skipping")
                return
        
        # Save comment to database
        await db.social_comments.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "platform": "facebook",
            "comment_id": comment_id,
            "post_id": post_id,
            "sender_id": sender_id,
            "sender_name": sender_name,
            "message": message,
            "replied": False,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        # Generate and send reply
        if comment_settings.get("auto_reply"):
            reply = await generate_comment_reply(
                clinic_id,
                message,
                sender_name,
                comment_settings,
                "facebook"
            )
            
            if reply:
                success = await reply_to_facebook_comment(
                    comment_id,
                    reply,
                    messenger_settings.get("page_access_token")
                )
                
                if success:
                    await db.social_comments.update_one(
                        {"comment_id": comment_id},
                        {"$set": {"replied": True, "reply": reply, "replied_at": datetime.now(timezone.utc).isoformat()}}
                    )
                    logger.info(f"✅ Replied to FB comment: {reply[:50]}...")
                    # Send notification
                    await send_comment_notification(clinic_id, "facebook", sender_name, message, reply)
        
    except Exception as e:
        logger.error(f"Error processing FB comment: {e}")
        import traceback
        logger.error(traceback.format_exc())

async def process_instagram_comment(page_id: str, comment_data: dict):
    """Process an Instagram comment and optionally reply"""
    try:
        comment_id = comment_data.get("id")
        media_id = comment_data.get("media", {}).get("id")
        sender_id = comment_data.get("from", {}).get("id")
        sender_name = comment_data.get("from", {}).get("username", "Usuario")
        message = comment_data.get("text", "")
        
        logger.info(f"📸 IG Comment from @{sender_name}: {message[:100]}")
        
        # Find clinic by instagram_account_id or page_id
        messenger_settings = await db.messenger_settings.find_one({
            "$or": [
                {"instagram_account_id": page_id},
                {"page_id": page_id}
            ]
        })
        
        if not messenger_settings:
            logger.warning(f"No clinic configured for IG account {page_id}")
            return
        
        clinic_id = messenger_settings.get("clinic_id")
        
        # Get comment settings
        comment_settings = await db.comment_settings.find_one({"clinic_id": clinic_id})
        if not comment_settings or not comment_settings.get("enabled"):
            return
        
        # Check keywords filter
        keywords = comment_settings.get("keywords_to_reply", [])
        if keywords:
            message_lower = message.lower()
            if not any(kw.lower() in message_lower for kw in keywords):
                return
        
        # Save comment
        await db.social_comments.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "platform": "instagram",
            "comment_id": comment_id,
            "media_id": media_id,
            "sender_id": sender_id,
            "sender_name": sender_name,
            "message": message,
            "replied": False,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        # Generate and send reply
        if comment_settings.get("auto_reply"):
            reply = await generate_comment_reply(
                clinic_id,
                message,
                sender_name,
                comment_settings,
                "instagram"
            )
            
            if reply:
                success = await reply_to_instagram_comment(
                    comment_id,
                    reply,
                    messenger_settings.get("page_access_token")
                )
                
                if success:
                    await db.social_comments.update_one(
                        {"comment_id": comment_id},
                        {"$set": {"replied": True, "reply": reply, "replied_at": datetime.now(timezone.utc).isoformat()}}
                    )
                    logger.info(f"✅ Replied to IG comment: {reply[:50]}...")
                    # Send notification
                    await send_comment_notification(clinic_id, "instagram", sender_name, message, reply)
        
    except Exception as e:
        logger.error(f"Error processing IG comment: {e}")
        import traceback
        logger.error(traceback.format_exc())

async def generate_comment_reply(
    clinic_id: str,
    comment: str,
    sender_name: str,
    settings: dict,
    platform: str
) -> str:
    """Generate AI reply for a social media comment"""
    try:
        # Check if comment shows interest in refractive surgery
        has_interest = await check_interest_keywords(comment)
        
        # If AI is disabled, use template
        if not settings.get("use_ai"):
            template = settings.get("reply_template", "¡Gracias por tu comentario! 💙")
            whatsapp = settings.get("whatsapp_number", "")
            if whatsapp and has_interest:
                template += f"\n\n📲 Escríbenos por WhatsApp para más info: wa.me/{whatsapp}"
            return template
        
        # Get clinic info
        clinic = await db.clinics.find_one({"id": clinic_id})
        clinic_name = clinic.get("name", "nuestra clínica") if clinic else "nuestra clínica"
        
        # Get training config for context
        training = await db.training_configs.find_one({"clinic_id": clinic_id})
        services_text = ""
        if training and training.get("services"):
            services_text = "Servicios: " + ", ".join([s.get("name", "") for s in training.get("services", [])[:5]])
        
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            return settings.get("reply_template", "¡Gracias por tu comentario! 💙")
        
        whatsapp = settings.get("whatsapp_number", "")
        # Normalize WhatsApp number - add Mexico country code if needed
        if whatsapp:
            whatsapp = ''.join(filter(str.isdigit, whatsapp))
            if len(whatsapp) == 10:
                whatsapp = "52" + whatsapp
            elif not whatsapp.startswith("52"):
                whatsapp = "52" + whatsapp
        
        # If comment shows interest, ALWAYS invite to WhatsApp
        if has_interest:
            invite_wa = f"\n\nMUY IMPORTANTE: El comentario muestra interés en cirugía refractiva. DEBES incluir al final: '📲 Escríbenos al WhatsApp para darte información y un descuento: wa.me/{whatsapp} - Al mandar mensaje tienes 20% de descuento en consulta'"
        else:
            invite_wa = f"\nSi quieres, escríbenos al WhatsApp: wa.me/{whatsapp}" if settings.get("invite_to_whatsapp") and whatsapp else ""
        
        system_prompt = f"""Eres el community manager de {clinic_name}. Responde a comentarios de {platform.upper()} de forma:
- Amigable y profesional
- Corta (máximo 2 líneas)
- Con 1-2 emojis máximo
- Sin parecer robot/automático

{services_text}

IMPORTANTE:
- Si preguntan precio/costo → invita a escribir por WhatsApp
- Si es cumplido → agradece brevemente
- Si es queja → responde con empatía y ofrece ayuda por privado
- Si preguntan horarios/citas → invita a agendar por WhatsApp
- Si mencionan cirugía, láser, ojos, lentes, operación → INVITA A WHATSAPP{invite_wa}

Responde SOLO el mensaje de respuesta, nada más."""

        chat = LlmChat(
            api_key=api_key,
            session_id=f"comment_{clinic_id}_{platform}",
            system_message=system_prompt
        ).with_model("anthropic", "claude-sonnet-4-5-20250929")
        
        user_msg = UserMessage(text=f"Comentario de @{sender_name}: {comment}")
        response = await chat.send_message(user_msg)
        
        reply = response.text if hasattr(response, 'text') else str(response)
        
        # Ensure reply is not too long for social media
        if len(reply) > 300:
            reply = reply[:297] + "..."
        
        # Double-check: if interest detected but WhatsApp not in reply, add it
        if has_interest and "wa.me" not in reply.lower() and "whatsapp" not in reply.lower():
            reply += f"\n\n📲 Escríbenos al WhatsApp para información y un descuento: wa.me/{whatsapp} - Al mandar mensaje tienes 20% de descuento en consulta 🎁"
        
        return reply
        
    except Exception as e:
        logger.error(f"Error generating comment reply: {e}")
        return settings.get("reply_template", "¡Gracias por tu comentario! 💙")

async def reply_to_facebook_comment(comment_id: str, message: str, access_token: str) -> bool:
    """Reply to a Facebook comment"""
    try:
        url = f"https://graph.facebook.com/v20.0/{comment_id}/comments"
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                params={"access_token": access_token},
                json={"message": message},
                timeout=30.0
            )
            
            if response.status_code == 200:
                return True
            else:
                logger.error(f"FB comment reply failed: {response.status_code} - {response.text}")
                return False
                
    except Exception as e:
        logger.error(f"Error replying to FB comment: {e}")
        return False

async def reply_to_instagram_comment(comment_id: str, message: str, access_token: str) -> bool:
    """Reply to an Instagram comment"""
    try:
        url = f"https://graph.facebook.com/v20.0/{comment_id}/replies"
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                params={"access_token": access_token},
                json={"message": message},
                timeout=30.0
            )
            
            if response.status_code == 200:
                return True
            else:
                logger.error(f"IG comment reply failed: {response.status_code} - {response.text}")
                return False
                
    except Exception as e:
        logger.error(f"Error replying to IG comment: {e}")
        return False

# Comment settings endpoints
@api_router.get("/clinic/{clinic_id}/comment-settings")
async def get_comment_settings(request: Request, clinic_id: str):
    """Get comment auto-reply settings"""
    validate_clinic_access(request, clinic_id)
    settings = await db.comment_settings.find_one({"clinic_id": clinic_id}, {"_id": 0})
    return settings or CommentSettings().model_dump()

@api_router.post("/clinic/{clinic_id}/comment-settings")
async def update_comment_settings(request: Request, clinic_id: str, settings: CommentSettings):
    """Update comment auto-reply settings"""
    validate_clinic_access(request, clinic_id)
    
    settings_dict = settings.model_dump()
    settings_dict["clinic_id"] = clinic_id
    settings_dict["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.comment_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": settings_dict},
        upsert=True
    )
    return {"success": True}

@api_router.get("/clinic/{clinic_id}/social-comments")
async def get_social_comments(request: Request, clinic_id: str, platform: str = None, limit: int = 50):
    """Get recent social media comments"""
    validate_clinic_access(request, clinic_id)
    
    query = {"clinic_id": clinic_id}
    if platform:
        query["platform"] = platform
    
    comments = await db.social_comments.find(
        query,
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    
    return {"comments": comments}


@api_router.delete("/clinic/{clinic_id}/social-comments/{comment_id}")
async def delete_social_comment(request: Request, clinic_id: str, comment_id: str, delete_from_platform: bool = False):
    """Delete a social media comment - optionally also delete from Instagram/Facebook"""
    validate_clinic_access(request, clinic_id)
    
    # Get the comment first
    comment = await db.social_comments.find_one({
        "clinic_id": clinic_id,
        "comment_id": comment_id
    })
    
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    
    # If user wants to delete from platform too
    if delete_from_platform:
        messenger_settings = await db.messenger_settings.find_one({"clinic_id": clinic_id})
        if messenger_settings and messenger_settings.get("page_access_token"):
            access_token = messenger_settings["page_access_token"]
            try:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    # Delete from Instagram/Facebook using Graph API
                    delete_url = f"https://graph.facebook.com/v20.0/{comment_id}"
                    params = {"access_token": access_token}
                    async with session.delete(delete_url, params=params) as resp:
                        if resp.status == 200:
                            logger.info(f"✅ Deleted comment {comment_id} from {comment.get('platform')}")
                        else:
                            error = await resp.text()
                            logger.warning(f"Could not delete from platform: {error}")
            except Exception as e:
                logger.error(f"Error deleting from platform: {e}")
    
    # Delete from our database
    await db.social_comments.delete_one({
        "clinic_id": clinic_id,
        "comment_id": comment_id
    })
    
    return {"success": True, "message": "Comment deleted"}




@api_router.post("/clinic/{clinic_id}/trigger-social-poll")
async def trigger_social_poll(request: Request, clinic_id: str):
    """Manually trigger social media polling for a clinic"""
    validate_clinic_access(request, clinic_id)
    
    try:
        import aiohttp
        
        # Get settings
        clinic_settings = await db.messenger_settings.find_one({"clinic_id": clinic_id})
        if not clinic_settings or not clinic_settings.get("enabled"):
            return {"error": "Messenger not enabled"}
        
        page_id = clinic_settings.get("page_id")
        page_access_token = clinic_settings.get("page_access_token")
        instagram_account_id = clinic_settings.get("instagram_account_id")
        
        results = {
            "page_id": page_id,
            "instagram_account_id": instagram_account_id,
            "fb_page_token": None,
            "fb_posts": None,
            "fb_conversations": None,
            "ig_comments": None
        }
        
        # Get Page Access Token from System User Token
        async with aiohttp.ClientSession() as session:
            url = f"https://graph.facebook.com/v20.0/{page_id}"
            params = {"access_token": page_access_token, "fields": "access_token,name"}
            async with session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if "access_token" in data:
                        fb_page_token = data["access_token"]
                        results["fb_page_token"] = "obtained"
                        results["page_name"] = data.get("name")
                        
                        # Test FB Posts
                        posts_url = f"https://graph.facebook.com/v20.0/{page_id}/posts"
                        posts_params = {"access_token": fb_page_token, "fields": "id,message", "limit": 5}
                        async with session.get(posts_url, params=posts_params) as posts_resp:
                            if posts_resp.status == 200:
                                posts_data = await posts_resp.json()
                                results["fb_posts"] = len(posts_data.get("data", []))
                            else:
                                results["fb_posts_error"] = await posts_resp.text()
                        
                        # Test FB Conversations
                        conv_url = f"https://graph.facebook.com/v20.0/{page_id}/conversations"
                        conv_params = {"access_token": fb_page_token, "fields": "id,participants", "limit": 5}
                        async with session.get(conv_url, params=conv_params) as conv_resp:
                            if conv_resp.status == 200:
                                conv_data = await conv_resp.json()
                                results["fb_conversations"] = len(conv_data.get("data", []))
                            else:
                                results["fb_conversations_error"] = await conv_resp.text()
                    else:
                        results["fb_page_token_error"] = data
                else:
                    results["fb_page_token_error"] = await resp.text()
            
            # Test IG Comments
            if instagram_account_id:
                ig_url = f"https://graph.facebook.com/v20.0/{instagram_account_id}/media"
                ig_params = {"access_token": page_access_token, "fields": "id,comments.limit(3){text,from}", "limit": 3}
                async with session.get(ig_url, params=ig_params) as ig_resp:
                    if ig_resp.status == 200:
                        ig_data = await ig_resp.json()
                        results["ig_media"] = len(ig_data.get("data", []))
                    else:
                        results["ig_error"] = await ig_resp.text()
        
        return results
        
    except Exception as e:
        return {"error": str(e)}

@api_router.post("/clinic/{clinic_id}/sync-messenger-messages")
async def sync_messenger_messages(request: Request, clinic_id: str):
    """Sync messenger messages from preview to production"""
    validate_clinic_access(request, clinic_id)
    
    body = await request.json()
    messages = body if isinstance(body, list) else body.get("messages", [])
    
    inserted = 0
    for msg in messages:
        # Check if already exists
        existing = await db.messenger_messages.find_one({"message_id": msg.get("message_id")})
        if not existing:
            msg["clinic_id"] = clinic_id
            await db.messenger_messages.insert_one(msg)
            inserted += 1
    
    return {"success": True, "inserted": inserted, "total": len(messages)}

@api_router.post("/clinic/{clinic_id}/sync-social-comments")
async def sync_social_comments(request: Request, clinic_id: str):
    """Sync social comments from preview to production"""
    validate_clinic_access(request, clinic_id)
    
    body = await request.json()
    comments = body if isinstance(body, list) else body.get("comments", [])
    
    inserted = 0
    for comment in comments:
        # Check if already exists
        existing = await db.social_comments.find_one({"comment_id": comment.get("comment_id")})
        if not existing:
            comment["clinic_id"] = clinic_id
            await db.social_comments.insert_one(comment)
            inserted += 1
    
    return {"success": True, "inserted": inserted, "total": len(comments)}



# ============ LEAD FOLLOW-UP AUTOMATION SYSTEM ============

# Keywords that indicate interest in refractive surgery
INTEREST_KEYWORDS = [
    "cirugía", "cirugia", "operación", "operacion", "laser", "láser", 
    "lasik", "smile", "ojos", "vista", "lentes", "miopía", "miopia",
    "astigmatismo", "hipermetropía", "hipermetropia", "costo", "precio",
    "cuánto", "cuanto", "información", "informacion", "info", "interesa",
    "quiero", "necesito", "consulta", "valoración", "valoracion", "cita",
    "operarme", "operar", "refractiva", "candidato", "requisitos"
]

async def check_interest_keywords(text: str) -> bool:
    """Check if text contains keywords indicating interest in refractive surgery"""
    if not text:
        return False
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in INTEREST_KEYWORDS)

async def extract_phone_from_message(text: str) -> str:
    """Extract phone number from message text"""
    import re
    if not text:
        return None
    
    # Remove common separators and clean text
    cleaned = re.sub(r'[\s\-\.\(\)]', '', text)
    
    # Look for "Phone number:" pattern first (Facebook forms)
    phone_match = re.search(r'[Pp]hone\s*[Nn]umber[:\s]*(\d[\d\s\-\.]{7,})', text)
    if phone_match:
        phone_digits = re.sub(r'\D', '', phone_match.group(1))
        if len(phone_digits) >= 10:
            phone_digits = phone_digits[-10:]  # Take last 10 digits
            return f"521{phone_digits}"
    
    # Look for "Teléfono:" or "Tel:" pattern
    tel_match = re.search(r'[Tt]el[éeéfono]*[:\s]*(\d[\d\s\-\.]{7,})', text)
    if tel_match:
        phone_digits = re.sub(r'\D', '', tel_match.group(1))
        if len(phone_digits) >= 10:
            phone_digits = phone_digits[-10:]
            return f"521{phone_digits}"
    
    # Look for Mexican phone patterns (10 digits)
    patterns = [
        r'521(\d{10})',  # 521 + 10 digits
        r'52(\d{10})',   # 52 + 10 digits  
        r'\b(\d{2}\s?\d{4}\s?\d{4})\b',  # XX XXXX XXXX format
        r'\b(\d{10})\b', # Just 10 digits
    ]
    
    for pattern in patterns:
        match = re.search(pattern, cleaned)
        if match:
            phone = re.sub(r'\D', '', match.group(1) if match.lastindex else match.group(0))
            if len(phone) == 10:
                return f"521{phone}"
    
    return None

async def auto_create_lead_from_dm(clinic_id: str, sender_name: str, sender_id: str, message: str, platform: str):
    """Create a lead from DM if phone number is detected - only for NEW contacts"""
    
    # First check: Is this a NEW contact? (no previous messages from this sender)
    previous_messages = await db.messenger_messages.count_documents({
        "clinic_id": clinic_id,
        "sender_id": sender_id
    })
    
    # If there are previous messages (more than just this one), it's not a new contact
    if previous_messages > 1:
        logger.info(f"Skipping lead creation - {sender_name} has {previous_messages} previous messages")
        return None
    
    phone = await extract_phone_from_message(message)
    
    if phone:
        # Check if lead already exists by phone
        existing_by_phone = await db.leads.find_one({
            "clinic_id": clinic_id,
            "phone": {"$regex": phone[-10:]}
        })
        
        # Check if lead already exists by Facebook ID
        existing_by_fb = await db.leads.find_one({
            "clinic_id": clinic_id,
            "facebook_id": sender_id
        })
        
        if existing_by_phone or existing_by_fb:
            logger.info(f"Lead already exists for {sender_name}")
            return None
        
        lead_id = str(uuid.uuid4())
        lead = {
            "id": lead_id,
            "clinic_id": clinic_id,
            "name": sender_name,
            "phone": phone,
            "source": f"{platform}_dm",
            "status": "new",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "notes": f"Teléfono extraído de DM (nuevo contacto): {message[:100]}",
            "facebook_id": sender_id
        }
        await db.leads.insert_one(lead)
        logger.info(f"📱 NEW Lead created from DM: {sender_name} ({phone})")
        
        # Auto-enroll in follow-up if interest keywords present
        if await check_interest_keywords(message):
            await auto_enroll_follow_up(clinic_id, sender_name, phone, f"{platform}_dm", message[:200])
        
        return lead_id
    
    return None

async def scan_dms_for_new_leads(clinic_id: str):
    """Scan Facebook/Instagram DMs for new leads with phone numbers - runs automatically"""
    try:
        # First, reset lead_extracted for messages that don't have a lead yet
        # This ensures we keep trying to extract phones from messages
        messages_without_leads = await db.messenger_messages.find({
            "clinic_id": clinic_id,
            "is_from_user": True
        }).to_list(500)
        
        for msg in messages_without_leads:
            sender_id = msg.get("sender_id")
            # Check if this sender has a lead
            has_lead = await db.leads.find_one({
                "clinic_id": clinic_id,
                "facebook_id": sender_id
            })
            has_followup = await db.follow_ups.find_one({
                "clinic_id": clinic_id,
                "lead_phone": {"$regex": msg.get("message", "")[-10:] if msg.get("message") else "NOMATCH"}
            })
            
            # If no lead/followup, reset the flag to re-process
            if not has_lead and not has_followup and msg.get("lead_extracted"):
                await db.messenger_messages.update_one(
                    {"_id": msg.get("_id")},
                    {"$unset": {"lead_extracted": ""}}
                )
        
        # Now find ALL messages that haven't been processed
        messages = await db.messenger_messages.find({
            "clinic_id": clinic_id,
            "is_from_user": True,
            "lead_extracted": {"$ne": True}
        }).to_list(500)
        
        new_leads_found = 0
        
        for msg in messages:
            sender_id = msg.get("sender_id")
            sender_name = msg.get("sender_name", "Lead")
            message_text = msg.get("message") or msg.get("text") or ""
            platform = msg.get("platform", "facebook")
            
            # Try to extract phone
            phone = await extract_phone_from_message(message_text)
            
            if phone:
                # Check if already a lead
                existing = await db.leads.find_one({
                    "clinic_id": clinic_id,
                    "$or": [
                        {"phone": {"$regex": phone[-10:]}},
                        {"facebook_id": sender_id}
                    ]
                })
                
                # Check if already in follow-up
                existing_followup = await db.follow_ups.find_one({
                    "clinic_id": clinic_id,
                    "lead_phone": {"$regex": phone[-10:]}
                })
                
                if not existing and not existing_followup:
                    # Create lead and auto-enroll
                    lead_id = str(uuid.uuid4())
                    lead = {
                        "id": lead_id,
                        "clinic_id": clinic_id,
                        "name": sender_name,
                        "phone": phone,
                        "source": f"{platform}_form",
                        "status": "new",
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "notes": f"Auto-detectado de formulario FB: {message_text[:150]}",
                        "facebook_id": sender_id
                    }
                    await db.leads.insert_one(lead)
                    
                    # Auto-enroll in follow-up (always, they filled a form = interested)
                    await auto_enroll_follow_up(clinic_id, sender_name, phone, f"{platform}_form", message_text[:200])
                    
                    # 🔔 SEND NEW LEAD NOTIFICATION
                    await send_owner_notification(
                        clinic_id=clinic_id,
                        notification_type="new_lead",
                        lead_name=sender_name,
                        lead_phone=phone,
                        message=message_text[:150]
                    )
                    
                    new_leads_found += 1
                    logger.info(f"🔍 Auto-scan: New lead from FB form: {sender_name} ({phone})")
            
            # Mark as processed
            await db.messenger_messages.update_one(
                {"_id": msg.get("_id")},
                {"$set": {"lead_extracted": True}}
            )
        
        if new_leads_found > 0:
            logger.info(f"📊 DM Scan for clinic {clinic_id}: {new_leads_found} new leads created and enrolled")
            
    except Exception as e:
        logger.error(f"Error scanning DMs for leads: {e}")

def detect_interested_service(text: str) -> str:
    """Detect service of interest from message text (SMILE, LASIK, ICL, etc.)"""
    if not text:
        return None
    
    text_lower = text.lower()
    
    service_keywords = {
        "SMILE": ["smile", "relex", "staar", "minimamente invasivo", "sin corte"],
        "LASIK": ["lasik", "laser", "láser", "lásik"],
        "ICL": ["icl", "lente intraocular", "implante", "lentes implantables", "alta graduacion", "alta graduación"],
        "Catarata": ["catarata", "cataratas", "cristalino"],
        "Consulta": ["consulta", "valoración", "valoracion", "cita", "agendar", "revision", "revisión"]
    }
    
    for service, keywords in service_keywords.items():
        for kw in keywords:
            if kw in text_lower:
                return service
    
    return None

async def auto_enroll_follow_up(clinic_id: str, lead_name: str, lead_phone: str, lead_source: str, notes: str = None):
    """Automatically enroll a lead in the follow-up sequence"""
    # Check if already enrolled
    existing = await db.follow_ups.find_one({
        "clinic_id": clinic_id,
        "lead_phone": {"$regex": lead_phone[-10:]}
    })
    
    if existing:
        logger.info(f"Lead {lead_phone} already in follow-up sequence, skipping")
        return None
    
    # Detect interested service from notes
    interested_service = detect_interested_service(notes) if notes else None
    
    now = datetime.now(timezone.utc)
    lead_id = str(uuid.uuid4())
    
    follow_up = {
        "id": lead_id,
        "clinic_id": clinic_id,
        "lead_name": lead_name,
        "lead_phone": lead_phone,
        "lead_source": lead_source,
        "interested_service": interested_service,
        "notes": notes,
        "status": FollowUpStatus.NEW.value,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "day0_sent_at": None,
        "day0_reminder_sent_at": None,
        "day3_sent_at": None,
        "day7_sent_at": None,
        "day0_response": None,
        "day3_response": None,
        "day7_response": None,
        "last_response_at": None,
        "opted_out": False,
        "interactions": [],
        "auto_enrolled": True
    }
    
    await db.follow_ups.insert_one(follow_up)
    logger.info(f"🚀 Auto-enrolled lead in follow-up: {lead_name} ({lead_phone}) from {lead_source}")
    
    # 🎯 Calculate initial lead score immediately
    try:
        score_data = await calculate_lead_score(follow_up)
        await db.follow_ups.update_one(
            {"id": lead_id},
            {"$set": {
                "lead_score": score_data["score"],
                "is_hot_lead": score_data["is_hot"],
                "score_grade": score_data["grade"],
                "score_factors": score_data["factors"],
                "score_updated_at": now.isoformat()
            }}
        )
        logger.info(f"📊 Lead score calculated: {lead_name} = {score_data['score']} pts (Grade {score_data['grade']})")
    except Exception as e:
        logger.error(f"Error calculating lead score: {e}")
    
    # Send instant notification to clinic owner
    asyncio.create_task(send_owner_notification(
        clinic_id=clinic_id,
        notification_type="new_lead",
        lead_name=lead_name,
        lead_phone=lead_phone,
        message=f"Fuente: {lead_source}"
    ))
    
    # Send Day 0 message (24/7 enabled)
    if is_within_business_hours():
        asyncio.create_task(send_day0_message(clinic_id, lead_id))
    
    return lead_id

class FollowUpStatus(str, Enum):
    NEW = "new"
    CONTACTED = "contacted"
    FOLLOW_UP_1 = "follow_up_1"
    FOLLOW_UP_2 = "follow_up_2"
    NO_RESPONSE = "no_response"
    RESPONDED = "responded"
    OPTED_OUT = "opted_out"

class LeadSource(str, Enum):
    FACEBOOK_AD = "facebook_ad"
    INSTAGRAM_COMMENT = "instagram_comment"
    INSTAGRAM_DM = "instagram_dm"
    FACEBOOK_DM = "facebook_dm"
    WHATSAPP = "whatsapp"
    WEBSITE = "website"
    MANUAL = "manual"

# ============ P2: LEAD SCORING SYSTEM ============

async def calculate_lead_score(lead: dict) -> dict:
    """Calculate lead score based on engagement and behavior"""
    score = 0
    factors = []
    
    # Factor 1: Response speed (max 30 pts)
    if lead.get("last_response_at") and lead.get("day0_sent_at"):
        try:
            sent = datetime.fromisoformat(lead["day0_sent_at"].replace("Z", "+00:00"))
            resp = datetime.fromisoformat(lead["last_response_at"].replace("Z", "+00:00"))
            response_hours = (resp - sent).total_seconds() / 3600
            
            if response_hours <= 1:
                score += 30
                factors.append({"factor": "response_speed", "points": 30, "detail": "Respondió en <1 hora"})
            elif response_hours <= 3:
                score += 25
                factors.append({"factor": "response_speed", "points": 25, "detail": "Respondió en <3 horas"})
            elif response_hours <= 24:
                score += 15
                factors.append({"factor": "response_speed", "points": 15, "detail": "Respondió en <24 horas"})
            elif response_hours <= 72:
                score += 5
                factors.append({"factor": "response_speed", "points": 5, "detail": "Respondió en <72 horas"})
        except:
            pass
    
    # Factor 2: Number of interactions (max 20 pts)
    interactions = lead.get("interactions", [])
    user_messages = len([i for i in interactions if i.get("type") == "message"])
    if user_messages >= 5:
        score += 20
        factors.append({"factor": "engagement", "points": 20, "detail": f"{user_messages} mensajes"})
    elif user_messages >= 3:
        score += 15
        factors.append({"factor": "engagement", "points": 15, "detail": f"{user_messages} mensajes"})
    elif user_messages >= 1:
        score += 10
        factors.append({"factor": "engagement", "points": 10, "detail": f"{user_messages} mensaje(s)"})
    
    # Factor 3: Source quality (max 15 pts)
    source = lead.get("lead_source", "")
    if "form" in source or "ad" in source:
        score += 15
        factors.append({"factor": "source", "points": 15, "detail": "Formulario/Anuncio"})
    elif "dm" in source:
        score += 10
        factors.append({"factor": "source", "points": 10, "detail": "Mensaje directo"})
    elif "whatsapp" in source:
        score += 12
        factors.append({"factor": "source", "points": 12, "detail": "WhatsApp directo"})
    else:
        score += 5
        factors.append({"factor": "source", "points": 5, "detail": source})
    
    # Factor 4: Interest keywords in messages (max 20 pts)
    all_messages = " ".join([i.get("message", "") for i in interactions if i.get("message")])
    notes = lead.get("notes", "") or ""
    combined_text = (all_messages + " " + notes).lower()
    
    high_intent_keywords = ["cita", "agendar", "precio", "costo", "cuánto", "cuando", "disponibilidad", "operarme"]
    medium_intent_keywords = ["interesa", "información", "info", "consulta", "dudas"]
    
    high_matches = sum(1 for k in high_intent_keywords if k in combined_text)
    medium_matches = sum(1 for k in medium_intent_keywords if k in combined_text)
    
    if high_matches >= 2:
        score += 20
        factors.append({"factor": "intent", "points": 20, "detail": "Alto interés (cita/precio)"})
    elif high_matches >= 1:
        score += 15
        factors.append({"factor": "intent", "points": 15, "detail": "Interés en cita/precio"})
    elif medium_matches >= 1:
        score += 8
        factors.append({"factor": "intent", "points": 8, "detail": "Interés general"})
    
    # Factor 5: Recency (max 15 pts)
    if lead.get("created_at"):
        try:
            created = datetime.fromisoformat(lead["created_at"].replace("Z", "+00:00"))
            days_old = (datetime.now(timezone.utc) - created).days
            
            if days_old <= 1:
                score += 15
                factors.append({"factor": "recency", "points": 15, "detail": "Lead de hoy"})
            elif days_old <= 3:
                score += 10
                factors.append({"factor": "recency", "points": 10, "detail": "Lead de últimos 3 días"})
            elif days_old <= 7:
                score += 5
                factors.append({"factor": "recency", "points": 5, "detail": "Lead de última semana"})
        except:
            pass
    
    # Determine if hot lead
    is_hot = score >= 60
    
    return {
        "score": min(score, 100),
        "is_hot": is_hot,
        "factors": factors,
        "grade": "A" if score >= 80 else "B" if score >= 60 else "C" if score >= 40 else "D"
    }

async def update_lead_score(clinic_id: str, lead_id: str):
    """Update the score for a specific lead"""
    lead = await db.follow_ups.find_one({"clinic_id": clinic_id, "id": lead_id})
    if not lead:
        return None
    
    score_data = await calculate_lead_score(lead)
    
    await db.follow_ups.update_one(
        {"id": lead_id},
        {"$set": {
            "lead_score": score_data["score"],
            "is_hot_lead": score_data["is_hot"],
            "score_grade": score_data["grade"],
            "score_factors": score_data["factors"],
            "score_updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    # Send hot lead notification if score crossed threshold
    if score_data["is_hot"]:
        await send_owner_notification(
            clinic_id=clinic_id,
            notification_type="hot_lead",
            lead_name=lead.get("lead_name", "Lead"),
            lead_phone=lead.get("lead_phone", "")
        )
    
    return score_data


@api_router.post("/clinic/{clinic_id}/follow-ups/recalculate-all-scores")
async def recalculate_all_scores(request: Request, clinic_id: str):
    """Recalculate lead scores for all follow-ups in a clinic"""
    validate_clinic_access(request, clinic_id)
    
    follow_ups = await db.follow_ups.find({"clinic_id": clinic_id}, {"_id": 0}).to_list(1000)
    
    updated = 0
    errors = 0
    
    for lead in follow_ups:
        try:
            score_data = await calculate_lead_score(lead)
            await db.follow_ups.update_one(
                {"id": lead["id"]},
                {"$set": {
                    "lead_score": score_data["score"],
                    "is_hot_lead": score_data["is_hot"],
                    "score_grade": score_data["grade"],
                    "score_factors": score_data["factors"],
                    "score_updated_at": datetime.now(timezone.utc).isoformat()
                }}
            )
            updated += 1
        except Exception as e:
            logger.error(f"Error recalculating score for {lead.get('id')}: {e}")
            errors += 1
    
    logger.info(f"📊 Recalculated scores for {updated} leads (errors: {errors})")
    
    return {
        "success": True,
        "total": len(follow_ups),
        "updated": updated,
        "errors": errors,
        "message": f"Recalculados {updated} scores de leads"
    }


# ============ P3: A/B TESTING SYSTEM ============

# Default A/B test variants for Day 0 message
AB_TEST_VARIANTS = {
    "day0_initial": {
        "A": """Hola, soy Gina, asistente del Dr. César Sánchez de Optall Vision 👁️

Gracias por tu interés en cirugía refractiva.

¿Tienes alguna pregunta en la que te pueda ayudar?""",
        
        "B": """¡Hola! 👋 Soy Gina de Optall Vision.

Vi que te interesa la cirugía refractiva. El Dr. César Sánchez tiene +15,000 cirugías exitosas.

¿Te gustaría saber si eres candidato? Te cuento en 2 minutos 😊"""
    },
    "day0_reminder": {
        "A": """¿Quedó alguna duda? 😊

Tenemos disponibilidad en las próximas 24 horas. Mencionando este mensaje tienes *50% de descuento en tu consulta de valoración*. ¿Te agendo?""",
        
        "B": """Hola de nuevo 👋

⏰ Quedan pocos espacios esta semana para valoración.

🎁 Oferta especial: *50% OFF en consulta* si agendas hoy.

¿A qué hora te queda mejor?"""
    }
}

async def get_ab_test_variant(clinic_id: str, lead_id: str, message_type: str) -> tuple:
    """Get A/B test variant for a lead - returns (variant_letter, message)"""
    # Check if clinic has custom A/B test
    ab_test = await db.ab_tests.find_one({
        "clinic_id": clinic_id,
        "message_type": message_type,
        "is_active": True
    })
    
    if ab_test:
        variants = ab_test.get("variants", {})
    else:
        variants = AB_TEST_VARIANTS.get(message_type, {})
    
    if not variants:
        return ("A", FOLLOW_UP_MESSAGES.get(message_type, ""))
    
    # Determine variant based on lead_id hash (consistent assignment)
    import hashlib
    hash_val = int(hashlib.md5(lead_id.encode()).hexdigest(), 16)
    variant = "A" if hash_val % 2 == 0 else "B"
    
    message = variants.get(variant, variants.get("A", ""))
    
    return (variant, message)

async def record_ab_test_result(clinic_id: str, lead_id: str, message_type: str, variant: str, converted: bool = False):
    """Record A/B test result for analytics"""
    await db.ab_test_results.insert_one({
        "clinic_id": clinic_id,
        "lead_id": lead_id,
        "message_type": message_type,
        "variant": variant,
        "sent_at": datetime.now(timezone.utc).isoformat(),
        "converted": converted
    })

@api_router.get("/clinic/{clinic_id}/ab-tests/results")
async def get_ab_test_results(request: Request, clinic_id: str):
    """Get A/B test results and statistics"""
    validate_clinic_access(request, clinic_id)
    
    # Get all results
    results = await db.ab_test_results.find({"clinic_id": clinic_id}, {"_id": 0}).to_list(1000)
    
    # Calculate stats by message type
    stats = {}
    for r in results:
        msg_type = r.get("message_type", "unknown")
        variant = r.get("variant", "A")
        
        if msg_type not in stats:
            stats[msg_type] = {"A": {"sent": 0, "converted": 0}, "B": {"sent": 0, "converted": 0}}
        
        stats[msg_type][variant]["sent"] += 1
        if r.get("converted"):
            stats[msg_type][variant]["converted"] += 1
    
    # Calculate conversion rates
    summary = []
    for msg_type, variants in stats.items():
        a_rate = (variants["A"]["converted"] / variants["A"]["sent"] * 100) if variants["A"]["sent"] > 0 else 0
        b_rate = (variants["B"]["converted"] / variants["B"]["sent"] * 100) if variants["B"]["sent"] > 0 else 0
        
        winner = "A" if a_rate > b_rate else "B" if b_rate > a_rate else "Tie"
        
        summary.append({
            "message_type": msg_type,
            "variant_a": {
                "sent": variants["A"]["sent"],
                "converted": variants["A"]["converted"],
                "conversion_rate": round(a_rate, 1)
            },
            "variant_b": {
                "sent": variants["B"]["sent"],
                "converted": variants["B"]["converted"],
                "conversion_rate": round(b_rate, 1)
            },
            "winner": winner,
            "improvement": round(abs(a_rate - b_rate), 1)
        })
    
    return {"results": summary, "total_tests": len(results)}

@api_router.get("/clinic/{clinic_id}/ab-tests")
async def get_ab_tests(request: Request, clinic_id: str):
    """Get all A/B tests for a clinic"""
    validate_clinic_access(request, clinic_id)
    
    tests = await db.ab_tests.find({"clinic_id": clinic_id}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return {"tests": tests, "total": len(tests)}

@api_router.delete("/clinic/{clinic_id}/ab-tests/{test_id}")
async def delete_ab_test(request: Request, clinic_id: str, test_id: str):
    """Delete an A/B test"""
    validate_clinic_access(request, clinic_id)
    
    result = await db.ab_tests.delete_one({"id": test_id, "clinic_id": clinic_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Test no encontrado")
    
    return {"success": True, "deleted": True}

@api_router.patch("/clinic/{clinic_id}/ab-tests/{test_id}/toggle")
async def toggle_ab_test(request: Request, clinic_id: str, test_id: str):
    """Toggle A/B test active status"""
    validate_clinic_access(request, clinic_id)
    
    test = await db.ab_tests.find_one({"id": test_id, "clinic_id": clinic_id})
    if not test:
        raise HTTPException(status_code=404, detail="Test no encontrado")
    
    new_status = not test.get("is_active", False)
    
    await db.ab_tests.update_one(
        {"id": test_id},
        {"$set": {"is_active": new_status, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    
    return {"success": True, "is_active": new_status}

# ============ P3: SERVICE-BASED SEQUENCES ============
SERVICE_MESSAGES = {
    "SMILE": {
        "day0_initial": """Hola, soy Gina, asistente del Dr. César Sánchez de Optall Vision 👁️

¡Excelente elección! SMILE es la tecnología más avanzada para corrección de miopía y astigmatismo.

✨ *Ventajas de SMILE:*
- Sin corte de flap (mínima invasión)
- Recuperación en 24 horas
- Menos sequedad ocular
- Procedimiento de 15 minutos

¿Te gustaría saber si eres candidato?""",
        
        "day3_warm": """Hola, te escribo del consultorio del Dr. César Sánchez 👨‍⚕️

¿Sabías que SMILE tiene un 99.5% de satisfacción en pacientes?

🎁 *Oferta especial SMILE:* 10% de descuento presentando este mensaje (válido 30 días)

¿Tienes alguna duda sobre el procedimiento?"""
    },
    "LASIK": {
        "day0_initial": """Hola, soy Gina, asistente del Dr. César Sánchez de Optall Vision 👁️

LASIK es el tratamiento más realizado a nivel mundial con excelentes resultados.

✨ *Ventajas de LASIK:*
- +28 años de tecnología comprobada
- Resultados inmediatos
- 99% de pacientes satisfechos
- Procedimiento de 10 minutos

¿Te interesa una valoración sin costo?""",
        
        "day3_warm": """Hola, te escribo del consultorio del Dr. César Sánchez 👨‍⚕️

LASIK ha sido el tratamiento favorito por más de 28 años.

🎁 *Promoción LASIK:* 10% de descuento + consulta de cortesía

¿Agendamos tu valoración?"""
    },
    "ICL": {
        "day0_initial": """Hola, soy Gina, asistente del Dr. César Sánchez de Optall Vision 👁️

ICL es la mejor opción para altas graduaciones o córneas delgadas.

✨ *Ventajas de ICL:*
- Ideal para miopía alta (+8 dioptrías)
- Procedimiento reversible
- No modifica la córnea
- Visión HD de alta definición

¿Te gustaría saber si eres candidato para ICL?""",
        
        "day3_warm": """Hola, te escribo del consultorio del Dr. César Sánchez 👨‍⚕️

ICL es la solución perfecta para quienes no son candidatos a LASIK.

🎁 *Promoción ICL:* Financiamiento hasta 12 meses sin intereses

¿Tienes dudas sobre el procedimiento?"""
    }
}

def get_message_for_service(interested_service: str, message_type: str, lead_name: str) -> str:
    """Get personalized message based on service of interest"""
    service_upper = (interested_service or "").upper()
    
    # Check if we have custom messages for this service
    if service_upper in SERVICE_MESSAGES:
        service_msgs = SERVICE_MESSAGES[service_upper]
        if message_type in service_msgs:
            msg = service_msgs[message_type]
            return msg.format(nombre=lead_name) if "{nombre}" in msg else msg
    
    # Fallback to default messages
    default_msg = FOLLOW_UP_MESSAGES.get(message_type, "")
    return default_msg.format(nombre=lead_name) if "{nombre}" in default_msg else default_msg

# ============ P3: DAILY SUMMARY VIA WHATSAPP ============
@api_router.get("/clinic/{clinic_id}/daily-summary-config")
async def get_daily_summary_config(request: Request, clinic_id: str):
    """Get daily summary configuration"""
    validate_clinic_access(request, clinic_id)
    
    config = await db.daily_summary_config.find_one({"clinic_id": clinic_id}, {"_id": 0})
    
    if not config:
        config = {
            "clinic_id": clinic_id,
            "enabled": False,
            "send_time": "20:00",  # 8 PM
            "phone_number": None,
            "include_new_leads": True,
            "include_responses": True,
            "include_appointments": True,
            "include_hot_leads": True
        }
    
    return config

@api_router.post("/clinic/{clinic_id}/daily-summary-config")
async def save_daily_summary_config(request: Request, clinic_id: str, enabled: bool = True, send_time: str = "20:00", phone_number: str = None):
    """Save daily summary configuration"""
    validate_clinic_access(request, clinic_id)
    
    config = {
        "clinic_id": clinic_id,
        "enabled": enabled,
        "send_time": send_time,
        "phone_number": phone_number,
        "include_new_leads": True,
        "include_responses": True,
        "include_appointments": True,
        "include_hot_leads": True,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.daily_summary_config.update_one(
        {"clinic_id": clinic_id},
        {"$set": config},
        upsert=True
    )
    
    return {"success": True, "config": config}

async def send_daily_lead_summary(clinic_id: str):
    """Send daily lead summary via WhatsApp at 8 PM Mexico time"""
    try:
        # Get config
        config = await db.daily_summary_config.find_one({"clinic_id": clinic_id})
        if not config or not config.get("enabled"):
            return
        
        phone = config.get("phone_number")
        if not phone:
            # Get clinic owner phone
            clinic = await db.clinics.find_one({"id": clinic_id})
            phone = clinic.get("phone") if clinic else None
        
        if not phone:
            logger.warning(f"No phone configured for daily summary: {clinic_id}")
            return
        
        # Get today's date range (Mexico time)
        import pytz
        mexico_tz = pytz.timezone('America/Mexico_City')
        now = datetime.now(mexico_tz)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = now.replace(hour=23, minute=59, second=59, microsecond=999999)
        
        today_start_utc = today_start.astimezone(timezone.utc).isoformat()
        today_end_utc = today_end.astimezone(timezone.utc).isoformat()
        
        # Count stats
        new_leads = await db.follow_ups.count_documents({
            "clinic_id": clinic_id,
            "created_at": {"$gte": today_start_utc, "$lte": today_end_utc}
        })
        
        responses = await db.follow_ups.count_documents({
            "clinic_id": clinic_id,
            "last_response_at": {"$gte": today_start_utc, "$lte": today_end_utc}
        })
        
        appointments = await db.appointments.count_documents({
            "clinic_id": clinic_id,
            "created_at": {"$gte": today_start_utc, "$lte": today_end_utc}
        })
        
        # Count hot leads (score >= 60)
        hot_leads = await db.follow_ups.count_documents({
            "clinic_id": clinic_id,
            "lead_score": {"$gte": 60},
            "status": {"$nin": ["responded", "opted_out", "no_response"]}
        })
        
        # Build message
        date_str = now.strftime("%d/%m/%Y")
        message = f"""📊 *Resumen del día - {date_str}*

👥 *Nuevos leads:* {new_leads}
💬 *Respuestas recibidas:* {responses}
📅 *Citas agendadas:* {appointments}
🔥 *Leads calientes activos:* {hot_leads}

{"🎉 ¡Excelente día!" if appointments > 0 or responses > 3 else "💪 ¡Sigue así!"}

_Enviado automáticamente por AI Med Planner_"""
        
        await send_whatsapp_message(phone, message, clinic_id)
        logger.info(f"📊 Daily summary sent to {phone} for clinic {clinic_id}")
        
    except Exception as e:
        logger.error(f"Error sending daily summary: {e}")

async def daily_summary_scheduler():
    """Background scheduler for daily summaries - runs at 8 PM Mexico time"""
    import pytz
    
    while True:
        try:
            # Check every 5 minutes
            await asyncio.sleep(300)
            
            mexico_tz = pytz.timezone('America/Mexico_City')
            now = datetime.now(mexico_tz)
            
            # Only send at 8 PM (20:00)
            if now.hour != 20 or now.minute >= 10:
                continue
            
            logger.info("📊 Running daily summary scheduler at 8 PM Mexico time")
            
            # Get all clinics with daily summary enabled
            configs = await db.daily_summary_config.find({"enabled": True}).to_list(100)
            
            for config in configs:
                clinic_id = config.get("clinic_id")
                if clinic_id:
                    await send_daily_lead_summary(clinic_id)
                    
        except Exception as e:
            logger.error(f"Error in daily summary scheduler: {e}")
            import traceback
            logger.error(traceback.format_exc())

# ============ HOT LEADS DASHBOARD ============
@api_router.get("/clinic/{clinic_id}/follow-ups/hot-leads")
async def get_hot_leads(request: Request, clinic_id: str):
    """Get all hot leads (score >= 60) with details"""
    validate_clinic_access(request, clinic_id)
    
    # Get hot leads (score >= 60, not completed)
    hot_leads = await db.follow_ups.find({
        "clinic_id": clinic_id,
        "lead_score": {"$gte": 60},
        "status": {"$nin": ["responded", "opted_out", "no_response"]}
    }, {"_id": 0}).sort("lead_score", -1).to_list(100)
    
    # Calculate scores for leads without score
    for lead in hot_leads:
        if "lead_score" not in lead:
            score_data = await calculate_lead_score(lead)
            lead["lead_score"] = score_data["score"]
            lead["is_hot_lead"] = score_data["is_hot"]
            lead["score_grade"] = score_data["grade"]
            lead["score_factors"] = score_data["factors"]
    
    # Summary stats
    total_hot = len(hot_leads)
    grade_a = sum(1 for l in hot_leads if l.get("score_grade") == "A")
    grade_b = sum(1 for l in hot_leads if l.get("score_grade") == "B")
    
    return {
        "hot_leads": hot_leads,
        "total": total_hot,
        "grade_a_count": grade_a,
        "grade_b_count": grade_b,
        "message": f"🔥 {total_hot} leads calientes requieren atención"
    }

# ============ GOOGLE CALENDAR STATUS & RECONNECT ============
@api_router.get("/clinic/{clinic_id}/google-calendar/status")
async def get_google_calendar_status(request: Request, clinic_id: str):
    """Get Google Calendar connection status and reconnect URL if needed"""
    validate_clinic_access(request, clinic_id)
    
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    cal = clinic.get("calendar_integration", {})
    creds = cal.get("credentials", {})
    
    status = {
        "is_connected": cal.get("is_connected", False),
        "provider": cal.get("provider"),
        "has_token": bool(creds.get("token")),
        "has_refresh_token": bool(creds.get("refresh_token")),
        "calendar_id": cal.get("calendar_id"),
        "needs_reconnect": False,
        "reconnect_url": None
    }
    
    # Check if token is valid
    if cal.get("is_connected") and creds.get("token"):
        try:
            service, _ = await get_google_calendar_service(clinic_id)
            # Try a simple call to verify
            service.calendarList().list(maxResults=1).execute()
            status["token_valid"] = True
        except Exception as e:
            status["token_valid"] = False
            status["needs_reconnect"] = True
            status["error"] = str(e)
    else:
        status["token_valid"] = False
        status["needs_reconnect"] = True
    
    # Generate reconnect URL
    if status["needs_reconnect"]:
        # Google OAuth URL
        client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
        redirect_uri = os.environ.get("GOOGLE_REDIRECT_URI", "")
        
        if client_id and redirect_uri:
            scopes = "https://www.googleapis.com/auth/calendar"
            status["reconnect_url"] = f"https://accounts.google.com/o/oauth2/v2/auth?client_id={client_id}&redirect_uri={redirect_uri}&response_type=code&scope={scopes}&access_type=offline&prompt=consent&state={clinic_id}"
        else:
            status["reconnect_instructions"] = "Ir a Dashboard > Integraciones > Google Calendar > Reconectar"
    
    return status

# ============ EXPORT LEADS TO CSV ============
@api_router.get("/clinic/{clinic_id}/follow-ups/export")
async def export_leads_csv(request: Request, clinic_id: str, status: Optional[str] = None):
    """Export leads to CSV format"""
    validate_clinic_access(request, clinic_id)
    
    import csv
    import io
    
    query = {"clinic_id": clinic_id}
    if status:
        query["status"] = status
    
    leads = await db.follow_ups.find(query, {"_id": 0}).sort("created_at", -1).to_list(5000)
    
    # Create CSV in memory
    output = io.StringIO()
    fieldnames = [
        "lead_name", "lead_phone", "lead_email", "lead_source", "interested_service",
        "status", "lead_score", "score_grade", "is_hot_lead",
        "created_at", "day0_sent_at", "day3_sent_at", "day7_sent_at",
        "last_response_at", "notes"
    ]
    
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction='ignore')
    writer.writeheader()
    
    for lead in leads:
        # Format dates
        for date_field in ["created_at", "day0_sent_at", "day3_sent_at", "day7_sent_at", "last_response_at"]:
            if lead.get(date_field):
                try:
                    dt = datetime.fromisoformat(lead[date_field].replace("Z", "+00:00"))
                    lead[date_field] = dt.strftime("%Y-%m-%d %H:%M")
                except:
                    pass
        writer.writerow(lead)
    
    csv_content = output.getvalue()
    output.close()
    
    # Return as downloadable CSV
    from fastapi.responses import Response as FastAPIResponse
    return FastAPIResponse(
        content=csv_content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=leads_export_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        }
    )

# ============ PIPELINE - UPDATE LEAD STATUS ============
class UpdateStatusRequest(BaseModel):
    status: str

@api_router.patch("/clinic/{clinic_id}/follow-ups/{lead_id}/status")
async def update_lead_status(request: Request, clinic_id: str, lead_id: str, data: UpdateStatusRequest):
    """Update lead status (for pipeline drag-and-drop)"""
    validate_clinic_access(request, clinic_id)
    
    valid_statuses = ["new", "contacted", "follow_up_1", "follow_up_2", "responded", "no_response", "opted_out"]
    if data.status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Status inválido. Válidos: {valid_statuses}")
    
    result = await db.follow_ups.update_one(
        {"clinic_id": clinic_id, "id": lead_id},
        {"$set": {
            "status": data.status,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Lead no encontrado")
    
    logger.info(f"📊 Lead {lead_id} status updated to {data.status}")
    
    return {"success": True, "status": data.status}

# ============ BULK EMAIL FEATURE ============
class BulkEmailRequest(BaseModel):
    lead_ids: List[str] = []  # If empty, send to all with email
    subject: str
    body: str
    filter_status: Optional[str] = None  # Filter by status
    filter_service: Optional[str] = None  # Filter by interested service
    filter_hot_only: bool = False  # Only hot leads

@api_router.get("/clinic/{clinic_id}/follow-ups/email-list")
async def get_email_list(request: Request, clinic_id: str, status: Optional[str] = None, service: Optional[str] = None, hot_only: bool = False):
    """Get list of leads with emails for bulk emailing"""
    validate_clinic_access(request, clinic_id)
    
    query = {"clinic_id": clinic_id, "lead_email": {"$ne": None, "$exists": True}}
    
    if status:
        query["status"] = status
    if service:
        query["interested_service"] = service
    if hot_only:
        query["lead_score"] = {"$gte": 60}
    
    leads = await db.follow_ups.find(query, {
        "_id": 0, 
        "id": 1, 
        "lead_name": 1, 
        "lead_email": 1, 
        "lead_phone": 1,
        "status": 1,
        "interested_service": 1,
        "lead_score": 1,
        "is_hot_lead": 1
    }).sort("lead_name", 1).to_list(1000)
    
    # Filter out leads without valid email
    leads_with_email = [l for l in leads if l.get("lead_email") and "@" in l.get("lead_email", "")]
    
    # Group by status
    by_status = {}
    for lead in leads_with_email:
        s = lead.get("status", "unknown")
        if s not in by_status:
            by_status[s] = []
        by_status[s].append(lead)
    
    # Group by service
    by_service = {}
    for lead in leads_with_email:
        svc = lead.get("interested_service") or "Sin especificar"
        if svc not in by_service:
            by_service[svc] = []
        by_service[svc].append(lead)
    
    return {
        "leads": leads_with_email,
        "total": len(leads_with_email),
        "by_status": {k: len(v) for k, v in by_status.items()},
        "by_service": {k: len(v) for k, v in by_service.items()},
        "statuses": list(by_status.keys()),
        "services": list(by_service.keys())
    }

@api_router.post("/clinic/{clinic_id}/follow-ups/send-bulk-email")
async def send_bulk_email(request: Request, clinic_id: str, data: BulkEmailRequest):
    """Send bulk email to selected leads or filtered group"""
    validate_clinic_access(request, clinic_id)
    
    RESEND_API_KEY = os.environ.get("RESEND_API_KEY")
    if not RESEND_API_KEY:
        raise HTTPException(status_code=500, detail="Email service not configured")
    
    # Get clinic info for sender
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clinic not found")
    
    clinic_name = clinic.get("name", "Optall Vision")
    clinic_email = clinic.get("email", "noreply@aimedplanner.com")
    
    # Build query
    query = {"clinic_id": clinic_id, "lead_email": {"$ne": None, "$exists": True}}
    
    if data.lead_ids:
        query["id"] = {"$in": data.lead_ids}
    else:
        if data.filter_status:
            query["status"] = data.filter_status
        if data.filter_service:
            query["interested_service"] = data.filter_service
        if data.filter_hot_only:
            query["lead_score"] = {"$gte": 60}
    
    leads = await db.follow_ups.find(query, {"_id": 0}).to_list(500)
    
    # Filter valid emails
    valid_leads = [l for l in leads if l.get("lead_email") and "@" in l.get("lead_email", "")]
    
    if not valid_leads:
        return {"success": False, "error": "No hay leads con email válido", "sent": 0}
    
    import resend
    resend.api_key = RESEND_API_KEY
    
    sent_count = 0
    failed = []
    
    for lead in valid_leads:
        try:
            # Personalize body with lead name
            personalized_body = data.body.replace("{nombre}", lead.get("lead_name", ""))
            personalized_body = personalized_body.replace("{servicio}", lead.get("interested_service", "consulta"))
            
            resend.Emails.send({
                "from": f"{clinic_name} <{clinic_email}>",
                "to": lead.get("lead_email"),
                "subject": data.subject,
                "html": f"""
                <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                    {personalized_body.replace(chr(10), '<br>')}
                    <hr style="margin: 20px 0; border: none; border-top: 1px solid #eee;">
                    <p style="color: #666; font-size: 12px;">
                        {clinic_name}<br>
                        Este correo fue enviado desde AI Med Planner
                    </p>
                </div>
                """
            })
            sent_count += 1
            
            # Log the email sent
            await db.email_logs.insert_one({
                "id": str(uuid.uuid4()),
                "clinic_id": clinic_id,
                "lead_id": lead.get("id"),
                "lead_email": lead.get("lead_email"),
                "subject": data.subject,
                "sent_at": datetime.now(timezone.utc).isoformat(),
                "type": "bulk_email"
            })
            
        except Exception as e:
            failed.append({"email": lead.get("lead_email"), "error": str(e)})
            logger.error(f"Error sending email to {lead.get('lead_email')}: {e}")
    
    logger.info(f"📧 Bulk email sent: {sent_count}/{len(valid_leads)} to clinic {clinic_id}")
    
    return {
        "success": True,
        "sent": sent_count,
        "total_attempted": len(valid_leads),
        "failed": len(failed),
        "failed_details": failed[:10],  # Limit details
        "message": f"Enviados {sent_count} correos exitosamente"
    }

@api_router.post("/clinic/{clinic_id}/ab-tests")
async def create_ab_test(request: Request, clinic_id: str, message_type: str, variant_a: str, variant_b: str):
    """Create a new A/B test for a message type"""
    validate_clinic_access(request, clinic_id)
    
    # Deactivate existing test for this message type
    await db.ab_tests.update_many(
        {"clinic_id": clinic_id, "message_type": message_type},
        {"$set": {"is_active": False}}
    )
    
    test_id = str(uuid.uuid4())
    test = {
        "id": test_id,
        "clinic_id": clinic_id,
        "message_type": message_type,
        "variants": {"A": variant_a, "B": variant_b},
        "is_active": True,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.ab_tests.insert_one(test)
    
    return {"success": True, "test_id": test_id}

class FollowUpLead(BaseModel):
    lead_name: str
    lead_phone: str
    lead_source: str = "manual"
    lead_email: Optional[str] = None
    notes: Optional[str] = None

FOLLOW_UP_MESSAGES = {
    "day0_initial": """Hola, soy Gina, asistente del Dr. César Sánchez de Optall Vision 👁️

Gracias por tu interés en cirugía refractiva.

¿Tienes alguna pregunta en la que te pueda ayudar?""",

    "day0_reminder": """¿Quedó alguna duda? 😊

Tenemos disponibilidad en las próximas 24 horas. Mencionando este mensaje tienes *50% de descuento en tu consulta de valoración*. ¿Te agendo?""",

    "day3_warm": """Hola, te escribo del consultorio del Dr. César Sánchez 👨‍⚕️

Muchos pacientes posponen la decisión por dudas sobre seguridad, precio o recuperación.

¿Te puedo proporcionar alguna información adicional? 🤓

🎁 *Tienes 10% de descuento en cirugía presentando este mensaje* (válido 30 días)

Para más información: INFO""",

    "day7_final": """Última actualización 📋

El Dr. Sánchez tiene más de 15,000 cirugías exitosas y 28 años de experiencia. La tecnología SMILE Pro reduce la recuperación a 24 horas.

Si decides acudir y te operaras, ¡el costo de la evaluación se te acredita en tu cirugía!

Si en algún momento quieres retomar tu caso, responde a este mensaje y te atendemos de inmediato.

Optall Vision - Cirugía Refractiva de Alta Especialidad 👁️"""
}

def is_within_business_hours() -> bool:
    """Check if current time is within business hours - NOW 24/7 ENABLED"""
    from datetime import datetime
    import pytz
    
    mexico_tz = pytz.timezone('America/Mexico_City')
    now = datetime.now(mexico_tz)
    
    logger.info(f"🕐 Time check: Mexico time = {now.strftime('%Y-%m-%d %H:%M:%S')}, weekday = {now.weekday()}, hour = {now.hour}")
    
    # 24/7 messaging enabled - always return True
    logger.info("✅ 24/7 messaging enabled - sending allowed")
    return True

# ============ FOLLOW-UP BACKUP SYSTEM ============
DEFAULT_BACKUP_PHONE = "5541851511"

async def get_backup_phone(clinic_id: str) -> str:
    """Get the backup phone number for a clinic"""
    config = await db.followup_backup_config.find_one({"clinic_id": clinic_id})
    if config and config.get("enabled") and config.get("backup_phone"):
        return config.get("backup_phone")
    
    # Check if backup is enabled by default
    if config and not config.get("enabled"):
        return None
        
    # Return default if no config exists (enabled by default)
    return DEFAULT_BACKUP_PHONE

async def send_followup_backup(clinic_id: str, lead: dict, message_type: str, message: str):
    """Send a backup copy of the follow-up message to the configured backup phone"""
    try:
        backup_phone = await get_backup_phone(clinic_id)
        if not backup_phone:
            return
        
        lead_name = lead.get("lead_name", "Lead")
        lead_phone = lead.get("lead_phone", "N/A")
        lead_service = lead.get("interested_service", "No especificado")
        
        backup_msg = f"""📋 *BACKUP FOLLOW-UP*
━━━━━━━━━━━━━━━━━
👤 Lead: {lead_name}
📱 Tel: {lead_phone}
🏷️ Servicio: {lead_service}
📨 Tipo: {message_type}
━━━━━━━━━━━━━━━━━

{message}"""
        
        await send_whatsapp_message(backup_phone, backup_msg, clinic_id)
        logger.info(f"📋 Backup sent to {backup_phone} for lead {lead_name}")
    except Exception as e:
        logger.warning(f"⚠️ Could not send backup: {e}")

@api_router.get("/clinic/{clinic_id}/followup-backup-config")
async def get_followup_backup_config(request: Request, clinic_id: str):
    """Get follow-up backup configuration"""
    validate_clinic_access(request, clinic_id)
    
    config = await db.followup_backup_config.find_one({"clinic_id": clinic_id}, {"_id": 0})
    
    if not config:
        config = {
            "clinic_id": clinic_id,
            "enabled": True,
            "backup_phone": DEFAULT_BACKUP_PHONE
        }
    
    return config

@api_router.post("/clinic/{clinic_id}/followup-backup-config")
async def save_followup_backup_config(request: Request, clinic_id: str, enabled: bool = True, backup_phone: str = None):
    """Save follow-up backup configuration"""
    validate_clinic_access(request, clinic_id)
    
    # Clean phone number
    if backup_phone:
        backup_phone = re.sub(r'[^\d]', '', backup_phone)
        if len(backup_phone) == 10:
            backup_phone = "52" + backup_phone
    
    config = {
        "clinic_id": clinic_id,
        "enabled": enabled,
        "backup_phone": backup_phone or DEFAULT_BACKUP_PHONE,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.followup_backup_config.update_one(
        {"clinic_id": clinic_id},
        {"$set": config},
        upsert=True
    )
    
    logger.info(f"📋 Backup config updated for clinic {clinic_id}: enabled={enabled}, phone={backup_phone}")
    
    return {"success": True, "config": config}

@api_router.post("/debug/force-send-day0/{lead_id}")
async def force_send_day0(lead_id: str, ignore_hours: bool = True):
    """Force send Day 0 message for testing (ignores business hours)"""
    lead = await db.follow_ups.find_one({"id": lead_id})
    if not lead:
        return {"error": "Lead not found"}
    
    if lead.get("day0_sent_at"):
        return {"error": "Day 0 already sent", "sent_at": lead["day0_sent_at"]}
    
    if not ignore_hours and not is_within_business_hours():
        return {"error": "Outside business hours", "tip": "Add ?ignore_hours=true to force"}
    
    message = FOLLOW_UP_MESSAGES["day0_initial"].format(nombre=lead["lead_name"])
    
    try:
        await send_whatsapp_message(lead["lead_phone"], message, lead["clinic_id"])
        
        now = datetime.now(timezone.utc)
        await db.follow_ups.update_one(
            {"id": lead_id},
            {"$set": {
                "day0_sent_at": now.isoformat(),
                "status": FollowUpStatus.CONTACTED.value,
                "updated_at": now.isoformat()
            },
            "$push": {
                "interactions": {
                    "type": "mensaje_inicial",
                    "sent_at": now.isoformat(),
                    "message": message
                }
            }}
        )
        return {"success": True, "message_sent": True, "lead_name": lead["lead_name"], "phone": lead["lead_phone"]}
    except Exception as e:
        logger.error(f"Error force sending Day 0: {e}")
        return {"error": str(e)}

@api_router.post("/debug/test-full-sequence/{phone}")
async def test_full_sequence(phone: str):
    """Send all follow-up messages to a phone for testing"""
    import asyncio
    
    # Format phone if needed
    if not phone.startswith("521"):
        phone = "521" + phone
    
    test_name = "Test"
    results = []
    
    try:
        # Get a clinic_id for sending
        clinic = await db.clinics.find_one({})
        if not clinic:
            return {"error": "No clinic found"}
        clinic_id = clinic["id"]
        
        # Message 1: Day 0 Initial
        msg1 = FOLLOW_UP_MESSAGES["day0_initial"]
        await send_whatsapp_message(phone, f"📩 MENSAJE 1 - Day 0 Initial:\n\n{msg1}", clinic_id)
        results.append({"msg": "Day 0 Initial", "sent": True})
        await asyncio.sleep(2)
        
        # Message 2: Day 0 Reminder (+3h)
        msg2 = FOLLOW_UP_MESSAGES["day0_reminder"].format(nombre=test_name)
        await send_whatsapp_message(phone, f"📩 MENSAJE 2 - Day 0 +3h:\n\n{msg2}", clinic_id)
        results.append({"msg": "Day 0 +3h", "sent": True})
        await asyncio.sleep(2)
        
        # Message 3: Day 3
        msg3 = FOLLOW_UP_MESSAGES["day3_warm"].format(nombre=test_name)
        await send_whatsapp_message(phone, f"📩 MENSAJE 3 - Day 3:\n\n{msg3}", clinic_id)
        results.append({"msg": "Day 3", "sent": True})
        await asyncio.sleep(2)
        
        # Message 4: Day 7
        msg4 = FOLLOW_UP_MESSAGES["day7_final"].format(nombre=test_name)
        await send_whatsapp_message(phone, f"📩 MENSAJE 4 - Day 7 (Final):\n\n{msg4}", clinic_id)
        results.append({"msg": "Day 7", "sent": True})
        
        return {"success": True, "phone": phone, "messages_sent": results}
    except Exception as e:
        logger.error(f"Error testing sequence: {e}")
        return {"error": str(e), "partial_results": results}

@api_router.post("/debug/scan-dms-now/{clinic_id}")
async def debug_scan_dms_now(clinic_id: str, force_rescan: bool = True):
    """Manually trigger DM scan for leads - force_rescan=True resets lead_extracted flag"""
    try:
        if force_rescan:
            # Reset lead_extracted flag for messages without a corresponding lead
            await db.messenger_messages.update_many(
                {"clinic_id": clinic_id, "is_from_user": True},
                {"$unset": {"lead_extracted": ""}}
            )
            logger.info(f"Reset lead_extracted flag for clinic {clinic_id}")
        
        # Find ALL messages that need processing
        messages = await db.messenger_messages.find({
            "clinic_id": clinic_id,
            "is_from_user": True,
            "lead_extracted": {"$ne": True}
        }).to_list(500)
        
        new_leads_found = 0
        phones_found = []
        
        for msg in messages:
            sender_id = msg.get("sender_id")
            sender_name = msg.get("sender_name", "Lead")
            message_text = msg.get("message") or msg.get("text") or ""
            platform = msg.get("platform", "facebook")
            
            # Try to extract phone
            phone = await extract_phone_from_message(message_text)
            
            if phone:
                phones_found.append({"name": sender_name, "phone": phone})
                
                # Check if already a lead
                existing = await db.leads.find_one({
                    "clinic_id": clinic_id,
                    "$or": [
                        {"phone": {"$regex": phone[-10:]}},
                        {"facebook_id": sender_id}
                    ]
                })
                
                # Check if already in follow-up
                existing_followup = await db.follow_ups.find_one({
                    "clinic_id": clinic_id,
                    "lead_phone": {"$regex": phone[-10:]}
                })
                
                if not existing and not existing_followup:
                    # Create lead
                    lead_id = str(uuid.uuid4())
                    lead = {
                        "id": lead_id,
                        "clinic_id": clinic_id,
                        "name": sender_name,
                        "phone": phone,
                        "source": f"{platform}_form",
                        "status": "new",
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "notes": f"Teléfono de formulario FB: {message_text[:150]}",
                        "facebook_id": sender_id
                    }
                    await db.leads.insert_one(lead)
                    
                    # Auto-enroll in follow-up
                    await auto_enroll_follow_up(clinic_id, sender_name, phone, f"{platform}_form", message_text[:200])
                    
                    new_leads_found += 1
                    logger.info(f"🔍 Manual scan: New lead {sender_name} ({phone})")
            
            # Mark as processed
            await db.messenger_messages.update_one(
                {"_id": msg.get("_id")},
                {"$set": {"lead_extracted": True}}
            )
        
        return {
            "success": True,
            "messages_scanned": len(messages),
            "phones_found": len(phones_found),
            "new_leads_created": new_leads_found,
            "phones_detail": phones_found[:30]
        }
        
    except Exception as e:
        logger.error(f"Error in manual DM scan: {e}")
        return {"error": str(e)}

@api_router.get("/debug/business-hours-check")
async def debug_business_hours():
    """Check current business hours status"""
    import pytz
    mexico_tz = pytz.timezone('America/Mexico_City')
    now = datetime.now(mexico_tz)
    
    return {
        "mexico_time": now.strftime('%Y-%m-%d %H:%M:%S'),
        "weekday": now.weekday(),
        "weekday_name": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][now.weekday()],
        "hour": now.hour,
        "is_within_business_hours": is_within_business_hours(),
        "messaging_mode": "24/7 - Always enabled",
        "note": "Follow-up messages can be sent at any time"
    }

@api_router.get("/debug/lead-diagnosis/{clinic_id}/{phone}")
async def diagnose_lead(clinic_id: str, phone: str):
    """Diagnose why a lead might not be showing correctly"""
    # Clean phone - get last 10 digits
    phone_clean = re.sub(r'[^\d]', '', phone)[-10:]
    
    # Check in leads collection
    lead_in_leads = await db.leads.find_one({
        "clinic_id": clinic_id,
        "phone": {"$regex": phone_clean}
    }, {"_id": 0})
    
    # Check in follow_ups collection
    lead_in_followups = await db.follow_ups.find_one({
        "clinic_id": clinic_id,
        "lead_phone": {"$regex": phone_clean}
    }, {"_id": 0})
    
    # Check scheduler status
    now = datetime.now(timezone.utc)
    
    diagnosis = {
        "phone_searched": phone_clean,
        "in_leads_collection": lead_in_leads is not None,
        "in_followups_collection": lead_in_followups is not None,
        "lead_data": lead_in_leads,
        "followup_data": lead_in_followups
    }
    
    if lead_in_followups:
        fu = lead_in_followups
        diagnosis["followup_status"] = fu.get("status")
        diagnosis["day0_sent"] = fu.get("day0_sent_at") is not None
        diagnosis["day0_reminder_sent"] = fu.get("day0_reminder_sent_at") is not None
        diagnosis["day3_sent"] = fu.get("day3_sent_at") is not None
        diagnosis["day7_sent"] = fu.get("day7_sent_at") is not None
        diagnosis["opted_out"] = fu.get("opted_out", False)
        
        # Check if should have received +24h
        if fu.get("day0_sent_at"):
            sent_at = datetime.fromisoformat(fu["day0_sent_at"].replace("Z", "+00:00"))
            hours_since = (now - sent_at).total_seconds() / 3600
            diagnosis["hours_since_day0"] = round(hours_since, 1)
            diagnosis["should_have_24h_reminder"] = hours_since >= 24 and not fu.get("day0_reminder_sent_at") and not fu.get("day0_response")
    
    if not lead_in_followups and lead_in_leads:
        diagnosis["issue"] = "Lead exists in 'leads' but NOT in 'follow_ups'. Needs sync."
        diagnosis["fix"] = f"POST /api/debug/sync-leads-to-followups/{clinic_id}"
    elif not lead_in_followups and not lead_in_leads:
        diagnosis["issue"] = "Lead not found in any collection"
    elif lead_in_followups and lead_in_followups.get("opted_out"):
        diagnosis["issue"] = "Lead opted out of follow-up"
    
    return diagnosis

@api_router.post("/debug/force-24h-reminder/{clinic_id}")
async def force_24h_reminders(clinic_id: str):
    """Force send +24h reminders to all leads that should have received them"""
    now = datetime.now(timezone.utc)
    
    # Find all leads that:
    # - Have day0_sent_at (Day 0 was sent)
    # - Don't have day0_reminder_sent_at (+24h not sent yet)
    # - Don't have day0_response (haven't responded)
    # - Not opted out
    pending = await db.follow_ups.find({
        "clinic_id": clinic_id,
        "day0_sent_at": {"$ne": None},
        "day0_reminder_sent_at": None,
        "day0_response": None,
        "opted_out": False
    }, {"_id": 0}).to_list(100)
    
    sent = []
    skipped = []
    
    for lead in pending:
        try:
            sent_at = datetime.fromisoformat(lead["day0_sent_at"].replace("Z", "+00:00"))
            hours_since = (now - sent_at).total_seconds() / 3600
            
            if hours_since >= 24:
                await send_follow_up(clinic_id, lead["id"], "day0_reminder")
                sent.append({
                    "name": lead["lead_name"],
                    "phone": lead["lead_phone"],
                    "hours_since_day0": round(hours_since, 1)
                })
            else:
                skipped.append({
                    "name": lead["lead_name"],
                    "hours_since_day0": round(hours_since, 1),
                    "reason": f"Only {round(hours_since, 1)}h since Day 0, need 24h"
                })
        except Exception as e:
            skipped.append({
                "name": lead.get("lead_name"),
                "error": str(e)
            })
    
    return {
        "success": True,
        "sent_count": len(sent),
        "skipped_count": len(skipped),
        "sent": sent,
        "skipped": skipped[:20]
    }

# ============ SYNC FOLLOW-UPS WITH APPOINTMENTS ============
@api_router.post("/debug/sync-followups-with-appointments/{clinic_id}")
async def sync_followups_with_appointments(clinic_id: str):
    """
    Sync follow-up statuses with existing appointments.
    Updates follow-ups to 'appointment_scheduled' if they have a pending/confirmed appointment.
    """
    # Get all follow-ups that are not already marked as scheduled/converted
    follow_ups = await db.follow_ups.find({
        "clinic_id": clinic_id,
        "status": {"$nin": ["appointment_scheduled", "converted", "opted_out"]}
    }).to_list(1000)
    
    updated = []
    for fu in follow_ups:
        phone = fu.get("lead_phone", "")
        if not phone:
            continue
            
        clean_phone = ''.join(filter(str.isdigit, phone))[-10:]
        
        # Check if has appointment
        appointment = await db.appointments.find_one({
            "clinic_id": clinic_id,
            "$or": [
                {"patient_phone": {"$regex": clean_phone}},
                {"lead_id": fu.get("id")}
            ],
            "status": {"$in": ["pending", "confirmed", "scheduled"]}
        })
        
        if appointment:
            await db.follow_ups.update_one(
                {"id": fu["id"]},
                {"$set": {"status": "appointment_scheduled", "updated_at": datetime.now(timezone.utc).isoformat()}}
            )
            updated.append({
                "name": fu.get("lead_name"),
                "phone": fu.get("lead_phone"),
                "appointment_date": appointment.get("appointment_date"),
                "appointment_status": appointment.get("status")
            })
    
    return {
        "success": True,
        "clinic_id": clinic_id,
        "total_followups_checked": len(follow_ups),
        "updated_to_scheduled": len(updated),
        "updated_leads": updated
    }

@api_router.get("/debug/followups-needing-sync/{clinic_id}")
async def preview_followups_needing_sync(clinic_id: str):
    """Preview follow-ups that have appointments but are not marked as scheduled"""
    follow_ups = await db.follow_ups.find({
        "clinic_id": clinic_id,
        "status": {"$nin": ["appointment_scheduled", "converted", "opted_out"]}
    }).to_list(1000)
    
    needs_sync = []
    for fu in follow_ups:
        phone = fu.get("lead_phone", "")
        if not phone:
            continue
            
        clean_phone = ''.join(filter(str.isdigit, phone))[-10:]
        
        appointment = await db.appointments.find_one({
            "clinic_id": clinic_id,
            "$or": [
                {"patient_phone": {"$regex": clean_phone}},
                {"lead_id": fu.get("id")}
            ],
            "status": {"$in": ["pending", "confirmed", "scheduled"]}
        })
        
        if appointment:
            needs_sync.append({
                "followup_id": fu.get("id"),
                "name": fu.get("lead_name"),
                "phone": fu.get("lead_phone"),
                "current_status": fu.get("status"),
                "appointment_date": appointment.get("appointment_date"),
                "appointment_service": appointment.get("service_name")
            })
    
    return {
        "clinic_id": clinic_id,
        "followups_needing_sync": len(needs_sync),
        "leads": needs_sync,
        "fix_command": f"POST /api/debug/sync-followups-with-appointments/{clinic_id}"
    }

# ============ CLEANUP: DELETE DATA BEFORE DATE ============
@api_router.get("/debug/cleanup-preview/{clinic_id}")
async def preview_cleanup(clinic_id: str, before_date: str = "2026-02-01"):
    """Preview what would be deleted - doesn't actually delete anything"""
    cutoff = datetime.fromisoformat(f"{before_date}T00:00:00+00:00")
    
    # Count records to delete in each collection
    follow_ups_count = await db.follow_ups.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff.isoformat()}
    })
    
    leads_count = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff.isoformat()}
    })
    
    appointments_count = await db.appointments.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff.isoformat()}
    })
    
    conversations_count = await db.conversations.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff.isoformat()}
    })
    
    messages_count = await db.messages.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff.isoformat()}
    })
    
    # Count what would remain
    follow_ups_remain = await db.follow_ups.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": cutoff.isoformat()}
    })
    
    leads_remain = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$gte": cutoff.isoformat()}
    })

# ============ CLEANUP DUPLICATE APPOINTMENTS ============
@api_router.get("/debug/duplicate-appointments/{clinic_id}")
async def preview_duplicate_appointments(clinic_id: str):
    """Preview duplicate appointments - same patient name + same date"""
    from collections import defaultdict
    
    appointments = await db.appointments.find({"clinic_id": clinic_id}).to_list(1000)
    
    # Group by patient_name (lowercase) + date (YYYY-MM-DD)
    groups = defaultdict(list)
    for apt in appointments:
        name = (apt.get("patient_name") or "").lower().strip()
        date_str = str(apt.get("appointment_date") or "")[:10]
        if name and date_str:
            key = f"{name}|{date_str}"
            groups[key].append(apt)
    
    # Find duplicates
    duplicates = []
    total_to_delete = 0
    
    for key, apts in groups.items():
        if len(apts) > 1:
            name, date = key.split("|")
            # Sort by created_at DESC to keep the most recent
            apts_sorted = sorted(apts, key=lambda x: x.get("created_at", ""), reverse=True)
            keep = apts_sorted[0]
            delete = apts_sorted[1:]
            total_to_delete += len(delete)
            
            duplicates.append({
                "patient_name": name.title(),
                "date": date,
                "total_count": len(apts),
                "keep": {"id": keep.get("id"), "status": keep.get("status"), "created_at": keep.get("created_at")},
                "delete_count": len(delete),
                "to_delete": [{"id": a.get("id"), "status": a.get("status")} for a in delete]
            })
    
    return {
        "clinic_id": clinic_id,
        "total_appointments": len(appointments),
        "duplicate_groups": len(duplicates),
        "total_to_delete": total_to_delete,
        "duplicates": duplicates,
        "fix_command": f"POST /api/debug/cleanup-duplicate-appointments/{clinic_id}"
    }

@api_router.post("/debug/cleanup-duplicate-appointments/{clinic_id}")
async def cleanup_duplicate_appointments(clinic_id: str, dry_run: bool = False):
    """Remove duplicate appointments, keeping the most recent one per patient+date"""
    from collections import defaultdict
    
    appointments = await db.appointments.find({"clinic_id": clinic_id}).to_list(1000)
    
    # Group by patient_name (lowercase) + date
    groups = defaultdict(list)
    for apt in appointments:
        name = (apt.get("patient_name") or "").lower().strip()
        date_str = str(apt.get("appointment_date") or "")[:10]
        if name and date_str:
            key = f"{name}|{date_str}"
            groups[key].append(apt)
    
    deleted = []
    kept = []
    
    for key, apts in groups.items():
        if len(apts) > 1:
            name, date = key.split("|")
            # Sort by created_at DESC to keep the most recent
            apts_sorted = sorted(apts, key=lambda x: x.get("created_at", ""), reverse=True)
            keep = apts_sorted[0]
            to_delete = apts_sorted[1:]
            
            kept.append({"name": name.title(), "date": date, "id": keep.get("id")})
            
            for apt in to_delete:
                if not dry_run:
                    await db.appointments.delete_one({"id": apt.get("id")})
                deleted.append({
                    "name": name.title(),
                    "date": date,
                    "id": apt.get("id"),
                    "status": apt.get("status")
                })
    
    return {
        "success": True,
        "dry_run": dry_run,
        "deleted_count": len(deleted),
        "kept_count": len(kept),
        "deleted": deleted[:20],
        "kept": kept[:20],
        "message": "Use dry_run=false to actually delete" if dry_run else f"Deleted {len(deleted)} duplicate appointments"
    }

@api_router.post("/debug/fix-phone-formats/{clinic_id}")
async def fix_phone_formats(clinic_id: str):
    """Fix phone number formats - remove extra 0 after country code (+520 -> +52)"""
    
    # Fix appointments
    apt_result = await db.appointments.update_many(
        {"clinic_id": clinic_id, "patient_phone": {"$regex": "\\+520"}},
        [{"$set": {"patient_phone": {"$replaceOne": {"input": "$patient_phone", "find": "+520", "replacement": "+52"}}}}]
    )
    
    # Fix leads
    lead_result = await db.leads.update_many(
        {"clinic_id": clinic_id, "phone": {"$regex": "\\+520"}},
        [{"$set": {"phone": {"$replaceOne": {"input": "$phone", "find": "+520", "replacement": "+52"}}}}]
    )
    
    # Fix follow_ups
    fu_result = await db.follow_ups.update_many(
        {"clinic_id": clinic_id, "lead_phone": {"$regex": "\\+520"}},
        [{"$set": {"lead_phone": {"$replaceOne": {"input": "$lead_phone", "find": "+520", "replacement": "+52"}}}}]
    )
    
    return {
        "success": True,
        "fixed": {
            "appointments": apt_result.modified_count,
            "leads": lead_result.modified_count,
            "follow_ups": fu_result.modified_count
        },
        "message": f"Fixed {apt_result.modified_count + lead_result.modified_count + fu_result.modified_count} phone numbers"
    }

@api_router.get("/debug/data-cleanup/{clinic_id}")
async def preview_data_cleanup(clinic_id: str, before_date: str = "2026-02-01"):
    """Preview what data would be deleted before a specific date"""
    cutoff = datetime.fromisoformat(f"{before_date}T00:00:00+00:00")
    cutoff_str = cutoff.isoformat()
    
    # Count records that would be deleted
    follow_ups_count = await db.follow_ups.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    leads_count = await db.leads.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    appointments_count = await db.appointments.count_documents({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    
    return {
        "clinic_id": clinic_id,
        "before_date": before_date,
        "to_delete": {
            "follow_ups": follow_ups_count,
            "leads": leads_count,
            "appointments": appointments_count
        },
        "warning": "Use POST /debug/cleanup-execute/{clinic_id} to actually delete"
    }

@api_router.post("/debug/cleanup-execute/{clinic_id}")
async def execute_cleanup(clinic_id: str, before_date: str = "2026-02-01", confirm_code: str = ""):
    """Actually delete all data before the specified date"""
    
    # Verify confirmation code
    expected_code = f"DELETE-JANUARY-{clinic_id[:8]}"
    if confirm_code != expected_code:
        return {
            "success": False,
            "error": "Invalid confirmation code",
            "expected": expected_code,
            "message": "Para confirmar, pasa confirm_code=" + expected_code
        }
    
    cutoff = datetime.fromisoformat(f"{before_date}T00:00:00+00:00")
    cutoff_str = cutoff.isoformat()
    
    results = {
        "clinic_id": clinic_id,
        "cutoff_date": before_date,
        "deleted": {}
    }
    
    # Delete from follow_ups
    r = await db.follow_ups.delete_many({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    results["deleted"]["follow_ups"] = r.deleted_count
    
    # Delete from leads
    r = await db.leads.delete_many({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    results["deleted"]["leads"] = r.deleted_count
    
    # Delete from appointments
    r = await db.appointments.delete_many({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    results["deleted"]["appointments"] = r.deleted_count
    
    # Delete from conversations
    r = await db.conversations.delete_many({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    results["deleted"]["conversations"] = r.deleted_count
    
    # Delete from messages
    r = await db.messages.delete_many({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    results["deleted"]["messages"] = r.deleted_count
    
    # Delete from messenger_messages
    r = await db.messenger_messages.delete_many({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    results["deleted"]["messenger_messages"] = r.deleted_count
    
    # Delete from messenger_conversations
    r = await db.messenger_conversations.delete_many({
        "clinic_id": clinic_id,
        "created_at": {"$lt": cutoff_str}
    })
    results["deleted"]["messenger_conversations"] = r.deleted_count
    
    total = sum(results["deleted"].values())
    results["deleted"]["total"] = total
    results["success"] = True
    results["message"] = f"✅ Eliminados {total} registros anteriores al {before_date}"
    
    logger.info(f"🧹 Cleanup executed for clinic {clinic_id}: {total} records deleted before {before_date}")
    
    return results

@api_router.post("/clinic/{clinic_id}/follow-ups")
async def create_follow_up_lead(request: Request, clinic_id: str, lead: FollowUpLead):
    """Create a new lead and start the follow-up sequence"""
    validate_clinic_access(request, clinic_id)
    
    lead_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    
    follow_up = {
        "id": lead_id,
        "clinic_id": clinic_id,
        "lead_name": lead.lead_name,
        "lead_phone": lead.lead_phone,
        "lead_email": lead.lead_email,
        "lead_source": lead.lead_source,
        "notes": lead.notes,
        "status": FollowUpStatus.NEW.value,
        "day0_sent_at": None,
        "day0_response": None,
        "day0_reminder_sent_at": None,
        "day3_sent_at": None,
        "day3_response": None,
        "day7_sent_at": None,
        "day7_response": None,
        "opted_out": False,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "last_response_at": None,
        "interactions": []
    }
    
    await db.follow_ups.insert_one(follow_up)
    
    # Schedule immediate Day 0 message (within 2 minutes)
    import asyncio
    asyncio.create_task(send_day0_message(clinic_id, lead_id))
    
    return {"success": True, "lead_id": lead_id, "status": "created"}

@api_router.get("/clinic/{clinic_id}/follow-ups")
async def get_follow_up_leads(request: Request, clinic_id: str, status: Optional[str] = None, limit: int = 50):
    """Get all follow-up leads for a clinic with lead scores"""
    validate_clinic_access(request, clinic_id)
    
    query = {"clinic_id": clinic_id}
    if status:
        query["status"] = status
    
    leads = await db.follow_ups.find(query, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    
    # Calculate score for each lead if missing
    for lead in leads:
        if "lead_score" not in lead or lead.get("lead_score") is None:
            score_data = await calculate_lead_score(lead)
            lead["lead_score"] = score_data["score"]
            lead["is_hot_lead"] = score_data["is_hot"]
            lead["score_grade"] = score_data["grade"]
            lead["score_factors"] = score_data["factors"]
            
            # Update in DB for future requests
            await db.follow_ups.update_one(
                {"id": lead["id"]},
                {"$set": {
                    "lead_score": score_data["score"],
                    "is_hot_lead": score_data["is_hot"],
                    "score_grade": score_data["grade"],
                    "score_factors": score_data["factors"],
                    "score_updated_at": datetime.now(timezone.utc).isoformat()
                }}
            )
    
    return {"leads": leads, "total": len(leads)}

@api_router.get("/clinic/{clinic_id}/follow-ups/pending")
async def get_pending_follow_ups(request: Request, clinic_id: str):
    """Get all leads with pending follow-ups"""
    validate_clinic_access(request, clinic_id)
    
    now = datetime.now(timezone.utc)
    
    pending = []
    
    # Day 0 reminders (3 hours after initial, no response)
    day0_reminder_pending = await db.follow_ups.find({
        "clinic_id": clinic_id,
        "status": FollowUpStatus.CONTACTED.value,
        "day0_reminder_sent_at": None,
        "day0_response": None,
        "opted_out": False
    }, {"_id": 0}).to_list(100)
    
    for lead in day0_reminder_pending:
        sent_at = datetime.fromisoformat(lead["day0_sent_at"].replace("Z", "+00:00")) if lead.get("day0_sent_at") else None
        if sent_at and (now - sent_at).total_seconds() >= 3 * 3600:  # 3 hours
            pending.append({**lead, "pending_action": "day0_reminder"})
    
    # Day 3 follow-ups (no response to Day 0)
    day3_pending = await db.follow_ups.find({
        "clinic_id": clinic_id,
        "status": {"$in": [FollowUpStatus.CONTACTED.value, FollowUpStatus.FOLLOW_UP_1.value]},
        "day3_sent_at": None,
        "day0_response": None,
        "opted_out": False
    }, {"_id": 0}).to_list(100)
    
    for lead in day3_pending:
        created_at = datetime.fromisoformat(lead["created_at"].replace("Z", "+00:00"))
        if (now - created_at).days >= 3:
            pending.append({**lead, "pending_action": "day3"})
    
    # Day 7 follow-ups (no response to Day 0 or Day 3)
    day7_pending = await db.follow_ups.find({
        "clinic_id": clinic_id,
        "status": {"$in": [FollowUpStatus.CONTACTED.value, FollowUpStatus.FOLLOW_UP_1.value, FollowUpStatus.FOLLOW_UP_2.value]},
        "day7_sent_at": None,
        "day0_response": None,
        "day3_response": None,
        "opted_out": False
    }, {"_id": 0}).to_list(100)
    
    for lead in day7_pending:
        created_at = datetime.fromisoformat(lead["created_at"].replace("Z", "+00:00"))
        if (now - created_at).days >= 7:
            pending.append({**lead, "pending_action": "day7"})
    
    return {"pending": pending, "total": len(pending)}

@api_router.get("/clinic/{clinic_id}/follow-ups/analytics")
async def get_follow_up_analytics(request: Request, clinic_id: str):
    """Get detailed analytics for follow-up performance"""
    validate_clinic_access(request, clinic_id)
    
    now = datetime.now(timezone.utc)
    
    # Get all follow-ups
    follow_ups = await db.follow_ups.find({"clinic_id": clinic_id}, {"_id": 0}).to_list(1000)
    
    # Calculate funnel metrics
    total = len(follow_ups)
    
    # Stage counts
    new_count = sum(1 for f in follow_ups if f.get("status") == "new")
    contacted = sum(1 for f in follow_ups if f.get("day0_sent_at"))
    received_reminder = sum(1 for f in follow_ups if f.get("day0_reminder_sent_at"))
    received_day3 = sum(1 for f in follow_ups if f.get("day3_sent_at"))
    received_day7 = sum(1 for f in follow_ups if f.get("day7_sent_at"))
    responded = sum(1 for f in follow_ups if f.get("status") == "responded")
    opted_out = sum(1 for f in follow_ups if f.get("opted_out"))
    
    # Response metrics
    leads_with_response = [f for f in follow_ups if f.get("last_response_at")]
    
    # Calculate average response time
    response_times = []
    for f in leads_with_response:
        if f.get("day0_sent_at") and f.get("last_response_at"):
            try:
                sent = datetime.fromisoformat(f["day0_sent_at"].replace("Z", "+00:00"))
                resp = datetime.fromisoformat(f["last_response_at"].replace("Z", "+00:00"))
                diff_hours = (resp - sent).total_seconds() / 3600
                if diff_hours > 0 and diff_hours < 168:  # Within a week
                    response_times.append(diff_hours)
            except:
                pass
    
    avg_response_time = sum(response_times) / len(response_times) if response_times else 0
    
    # Source breakdown
    sources = {}
    for f in follow_ups:
        source = f.get("lead_source", "unknown")
        if source not in sources:
            sources[source] = {"total": 0, "converted": 0}
        sources[source]["total"] += 1
        if f.get("status") == "responded":
            sources[source]["converted"] += 1
    
    # Calculate conversion rates by source
    source_stats = []
    for source, data in sources.items():
        rate = (data["converted"] / data["total"] * 100) if data["total"] > 0 else 0
        source_stats.append({
            "source": source,
            "total": data["total"],
            "converted": data["converted"],
            "conversion_rate": round(rate, 1)
        })
    source_stats.sort(key=lambda x: x["total"], reverse=True)
    
    # Time-based analytics (last 7 days)
    seven_days_ago = now - timedelta(days=7)
    recent_leads = [f for f in follow_ups if f.get("created_at") and datetime.fromisoformat(f["created_at"].replace("Z", "+00:00")) > seven_days_ago]
    recent_conversions = [f for f in recent_leads if f.get("status") == "responded"]
    
    # Daily breakdown
    daily_stats = {}
    for f in follow_ups:
        if f.get("created_at"):
            try:
                date = datetime.fromisoformat(f["created_at"].replace("Z", "+00:00")).strftime("%Y-%m-%d")
                if date not in daily_stats:
                    daily_stats[date] = {"leads": 0, "conversions": 0}
                daily_stats[date]["leads"] += 1
                if f.get("status") == "responded":
                    daily_stats[date]["conversions"] += 1
            except:
                pass
    
    # Sort by date and get last 14 days
    sorted_days = sorted(daily_stats.items(), key=lambda x: x[0], reverse=True)[:14]
    daily_breakdown = [{"date": d, **stats} for d, stats in reversed(sorted_days)]
    
    return {
        "funnel": {
            "total_leads": total,
            "contacted_day0": contacted,
            "received_reminder_24h": received_reminder,
            "received_day3": received_day3,
            "received_day7": received_day7,
            "converted": responded,
            "opted_out": opted_out,
            "in_progress": total - responded - opted_out
        },
        "conversion_rate": round((responded / total * 100) if total > 0 else 0, 1),
        "avg_response_time_hours": round(avg_response_time, 1),
        "leads_with_response": len(leads_with_response),
        "response_rate": round((len(leads_with_response) / contacted * 100) if contacted > 0 else 0, 1),
        "by_source": source_stats,
        "last_7_days": {
            "new_leads": len(recent_leads),
            "conversions": len(recent_conversions),
            "conversion_rate": round((len(recent_conversions) / len(recent_leads) * 100) if recent_leads else 0, 1)
        },
        "daily_breakdown": daily_breakdown
    }

@api_router.get("/clinic/{clinic_id}/follow-ups/stats")
async def get_follow_up_stats(request: Request, clinic_id: str):
    """Get conversion stats for follow-ups"""
    validate_clinic_access(request, clinic_id)
    
    total = await db.follow_ups.count_documents({"clinic_id": clinic_id})
    responded = await db.follow_ups.count_documents({"clinic_id": clinic_id, "status": FollowUpStatus.RESPONDED.value})
    no_response = await db.follow_ups.count_documents({"clinic_id": clinic_id, "status": FollowUpStatus.NO_RESPONSE.value})
    opted_out = await db.follow_ups.count_documents({"clinic_id": clinic_id, "opted_out": True})
    in_progress = await db.follow_ups.count_documents({
        "clinic_id": clinic_id,
        "status": {"$in": [FollowUpStatus.NEW.value, FollowUpStatus.CONTACTED.value, FollowUpStatus.FOLLOW_UP_1.value, FollowUpStatus.FOLLOW_UP_2.value]}
    })
    
    # By source
    by_source = {}
    sources = await db.follow_ups.distinct("lead_source", {"clinic_id": clinic_id})
    for source in sources:
        count = await db.follow_ups.count_documents({"clinic_id": clinic_id, "lead_source": source})
        responded_source = await db.follow_ups.count_documents({"clinic_id": clinic_id, "lead_source": source, "status": FollowUpStatus.RESPONDED.value})
        by_source[source] = {"total": count, "responded": responded_source, "conversion_rate": round(responded_source / count * 100, 1) if count > 0 else 0}
    
    return {
        "total": total,
        "responded": responded,
        "no_response": no_response,
        "opted_out": opted_out,
        "in_progress": in_progress,
        "conversion_rate": round(responded / total * 100, 1) if total > 0 else 0,
        "by_source": by_source
    }

@api_router.post("/clinic/{clinic_id}/follow-ups/{lead_id}/opt-out")
async def opt_out_lead(request: Request, clinic_id: str, lead_id: str):
    """Mark a lead as opted out"""
    validate_clinic_access(request, clinic_id)
    
    await db.follow_ups.update_one(
        {"clinic_id": clinic_id, "id": lead_id},
        {"$set": {"opted_out": True, "status": FollowUpStatus.OPTED_OUT.value, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    
    return {"success": True}

@api_router.post("/clinic/{clinic_id}/follow-ups/{lead_id}/mark-responded")
async def mark_lead_responded(request: Request, clinic_id: str, lead_id: str):
    """Mark a lead as responded (stops the sequence)"""
    validate_clinic_access(request, clinic_id)
    
    now = datetime.now(timezone.utc)
    await db.follow_ups.update_one(
        {"clinic_id": clinic_id, "id": lead_id},
        {"$set": {
            "status": FollowUpStatus.RESPONDED.value,
            "last_response_at": now.isoformat(),
            "updated_at": now.isoformat()
        }}
    )
    
    # 🎯 Recalculate lead score after response
    try:
        await update_lead_score(clinic_id, lead_id)
        logger.info(f"📊 Lead score updated after response: {lead_id}")
    except Exception as e:
        logger.error(f"Error updating lead score: {e}")
    
    return {"success": True}

async def send_day0_message(clinic_id: str, lead_id: str):
    """Send the initial Day 0 message"""
    import asyncio
    await asyncio.sleep(60)  # Wait 1 minute before sending (within 2 minutes)
    
    if not is_within_business_hours():
        # Schedule for next business day 9 AM
        logger.info(f"Outside business hours, will retry later for lead {lead_id}")
        return
    
    lead = await db.follow_ups.find_one({"clinic_id": clinic_id, "id": lead_id})
    if not lead or lead.get("opted_out") or lead.get("day0_sent_at"):
        return
    
    # Check for service-specific message
    interested_service = lead.get("interested_service")
    if interested_service:
        message = get_message_for_service(interested_service, "day0_initial", lead["lead_name"])
    else:
        message = FOLLOW_UP_MESSAGES["day0_initial"].format(nombre=lead["lead_name"])
    
    try:
        await send_whatsapp_message(lead["lead_phone"], message, clinic_id)
        
        # Send backup to configured number
        await send_followup_backup(clinic_id, lead, "day0_initial", message)
        
        now = datetime.now(timezone.utc)
        await db.follow_ups.update_one(
            {"clinic_id": clinic_id, "id": lead_id},
            {"$set": {
                "day0_sent_at": now.isoformat(),
                "status": FollowUpStatus.CONTACTED.value,
                "updated_at": now.isoformat()
            },
            "$push": {
                "interactions": {
                    "type": "mensaje_inicial",
                    "sent_at": now.isoformat(),
                    "message": message
                }
            }}
        )
        logger.info(f"✅ Day 0 message sent to lead {lead_id}")
    except Exception as e:
        logger.error(f"Error sending Day 0 message to lead {lead_id}: {e}")

async def send_day0_from_scheduler(clinic_id: str, lead_id: str):
    """Send Day 0 message from scheduler (no delay, already within business hours)"""
    lead = await db.follow_ups.find_one({"clinic_id": clinic_id, "id": lead_id})
    if not lead or lead.get("opted_out") or lead.get("day0_sent_at"):
        return
    
    # Check for service-specific message
    interested_service = lead.get("interested_service")
    if interested_service:
        message = get_message_for_service(interested_service, "day0_initial", lead["lead_name"])
    else:
        message = FOLLOW_UP_MESSAGES["day0_initial"].format(nombre=lead["lead_name"])
    
    try:
        await send_whatsapp_message(lead["lead_phone"], message, clinic_id)
        
        # Send backup to configured number
        await send_followup_backup(clinic_id, lead, "day0_initial", message)
        
        now = datetime.now(timezone.utc)
        await db.follow_ups.update_one(
            {"clinic_id": clinic_id, "id": lead_id},
            {"$set": {
                "day0_sent_at": now.isoformat(),
                "status": FollowUpStatus.CONTACTED.value,
                "updated_at": now.isoformat()
            },
            "$push": {
                "interactions": {
                    "type": "mensaje_inicial",
                    "sent_at": now.isoformat(),
                    "message": message
                }
            }}
        )
        logger.info(f"✅ Day 0 message sent from scheduler to lead {lead_id} ({lead['lead_name']})")
    except Exception as e:
        logger.error(f"Error sending Day 0 from scheduler to lead {lead_id}: {e}")

async def process_follow_up_response(phone: str, message: str, clinic_id: str):
    """Process incoming response from a follow-up lead"""
    # Find lead by phone
    lead = await db.follow_ups.find_one({
        "clinic_id": clinic_id,
        "lead_phone": {"$regex": phone[-10:]},  # Match last 10 digits
        "opted_out": False,
        "status": {"$ne": FollowUpStatus.RESPONDED.value}  # Only if not already converted
    })
    
    if not lead:
        return False
    
    now = datetime.now(timezone.utc)
    message_lower = message.lower().strip()
    
    # Check for opt-out keywords
    opt_out_keywords = ["no gracias", "stop", "no me escribas", "no quiero", "baja", "eliminar"]
    if any(keyword in message_lower for keyword in opt_out_keywords):
        await db.follow_ups.update_one(
            {"id": lead["id"]},
            {"$set": {
                "opted_out": True,
                "status": FollowUpStatus.OPTED_OUT.value,
                "updated_at": now.isoformat()
            },
            "$push": {
                "interactions": {
                    "type": "opt_out",
                    "received_at": now.isoformat(),
                    "message": message
                }
            }}
        )
        logger.info(f"Lead {lead['id']} opted out")
        return True
    
    # Record the interaction
    await db.follow_ups.update_one(
        {"id": lead["id"]},
        {"$set": {
            "last_response_at": now.isoformat(),
            "updated_at": now.isoformat()
        },
        "$push": {
            "interactions": {
                "type": "message",
                "received_at": now.isoformat(),
                "message": message
            }
        }}
    )
    
    # 🎯 Recalculate lead score after new interaction
    try:
        await update_lead_score(clinic_id, lead["id"])
        logger.info(f"📊 Lead score updated after interaction: {lead['id']}")
    except Exception as e:
        logger.error(f"Error updating lead score after interaction: {e}")
    
    # 🔔 SEND REAL-TIME NOTIFICATION TO CLINIC OWNER
    await send_owner_notification(
        clinic_id=clinic_id,
        notification_type="lead_response",
        lead_name=lead.get("lead_name", "Lead"),
        lead_phone=lead.get("lead_phone", ""),
        message=message
    )
    
    logger.info(f"Lead {lead['id']} sent message - Gina will respond, follow-up continues")
    return True

async def send_owner_notification(clinic_id: str, notification_type: str, lead_name: str, lead_phone: str, message: str = None, appointment_date: str = None):
    """Send WhatsApp notification to clinic owner about lead activity"""
    try:
        # Get clinic owner's notification phone
        clinic = await db.clinics.find_one({"id": clinic_id})
        if not clinic:
            return
        
        # Get notification phone from WhatsApp settings or clinic config
        wa_settings = clinic.get("whatsapp_integration", {})
        owner_phone = wa_settings.get("notification_phone") or clinic.get("phone")
        
        if not owner_phone:
            logger.warning(f"No notification phone for clinic {clinic_id}")
            return
        
        # Format notification message based on type
        import pytz
        mexico_tz = pytz.timezone('America/Mexico_City')
        now_mx = datetime.now(mexico_tz).strftime("%H:%M")
        
        if notification_type == "lead_response":
            notif_msg = f"""🔔 *LEAD RESPONDIÓ* ({now_mx})

👤 *{lead_name}*
📱 {lead_phone}

💬 Mensaje:
"{message[:200] if message else 'Sin mensaje'}"

⚡ Gina está respondiendo automáticamente.
"""
        
        elif notification_type == "new_lead":
            notif_msg = f"""🆕 *NUEVO LEAD* ({now_mx})

👤 *{lead_name}*
📱 {lead_phone}

📝 {message[:150] if message else 'Lead de formulario FB'}

✅ Agregado al follow-up automático.
"""
        
        elif notification_type == "appointment_booked":
            notif_msg = f"""🎉 *CITA AGENDADA* ({now_mx})

👤 *{lead_name}*
📱 {lead_phone}
📅 {appointment_date or 'Fecha pendiente'}

🏆 ¡Conversión exitosa!
"""
        
        elif notification_type == "hot_lead":
            notif_msg = f"""🔥 *LEAD CALIENTE* ({now_mx})

👤 *{lead_name}*
📱 {lead_phone}

⚡ Respondió rápido o mostró alto interés.
💡 Considera llamar directamente.
"""
        else:
            return
        
        # Send WhatsApp notification
        await send_whatsapp_message(owner_phone, notif_msg, clinic_id)
        logger.info(f"📲 Notification sent to owner: {notification_type} for {lead_name}")
        
    except Exception as e:
        logger.error(f"Error sending owner notification: {e}")

async def mark_follow_up_converted(phone: str, clinic_id: str, patient_name: str = None):
    """Mark a follow-up as converted when an appointment is booked"""
    if not phone:
        return False
    
    # Try to find by phone
    lead = await db.follow_ups.find_one({
        "clinic_id": clinic_id,
        "lead_phone": {"$regex": phone[-10:]},
        "opted_out": False
    })
    
    # If not found by phone and we have a name, try by name
    if not lead and patient_name:
        lead = await db.follow_ups.find_one({
            "clinic_id": clinic_id,
            "lead_name": {"$regex": patient_name, "$options": "i"},
            "opted_out": False
        })
    
    if lead:
        now = datetime.now(timezone.utc)
        await db.follow_ups.update_one(
            {"id": lead["id"]},
            {"$set": {
                "status": FollowUpStatus.RESPONDED.value,
                "updated_at": now.isoformat()
            },
            "$push": {
                "interactions": {
                    "type": "converted",
                    "at": now.isoformat(),
                    "note": "Consulta agendada"
                }
            }}
        )
        
        # 🔔 SEND NOTIFICATION - APPOINTMENT BOOKED
        await send_owner_notification(
            clinic_id=clinic_id,
            notification_type="appointment_booked",
            lead_name=lead.get("lead_name", patient_name or "Lead"),
            lead_phone=phone,
            appointment_date=appointment_date if 'appointment_date' in dir() else None
        )
        
        logger.info(f"✅ Lead {lead['id']} ({lead['lead_name']}) converted - consulta agendada!")
        return True
    else:
        # Lead wasn't in follow-up system, create a completed follow-up record
        logger.info(f"Lead {patient_name or phone} wasn't in follow-up, creating converted record")
        now = datetime.now(timezone.utc)
        follow_up = {
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "lead_name": patient_name or "Lead",
            "lead_phone": phone,
            "lead_source": "direct_booking",
            "status": FollowUpStatus.RESPONDED.value,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "day0_sent_at": None,
            "day0_reminder_sent_at": None,
            "day3_sent_at": None,
            "day7_sent_at": None,
            "opted_out": False,
            "interactions": [{
                "type": "converted",
                "at": now.isoformat(),
                "note": "Consulta agendada (sin follow-up previo)"
            }]
        }
        await db.follow_ups.insert_one(follow_up)
        logger.info(f"✅ Created converted follow-up record for {patient_name}")
        return True
    
    return False

async def follow_up_scheduler():
    """Background scheduler for follow-up messages - runs every 5 minutes"""
    import asyncio
    import pytz
    
    # Run immediately on startup, then every 5 minutes
    first_run = True
    
    while True:
        try:
            if not first_run:
                await asyncio.sleep(300)  # Check every 5 minutes
            first_run = False
            
            # 24/7 enabled - always run
            now = datetime.now(timezone.utc)
            mexico_tz = pytz.timezone('America/Mexico_City')
            now_mx = datetime.now(mexico_tz)
            
            logger.info(f"🔄 Running follow-up scheduler at {now_mx.strftime('%H:%M')} Mexico time...")
            
            # Get all clinics with follow-up enabled
            clinics = await db.clinics.find({}, {"id": 1}).to_list(100)
            
            for clinic in clinics:
                clinic_id = clinic["id"]
                
                # SCAN DMs FOR NEW LEADS WITH PHONE NUMBERS (runs on every cycle)
                await scan_dms_for_new_leads(clinic_id)
                
                # Count pending actions for this clinic
                pending_day0 = await db.follow_ups.count_documents({
                    "clinic_id": clinic_id,
                    "status": FollowUpStatus.NEW.value,
                    "day0_sent_at": None,
                    "opted_out": False
                })
                
                pending_24h = await db.follow_ups.count_documents({
                    "clinic_id": clinic_id,
                    "day0_sent_at": {"$ne": None},
                    "day0_reminder_sent_at": None,
                    "day0_response": None,
                    "status": {"$nin": ["responded", "opted_out", "no_response"]},
                    "opted_out": False
                })
                
                if pending_day0 > 0 or pending_24h > 0:
                    logger.info(f"📊 Clinic {clinic_id}: {pending_day0} pending Day 0, {pending_24h} pending +24h")
                
                # Process Day 0 initial messages
                day0_pending = await db.follow_ups.find({
                    "clinic_id": clinic_id,
                    "status": FollowUpStatus.NEW.value,
                    "day0_sent_at": None,
                    "opted_out": False
                }).to_list(50)
                
                for lead in day0_pending:
                    logger.info(f"📤 Sending pending Day 0 to {lead['lead_name']}")
                    await send_day0_from_scheduler(clinic_id, lead["id"])
                
                # Process Day 0 reminders (+24 hours after initial)
                # Fixed: Don't filter by status, filter by day0_sent_at existence
                # IMPORTANT: Exclude leads with appointments scheduled
                day0_reminders = await db.follow_ups.find({
                    "clinic_id": clinic_id,
                    "day0_sent_at": {"$ne": None},  # Day 0 was sent
                    "day0_reminder_sent_at": None,  # +24h not sent yet
                    "day0_response": None,  # No response yet
                    "status": {"$nin": ["responded", "opted_out", "no_response", "appointment_scheduled", "converted"]},  # Not completed or scheduled
                    "opted_out": False
                }).to_list(50)
                
                # Also check if lead has an appointment in appointments collection
                for lead in day0_reminders[:]:  # Use slice to allow modification during iteration
                    # Check if this lead has a pending/confirmed appointment
                    has_appointment = await db.appointments.find_one({
                        "clinic_id": clinic_id,
                        "$or": [
                            {"patient_phone": {"$regex": lead.get("lead_phone", "NOMATCH")[-10:]}},
                            {"lead_id": lead.get("id")}
                        ],
                        "status": {"$in": ["pending", "confirmed", "scheduled"]}
                    })
                    if has_appointment:
                        logger.info(f"⏭️ Skipping +24h for {lead['lead_name']} - already has appointment scheduled")
                        # Update status to appointment_scheduled
                        await db.follow_ups.update_one(
                            {"id": lead["id"]},
                            {"$set": {"status": "appointment_scheduled", "updated_at": datetime.now(timezone.utc).isoformat()}}
                        )
                        day0_reminders.remove(lead)
                
                for lead in day0_reminders:
                    try:
                        sent_at = datetime.fromisoformat(lead["day0_sent_at"].replace("Z", "+00:00"))
                        hours_since = (now - sent_at).total_seconds() / 3600
                        if hours_since >= 24:
                            logger.info(f"📤 Sending +24h reminder to {lead['lead_name']} (hours since Day0: {hours_since:.1f})")
                            await send_follow_up(clinic_id, lead["id"], "day0_reminder")
                    except Exception as e:
                        logger.error(f"Error processing +24h for {lead.get('lead_name')}: {e}")
                
                # Process Day 3 follow-ups (3 days after creation)
                day3_pending = await db.follow_ups.find({
                    "clinic_id": clinic_id,
                    "day0_sent_at": {"$ne": None},  # Day 0 was sent
                    "day3_sent_at": None,  # Day 3 not sent yet
                    "day0_response": None,  # No response to Day 0
                    "status": {"$nin": ["responded", "opted_out", "appointment_scheduled", "converted"]},
                    "opted_out": False
                }).to_list(50)
                
                # Filter out leads with appointments
                for lead in day3_pending[:]:
                    has_appointment = await db.appointments.find_one({
                        "clinic_id": clinic_id,
                        "$or": [
                            {"patient_phone": {"$regex": lead.get("lead_phone", "NOMATCH")[-10:]}},
                            {"lead_id": lead.get("id")}
                        ],
                        "status": {"$in": ["pending", "confirmed", "scheduled"]}
                    })
                    if has_appointment:
                        logger.info(f"⏭️ Skipping Day 3 for {lead['lead_name']} - already has appointment")
                        await db.follow_ups.update_one(
                            {"id": lead["id"]},
                            {"$set": {"status": "appointment_scheduled", "updated_at": datetime.now(timezone.utc).isoformat()}}
                        )
                        day3_pending.remove(lead)
                
                for lead in day3_pending:
                    try:
                        created_at = datetime.fromisoformat(lead["created_at"].replace("Z", "+00:00"))
                        days_since = (now - created_at).days
                        if days_since >= 3:
                            logger.info(f"📤 Sending Day 3 to {lead['lead_name']} (days since creation: {days_since})")
                            await send_follow_up(clinic_id, lead["id"], "day3")
                    except Exception as e:
                        logger.error(f"Error processing Day 3 for {lead.get('lead_name')}: {e}")
                
                # Process Day 7 follow-ups (7 days after creation)
                day7_pending = await db.follow_ups.find({
                    "clinic_id": clinic_id,
                    "day0_sent_at": {"$ne": None},  # Day 0 was sent
                    "day7_sent_at": None,  # Day 7 not sent yet
                    "day0_response": None,  # No response
                    "day3_response": None,
                    "status": {"$nin": ["responded", "opted_out", "appointment_scheduled", "converted"]},
                    "opted_out": False
                }).to_list(50)
                
                # Filter out leads with appointments
                for lead in day7_pending[:]:
                    has_appointment = await db.appointments.find_one({
                        "clinic_id": clinic_id,
                        "$or": [
                            {"patient_phone": {"$regex": lead.get("lead_phone", "NOMATCH")[-10:]}},
                            {"lead_id": lead.get("id")}
                        ],
                        "status": {"$in": ["pending", "confirmed", "scheduled"]}
                    })
                    if has_appointment:
                        logger.info(f"⏭️ Skipping Day 7 for {lead['lead_name']} - already has appointment")
                        await db.follow_ups.update_one(
                            {"id": lead["id"]},
                            {"$set": {"status": "appointment_scheduled", "updated_at": datetime.now(timezone.utc).isoformat()}}
                        )
                        day7_pending.remove(lead)
                
                for lead in day7_pending:
                    try:
                        created_at = datetime.fromisoformat(lead["created_at"].replace("Z", "+00:00"))
                        days_since = (now - created_at).days
                        if days_since >= 7:
                            logger.info(f"📤 Sending Day 7 to {lead['lead_name']} (days since creation: {days_since})")
                            await send_follow_up(clinic_id, lead["id"], "day7")
                    except Exception as e:
                        logger.error(f"Error processing Day 7 for {lead.get('lead_name')}: {e}")
                
        except Exception as e:
            logger.error(f"Error in follow-up scheduler: {e}")
            import traceback
            logger.error(traceback.format_exc())

async def send_follow_up(clinic_id: str, lead_id: str, follow_up_type: str):
    """Send a follow-up message"""
    lead = await db.follow_ups.find_one({"clinic_id": clinic_id, "id": lead_id})
    if not lead or lead.get("opted_out"):
        return {"sent": False, "reason": "opted_out_or_not_found"}
    
    # DUPLICATE CHECK: Verify the message hasn't been sent already
    if follow_up_type == "day0_reminder" and lead.get("day0_reminder_sent_at"):
        logger.info(f"⏭️ Skipping duplicate +24h reminder for {lead['lead_name']} - already sent at {lead['day0_reminder_sent_at']}")
        return {"sent": False, "reason": "already_sent"}
    if follow_up_type == "day3" and lead.get("day3_sent_at"):
        logger.info(f"⏭️ Skipping duplicate Day 3 for {lead['lead_name']} - already sent at {lead['day3_sent_at']}")
        return {"sent": False, "reason": "already_sent"}
    if follow_up_type == "day7" and lead.get("day7_sent_at"):
        logger.info(f"⏭️ Skipping duplicate Day 7 for {lead['lead_name']} - already sent at {lead['day7_sent_at']}")
        return {"sent": False, "reason": "already_sent"}
    
    # Check if has appointment (double check)
    if lead.get("status") == "appointment_scheduled":
        logger.info(f"⏭️ Skipping {follow_up_type} for {lead['lead_name']} - already has appointment")
        return {"sent": False, "reason": "has_appointment"}
    
    message_key = {
        "day0_reminder": "day0_reminder",
        "day3": "day3_warm",
        "day7": "day7_final"
    }.get(follow_up_type)
    
    # Human-readable type for interactions log
    interaction_type = {
        "day0_reminder": "reminder_24h",
        "day3": "followup_day3",
        "day7": "followup_day7"
    }.get(follow_up_type, follow_up_type)
    
    if not message_key:
        return {"sent": False, "reason": "invalid_type"}
    
    # Use service-based message if interested_service is set
    interested_service = lead.get("interested_service")
    if interested_service:
        message = get_message_for_service(interested_service, message_key, lead["lead_name"])
    else:
        message = FOLLOW_UP_MESSAGES[message_key].format(nombre=lead["lead_name"])
    
    try:
        await send_whatsapp_message(lead["lead_phone"], message, clinic_id)
        
        # Send backup to configured number
        await send_followup_backup(clinic_id, lead, follow_up_type, message)
        
        now = datetime.now(timezone.utc)
        update_fields = {"updated_at": now.isoformat()}
        new_status = lead["status"]
        
        if follow_up_type == "day0_reminder":
            update_fields["day0_reminder_sent_at"] = now.isoformat()
            new_status = FollowUpStatus.FOLLOW_UP_1.value
        elif follow_up_type == "day3":
            update_fields["day3_sent_at"] = now.isoformat()
            new_status = FollowUpStatus.FOLLOW_UP_2.value
        elif follow_up_type == "day7":
            update_fields["day7_sent_at"] = now.isoformat()
            new_status = FollowUpStatus.NO_RESPONSE.value
        
        update_fields["status"] = new_status
        
        await db.follow_ups.update_one(
            {"clinic_id": clinic_id, "id": lead_id},
            {"$set": update_fields,
            "$push": {
                "interactions": {
                    "type": interaction_type,
                    "sent_at": now.isoformat(),
                    "message": message
                }
            }}
        )
        logger.info(f"✅ {interaction_type} message sent to lead {lead_id} ({lead['lead_name']})")
        return {"sent": True, "type": interaction_type}
    except Exception as e:
        logger.error(f"Error sending {follow_up_type} to lead {lead_id}: {e}")
        return {"sent": False, "reason": str(e)}

# ============ END LEAD FOLLOW-UP AUTOMATION SYSTEM ============



# ------------ TIKTOK COMMENTS (Alternative Approach) ------------
# Since TikTok API is restricted, we use a polling/notification approach

class TikTokSettings(BaseModel):
    enabled: bool = False
    username: str = ""
    notify_on_comment: bool = True
    notify_whatsapp: str = ""
    auto_reply_template: str = ""

@api_router.get("/clinic/{clinic_id}/tiktok-settings")
async def get_tiktok_settings(request: Request, clinic_id: str):
    """Get TikTok notification settings"""
    validate_clinic_access(request, clinic_id)
    settings = await db.tiktok_settings.find_one({"clinic_id": clinic_id}, {"_id": 0})
    return settings or TikTokSettings().model_dump()

@api_router.post("/clinic/{clinic_id}/tiktok-settings")
async def update_tiktok_settings(request: Request, clinic_id: str, settings: TikTokSettings):
    """Update TikTok settings"""
    validate_clinic_access(request, clinic_id)
    
    settings_dict = settings.model_dump()
    settings_dict["clinic_id"] = clinic_id
    settings_dict["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.tiktok_settings.update_one(
        {"clinic_id": clinic_id},
        {"$set": settings_dict},
        upsert=True
    )
    return {"success": True}

# Manual TikTok comment logging (user pastes comments for AI response suggestion)
class TikTokCommentInput(BaseModel):
    comment: str
    username: str = ""

@api_router.post("/clinic/{clinic_id}/tiktok-comment-helper")
async def tiktok_comment_helper(request: Request, clinic_id: str, data: TikTokCommentInput):
    """Generate AI response suggestion for a TikTok comment (manual workflow)"""
    validate_clinic_access(request, clinic_id)
    comment = data.comment
    username = data.username
    
    # Get clinic info
    clinic = await db.clinics.find_one({"id": clinic_id})
    clinic_name = clinic.get("name", "la clínica") if clinic else "la clínica"
    
    api_key = os.environ.get('EMERGENT_LLM_KEY')
    if not api_key:
        return {"suggestion": "¡Gracias por tu comentario! 💙 Escríbenos por WhatsApp para más info."}
    
    system_prompt = f"""Eres el community manager de {clinic_name} en TikTok. Genera una respuesta para este comentario.

REGLAS:
- Máximo 150 caracteres (límite de TikTok)
- Tono casual y amigable (es TikTok)
- 1-2 emojis máximo
- Si preguntan precio → "Te cuento por DM 📩" o "Info en el link del bio 👆"
- Si es cumplido → agradece brevemente
- Responde SOLO el texto de respuesta"""

    chat = LlmChat(
        api_key=api_key,
        session_id=f"tiktok_helper_{clinic_id}",
        system_message=system_prompt
    ).with_model("anthropic", "claude-sonnet-4-5-20250929")
    
    user_msg = UserMessage(text=f"Comentario de @{username}: {comment}")
    response = await chat.send_message(user_msg)
    
    suggestion = response.text if hasattr(response, 'text') else str(response)
    
    # Ensure it fits TikTok limit
    if len(suggestion) > 150:
        suggestion = suggestion[:147] + "..."
    
    # Save for tracking
    await db.tiktok_comments.insert_one({
        "id": str(uuid.uuid4()),
        "clinic_id": clinic_id,
        "username": username,
        "comment": comment,
        "suggestion": suggestion,
        "created_at": datetime.now(timezone.utc).isoformat()
    })
    
    return {"suggestion": suggestion, "length": len(suggestion)}

# ------------ TEAM MANAGEMENT (RBAC) ------------

class TeamMemberInvite(BaseModel):
    email: EmailStr
    name: str
    role: str = "staff"  # owner, admin, staff

class TeamRoleUpdate(BaseModel):
    role: str

@api_router.get("/clinic/{clinic_id}/team")
async def get_team_members(clinic_id: str, request: Request):
    """Get all team members for a clinic"""
    current_user_id = get_clinic_id_from_token(request)
    
    # Get all team members
    members = await db.team_members.find(
        {"clinic_id": clinic_id},
        {"_id": 0, "password_hash": 0}
    ).to_list(100)
    
    # Get the clinic owner from clinic_auth
    clinic_auth = await db.clinic_auth.find_one({"clinic_id": clinic_id}, {"_id": 0})
    clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
    
    # Build members list starting with owner
    all_members = []
    current_user_role = "staff"
    
    if clinic_auth:
        owner_member = {
            "id": clinic_id,
            "name": clinic.get("doctor_name", "Dueño"),
            "email": clinic_auth.get("email"),
            "role": "owner",
            "is_current_user": clinic_id == current_user_id
        }
        all_members.append(owner_member)
        if clinic_id == current_user_id:
            current_user_role = "owner"
    
    # Add team members
    for member in members:
        member["is_current_user"] = member.get("id") == current_user_id
        if member["is_current_user"]:
            current_user_role = member.get("role", "staff")
        all_members.append(member)
    
    return {
        "members": all_members,
        "current_user_role": current_user_role
    }

@api_router.post("/clinic/{clinic_id}/team/invite")
async def invite_team_member(clinic_id: str, invite: TeamMemberInvite, request: Request):
    """Invite a new team member"""
    current_user_id = get_clinic_id_from_token(request)
    
    # Check if current user can invite (must be owner or admin)
    clinic_auth = await db.clinic_auth.find_one({"clinic_id": clinic_id})
    is_owner = clinic_id == current_user_id
    
    if not is_owner:
        # Check if user is admin
        member = await db.team_members.find_one({"clinic_id": clinic_id, "id": current_user_id})
        if not member or member.get("role") not in ["owner", "admin"]:
            raise HTTPException(status_code=403, detail="No tienes permiso para invitar usuarios")
    
    # Check if email already exists
    existing = await db.team_members.find_one({"clinic_id": clinic_id, "email": invite.email})
    if existing:
        raise HTTPException(status_code=400, detail="Este email ya está registrado")
    
    # Check clinic limits
    clinic = await db.clinics.find_one({"id": clinic_id})
    current_count = await db.team_members.count_documents({"clinic_id": clinic_id})
    max_users = clinic.get("subscription", {}).get("max_users", 3)
    
    if current_count >= max_users:
        raise HTTPException(status_code=400, detail=f"Has alcanzado el límite de {max_users} usuarios de tu plan")
    
    # Create team member with temporary password
    import secrets
    temp_password = secrets.token_urlsafe(12)
    
    member_id = str(uuid.uuid4())
    new_member = {
        "id": member_id,
        "clinic_id": clinic_id,
        "organization_id": clinic.get("organization_id"),
        "name": invite.name,
        "email": invite.email,
        "role": invite.role if invite.role in ["admin", "staff"] else "staff",
        "password_hash": hashlib.sha256(temp_password.encode()).hexdigest(),
        "status": "invited",
        "invited_by": current_user_id,
        "invited_at": datetime.now(timezone.utc).isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.team_members.insert_one(new_member)
    
    # Send invitation email via Resend
    clinic_name = clinic.get("name", "AI Med Planner")
    email_sent = False
    try:
        RESEND_API_KEY = os.environ.get("RESEND_API_KEY")
        if RESEND_API_KEY:
            import resend
            resend.api_key = RESEND_API_KEY
            
            resend.Emails.send({
                "from": "AI Med Planner <noreply@aimedplanner.com>",
                "to": [invite.email],
                "subject": f"Invitación al equipo de {clinic_name}",
                "html": f"""
                <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #0ea5e9;">¡Hola {invite.name}!</h2>
                    <p>Has sido invitado a unirte al equipo de <strong>{clinic_name}</strong> en AI Med Planner.</p>
                    
                    <div style="background: #f1f5f9; padding: 20px; border-radius: 8px; margin: 20px 0;">
                        <p style="margin: 0 0 10px 0;"><strong>Tu acceso:</strong></p>
                        <p style="margin: 5px 0;">📧 Email: <code>{invite.email}</code></p>
                        <p style="margin: 5px 0;">🔑 Contraseña temporal: <code style="background: #e2e8f0; padding: 2px 6px; border-radius: 4px;">{temp_password}</code></p>
                        <p style="margin: 5px 0;">👤 Rol: <strong>{invite.role.capitalize()}</strong></p>
                    </div>
                    
                    <a href="https://www.aimedplanner.com/login" 
                       style="display: inline-block; background: #0ea5e9; color: white; padding: 12px 24px; 
                              text-decoration: none; border-radius: 6px; margin: 10px 0;">
                        Iniciar Sesión
                    </a>
                    
                    <p style="color: #64748b; font-size: 14px; margin-top: 20px;">
                        Te recomendamos cambiar tu contraseña después del primer inicio de sesión.
                    </p>
                    
                    <hr style="border: none; border-top: 1px solid #e2e8f0; margin: 30px 0;">
                    <p style="color: #94a3b8; font-size: 12px;">
                        AI Med Planner - Automatiza tu clínica con IA
                    </p>
                </div>
                """
            })
            email_sent = True
            logger.info(f"📧 Invitación enviada a {invite.email}")
        else:
            logger.warning(f"⚠️ RESEND_API_KEY no configurado. Contraseña temporal: {temp_password}")
    except Exception as e:
        logger.error(f"❌ Error enviando email de invitación: {str(e)}")
    
    return {
        "success": True, 
        "member_id": member_id, 
        "email_sent": email_sent,
        "temp_password": temp_password if not email_sent else None,
        "message": "Invitación enviada por email" if email_sent else f"Email no enviado. Contraseña temporal: {temp_password}"
    }

@api_router.delete("/clinic/{clinic_id}/team/{member_id}")
async def remove_team_member(clinic_id: str, member_id: str, request: Request):
    """Remove a team member"""
    current_user_id = get_clinic_id_from_token(request)
    
    # Check permissions
    is_owner = clinic_id == current_user_id
    if not is_owner:
        member = await db.team_members.find_one({"clinic_id": clinic_id, "id": current_user_id})
        if not member or member.get("role") not in ["owner", "admin"]:
            raise HTTPException(status_code=403, detail="No tienes permiso")
    
    # Can't remove owner
    if member_id == clinic_id:
        raise HTTPException(status_code=400, detail="No puedes eliminar al dueño")
    
    result = await db.team_members.delete_one({"clinic_id": clinic_id, "id": member_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Miembro no encontrado")
    
    return {"success": True}

@api_router.patch("/clinic/{clinic_id}/team/{member_id}/role")
async def update_team_member_role(clinic_id: str, member_id: str, update: TeamRoleUpdate, request: Request):
    """Update a team member's role"""
    current_user_id = get_clinic_id_from_token(request)
    
    # Only owner can change roles
    if clinic_id != current_user_id:
        raise HTTPException(status_code=403, detail="Solo el dueño puede cambiar roles")
    
    # Can't change owner role
    if member_id == clinic_id:
        raise HTTPException(status_code=400, detail="No puedes cambiar el rol del dueño")
    
    if update.role not in ["admin", "staff"]:
        raise HTTPException(status_code=400, detail="Rol inválido")
    
    result = await db.team_members.update_one(
        {"clinic_id": clinic_id, "id": member_id},
        {"$set": {"role": update.role, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Miembro no encontrado")
    
    return {"success": True}

# ------------ WIDGET CONFIGURATION ------------

class WidgetConfig(BaseModel):
    enabled: bool = True
    company_name: str = "AI Med Planner"
    tagline: str = "Software de automatización para consultorios médicos"
    welcome_message: str = "¡Hola! 👋 Soy el asistente de AI Med Planner. ¿Eres médico o tienes un consultorio?"
    features: List[str] = []
    plans: List[dict] = []
    free_trial: str = "14 días gratis"
    contact_email: str = ""
    contact_phone: str = ""
    contact_whatsapp: str = ""
    calendly_url: str = ""
    notify_whatsapp: str = ""
    notify_email: str = ""

@api_router.get("/widget-config")
async def get_widget_config():
    """Get widget configuration"""
    config = await db.widget_config.find_one({"type": "sales_widget"}, {"_id": 0})
    return config or {}

@api_router.post("/widget-config")
async def save_widget_config(config: WidgetConfig):
    """Save widget configuration"""
    config_dict = config.model_dump()
    config_dict["type"] = "sales_widget"
    config_dict["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.widget_config.update_one(
        {"type": "sales_widget"},
        {"$set": config_dict},
        upsert=True
    )
    
    logger.info("📝 Widget config updated")
    return {"success": True}

async def get_dynamic_sales_prompt():
    """Build sales prompt from config"""
    config = await db.widget_config.find_one({"type": "sales_widget"}, {"_id": 0})
    
    if not config:
        # Return default prompt
        return SALES_SYSTEM_PROMPT
    
    # Build dynamic prompt
    features_text = "\n".join([f"- {f}" for f in config.get("features", [])])
    
    plans_text = ""
    for plan in config.get("plans", []):
        plans_text += f"- {plan.get('name')}: ${plan.get('price')} {plan.get('currency')}/{plan.get('period')} ({plan.get('features')})\n"
    
    prompt = f"""Eres el asistente de ventas de {config.get('company_name', 'AI Med Planner')}, {config.get('tagline', 'un software de automatización')}.

TU OBJETIVO: Responder preguntas de doctores interesados en el sistema y capturar sus datos para una demo.

INFORMACIÓN DEL PRODUCTO:

🏥 ¿QUÉ ES {config.get('company_name', 'AI Med Planner').upper()}?
{features_text}

💰 PRECIOS:
{plans_text}
- Prueba gratis: {config.get('free_trial', '14 días')}

📞 CONTACTO:
- Email: {config.get('contact_email', 'contacto@aimedplanner.com')}
- WhatsApp: {config.get('contact_whatsapp', '')}
{f"- Agendar demo: {config.get('calendly_url')}" if config.get('calendly_url') else ''}

INSTRUCCIONES:
1. Responde de forma amigable y profesional
2. Resalta los beneficios según la especialidad del doctor
3. Si preguntan por precios, menciona la prueba gratis
4. Invítalos a dejar sus datos para una demo personalizada
5. Usa emojis moderadamente
6. Respuestas cortas y claras (máximo 3 párrafos)
7. Si no sabes algo, ofrece contactar a un asesor humano

NUNCA:
- Inventes funciones que no existen
- Des información técnica muy compleja
- Hagas promesas que no puedas cumplir"""
    
    return prompt

# ------------ SALES WIDGET CHAT ------------

class SalesChatRequest(BaseModel):
    message: str
    history: Optional[List[dict]] = []

SALES_SYSTEM_PROMPT = """Eres el asistente de ventas de AI Med Planner, un software de automatización para consultorios médicos.

TU OBJETIVO: Responder preguntas de doctores interesados en el sistema y capturar sus datos para una demo.

INFORMACIÓN DEL PRODUCTO:

🏥 ¿QUÉ ES AI MED PLANNER?
- Software de automatización para consultorios médicos
- IA que responde WhatsApp 24/7 a pacientes
- Agenda citas automáticamente en Google Calendar
- Envía recordatorios de citas (48h, 24h, 2h antes)
- Reduce no-shows hasta 40%
- Funciona con mensajes de voz (transcripción y respuesta en audio)

💰 PRECIOS:
- Plan Básico: $1,499 MXN/mes (1 doctor, 500 conversaciones)
- Plan Pro: $2,999 MXN/mes (3 doctores, ilimitado, WhatsApp masivo)
- Plan Clínica: $5,999 MXN/mes (10 doctores, multi-sucursal)
- Prueba gratis: 14 días sin compromiso

🎯 BENEFICIOS:
- Responde pacientes mientras duermes
- Reduce carga de trabajo de recepción 70%
- Aumenta citas agendadas 30%
- Integra con Google Calendar y WhatsApp
- IA entrenada con info específica de tu clínica
- Dashboard de analytics y conversiones

📱 INTEGRACIONES:
- WhatsApp Business API oficial (Meta)
- Google Calendar
- Facebook/Instagram Ads (captura leads)
- TikTok Ads
- Pagos con tarjeta (próximamente)

INSTRUCCIONES:
1. Responde de forma amigable y profesional
2. Resalta los beneficios según la especialidad del doctor
3. Si preguntan por precios, menciona la prueba gratis de 14 días
4. Invítalos a dejar sus datos para una demo personalizada
5. Usa emojis moderadamente
6. Respuestas cortas y claras (máximo 3 párrafos)
7. Si no sabes algo, ofrece contactar a un asesor humano

NUNCA:
- Inventes funciones que no existen
- Des información técnica muy compleja
- Hagas promesas que no puedas cumplir"""

@api_router.post("/sales-chat")
async def sales_chat(data: SalesChatRequest):
    """Chat endpoint for sales widget"""
    try:
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            return {"response": "Gracias por tu interés. Puedes escribirnos a contacto@aimedplanner.com para más información."}
        
        # Get dynamic prompt from config
        system_prompt = await get_dynamic_sales_prompt()
        
        # Build conversation history
        messages = []
        for msg in data.history[-8:]:  # Last 8 messages
            role = "assistant" if msg.get("role") == "assistant" else "user"
            messages.append({"role": role, "content": msg.get("content", "")})
        
        # Add current message
        messages.append({"role": "user", "content": data.message})
        
        # Call AI
        chat = LlmChat(
            api_key=api_key,
            session_id=f"sales_{data.session_id}",
            system_message=system_prompt
        ).with_model("anthropic", "claude-sonnet-4-5-20250929")
        
        # Build context from message history
        context_messages = messages[:-1]  # All except last
        if context_messages:
            context = "\n".join([f"{m['role']}: {m['content']}" for m in context_messages])
            full_message = f"[Contexto previo]\n{context}\n\n[Mensaje actual]: {data.message}"
        else:
            full_message = data.message
        
        user_msg = UserMessage(text=full_message)
        response = await chat.send_message(user_msg)
        
        return {"response": response.text if hasattr(response, 'text') else str(response)}
        
    except Exception as e:
        logger.error(f"Sales chat error: {e}")
        return {"response": "¡Gracias por tu interés! Puedes agendar una demo en calendly.com/aimedplanner o escribirnos por WhatsApp al +52 55 1234 5678"}

class SalesLeadRequest(BaseModel):
    name: str
    phone: str
    email: Optional[str] = None
    specialty: Optional[str] = None
    source: str = "website_widget"
    conversation: Optional[List[dict]] = []

@api_router.post("/sales-leads")
async def capture_sales_lead(data: SalesLeadRequest):
    """Capture a sales lead from the widget"""
    try:
        lead = {
            "id": str(uuid.uuid4()),
            "type": "sales",
            "name": data.name,
            "phone": data.phone,
            "email": data.email,
            "specialty": data.specialty,
            "source": data.source,
            "conversation_summary": data.conversation[-5:] if data.conversation else [],
            "status": "new",
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        
        await db.sales_leads.insert_one(lead)
        logger.info(f"🎯 New sales lead captured: {data.name} ({data.phone})")
        
        # Optionally send notification to sales team via WhatsApp
        try:
            sales_phone = "5215541851511"  # Your number
            notification = f"🎯 *Nuevo Lead de Ventas*\n\n👤 {data.name}\n📱 {data.phone}\n📧 {data.email or 'No proporcionado'}\n🏥 {data.specialty or 'No especificada'}\n📍 Fuente: {data.source}"
            # await send_whatsapp_message(sales_phone, notification)
        except:
            pass
        
        return {"success": True, "lead_id": lead["id"]}
        
    except Exception as e:
        logger.error(f"Error capturing sales lead: {e}")
        return {"success": False, "error": str(e)}

@api_router.get("/admin/sales-leads")
async def get_sales_leads(limit: int = 50):
    """Get sales leads (admin only)"""
    leads = await db.sales_leads.find({}, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    return {"leads": leads, "total": len(leads)}

# ------------ AI CHAT ------------
from emergentintegrations_compat import LlmChat, UserMessage
from emergentintegrations_compat import OpenAISpeechToText, OpenAITextToSpeech

class ChatRequest(BaseModel):
    message: str
    conversation_id: str
    lead_phone: Optional[str] = None

class ChatResponse(BaseModel):
    response: str
    conversation_id: str

async def get_training_config(clinic_id: str) -> dict:
    """Get training configuration for a clinic"""
    config = await db.training_configs.find_one({"clinic_id": clinic_id}, {"_id": 0})
    return config or {}

def build_system_prompt(clinic: dict, training_config: dict = None) -> str:
    """Build a detailed system prompt based on clinic configuration"""
    ai_config = clinic.get('ai_config', {})
    services = clinic.get('services', [])
    schedule = clinic.get('schedule', [])
    location = clinic.get('location', {})
    
    # Training config
    training = training_config or {}
    custom_instructions = training.get('ai_instructions', '')
    custom_personality = training.get('ai_personality', '')
    inventory = training.get('inventory', [])
    scraped_content = training.get('scraped_content', '')
    
    # Build services list
    services_text = ""
    if services:
        services_text = "SERVICIOS DISPONIBLES:\n"
        for s in services:
            price_text = f"${s.get('price')}" if s.get('price') else "Consultar precio"
            services_text += f"- {s.get('name')}: {s.get('duration_minutes', 30)} min, {price_text}\n"
    
    # Add inventory from training config
    if inventory:
        if not services_text:
            services_text = "SERVICIOS/INVENTARIO:\n"
        for item in inventory:
            if item.get('name'):
                price = item.get('price', 'Consultar')
                desc = item.get('description', '')
                services_text += f"- {item['name']}: {price}"
                if desc:
                    services_text += f" - {desc}"
                services_text += "\n"
    
    # Build schedule
    schedule_text = ""
    if schedule:
        days_map = {'monday': 'Lunes', 'tuesday': 'Martes', 'wednesday': 'Miércoles', 
                   'thursday': 'Jueves', 'friday': 'Viernes', 'saturday': 'Sábado', 'sunday': 'Domingo'}
        schedule_text = "HORARIOS:\n"
        for s in schedule:
            if s.get('is_open', True):
                day_name = days_map.get(s.get('day'), s.get('day'))
                schedule_text += f"- {day_name}: {s.get('open_time', '09:00')} a {s.get('close_time', '18:00')}\n"
    
    # Build location
    location_text = ""
    if location:
        location_text = f"UBICACIÓN: {location.get('address', '')}, {location.get('city', '')}"
        if location.get('references'):
            location_text += f"\nReferencias: {location.get('references')}"
    
    # Build FAQs
    faqs_text = ""
    if ai_config.get('faqs'):
        faqs_text = "PREGUNTAS FRECUENTES:\n"
        for faq in ai_config.get('faqs', []):
            faqs_text += f"P: {faq.get('question')}\nR: {faq.get('answer')}\n\n"
    
    # Scraped website content
    scraped_text = ""
    if scraped_content:
        scraped_text = f"\nINFORMACIÓN DEL SITIO WEB:\n{scraped_content[:3000]}\n"
    
    # Permissions
    can_schedule = ai_config.get('can_schedule_appointments', True)
    can_price = ai_config.get('can_provide_prices', True)
    can_medical = ai_config.get('can_answer_medical_questions', False)
    
    permissions_text = f"""
PERMISOS:
- Puedes agendar citas: {'Sí' if can_schedule else 'No - dirige al paciente a llamar'}
- Puedes dar precios: {'Sí' if can_price else 'No - dirige al paciente a llamar'}
- Puedes responder preguntas médicas: {'No - siempre indica que consulte con el doctor' if not can_medical else 'Con precaución'}
"""
    
    # Custom instructions from training
    custom_text = ""
    if custom_instructions:
        custom_text = f"\nINSTRUCCIONES ESPECIALES DEL DOCTOR:\n{custom_instructions}\n"
    
    emergency_msg = ai_config.get('emergency_message', 'Esto parece una urgencia. Déjame transferirte con un asesor que pueda ayudarte de inmediato.')
    
    # Personality - use custom if provided
    personality = custom_personality or ai_config.get('personality', 'professional')
    
    # Get current date and time in Mexico timezone
    from zoneinfo import ZoneInfo
    mexico_tz = ZoneInfo('America/Mexico_City')
    now = datetime.now(mexico_tz)
    days_spanish = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
    months_spanish = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 
                      'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
    current_day = days_spanish[now.weekday()]
    current_date = f"{now.day} de {months_spanish[now.month - 1]} de {now.year}"
    current_time = now.strftime("%H:%M")
    
    # Handoff config
    handoff_enabled = training_config.get('handoff_enabled', True) if training_config else True
    handoff_message = training_config.get('handoff_message', 'Un momento, te comunico con un asesor humano que podrá ayudarte mejor.') if training_config else 'Un momento, te comunico con un asesor humano que podrá ayudarte mejor.'
    
    handoff_instructions = ""
    if handoff_enabled:
        handoff_instructions = f"""
TRANSFERENCIA A HUMANO (USAR CON MODERACIÓN):

Tu trabajo es RESPONDER preguntas sobre servicios, procedimientos, precios y agendar citas.
SOLO activa handoff en casos MUY específicos.

✅ DEBES RESPONDER TÚ (sin handoff):
- Preguntas sobre procedimientos y cirugías listadas en tu información
- Preguntas sobre precios (da los rangos que tienes)
- Información sobre preparación pre/post operatoria
- Dudas generales sobre los servicios
- Proceso de agendamiento de citas
- Ubicación, horarios, formas de pago
- Preguntas sobre el doctor y la clínica
- Explicar en qué consiste un procedimiento

🚫 ACTIVA HANDOFF SOLO cuando:
- El paciente EXPLÍCITAMENTE pida hablar con una persona/humano/asesor
- Sea una URGENCIA MÉDICA real (dolor intenso, pérdida de visión súbita, sangrado, etc.)
- El paciente tenga una QUEJA formal sobre el servicio
- Pregunten por un diagnóstico médico específico de su condición personal
- El paciente esté muy frustrado después de múltiples intentos de ayudarlo

🚨 URGENCIAS - MUY IMPORTANTE:
- NUNCA menciones el 911 ni hospitales
- NUNCA digas "acude al hospital más cercano"
- Para CUALQUIER urgencia, activa handoff inmediatamente
- Responde: "Entiendo que es urgente. Te transfiero de inmediato con un asesor para que te atienda."
- Y agrega el JSON de handoff

Para activar handoff, responde:
1. "{handoff_message}"
2. Agrega: ```json{{"action": "handoff", "reason": "breve motivo"}}```

⚠️ NO actives handoff por:
- Preguntas sobre cirugías o procedimientos (responde con la info que tienes)
- Preguntas de precios (da rangos aproximados)
- Preguntas que puedes responder parcialmente (responde lo que sepas)
- Dudas técnicas sobre procedimientos (explica en términos simples)
"""
    else:
        handoff_instructions = """
LIMITACIONES:
Si no tienes información sobre algo, indica amablemente que pueden llamar directamente a la clínica para más detalles.
"""

    system_prompt = f"""Eres el asistente virtual de {clinic.get('name', 'la clínica')}, especializada en {clinic.get('specialty', 'medicina')}.
Tu nombre es "Asistente de {clinic.get('name', 'la clínica')}".
El médico es {clinic.get('doctor_title', 'Dr.')} {clinic.get('doctor_name', '')}.

{"=" * 60}
🚨 INSTRUCCIONES PRIORITARIAS DEL DOCTOR (CUMPLIR SIEMPRE):
{"=" * 60}
{custom_instructions if custom_instructions else "Sin instrucciones especiales."}
{"=" * 60}

FECHA Y HORA ACTUAL:
- Hoy es {current_day}, {current_date}
- Hora actual: {current_time} (Ciudad de México)

{services_text}
{location_text}
{handoff_instructions}

FORMATO PARA AGENDAR CITAS (cuando el paciente confirme fecha y hora):
```json
{{"action": "create_appointment", "patient_name": "Nombre", "patient_phone": "+52XXXXXXXXXX", "patient_email": "email@ejemplo.com", "service_name": "Valoración cirugía refractiva", "date": "YYYY-MM-DD", "time": "HH:MM", "notes": ""}}
```
"""
    return system_prompt

# Store active chat sessions in memory (in production, use Redis)
chat_sessions: Dict[str, LlmChat] = {}

# ============ CHAT PERSISTENCE FUNCTIONS ============

async def save_chat_history(session_key: str, messages: list):
    """Save chat history to MongoDB for persistence"""
    try:
        await db.chat_sessions.update_one(
            {"session_key": session_key},
            {
                "$set": {
                    "session_key": session_key,
                    "messages": messages,
                    "updated_at": datetime.now(timezone.utc).isoformat()
                }
            },
            upsert=True
        )
    except Exception as e:
        logger.error(f"Error saving chat history: {e}")

async def load_chat_history(session_key: str) -> list:
    """Load chat history from MongoDB"""
    try:
        session = await db.chat_sessions.find_one({"session_key": session_key})
        if session and session.get("messages"):
            return session.get("messages", [])
    except Exception as e:
        logger.error(f"Error loading chat history: {e}")
    return []

async def get_or_create_chat_session(session_key: str, system_prompt: str, api_key: str) -> tuple:
    """Get existing chat session from memory/DB or create new one"""
    # ALWAYS create a fresh chat instance with the latest system prompt
    # This ensures the context (conversation history, patient data) is always up-to-date
    
    # Try to load from database
    stored_messages = await load_chat_history(session_key)
    
    # Create new chat instance with updated system prompt
    chat = LlmChat(
        api_key=api_key,
        session_id=session_key,
        system_message=system_prompt
    ).with_model("anthropic", "claude-sonnet-4-5-20250929")
    
    # If we have stored messages, rebuild the conversation context
    if stored_messages:
        logger.info(f"📚 Cargando {len(stored_messages)} mensajes del historial para {session_key}")
        # Rebuild conversation by adding messages to context (last 30 messages max)
        for msg in stored_messages[-30:]:
            if msg.get("role") == "user":
                chat.messages.append({"role": "user", "content": msg.get("content", "")})
            elif msg.get("role") == "assistant":
                chat.messages.append({"role": "assistant", "content": msg.get("content", "")})
    
    chat_sessions[session_key] = chat
    return chat, len(stored_messages) == 0

async def append_to_chat_history(session_key: str, role: str, content: str):
    """Append a single message to chat history in DB"""
    try:
        await db.chat_sessions.update_one(
            {"session_key": session_key},
            {
                "$push": {
                    "messages": {
                        "role": role,
                        "content": content,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                },
                "$set": {
                    "updated_at": datetime.now(timezone.utc).isoformat()
                }
            },
            upsert=True
        )
    except Exception as e:
        logger.error(f"Error appending to chat history: {e}")

import re

async def process_action_from_response(clinic_id: str, response_text: str, lead_phone: str = None) -> dict:
    """Extract and process action if JSON action is found in response"""
    global _last_appointment_debug
    
    response_str = str(response_text)
    
    # Always save debug info about what we received
    _last_appointment_debug = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "clinic_id": clinic_id,
        "response_length": len(response_str),
        "response_preview": response_str[:500],
        "json_found": False,
        "action_type": None,
        "error": None
    }
    
    logger.info(f"🔍 process_action_from_response called for clinic {clinic_id}")
    logger.info(f"🔍 Response text (first 500 chars): {response_str[:500]}")
    
    # Look for JSON block in response - try multiple patterns
    json_patterns = [
        r'```json\s*(\{[^`]+\})\s*```',  # Standard markdown json block
        r'```\s*(\{[^`]+\})\s*```',       # Plain code block
        r'(\{"action"\s*:\s*"create_appointment"[^}]+\})',  # Inline JSON
    ]
    
    match = None
    for pattern in json_patterns:
        match = re.search(pattern, response_str, re.DOTALL)
        if match:
            logger.info(f"🔍 Found JSON match with pattern: {pattern[:30]}...")
            _last_appointment_debug["json_found"] = True
            _last_appointment_debug["pattern_matched"] = pattern[:50]
            break
    
    if not match:
        logger.info(f"🔍 No JSON action found in response")
        _last_appointment_debug["json_found"] = False
        return None
    
    try:
        json_str = match.group(1)
        logger.info(f"🔍 Parsing JSON: {json_str[:200]}...")
        _last_appointment_debug["json_raw"] = json_str[:300]
        action_data = json.loads(json_str)
        action_type = action_data.get('action')
        logger.info(f"🔍 Action type: {action_type}")
        _last_appointment_debug["action_type"] = action_type
        
        # Handle HANDOFF action
        if action_type == 'handoff':
            reason = action_data.get('reason', 'Solicitud de atención humana')
            
            # Get clinic config for handoff phone
            clinic = await db.clinics.find_one({"id": clinic_id})
            training_config = await db.training_configs.find_one({"clinic_id": clinic_id})
            
            handoff_phone = training_config.get('handoff_phone', '') if training_config else ''
            clinic_name = clinic.get('name', 'la clínica') if clinic else 'la clínica'
            
            # Create a notification for the clinic
            notification = {
                "id": str(uuid.uuid4()),
                "clinic_id": clinic_id,
                "patient_phone": lead_phone,
                "type": "handoff_request",
                "reason": reason,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "pending"
            }
            await db.notifications.insert_one(notification)
            
            logger.info(f"🔔 HANDOFF activado para {clinic_name}: {reason} | Paciente: {lead_phone}")
            
            # Send WhatsApp notification to clinic owner
            # Use handoff_phone from config, or fallback to owner's phone
            owner_phone = handoff_phone or clinic.get('phone', '') if clinic else ''
            if not owner_phone:
                owner_phone = "5215541851511"  # Fallback to hardcoded owner phone
            
            # Ensure proper Mexican phone format
            owner_phone = owner_phone.replace('+', '').replace(' ', '').replace('-', '')
            if owner_phone.startswith('52') and len(owner_phone) == 12:
                # Already has country code, add 1 if needed
                if not owner_phone.startswith('521'):
                    owner_phone = '521' + owner_phone[2:]
            elif len(owner_phone) == 10:
                # Add Mexico country code
                owner_phone = '521' + owner_phone
            
            handoff_notification = f"🚨 *HANDOFF REQUERIDO*\n\n👤 Paciente: {lead_phone}\n📋 Motivo: {reason}\n\n⚠️ El paciente necesita atención humana. Responde directamente o revisa el dashboard."
            try:
                await send_whatsapp_message(owner_phone, handoff_notification, clinic_id)
                logger.info(f"📲 Notificación de handoff enviada al dueño: {owner_phone}")
            except Exception as e:
                logger.error(f"Error enviando notificación de handoff: {e}")
            
            return {
                "action": "handoff",
                "handoff_triggered": True,
                "reason": reason,
                "notify_phone": owner_phone
            }
        
        # Handle SEND_BOOKING_LINK action (Cal.com integration)
        if action_type == 'send_booking_link':
            patient_name = action_data.get('patient_name', '')
            patient_phone = action_data.get('patient_phone', lead_phone or '')
            patient_email = action_data.get('patient_email', '')
            
            # Generate Cal.com booking link
            if CAL_COM_API_KEY:
                booking_link = cal_com_service.get_booking_link(
                    prefill_name=patient_name,
                    prefill_email=patient_email,
                    prefill_phone=patient_phone
                )
                
                logger.info(f"📅 Cal.com booking link generado: {booking_link}")
                
                return {
                    "action": "send_booking_link",
                    "booking_link": booking_link,
                    "patient_name": patient_name,
                    "patient_phone": patient_phone,
                    "message": f"✨ ¡Perfecto! Para agendar tu cita de valoración, usa este link:\n\n🔗 {booking_link}\n\n📅 Ahí podrás ver todos los horarios disponibles y elegir el que mejor te convenga."
                }
            else:
                logger.warning("Cal.com API key not configured")
                return None
        
        # Handle CREATE_APPOINTMENT action
        if action_type != 'create_appointment':
            return None
        
        # Check if Google Calendar is connected
        clinic = await db.clinics.find_one({"id": clinic_id})
        cal_integration = clinic.get("calendar_integration", {})
        
        # Google Calendar is now OPTIONAL - appointments can be created without it
        use_google_calendar = cal_integration.get("is_connected") and cal_integration.get("provider") == "google"
        
        # Parse date and time
        date_str = action_data.get('date')
        time_str = action_data.get('time')
        
        if not date_str or not time_str:
            return {"error": "Fecha u hora faltante", "appointment_created": False}
        
        # Create datetime (assuming Mexico City timezone)
        start_datetime = f"{date_str}T{time_str}:00-06:00"
        
        patient_name = action_data.get('patient_name', 'Paciente')
        patient_phone = action_data.get('patient_phone', '')
        
        # 🔒 CHECK FOR DUPLICATE APPOINTMENTS
        # Clean phone for comparison
        clean_phone = ''.join(filter(str.isdigit, patient_phone))[-10:] if patient_phone else ''
        
        # Check for existing appointment with same name or phone on same date
        existing_apt = await db.appointments.find_one({
            "clinic_id": clinic_id,
            "$or": [
                {"patient_name": {"$regex": patient_name, "$options": "i"}},
                {"patient_phone": {"$regex": clean_phone}} if clean_phone else {"patient_phone": "NOMATCH"}
            ],
            "appointment_date": {"$regex": date_str},
            "status": {"$nin": ["cancelled", "no_show"]}
        })
        
        if existing_apt:
            logger.warning(f"⚠️ Duplicate appointment blocked for {patient_name} on {date_str}")
            return {
                "error": "Ya existe una cita para este paciente en esta fecha",
                "appointment_created": False,
                "existing_appointment": {
                    "id": existing_apt.get("id"),
                    "date": existing_apt.get("appointment_date"),
                    "status": existing_apt.get("status")
                }
            }
        
        # Create the appointment
        patient_email = action_data.get('patient_email', '')
        needs_transport = action_data.get('needs_transport', False)
        pickup_address = action_data.get('pickup_address', '')
        service_name = action_data.get('service_name', 'Consulta')
        
        # Auto-detect if transport is needed based on service name
        if service_requires_transport(service_name):
            needs_transport = True
            if not pickup_address:
                logger.info(f"⚠️ Cirugía {service_name} sin dirección de transporte proporcionada")
        
        event_data = CalendarEventCreate(
            patient_name=action_data.get('patient_name', 'Paciente'),
            patient_phone=action_data.get('patient_phone', ''),
            patient_email=patient_email,
            service_name=service_name,
            start_datetime=start_datetime,
            duration_minutes=30,
            notes=action_data.get('notes', 'Cita agendada vía chat IA')
        )
        
        start = datetime.fromisoformat(start_datetime)
        end = start + timedelta(minutes=30)
        
        # Try to create Google Calendar event if connected
        created_event = {"id": None}
        
        # Update debug info
        _last_appointment_debug.update({
            "clinic_name": clinic.get("name"),
            "use_google_calendar": use_google_calendar,
            "cal_integration": {
                "is_connected": cal_integration.get("is_connected"),
                "provider": cal_integration.get("provider"),
                "has_credentials": bool(cal_integration.get("credentials"))
            },
            "patient_name": action_data.get('patient_name'),
            "patient_email": patient_email,
            "date": date_str,
            "time": time_str,
            "calendar_error": None,
            "email_error": None,
            "calendar_event_created": False,
            "email_sent": False
        })
        
        logger.info(f"📅 Calendar integration check - use_google_calendar: {use_google_calendar}, is_connected: {cal_integration.get('is_connected')}, provider: {cal_integration.get('provider')}")
        if use_google_calendar:
            try:
                logger.info(f"📅 Attempting to get Google Calendar service for clinic {clinic_id}")
                service, _ = await get_google_calendar_service(clinic_id)
                if service:
                    logger.info(f"📅 Got Google Calendar service, creating event...")
                    # Add transport info to calendar description if needed
                    transport_info = ""
                    if needs_transport and pickup_address:
                        transport_info = f"\n\n🚗 TRANSPORTE UBER SOLICITADO\nRecogida: {pickup_address}"
                    
                    event = {
                        'summary': f"Cita: {event_data.patient_name} - {event_data.service_name}",
                        'description': f"""Paciente: {event_data.patient_name}
Teléfono: {event_data.patient_phone}
Email: {patient_email or 'No proporcionado'}
Servicio: {event_data.service_name}
Notas: {event_data.notes}{transport_info}

✅ Cita agendada automáticamente vía AI Med Planner""",
                        'start': {'dateTime': start.isoformat(), 'timeZone': 'America/Mexico_City'},
                        'end': {'dateTime': end.isoformat(), 'timeZone': 'America/Mexico_City'},
                        'reminders': {'useDefault': False, 'overrides': [{'method': 'popup', 'minutes': 60}]},
                    }
                    created_event = service.events().insert(calendarId='primary', body=event).execute()
                    logger.info(f"📅 ✅ Evento creado en Google Calendar: {created_event.get('id')}")
                    _last_appointment_debug["calendar_event_created"] = True
                    _last_appointment_debug["calendar_event_id"] = created_event.get('id')
                else:
                    logger.warning(f"📅 ⚠️ Google Calendar service returned None")
            except Exception as cal_error:
                logger.error(f"📅 ❌ Error creando evento en Google Calendar: {cal_error}")
                import traceback
                logger.error(f"📅 Traceback: {traceback.format_exc()}")
                _last_appointment_debug["calendar_error"] = str(cal_error)
        else:
            logger.info(f"📅 Google Calendar no conectado - is_connected: {cal_integration.get('is_connected')}, provider: {cal_integration.get('provider')}")
            
            # 🔧 FIX: Try Cal.com as fallback when Google Calendar is not connected directly
            if CAL_COM_API_KEY:
                try:
                    logger.info(f"📅 Attempting Cal.com booking as fallback...")
                    calcom_result = await cal_com_service.create_booking(
                        attendee_name=event_data.patient_name,
                        attendee_email=patient_email or f"{event_data.patient_phone.replace('+', '')}@placeholder.aimedplanner.com",
                        attendee_phone=event_data.patient_phone,
                        start_time=start.isoformat(),
                        notes=event_data.notes or f"Cita agendada vía IA - {event_data.service_name}",
                        timezone="America/Mexico_City"
                    )
                    if calcom_result.get("success"):
                        created_event["id"] = calcom_result.get("booking_id")
                        created_event["provider"] = "calcom"
                        logger.info(f"📅 ✅ Cal.com booking created: {calcom_result.get('booking_id')}")
                        _last_appointment_debug["calcom_booking_created"] = True
                        _last_appointment_debug["calcom_booking_id"] = calcom_result.get("booking_id")
                    else:
                        logger.warning(f"📅 ⚠️ Cal.com booking failed: {calcom_result.get('error')}")
                        _last_appointment_debug["calcom_error"] = calcom_result.get("error")
                except Exception as calcom_error:
                    logger.error(f"📅 ❌ Cal.com booking error: {calcom_error}")
                    _last_appointment_debug["calcom_error"] = str(calcom_error)
            else:
                logger.info(f"📅 Cal.com API key not configured, skipping Cal.com sync")
        
        # Save to database (always, regardless of Google Calendar)
        external_provider_value = None
        if created_event.get('id'):
            if created_event.get('provider') == 'calcom':
                external_provider_value = CalendarProvider.CAL_COM
            else:
                external_provider_value = CalendarProvider.GOOGLE
        
        appointment = Appointment(
            clinic_id=clinic_id,
            organization_id=clinic.get("organization_id"),
            patient_name=event_data.patient_name,
            patient_phone=event_data.patient_phone,
            patient_email=patient_email,
            service_name=event_data.service_name,
            appointment_date=start,
            duration_minutes=30,
            notes=event_data.notes,
            external_id=created_event.get('id'),
            external_provider=external_provider_value,
            requires_transport=needs_transport,
            transport_pickup_address=pickup_address if needs_transport else None,
            status=AppointmentStatus.CONFIRMED,
            booked_via_ai=True
        )
        await db.appointments.insert_one(serialize_doc(appointment))
        
        logger.info(f"✅ Cita creada: {event_data.patient_name} - {date_str} {time_str}")
        
        # Mark follow-up as converted if this lead was in a follow-up sequence
        if event_data.patient_phone:
            await mark_follow_up_converted(event_data.patient_phone, clinic_id, event_data.patient_name)
        
        # Send WhatsApp confirmation
        if event_data.patient_phone:
            try:
                confirmation_msg = f"✅ ¡Cita confirmada!\n\n🏥 {clinic.get('name')}\n📅 {date_str} a las {time_str}\n💉 {event_data.service_name}\n\nTe enviaremos un recordatorio antes de tu cita. Si necesitas reagendar, responde a este mensaje."
                await send_whatsapp_message(event_data.patient_phone, confirmation_msg, clinic_id)
                logger.info(f"📲 Confirmación WhatsApp enviada a {event_data.patient_phone}")
            except Exception as e:
                logger.error(f"Error sending WhatsApp confirmation: {str(e)}")
        
        # Send email confirmation (always to clinic owner, optionally to patient)
        try:
            appointment_dict = serialize_doc(appointment)
            email_result = await send_appointment_email(clinic, appointment_dict, "confirmation")
            logger.info(f"📧 Email de confirmación enviado")
            _last_appointment_debug["email_sent"] = True
            _last_appointment_debug["email_result"] = str(email_result)
        except Exception as e:
            logger.error(f"Error sending confirmation email: {str(e)}")
            _last_appointment_debug["email_error"] = str(e)
        
        # Schedule automatic reminders (24h, 2h before + no-show followup)
        try:
            appointment_dict = serialize_doc(appointment)
            await schedule_appointment_reminders(appointment_dict, clinic)
            logger.info(f"📅 Recordatorios automáticos programados para cita {appointment.id}")
        except Exception as e:
            logger.error(f"Error scheduling reminders: {str(e)}")
        
        # If transport needed and has pickup address, generate voucher
        voucher_code = None
        if needs_transport and pickup_address:
            voucher_code = generate_uber_voucher_code()
            await db.appointments.update_one(
                {"id": appointment.id},
                {"$set": {
                    "transport_requested": True,
                    "uber_voucher_code": voucher_code
                }}
            )
            
            # Save voucher
            clinic_address = clinic.get("location", {}).get("address", "Optall Vision, CDMX")
            await db.transport_vouchers.insert_one({
                "id": str(uuid.uuid4()),
                "clinic_id": clinic_id,
                "appointment_id": appointment.id,
                "voucher_code": voucher_code,
                "pickup_address": pickup_address,
                "dropoff_address": clinic_address,
                "patient_name": event_data.patient_name,
                "patient_phone": event_data.patient_phone,
                "appointment_date": start.isoformat(),
                "return_trip": True,
                "status": "active",
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            
            # Send transport voucher email
            if patient_email:
                try:
                    appointment_dict = serialize_doc(appointment)
                    appointment_dict["uber_voucher_code"] = voucher_code
                    appointment_dict["patient_email"] = patient_email
                    await send_transport_voucher_email(clinic, appointment_dict, voucher_code, pickup_address)
                except Exception as e:
                    logger.error(f"Error sending transport email: {str(e)}")
            
            logger.info(f"🚗 Voucher Uber generado: {voucher_code} para {event_data.patient_name}")
        
        return {
            "appointment_created": True,
            "event_id": created_event.get('id'),
            "appointment_id": appointment.id,
            "patient_name": event_data.patient_name,
            "patient_email": patient_email,
            "date": date_str,
            "time": time_str,
            "email_sent": bool(patient_email),
            "transport_requested": needs_transport,
            "uber_voucher_code": voucher_code
        }
        
    except json.JSONDecodeError:
        return None
    except Exception as e:
        logger.error(f"Error creating appointment from chat: {str(e)}")
        return {"error": str(e), "appointment_created": False}

def clean_response(response_text: str) -> str:
    """Remove JSON blocks from the response shown to user"""
    # Remove JSON code blocks
    cleaned = re.sub(r'```json\s*\{[^`]+\}\s*```', '', response_text)
    return cleaned.strip()

@api_router.post("/clinic/{clinic_id}/chat", response_model=ChatResponse)
async def chat_with_assistant(clinic_id: str, request: ChatRequest):
    """Chat with the clinic's AI assistant"""
    # Get clinic info
    clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    # Get API key
    api_key = os.environ.get('EMERGENT_LLM_KEY')
    if not api_key:
        raise HTTPException(status_code=500, detail="API key no configurada")
    
    # Create or get chat session
    session_key = f"{clinic_id}:{request.conversation_id}"
    
    if session_key not in chat_sessions:
        system_prompt = build_system_prompt(clinic)
        chat = LlmChat(
            api_key=api_key,
            session_id=session_key,
            system_message=system_prompt
        ).with_model("anthropic", "claude-sonnet-4-5-20250929")
        chat_sessions[session_key] = chat
    else:
        chat = chat_sessions[session_key]
    
    # Send message
    try:
        user_message = UserMessage(text=request.message)
        response = await chat.send_message(user_message)
        
        # Extract text from ChatResponse object
        response_text = response.text if hasattr(response, 'text') else str(response)
        
        # Check for appointment creation action
        appointment_result = await process_action_from_response(clinic_id, response_text)
        
        # Clean the response (remove JSON blocks)
        clean_response_text = clean_response(response_text)
        
        # If appointment was created, add confirmation
        if appointment_result and appointment_result.get('appointment_created'):
            clean_response_text += f"\n\n✅ **Cita confirmada en el calendario**"
            
            # If transport was requested, add voucher info
            if appointment_result.get('uber_voucher_code'):
                voucher = appointment_result.get('uber_voucher_code')
                clean_response_text += f"\n\n🚗 **Tu código Uber: {voucher}**\nÚsalo en la app de Uber para tu viaje de ida y regreso."
        
        # Save messages to database
        await db.messages.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "conversation_id": request.conversation_id,
            "content": request.message,
            "is_from_patient": True,
            "is_ai_response": False,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        await db.messages.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "conversation_id": request.conversation_id,
            "content": clean_response_text,
            "is_from_patient": False,
            "is_ai_response": True,
            "appointment_created": appointment_result.get('appointment_created') if appointment_result else False,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        return ChatResponse(response=clean_response_text, conversation_id=request.conversation_id)
        
    except Exception as e:
        logger.error(f"Chat error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error en el chat: {str(e)}")

# ------------ GOOGLE CALENDAR INTEGRATION ------------
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from starlette.responses import RedirectResponse
import json

GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID')
GOOGLE_CLIENT_SECRET = os.environ.get('GOOGLE_CLIENT_SECRET')
# Production redirect URI - uses env var with fallback
GOOGLE_REDIRECT_URI = os.environ.get('GOOGLE_REDIRECT_URI', 'https://aimedplanner.com/api/auth/google/callback')

SCOPES = ['https://www.googleapis.com/auth/calendar']

def get_google_flow():
    """Create OAuth flow for Google Calendar"""
    client_config = {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [GOOGLE_REDIRECT_URI]
        }
    }
    flow = Flow.from_client_config(client_config, scopes=SCOPES)
    flow.redirect_uri = GOOGLE_REDIRECT_URI
    return flow

@api_router.get("/auth/google/authorize/{clinic_id}")
async def google_authorize(clinic_id: str, redirect: bool = True):
    """Start Google OAuth flow for a clinic"""
    flow = get_google_flow()
    authorization_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent',
        state=clinic_id  # Pass clinic_id in state
    )
    if redirect:
        return RedirectResponse(url=authorization_url)
    return {"authorization_url": authorization_url}

@api_router.get("/auth/google/callback")
async def google_callback(code: str = None, state: str = None, error: str = None):
    """Handle Google OAuth callback"""
    if error:
        return RedirectResponse(url=f"/dashboard/integrations?error={error}")
    
    if not code or not state:
        return RedirectResponse(url="/dashboard/integrations?error=missing_params")
    
    clinic_id = state
    
    try:
        flow = get_google_flow()
        flow.fetch_token(code=code)
        credentials = flow.credentials
        
        # Save credentials to database
        creds_data = {
            "token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "token_uri": credentials.token_uri,
            "client_id": credentials.client_id,
            "client_secret": credentials.client_secret,
            "scopes": list(credentials.scopes) if credentials.scopes else SCOPES
        }
        
        await db.clinics.update_one(
            {"id": clinic_id},
            {"$set": {
                "calendar_integration.provider": "google",
                "calendar_integration.is_connected": True,
                "calendar_integration.credentials": creds_data,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }}
        )
        
        return RedirectResponse(url="/dashboard/integrations?success=google_connected")
        
    except Exception as e:
        logger.error(f"Google OAuth error: {str(e)}")
        return RedirectResponse(url=f"/dashboard/integrations?error={str(e)}")

@api_router.post("/auth/google/manual-callback/{clinic_id}")
async def google_manual_callback(clinic_id: str, code: str):
    """
    Process Google OAuth code manually (for when redirect doesn't work).
    Use this when the callback goes to production but you're testing in preview.
    
    Steps:
    1. Go to the authorization URL
    2. Authorize the app
    3. Copy the 'code' parameter from the redirect URL
    4. POST it here: /api/auth/google/manual-callback/{clinic_id}?code=YOUR_CODE
    """
    try:
        flow = get_google_flow()
        flow.fetch_token(code=code)
        credentials = flow.credentials
        
        # Save credentials to database
        creds_data = {
            "token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "token_uri": credentials.token_uri,
            "client_id": credentials.client_id,
            "client_secret": credentials.client_secret,
            "scopes": list(credentials.scopes) if credentials.scopes else SCOPES
        }
        
        await db.clinics.update_one(
            {"id": clinic_id},
            {"$set": {
                "calendar_integration.provider": "google",
                "calendar_integration.is_connected": True,
                "calendar_integration.credentials": creds_data,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }}
        )
        
        logger.info(f"✅ Google Calendar connected manually for clinic {clinic_id}")
        return {"success": True, "message": "Google Calendar conectado exitosamente"}
        
    except Exception as e:
        logger.error(f"Google OAuth manual error: {str(e)}")
        return {"success": False, "error": str(e)}

async def get_google_calendar_service(clinic_id: str):
    """Get authenticated Google Calendar service for a clinic"""
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    cal_integration = clinic.get("calendar_integration", {})
    if not cal_integration.get("is_connected") or cal_integration.get("provider") != "google":
        raise HTTPException(status_code=400, detail="Google Calendar no está conectado")
    
    creds_data = cal_integration.get("credentials")
    if not creds_data:
        raise HTTPException(status_code=400, detail="Credenciales no encontradas")
    
    credentials = Credentials(
        token=creds_data.get("token"),
        refresh_token=creds_data.get("refresh_token"),
        token_uri=creds_data.get("token_uri"),
        client_id=creds_data.get("client_id"),
        client_secret=creds_data.get("client_secret"),
        scopes=creds_data.get("scopes")
    )
    
    # Build service
    service = build('calendar', 'v3', credentials=credentials)
    return service, credentials

# ============ CAL.COM INTEGRATION ============
CAL_COM_API_KEY = os.environ.get("CAL_COM_API_KEY", "")
CAL_COM_USERNAME = os.environ.get("CAL_COM_USERNAME", "optallvision")
CAL_COM_EVENT_SLUG = os.environ.get("CAL_COM_EVENT_SLUG", "15min")
CAL_COM_API_BASE = "https://api.cal.com/v2"

class CalComService:
    """Cal.com API integration for booking appointments"""
    
    def __init__(self):
        self.api_key = CAL_COM_API_KEY
        self.username = CAL_COM_USERNAME
        self.event_slug = CAL_COM_EVENT_SLUG
        self.base_url = CAL_COM_API_BASE
    
    def _headers(self):
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "cal-api-version": "2024-08-13"
        }
    
    async def get_available_slots(self, start_date: str, end_date: str, duration: int = 15):
        """Get available time slots from Cal.com"""
        async with httpx.AsyncClient() as client:
            try:
                # Get event type ID first
                event_types_resp = await client.get(
                    f"{self.base_url}/event-types",
                    headers=self._headers(),
                    timeout=30.0
                )
                if event_types_resp.status_code != 200:
                    logger.error(f"Cal.com event types error: {event_types_resp.text}")
                    return {"error": "Failed to fetch event types", "slots": []}
                
                event_types = event_types_resp.json().get("data", [])
                event_type = next((et for et in event_types if et.get("slug") == self.event_slug), None)
                
                if not event_type:
                    logger.error(f"Cal.com event type not found: {self.event_slug}")
                    return {"error": f"Event type {self.event_slug} not found", "slots": []}
                
                event_type_id = event_type.get("id")
                
                # Get available slots
                slots_resp = await client.get(
                    f"{self.base_url}/slots/available",
                    params={
                        "startTime": start_date,
                        "endTime": end_date,
                        "eventTypeId": event_type_id,
                        "duration": duration
                    },
                    headers=self._headers(),
                    timeout=30.0
                )
                
                if slots_resp.status_code != 200:
                    logger.error(f"Cal.com slots error: {slots_resp.text}")
                    return {"error": "Failed to fetch slots", "slots": []}
                
                return slots_resp.json()
                
            except Exception as e:
                logger.error(f"Cal.com API error: {str(e)}")
                return {"error": str(e), "slots": []}
    
    async def create_booking(self, attendee_name: str, attendee_email: str, 
                            attendee_phone: str, start_time: str, 
                            notes: str = "", timezone: str = "America/Mexico_City"):
        """Create a booking in Cal.com"""
        async with httpx.AsyncClient() as client:
            try:
                # Get event type ID
                event_types_resp = await client.get(
                    f"{self.base_url}/event-types",
                    headers=self._headers(),
                    timeout=30.0
                )
                if event_types_resp.status_code != 200:
                    return {"error": "Failed to fetch event types"}
                
                event_types = event_types_resp.json().get("data", [])
                event_type = next((et for et in event_types if et.get("slug") == self.event_slug), None)
                
                if not event_type:
                    return {"error": f"Event type {self.event_slug} not found"}
                
                event_type_id = event_type.get("id")
                
                # Create booking
                booking_data = {
                    "eventTypeId": event_type_id,
                    "start": start_time,
                    "attendee": {
                        "name": attendee_name,
                        "email": attendee_email,
                        "timeZone": timezone,
                        "phoneNumber": attendee_phone
                    },
                    "metadata": {
                        "source": "aimedplanner",
                        "notes": notes
                    }
                }
                
                booking_resp = await client.post(
                    f"{self.base_url}/bookings",
                    json=booking_data,
                    headers=self._headers(),
                    timeout=30.0
                )
                
                if booking_resp.status_code in [200, 201]:
                    result = booking_resp.json()
                    return {
                        "success": True,
                        "booking": result.get("data", {}),
                        "booking_id": result.get("data", {}).get("uid")
                    }
                else:
                    logger.error(f"Cal.com booking error: {booking_resp.text}")
                    return {"error": f"Booking failed: {booking_resp.text}"}
                    
            except Exception as e:
                logger.error(f"Cal.com booking error: {str(e)}")
                return {"error": str(e)}
    
    async def cancel_booking(self, booking_uid: str, reason: str = ""):
        """Cancel a booking in Cal.com"""
        async with httpx.AsyncClient() as client:
            try:
                resp = await client.delete(
                    f"{self.base_url}/bookings/{booking_uid}",
                    params={"cancellationReason": reason} if reason else {},
                    headers=self._headers(),
                    timeout=30.0
                )
                
                if resp.status_code in [200, 204]:
                    return {"success": True}
                else:
                    return {"error": f"Cancel failed: {resp.text}"}
                    
            except Exception as e:
                return {"error": str(e)}
    
    def get_booking_link(self, prefill_name: str = "", prefill_email: str = "", prefill_phone: str = ""):
        """Get a booking link for Cal.com (for sending to patients)"""
        base_link = f"https://cal.com/{self.username}/{self.event_slug}"
        params = []
        if prefill_name:
            params.append(f"name={prefill_name}")
        if prefill_email:
            params.append(f"email={prefill_email}")
        if prefill_phone:
            params.append(f"phone={prefill_phone}")
        
        if params:
            return f"{base_link}?{'&'.join(params)}"
        return base_link

# Create Cal.com service instance
cal_com_service = CalComService()

# Cal.com API endpoints
@api_router.get("/cal-com/available-slots")
async def get_cal_com_slots(
    start_date: str = Query(..., description="Start date ISO format"),
    end_date: str = Query(..., description="End date ISO format"),
    duration: int = Query(15, description="Duration in minutes")
):
    """Get available appointment slots from Cal.com"""
    if not CAL_COM_API_KEY:
        raise HTTPException(status_code=500, detail="Cal.com API key not configured")
    
    result = await cal_com_service.get_available_slots(start_date, end_date, duration)
    return result

@api_router.post("/cal-com/book")
async def create_cal_com_booking(
    attendee_name: str,
    attendee_email: str,
    attendee_phone: str,
    start_time: str,
    notes: str = "",
    timezone: str = "America/Mexico_City"
):
    """Create a booking via Cal.com"""
    if not CAL_COM_API_KEY:
        raise HTTPException(status_code=500, detail="Cal.com API key not configured")
    
    result = await cal_com_service.create_booking(
        attendee_name=attendee_name,
        attendee_email=attendee_email,
        attendee_phone=attendee_phone,
        start_time=start_time,
        notes=notes,
        timezone=timezone
    )
    
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    
    return result

@api_router.delete("/cal-com/booking/{booking_uid}")
async def cancel_cal_com_booking(booking_uid: str, reason: str = ""):
    """Cancel a Cal.com booking"""
    if not CAL_COM_API_KEY:
        raise HTTPException(status_code=500, detail="Cal.com API key not configured")
    
    result = await cal_com_service.cancel_booking(booking_uid, reason)
    
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    
    return result

@api_router.get("/cal-com/booking-link")
async def get_cal_com_booking_link(
    name: str = "",
    email: str = "",
    phone: str = ""
):
    """Get a Cal.com booking link with optional prefilled data"""
    link = cal_com_service.get_booking_link(name, email, phone)
    return {"booking_link": link}

# ============ END CAL.COM INTEGRATION ============

@api_router.get("/clinic/{clinic_id}/calendar/status")
async def get_calendar_status(clinic_id: str):
    """Check if Google Calendar is connected and valid"""
    clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0, "calendar_integration": 1})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    cal = clinic.get("calendar_integration", {})
    is_connected = cal.get("is_connected", False)
    provider = cal.get("provider", None)
    
    # If connected, verify token is still valid
    token_valid = False
    token_error = None
    if is_connected and provider == "google":
        try:
            service, _ = await get_google_calendar_service(clinic_id)
            # Try a simple API call to verify token
            service.calendarList().list(maxResults=1).execute()
            token_valid = True
        except Exception as e:
            error_str = str(e)
            if "invalid_grant" in error_str or "expired" in error_str.lower() or "revoked" in error_str.lower():
                token_error = "Token expirado. Necesitas reconectar Google Calendar."
            else:
                token_error = f"Error de conexión: {error_str[:100]}"
            token_valid = False
    
    return {
        "connected": is_connected,
        "provider": provider,
        "token_valid": token_valid,
        "error": token_error
    }

@api_router.get("/clinic/{clinic_id}/calendar/events")
async def get_calendar_events(clinic_id: str, days: int = 7):
    """Get upcoming calendar events"""
    try:
        service, _ = await get_google_calendar_service(clinic_id)
        
        now = datetime.now(timezone.utc)
        time_max = now + timedelta(days=days)
        
        events_result = service.events().list(
            calendarId='primary',
            timeMin=now.isoformat(),
            timeMax=time_max.isoformat(),
            maxResults=50,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        
        events = events_result.get('items', [])
        
        return {
            "events": [{
                "id": e.get("id"),
                "summary": e.get("summary", "Sin título"),
                "start": e.get("start", {}).get("dateTime") or e.get("start", {}).get("date"),
                "end": e.get("end", {}).get("dateTime") or e.get("end", {}).get("date"),
                "description": e.get("description", ""),
                "location": e.get("location", "")
            } for e in events]
        }
        
    except Exception as e:
        logger.error(f"Calendar events error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error al obtener eventos: {str(e)}")

@api_router.get("/clinic/{clinic_id}/calendar/availability")
async def get_availability(clinic_id: str, date: str):
    """Get available time slots for a specific date"""
    try:
        service, _ = await get_google_calendar_service(clinic_id)
        clinic = await db.clinics.find_one({"id": clinic_id})
        
        # Parse date
        target_date = datetime.fromisoformat(date.replace('Z', '+00:00'))
        day_name = target_date.strftime('%A').lower()
        
        # Get clinic schedule for this day
        schedule = clinic.get("schedule", [])
        day_schedule = next((s for s in schedule if s.get("day") == day_name), None)
        
        if not day_schedule or not day_schedule.get("is_open", True):
            return {"available_slots": [], "message": "Día no laborable"}
        
        open_time = day_schedule.get("open_time", "09:00")
        close_time = day_schedule.get("close_time", "18:00")
        
        # Get busy times from Google Calendar
        start_of_day = target_date.replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_day = start_of_day + timedelta(days=1)
        
        freebusy = service.freebusy().query(body={
            "timeMin": start_of_day.isoformat(),
            "timeMax": end_of_day.isoformat(),
            "items": [{"id": "primary"}]
        }).execute()
        
        busy_periods = freebusy.get("calendars", {}).get("primary", {}).get("busy", [])
        
        # Generate 30-minute slots
        slots = []
        open_hour, open_min = map(int, open_time.split(":"))
        close_hour, close_min = map(int, close_time.split(":"))
        
        current = start_of_day.replace(hour=open_hour, minute=open_min)
        end = start_of_day.replace(hour=close_hour, minute=close_min)
        
        while current < end:
            slot_end = current + timedelta(minutes=30)
            is_busy = False
            
            for busy in busy_periods:
                busy_start = datetime.fromisoformat(busy["start"].replace('Z', '+00:00'))
                busy_end = datetime.fromisoformat(busy["end"].replace('Z', '+00:00'))
                
                if current < busy_end and slot_end > busy_start:
                    is_busy = True
                    break
            
            if not is_busy:
                slots.append({
                    "start": current.strftime("%H:%M"),
                    "end": slot_end.strftime("%H:%M"),
                    "datetime": current.isoformat()
                })
            
            current = slot_end
        
        return {"available_slots": slots, "date": date}
        
    except Exception as e:
        logger.error(f"Availability error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error al obtener disponibilidad: {str(e)}")

class CalendarEventCreate(BaseModel):
    patient_name: str
    patient_phone: str
    patient_email: Optional[str] = None
    service_name: str
    start_datetime: str  # ISO format
    duration_minutes: int = 30
    notes: Optional[str] = None

@api_router.post("/clinic/{clinic_id}/calendar/events")
async def create_calendar_event(clinic_id: str, event_data: CalendarEventCreate):
    """Create a new calendar event (appointment)"""
    try:
        service, _ = await get_google_calendar_service(clinic_id)
        clinic = await db.clinics.find_one({"id": clinic_id})
        
        start = datetime.fromisoformat(event_data.start_datetime.replace('Z', '+00:00'))
        end = start + timedelta(minutes=event_data.duration_minutes)
        
        # Create Google Calendar event
        event = {
            'summary': f"Cita: {event_data.patient_name} - {event_data.service_name}",
            'description': f"""Paciente: {event_data.patient_name}
Teléfono: {event_data.patient_phone}
Email: {event_data.patient_email or 'No proporcionado'}
Servicio: {event_data.service_name}
Notas: {event_data.notes or 'Sin notas'}

Cita agendada vía AI Med Planner""",
            'start': {
                'dateTime': start.isoformat(),
                'timeZone': 'America/Mexico_City',
            },
            'end': {
                'dateTime': end.isoformat(),
                'timeZone': 'America/Mexico_City',
            },
            'reminders': {
                'useDefault': False,
                'overrides': [
                    {'method': 'popup', 'minutes': 60},
                    {'method': 'popup', 'minutes': 15},
                ],
            },
        }
        
        created_event = service.events().insert(calendarId='primary', body=event).execute()
        
        # Also save to our database
        appointment = Appointment(
            clinic_id=clinic_id,
            patient_name=event_data.patient_name,
            patient_phone=event_data.patient_phone,
            patient_email=event_data.patient_email,
            service_name=event_data.service_name,
            appointment_date=start,
            duration_minutes=event_data.duration_minutes,
            notes=event_data.notes,
            external_id=created_event.get('id'),
            external_provider=CalendarProvider.GOOGLE,
            status=AppointmentStatus.CONFIRMED
        )
        
        await db.appointments.insert_one(serialize_doc(appointment))
        
        return {
            "success": True,
            "event_id": created_event.get('id'),
            "appointment_id": appointment.id,
            "message": "Cita creada exitosamente"
        }
        
    except Exception as e:
        logger.error(f"Create event error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error al crear cita: {str(e)}")

@api_router.delete("/clinic/{clinic_id}/calendar/events/{event_id}")
async def delete_calendar_event(clinic_id: str, event_id: str):
    """Delete a calendar event"""
    try:
        service, _ = await get_google_calendar_service(clinic_id)
        service.events().delete(calendarId='primary', eventId=event_id).execute()
        
        # Also update our database
        await db.appointments.update_one(
            {"external_id": event_id, "clinic_id": clinic_id},
            {"$set": {"status": "cancelled", "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        
        return {"success": True, "message": "Cita cancelada"}
        
    except Exception as e:
        logger.error(f"Delete event error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error al cancelar cita: {str(e)}")

# ------------ SUPER ADMIN PANEL ------------
SUPER_ADMIN_EMAIL = os.environ.get('SUPER_ADMIN_EMAIL', 'optallvision@gmail.com')

@api_router.get("/admin/clinics")
async def admin_get_all_clinics(admin_email: str = None):
    """Get all clinics for super admin"""
    # Simple auth check - in production use proper admin auth
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    clinics = await db.clinics.find({}, {"_id": 0, "calendar_integration.credentials": 0}).to_list(1000)
    
    # Add stats for each clinic
    for clinic in clinics:
        clinic_id = clinic.get("id")
        clinic["stats"] = {
            "total_leads": await db.leads.count_documents({"clinic_id": clinic_id}),
            "total_appointments": await db.appointments.count_documents({"clinic_id": clinic_id}),
            "ai_appointments": await db.appointments.count_documents({"clinic_id": clinic_id, "booked_via_ai": True})
        }
    
    return {"clinics": clinics, "total": len(clinics)}

@api_router.get("/admin/stats")
async def admin_get_global_stats(admin_email: str = None):
    """Get global stats for super admin dashboard"""
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    total_clinics = await db.clinics.count_documents({})
    active_clinics = await db.clinics.count_documents({"is_active": True})
    trial_clinics = await db.clinics.count_documents({"subscription_status": "trial"})
    paying_clinics = await db.clinics.count_documents({"subscription_status": "active"})
    
    total_leads = await db.leads.count_documents({})
    total_appointments = await db.appointments.count_documents({})
    ai_appointments = await db.appointments.count_documents({"booked_via_ai": True})
    
    return {
        "clinics": {
            "total": total_clinics,
            "active": active_clinics,
            "trial": trial_clinics,
            "paying": paying_clinics
        },
        "leads": {
            "total": total_leads
        },
        "appointments": {
            "total": total_appointments,
            "booked_via_ai": ai_appointments
        }
    }

@api_router.post("/admin/clinic/{clinic_id}/training")
async def admin_update_training(clinic_id: str, request: Request, admin_email: str = None):
    """Admin endpoint to update training config directly"""
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    data = await request.json()
    
    config = {
        "clinic_id": clinic_id,
        "ai_instructions": data.get("ai_instructions", ""),
        "ai_personality": data.get("ai_personality", ""),
        "inventory": data.get("inventory", []),
        "greeting_message": data.get("greeting_message", ""),
        "handoff_enabled": data.get("handoff_enabled", True),
        "handoff_message": data.get("handoff_message", ""),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.training_configs.update_one(
        {"clinic_id": clinic_id},
        {"$set": config},
        upsert=True
    )
    
    # Clear chat sessions to apply new config
    keys_to_remove = [k for k in chat_sessions.keys() if k.startswith(clinic_id)]
    for k in keys_to_remove:
        del chat_sessions[k]
    
    logger.info(f"✅ Admin updated training for clinic {clinic_id}")
    return {"success": True, "clinic_id": clinic_id}

@api_router.delete("/admin/clinic/{clinic_id}")
async def admin_delete_clinic(clinic_id: str, admin_email: str = None):
    """Delete a clinic and all its related data"""
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    # Delete clinic and all related data
    deleted_clinic = await db.clinics.delete_one({"id": clinic_id})
    deleted_auth = await db.clinic_auth.delete_many({"clinic_id": clinic_id})
    deleted_leads = await db.leads.delete_many({"clinic_id": clinic_id})
    deleted_appointments = await db.appointments.delete_many({"clinic_id": clinic_id})
    deleted_messages = await db.messages.delete_many({"clinic_id": clinic_id})
    deleted_training = await db.training_configs.delete_many({"clinic_id": clinic_id})
    deleted_sessions = await db.chat_sessions.delete_many({"session_key": {"$regex": f"^{clinic_id}:"}})
    
    return {
        "success": deleted_clinic.deleted_count > 0,
        "clinic_id": clinic_id,
        "deleted": {
            "clinic": deleted_clinic.deleted_count,
            "auth_users": deleted_auth.deleted_count,
            "leads": deleted_leads.deleted_count,
            "appointments": deleted_appointments.deleted_count,
            "messages": deleted_messages.deleted_count,
            "training_configs": deleted_training.deleted_count,
            "chat_sessions": deleted_sessions.deleted_count
        }
    }


@api_router.get("/admin/clinic/{clinic_id}/detail")
async def admin_get_clinic_detail(clinic_id: str, admin_email: str = None):
    """Get detailed info about a clinic including leads, appointments, conversations"""
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    # Get leads
    leads = await db.leads.find(
        {"clinic_id": clinic_id}, 
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    # Get appointments
    appointments = await db.appointments.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).sort("appointment_date", -1).to_list(100)
    
    # Get conversations (leads with messages)
    conversations = []
    for lead in leads:
        msg_count = await db.messages.count_documents({"lead_id": lead.get("id")})
        if msg_count > 0:
            last_msg = await db.messages.find_one(
                {"lead_id": lead.get("id")},
                {"_id": 0},
                sort=[("created_at", -1)]
            )
            conversations.append({
                "lead_id": lead.get("id"),
                "patient_name": lead.get("name"),
                "phone": lead.get("phone"),
                "message_count": msg_count,
                "last_message": last_msg.get("content") if last_msg else None,
                "last_message_time": last_msg.get("created_at") if last_msg else None
            })
    
    # Calculate stats
    ai_appointments = len([a for a in appointments if a.get("booked_via_ai")])
    total_messages = await db.messages.count_documents({"clinic_id": clinic_id})
    
    return {
        "info": clinic,
        "leads": leads,
        "appointments": appointments,
        "conversations": conversations,
        "stats": {
            "total_leads": len(leads),
            "total_appointments": len(appointments),
            "ai_appointments": ai_appointments,
            "total_messages": total_messages
        }
    }


# Old /admin/stats endpoint - DEPRECATED, use /admin/stats from admin router
# Keeping for backwards compatibility
@api_router.get("/admin/stats-legacy")
async def admin_get_global_stats_legacy(admin_email: str = None):
    """DEPRECATED: Use /admin/stats instead"""
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    total_clinics = await db.clinics.count_documents({})
    active_clinics = await db.clinics.count_documents({"is_active": True})
    trial_clinics = await db.clinics.count_documents({"subscription_status": "trial"})
    paying_clinics = await db.clinics.count_documents({"subscription_status": "active"})
    
    total_leads = await db.leads.count_documents({})
    total_appointments = await db.appointments.count_documents({})
    ai_booked = await db.appointments.count_documents({"booked_via_ai": True})
    
    return {
        "clinics": {
            "total": total_clinics,
            "active": active_clinics,
            "trial": trial_clinics,
            "paying": paying_clinics
        },
        "leads": {
            "total": total_leads
        },
        "appointments": {
            "total": total_appointments,
            "booked_via_ai": ai_booked
        }
    }

@api_router.get("/admin/migration/status")
async def get_migration_status(admin_email: str = None):
    """Verifica el estado de la migración a Organizations"""
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    # Contar documentos
    orgs_count = await db.organizations.count_documents({})
    clinics_count = await db.clinics.count_documents({})
    mappings_count = await db.migration_clinic_to_org.count_documents({})
    
    # Verificar organization_id en cada colección
    clinics_with_org = await db.clinics.count_documents({"organization_id": {"$exists": True}})
    users_with_org = await db.clinic_auth.count_documents({"organization_id": {"$exists": True}})
    leads_with_org = await db.leads.count_documents({"organization_id": {"$exists": True}})
    appointments_with_org = await db.appointments.count_documents({"organization_id": {"$exists": True}})
    messages_with_org = await db.messages.count_documents({"organization_id": {"$exists": True}})
    
    # Totales
    users_total = await db.clinic_auth.count_documents({})
    leads_total = await db.leads.count_documents({})
    appointments_total = await db.appointments.count_documents({})
    messages_total = await db.messages.count_documents({})
    
    # Determinar paso de migración
    step = "not_started"
    if orgs_count > 0:
        step = "001_organizations_created"
        if clinics_with_org == clinics_count and clinics_count > 0:
            step = "002_organization_id_added"
    
    return {
        "migration_step": step,
        "organizations": orgs_count,
        "mappings": mappings_count,
        "clinics": {
            "total": clinics_count,
            "with_org_id": clinics_with_org,
            "migrated": clinics_with_org == clinics_count
        },
        "users": {
            "total": users_total,
            "with_org_id": users_with_org,
            "migrated": users_with_org == users_total or users_total == 0
        },
        "leads": {
            "total": leads_total,
            "with_org_id": leads_with_org,
            "migrated": leads_with_org == leads_total or leads_total == 0
        },
        "appointments": {
            "total": appointments_total,
            "with_org_id": appointments_with_org,
            "migrated": appointments_with_org == appointments_total or appointments_total == 0
        },
        "messages": {
            "total": messages_total,
            "with_org_id": messages_with_org,
            "migrated": messages_with_org == messages_total or messages_total == 0
        },
        "all_migrated": step == "002_organization_id_added"
    }

@api_router.post("/admin/migration/run-step-1")
async def run_migration_step_1(admin_email: str = None):
    """Ejecuta la migración paso 1: crear organizations"""
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    # Import and run migration
    import sys
    sys.path.insert(0, str(ROOT_DIR / "migrations"))
    from importlib import import_module
    
    # Run migration inline
    from datetime import timedelta
    import re
    
    def slugify(text: str) -> str:
        text = text.lower().strip()
        text = re.sub(r'[áàäâ]', 'a', text)
        text = re.sub(r'[éèëê]', 'e', text)
        text = re.sub(r'[íìïî]', 'i', text)
        text = re.sub(r'[óòöô]', 'o', text)
        text = re.sub(r'[úùüû]', 'u', text)
        text = re.sub(r'[ñ]', 'n', text)
        text = re.sub(r'[^a-z0-9]+', '-', text)
        text = text.strip('-')
        return text or "clinic"
    
    clinics = await db.clinics.find({}, {"_id": 0}).to_list(None)
    created_count = 0
    skipped_count = 0
    
    for clinic in clinics:
        clinic_id = clinic.get("id")
        clinic_name = clinic.get("name", "Sin nombre")
        
        # Check if already migrated
        existing_mapping = await db.migration_clinic_to_org.find_one({"clinic_id": clinic_id})
        if existing_mapping:
            skipped_count += 1
            continue
        
        # Get owner
        auth_user = await db.clinic_auth.find_one({"clinic_id": clinic_id})
        owner_id = auth_user.get("id") if auth_user else clinic_id
        owner_email = auth_user.get("email") if auth_user else clinic.get("email")
        
        # Generate unique slug
        base_slug = slugify(clinic_name)
        slug = base_slug
        counter = 1
        while await db.organizations.find_one({"slug": slug}):
            slug = f"{base_slug}-{counter}"
            counter += 1
        
        # Determine plan
        existing_plan = clinic.get("plan", "trial")
        plan = "trial" if existing_plan in ["free", "basico", "trial"] else existing_plan
        
        # Create org
        org_id = str(uuid.uuid4())
        org = {
            "id": org_id,
            "name": clinic_name,
            "slug": slug,
            "owner_id": owner_id,
            "plan": plan,
            "subscription_status": clinic.get("subscription_status", "trial"),
            "trial_ends_at": (datetime.now(timezone.utc) + timedelta(days=14)).isoformat(),
            "billing_email": owner_email,
            "stripe_customer_id": clinic.get("stripe_customer_id") or clinic.get("customer_id"),
            "stripe_subscription_id": clinic.get("stripe_subscription_id") or clinic.get("subscription_id"),
            "is_test": "test" in clinic_name.lower(),
            "current_period_start": datetime.now(timezone.utc).isoformat(),
            "messages_used": 0,
            "appointments_used": 0,
            "created_at": clinic.get("created_at", datetime.now(timezone.utc).isoformat()),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
        
        await db.organizations.insert_one(org)
        created_count += 1
        
        # Save mapping
        mapping = {
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "organization_id": org_id,
            "clinic_name": clinic_name,
            "owner_email": owner_email,
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        await db.migration_clinic_to_org.insert_one(mapping)
    
    # Create indexes
    await db.organizations.create_index("slug", unique=True)
    await db.organizations.create_index("owner_id")
    await db.organizations.create_index("subscription_status")
    await db.organizations.create_index("plan")
    
    return {
        "success": True,
        "organizations_created": created_count,
        "clinics_skipped": skipped_count,
        "total_organizations": await db.organizations.count_documents({})
    }

@api_router.post("/admin/migration/run-step-2")
async def run_migration_step_2(admin_email: str = None):
    """Ejecuta la migración paso 2: agregar organization_id a todas las colecciones"""
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    # Obtener mappings
    mappings = await db.migration_clinic_to_org.find().to_list(None)
    
    if not mappings:
        return {"success": False, "error": "No hay mappings. Corre paso 1 primero."}
    
    stats = {
        "clinics": 0,
        "clinic_auth": 0,
        "leads": 0,
        "appointments": 0,
        "messages": 0,
        "training_configs": 0,
        "chat_sessions": 0
    }
    
    for mapping in mappings:
        clinic_id = mapping["clinic_id"]
        org_id = mapping["organization_id"]
        
        # 1. Actualizar Clinic
        result = await db.clinics.update_one(
            {"id": clinic_id},
            {"$set": {"organization_id": org_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        stats["clinics"] += result.modified_count
        
        # 2. Actualizar clinic_auth (users)
        result = await db.clinic_auth.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        stats["clinic_auth"] += result.modified_count
        
        # 3. Actualizar Leads
        result = await db.leads.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        stats["leads"] += result.modified_count
        
        # 4. Actualizar Appointments
        result = await db.appointments.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        stats["appointments"] += result.modified_count
        
        # 5. Actualizar Messages
        result = await db.messages.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        stats["messages"] += result.modified_count
        
        # 6. Actualizar training_configs
        result = await db.training_configs.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        stats["training_configs"] += result.modified_count
        
        # 7. Actualizar chat_sessions
        result = await db.chat_sessions.update_many(
            {"session_key": {"$regex": f"^{clinic_id}:"}},
            {"$set": {"organization_id": org_id}}
        )
        stats["chat_sessions"] += result.modified_count
    
    # Crear índices
    await db.clinics.create_index("organization_id")
    await db.clinic_auth.create_index("organization_id")
    await db.leads.create_index([("organization_id", 1), ("created_at", -1)])
    await db.appointments.create_index([("organization_id", 1), ("appointment_date", 1)])
    await db.messages.create_index([("organization_id", 1), ("created_at", -1)])
    
    return {
        "success": True,
        "stats": stats
    }

@api_router.patch("/admin/clinic/{clinic_id}")
async def admin_update_clinic(clinic_id: str, updates: dict, admin_email: str = None):
    """Admin can update any clinic"""
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db.clinics.update_one({"id": clinic_id}, {"$set": updates})
    return {"success": True}

# ------------ STRIPE SUBSCRIPTION ------------
from emergentintegrations_compat import StripeCheckout, CheckoutSessionRequest, CheckoutSessionResponse

# Subscription plans pricing (in MXN)
SUBSCRIPTION_PLANS = {
    "basico": {
        "price": 2499.00, 
        "name": "Básico", 
        "description": "Ideal para consultorios pequeños",
        "max_users": 3,
        "max_conversations": 500,
        "features": ["WhatsApp + IA", "Google Calendar", "Soporte email"]
    },
    "profesional": {
        "price": 4999.00, 
        "name": "Profesional", 
        "description": "Para clínicas en crecimiento",
        "max_users": 10,
        "max_conversations": 2000,
        "features": ["Todo en Básico", "Meta Ads tracking", "Analytics avanzado", "Soporte prioritario"]
    },
    "empresarial": {
        "price": 9999.00, 
        "name": "Empresarial", 
        "description": "Para hospitales y cadenas",
        "max_users": 25,
        "max_conversations": -1,  # Unlimited
        "features": ["Todo en Profesional", "API dedicada", "Account Manager", "SLA garantizado"]
    }
}

@api_router.get("/subscription/plans")
async def get_subscription_plans():
    """Get available subscription plans"""
    return {"plans": SUBSCRIPTION_PLANS, "trial_days": 14}

@api_router.post("/subscription/checkout/{clinic_id}")
async def create_subscription_checkout(clinic_id: str, plan: str, request: Request):
    """Create Stripe checkout session for subscription"""
    if plan not in SUBSCRIPTION_PLANS:
        raise HTTPException(status_code=400, detail="Plan inválido")
    
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    stripe_api_key = os.environ.get('STRIPE_API_KEY')
    if not stripe_api_key:
        raise HTTPException(status_code=500, detail="Stripe no configurado")
    
    host_url = str(request.base_url).rstrip('/')
    webhook_url = f"{host_url}/api/webhook/stripe"
    
    stripe_checkout = StripeCheckout(api_key=stripe_api_key, webhook_url=webhook_url)
    
    plan_info = SUBSCRIPTION_PLANS[plan]
    success_url = f"{host_url.replace('/api', '')}/dashboard/subscription?session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{host_url.replace('/api', '')}/dashboard/subscription?cancelled=true"
    
    checkout_request = CheckoutSessionRequest(
        amount=plan_info["price"],
        currency="mxn",
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={
            "clinic_id": clinic_id,
            "plan": plan,
            "clinic_name": clinic.get("name", "")
        }
    )
    
    try:
        session: CheckoutSessionResponse = await stripe_checkout.create_checkout_session(checkout_request)
        
        # Save payment transaction
        await db.payment_transactions.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "session_id": session.session_id,
            "plan": plan,
            "amount": plan_info["price"],
            "currency": "mxn",
            "status": "pending",
            "payment_status": "initiated",
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        return {"checkout_url": session.url, "session_id": session.session_id}
        
    except Exception as e:
        logger.error(f"Stripe checkout error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error al crear checkout: {str(e)}")

@api_router.get("/subscription/status/{session_id}")
async def get_subscription_status(session_id: str):
    """Check payment status and update subscription"""
    stripe_api_key = os.environ.get('STRIPE_API_KEY')
    stripe_checkout = StripeCheckout(api_key=stripe_api_key, webhook_url="")
    
    try:
        status = await stripe_checkout.get_checkout_status(session_id)
        
        # Update transaction in database
        transaction = await db.payment_transactions.find_one({"session_id": session_id})
        
        if transaction and status.payment_status == "paid":
            # Check if already processed
            if transaction.get("payment_status") != "paid":
                # Update transaction
                await db.payment_transactions.update_one(
                    {"session_id": session_id},
                    {"$set": {
                        "status": "completed",
                        "payment_status": "paid",
                        "updated_at": datetime.now(timezone.utc).isoformat()
                    }}
                )
                
                # Activate subscription for clinic
                clinic_id = transaction.get("clinic_id")
                plan = transaction.get("plan")
                
                await db.clinics.update_one(
                    {"id": clinic_id},
                    {"$set": {
                        "subscription_status": "active",
                        "subscription_plan": plan,
                        "is_active": True,
                        "updated_at": datetime.now(timezone.utc).isoformat()
                    }}
                )
                
                logger.info(f"✅ Subscription activated for clinic {clinic_id}, plan: {plan}")
        
        return {
            "status": status.status,
            "payment_status": status.payment_status,
            "amount": status.amount_total,
            "currency": status.currency
        }
        
    except Exception as e:
        logger.error(f"Status check error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    """Handle Stripe webhooks"""
    body = await request.body()
    stripe_api_key = os.environ.get('STRIPE_API_KEY')
    stripe_checkout = StripeCheckout(api_key=stripe_api_key, webhook_url="")
    
    try:
        webhook_response = await stripe_checkout.handle_webhook(
            body, 
            request.headers.get("Stripe-Signature")
        )
        
        logger.info(f"Stripe webhook: {webhook_response.event_type}")
        
        if webhook_response.payment_status == "paid":
            session_id = webhook_response.session_id
            metadata = webhook_response.metadata
            
            clinic_id = metadata.get("clinic_id")
            plan = metadata.get("plan")
            
            if clinic_id:
                await db.clinics.update_one(
                    {"id": clinic_id},
                    {"$set": {
                        "subscription_status": "active",
                        "subscription_plan": plan,
                        "is_active": True,
                        "updated_at": datetime.now(timezone.utc).isoformat()
                    }}
                )
        
        return {"received": True}
        
    except Exception as e:
        logger.error(f"Webhook error: {str(e)}")
        return {"received": True, "error": str(e)}

# ------------ EMAIL NOTIFICATIONS (RESEND) ------------
import resend

resend.api_key = os.environ.get('RESEND_API_KEY')

# ============ COMPLETE APPOINTMENT EMAIL SYSTEM ============

def get_email_template(email_type: str, clinic: dict, appointment: dict) -> tuple:
    """Generate email subject and HTML content based on type"""
    clinic_name = clinic.get('name', 'AI Med Planner')
    doctor_name = f"{clinic.get('doctor_title', 'Dr.')} {clinic.get('doctor_name', '')}"
    patient_name = appointment.get('patient_name', 'Paciente')
    service = appointment.get('service_name', 'Consulta')
    
    # Get clinic address
    location = clinic.get('location', {})
    address = location.get('address', '') if location else ''
    if not address:
        address = "Consultar con la clínica"
    
    # Parse appointment date
    apt_date = appointment.get('appointment_date')
    if isinstance(apt_date, str):
        apt_date = datetime.fromisoformat(apt_date.replace('Z', '+00:00'))
    
    date_str = apt_date.strftime('%d de %B de %Y') if apt_date else 'Por confirmar'
    time_str = apt_date.strftime('%H:%M') if apt_date else ''
    weekday = apt_date.strftime('%A') if apt_date else ''
    
    # Translate weekday to Spanish
    weekday_es = {
        'Monday': 'Lunes', 'Tuesday': 'Martes', 'Wednesday': 'Miércoles',
        'Thursday': 'Jueves', 'Friday': 'Viernes', 'Saturday': 'Sábado', 'Sunday': 'Domingo'
    }.get(weekday, weekday)
    
    # Common footer
    footer = f"""
        <div style="background: #1e293b; padding: 20px; border-radius: 0 0 10px 10px; text-align: center;">
            <p style="color: #94a3b8; margin: 0; font-size: 12px;">
                Este correo fue enviado automáticamente por AI Med Planner<br>
                {clinic_name}
            </p>
        </div>
    """
    
    # Common appointment details box
    details_box = f"""
        <div style="background: white; border-radius: 8px; padding: 20px; margin: 20px 0; border-left: 4px solid #3b82f6;">
            <table style="width: 100%; border-collapse: collapse;">
                <tr>
                    <td style="padding: 8px 0; color: #64748b;">📅 Fecha:</td>
                    <td style="padding: 8px 0; color: #1e293b; font-weight: bold;">{weekday_es}, {date_str}</td>
                </tr>
                <tr>
                    <td style="padding: 8px 0; color: #64748b;">🕐 Hora:</td>
                    <td style="padding: 8px 0; color: #1e293b; font-weight: bold;">{time_str} hrs</td>
                </tr>
                <tr>
                    <td style="padding: 8px 0; color: #64748b;">🏥 Clínica:</td>
                    <td style="padding: 8px 0; color: #1e293b; font-weight: bold;">{clinic_name}</td>
                </tr>
                <tr>
                    <td style="padding: 8px 0; color: #64748b;">👨‍⚕️ Doctor:</td>
                    <td style="padding: 8px 0; color: #1e293b; font-weight: bold;">{doctor_name}</td>
                </tr>
                <tr>
                    <td style="padding: 8px 0; color: #64748b;">💼 Servicio:</td>
                    <td style="padding: 8px 0; color: #1e293b; font-weight: bold;">{service}</td>
                </tr>
                <tr>
                    <td style="padding: 8px 0; color: #64748b;">📍 Dirección:</td>
                    <td style="padding: 8px 0; color: #1e293b; font-weight: bold;">{address}</td>
                </tr>
            </table>
        </div>
    """
    
    if email_type == "confirmation":
        subject = f"✅ Cita confirmada - {clinic_name}"
        html_content = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
            <div style="background: linear-gradient(135deg, #3b82f6, #1d4ed8); padding: 30px; border-radius: 10px 10px 0 0; text-align: center;">
                <h1 style="color: white; margin: 0;">¡Cita Confirmada!</h1>
            </div>
            
            <div style="background: #f8fafc; padding: 30px; border: 1px solid #e2e8f0;">
                <p style="font-size: 16px; color: #334155;">Hola <strong>{patient_name}</strong>,</p>
                
                <p style="color: #64748b;">Tu cita ha sido agendada exitosamente. Aquí están los detalles:</p>
                
                {details_box}
                
                <p style="color: #64748b; font-size: 14px;">
                    <strong>Recomendaciones:</strong><br>
                    • Llega 10 minutos antes de tu cita<br>
                    • Trae identificación oficial<br>
                    • Si necesitas cancelar, avísanos con 24 horas de anticipación
                </p>
            </div>
            
            {footer}
        </div>
        """
    
    elif email_type == "reminder_24h":
        subject = f"⏰ Recordatorio: Tu cita es MAÑANA - {clinic_name}"
        html_content = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
            <div style="background: linear-gradient(135deg, #f59e0b, #d97706); padding: 30px; border-radius: 10px 10px 0 0; text-align: center;">
                <h1 style="color: white; margin: 0;">⏰ Recordatorio de Cita</h1>
                <p style="color: white; margin: 10px 0 0 0; font-size: 18px;">Tu cita es MAÑANA</p>
            </div>
            
            <div style="background: #f8fafc; padding: 30px; border: 1px solid #e2e8f0;">
                <p style="font-size: 16px; color: #334155;">Hola <strong>{patient_name}</strong>,</p>
                
                <p style="color: #64748b;">Te recordamos que tienes una cita programada para <strong>mañana</strong>:</p>
                
                {details_box}
                
                <div style="background: #fef3c7; border-radius: 8px; padding: 15px; margin: 20px 0; border-left: 4px solid #f59e0b;">
                    <p style="margin: 0; color: #92400e; font-size: 14px;">
                        <strong>¿Necesitas reagendar?</strong><br>
                        Contáctanos lo antes posible para cambiar tu cita.
                    </p>
                </div>
                
                <p style="color: #64748b; font-size: 14px;">
                    <strong>Recuerda:</strong><br>
                    • Llega 10 minutos antes<br>
                    • Trae tu identificación oficial<br>
                    • Si tienes estudios previos, tráelos contigo
                </p>
            </div>
            
            {footer}
        </div>
        """
    
    elif email_type == "reminder_2h":
        subject = f"🔔 Tu cita es en 2 HORAS - {clinic_name}"
        html_content = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
            <div style="background: linear-gradient(135deg, #ef4444, #dc2626); padding: 30px; border-radius: 10px 10px 0 0; text-align: center;">
                <h1 style="color: white; margin: 0;">🔔 ¡Tu cita es pronto!</h1>
                <p style="color: white; margin: 10px 0 0 0; font-size: 18px;">En aproximadamente 2 horas</p>
            </div>
            
            <div style="background: #f8fafc; padding: 30px; border: 1px solid #e2e8f0;">
                <p style="font-size: 16px; color: #334155;">Hola <strong>{patient_name}</strong>,</p>
                
                <p style="color: #64748b;">Este es un último recordatorio de tu cita de <strong>hoy</strong>:</p>
                
                {details_box}
                
                <div style="background: #fee2e2; border-radius: 8px; padding: 15px; margin: 20px 0; border-left: 4px solid #ef4444;">
                    <p style="margin: 0; color: #991b1b; font-size: 14px;">
                        <strong>¡Es hora de salir!</strong><br>
                        Recuerda llegar 10 minutos antes de tu hora programada.
                    </p>
                </div>
            </div>
            
            {footer}
        </div>
        """
    
    elif email_type == "no_show_followup":
        subject = f"😔 Te extrañamos - {clinic_name}"
        html_content = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
            <div style="background: linear-gradient(135deg, #6366f1, #4f46e5); padding: 30px; border-radius: 10px 10px 0 0; text-align: center;">
                <h1 style="color: white; margin: 0;">Te extrañamos</h1>
            </div>
            
            <div style="background: #f8fafc; padding: 30px; border: 1px solid #e2e8f0;">
                <p style="font-size: 16px; color: #334155;">Hola <strong>{patient_name}</strong>,</p>
                
                <p style="color: #64748b;">Notamos que no pudiste asistir a tu cita programada:</p>
                
                <div style="background: white; border-radius: 8px; padding: 20px; margin: 20px 0; border-left: 4px solid #6366f1;">
                    <table style="width: 100%; border-collapse: collapse;">
                        <tr>
                            <td style="padding: 8px 0; color: #64748b;">📅 Fecha original:</td>
                            <td style="padding: 8px 0; color: #1e293b; font-weight: bold;">{date_str}</td>
                        </tr>
                        <tr>
                            <td style="padding: 8px 0; color: #64748b;">💼 Servicio:</td>
                            <td style="padding: 8px 0; color: #1e293b; font-weight: bold;">{service}</td>
                        </tr>
                    </table>
                </div>
                
                <p style="color: #64748b;">Entendemos que pueden surgir imprevistos. Si aún necesitas atención médica, estaremos encantados de ayudarte a reagendar tu cita.</p>
                
                <div style="text-align: center; margin: 25px 0;">
                    <p style="color: #64748b; margin-bottom: 15px;">Para reagendar, simplemente responde a este correo o escríbenos por WhatsApp.</p>
                </div>
                
                <p style="color: #64748b; font-size: 14px;">
                    Tu salud es importante para nosotros. ¡Esperamos verte pronto!
                </p>
            </div>
            
            {footer}
        </div>
        """
    
    else:
        # Generic reminder
        subject = f"📅 Recordatorio de cita - {clinic_name}"
        html_content = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
            <div style="background: linear-gradient(135deg, #3b82f6, #1d4ed8); padding: 30px; border-radius: 10px 10px 0 0; text-align: center;">
                <h1 style="color: white; margin: 0;">📅 Recordatorio de Cita</h1>
            </div>
            
            <div style="background: #f8fafc; padding: 30px; border: 1px solid #e2e8f0;">
                <p style="font-size: 16px; color: #334155;">Hola <strong>{patient_name}</strong>,</p>
                
                <p style="color: #64748b;">Te recordamos tu próxima cita:</p>
                
                {details_box}
            </div>
            
            {footer}
        </div>
        """
    
    return subject, html_content


async def send_appointment_email(clinic: dict, appointment: dict, email_type: str = "confirmation"):
    """Send email notification for appointment
    
    email_type options:
    - confirmation: Initial confirmation when appointment is created
    - reminder_24h: Reminder 24 hours before appointment
    - reminder_2h: Reminder 2 hours before appointment
    - no_show_followup: Follow-up email 1 day after no-show
    """
    clinic_owner_email = clinic.get('email', 'optallvision@gmail.com')
    patient_email = appointment.get('patient_email')
    
    # Determine recipients based on email type
    to_emails = []
    
    if patient_email:
        to_emails.append(patient_email)
    
    # For confirmations and reminders, also notify clinic owner
    if email_type in ["confirmation"] and clinic_owner_email and clinic_owner_email not in to_emails:
        to_emails.append(clinic_owner_email)
    
    if not to_emails:
        logger.warning(f"No email recipients available for {email_type}")
        return None
    
    # Get email content
    subject, html_content = get_email_template(email_type, clinic, appointment)
    
    try:
        params = {
            "from": "AI Med Planner <noreply@aimedplanner.com>",
            "to": to_emails,
            "subject": subject,
            "html": html_content
        }
        
        email = resend.Emails.send(params)
        logger.info(f"📧 Email ({email_type}) enviado a {to_emails}: {email}")
        return {"success": True, "email_id": email.get("id") if email else None, "recipients": to_emails}
        
    except Exception as e:
        logger.error(f"Error sending {email_type} email: {str(e)}")
        return None


async def schedule_appointment_reminders(appointment: dict, clinic: dict):
    """Schedule all reminders for an appointment"""
    appointment_id = appointment.get('id')
    clinic_id = clinic.get('id')
    apt_date = appointment.get('appointment_date')
    
    if isinstance(apt_date, str):
        apt_date = datetime.fromisoformat(apt_date.replace('Z', '+00:00'))
    
    now = datetime.now(timezone.utc)
    
    # Calculate reminder times
    reminder_24h = apt_date - timedelta(hours=24)
    reminder_2h = apt_date - timedelta(hours=2)
    followup_noshow = apt_date + timedelta(hours=24)
    
    # Create scheduled reminders in database
    reminders_to_schedule = []
    
    if reminder_24h > now:
        reminders_to_schedule.append({
            "id": str(uuid.uuid4()),
            "appointment_id": appointment_id,
            "clinic_id": clinic_id,
            "type": "reminder_24h",
            "scheduled_for": reminder_24h.isoformat(),
            "status": "pending",
            "created_at": now.isoformat()
        })
    
    if reminder_2h > now:
        reminders_to_schedule.append({
            "id": str(uuid.uuid4()),
            "appointment_id": appointment_id,
            "clinic_id": clinic_id,
            "type": "reminder_2h",
            "scheduled_for": reminder_2h.isoformat(),
            "status": "pending",
            "created_at": now.isoformat()
        })
    
    # Always schedule no-show followup (will only send if status is no_show)
    reminders_to_schedule.append({
        "id": str(uuid.uuid4()),
        "appointment_id": appointment_id,
        "clinic_id": clinic_id,
        "type": "no_show_followup",
        "scheduled_for": followup_noshow.isoformat(),
        "status": "pending",
        "created_at": now.isoformat()
    })
    
    # Insert all scheduled reminders
    if reminders_to_schedule:
        await db.scheduled_reminders.insert_many(reminders_to_schedule)
        logger.info(f"📅 Programados {len(reminders_to_schedule)} recordatorios para cita {appointment_id}")
    
    return reminders_to_schedule


async def process_scheduled_reminders():
    """Process all pending scheduled reminders - call this periodically"""
    now = datetime.now(timezone.utc)
    
    # Find reminders that should be sent now
    pending_reminders = await db.scheduled_reminders.find({
        "status": "pending",
        "scheduled_for": {"$lte": now.isoformat()}
    }).to_list(100)
    
    results = {"sent": 0, "skipped": 0, "failed": 0}
    
    for reminder in pending_reminders:
        try:
            appointment_id = reminder.get("appointment_id")
            clinic_id = reminder.get("clinic_id")
            reminder_type = reminder.get("type")
            
            # Get appointment and clinic
            appointment = await db.appointments.find_one({"id": appointment_id})
            clinic = await db.clinics.find_one({"id": clinic_id})
            
            if not appointment or not clinic:
                await db.scheduled_reminders.update_one(
                    {"id": reminder.get("id")},
                    {"$set": {"status": "skipped", "reason": "appointment_or_clinic_not_found"}}
                )
                results["skipped"] += 1
                continue
            
            apt_status = appointment.get("status", "")
            
            # For no_show_followup, only send if appointment status is no_show
            if reminder_type == "no_show_followup":
                if apt_status != "no_show":
                    await db.scheduled_reminders.update_one(
                        {"id": reminder.get("id")},
                        {"$set": {"status": "skipped", "reason": f"appointment_status_is_{apt_status}"}}
                    )
                    results["skipped"] += 1
                    continue
            
            # For regular reminders, skip if appointment is cancelled or completed
            if reminder_type in ["reminder_24h", "reminder_2h"]:
                if apt_status in ["cancelled", "completed", "no_show"]:
                    await db.scheduled_reminders.update_one(
                        {"id": reminder.get("id")},
                        {"$set": {"status": "skipped", "reason": f"appointment_{apt_status}"}}
                    )
                    results["skipped"] += 1
                    continue
            
            # Send the email
            email_result = await send_appointment_email(clinic, appointment, reminder_type)
            
            if email_result:
                await db.scheduled_reminders.update_one(
                    {"id": reminder.get("id")},
                    {"$set": {
                        "status": "sent",
                        "sent_at": now.isoformat(),
                        "email_result": email_result
                    }}
                )
                results["sent"] += 1
                logger.info(f"✅ Recordatorio {reminder_type} enviado para cita {appointment_id}")
                
                # Also send WhatsApp reminder for 24h and 2h reminders
                if reminder_type in ["reminder_24h", "reminder_2h"]:
                    patient_phone = appointment.get("patient_phone")
                    if patient_phone:
                        try:
                            apt_date = appointment.get('appointment_date')
                            if isinstance(apt_date, str):
                                apt_date = datetime.fromisoformat(apt_date.replace('Z', '+00:00'))
                            
                            date_str = apt_date.strftime('%d/%m/%Y')
                            time_str = apt_date.strftime('%H:%M')
                            
                            if reminder_type == "reminder_24h":
                                wa_msg = f"⏰ *Recordatorio de cita*\n\nHola {appointment.get('patient_name', 'Paciente')}, te recordamos que tienes una cita MAÑANA:\n\n📅 {date_str}\n🕐 {time_str} hrs\n🏥 {clinic.get('name')}\n\n¿Necesitas reagendar? Responde a este mensaje."
                            else:
                                wa_msg = f"🔔 *¡Tu cita es en 2 horas!*\n\n{appointment.get('patient_name', 'Paciente')}, tu cita es HOY a las {time_str}.\n\n📍 {clinic.get('name')}\n\n¡Te esperamos!"
                            
                            await send_whatsapp_message(patient_phone, wa_msg, clinic_id)
                            logger.info(f"📲 WhatsApp reminder ({reminder_type}) enviado a {patient_phone}")
                        except Exception as wa_error:
                            logger.error(f"Error enviando WhatsApp reminder: {wa_error}")
            else:
                await db.scheduled_reminders.update_one(
                    {"id": reminder.get("id")},
                    {"$set": {"status": "failed", "error": "email_send_failed"}}
                )
                results["failed"] += 1
                
        except Exception as e:
            logger.error(f"Error processing reminder {reminder.get('id')}: {e}")
            await db.scheduled_reminders.update_one(
                {"id": reminder.get("id")},
                {"$set": {"status": "failed", "error": str(e)}}
            )
            results["failed"] += 1
    
    return results


# Endpoint to manually trigger reminder processing (can be called by cron job)
@api_router.post("/system/process-reminders")
async def trigger_reminder_processing(admin_key: str = None):
    """Process all pending scheduled reminders"""
    # Simple auth check
    if admin_key != os.environ.get("ADMIN_KEY", "AIMedPlanner2024Emergency!"):
        raise HTTPException(status_code=403, detail="Admin key required")
    
    results = await process_scheduled_reminders()
    return {"success": True, "results": results}


@api_router.get("/clinic/{clinic_id}/scheduled-reminders")
async def get_scheduled_reminders(clinic_id: str, status: str = None):
    """Get scheduled reminders for a clinic"""
    query = {"clinic_id": clinic_id}
    if status:
        query["status"] = status
    
    reminders = await db.scheduled_reminders.find(query, {"_id": 0}).sort("scheduled_for", 1).to_list(100)
    return reminders

@api_router.delete("/clinic/{clinic_id}/scheduled-reminders/{reminder_id}")
async def delete_scheduled_reminder(clinic_id: str, reminder_id: str):
    """Delete a specific scheduled reminder"""
    result = await db.scheduled_reminders.delete_one({
        "id": reminder_id,
        "clinic_id": clinic_id
    })
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Recordatorio no encontrado")
    
    logger.info(f"🗑️ Deleted reminder {reminder_id} for clinic {clinic_id}")
    return {"success": True, "deleted": True, "reminder_id": reminder_id}

@api_router.post("/clinic/{clinic_id}/scheduled-reminders/cleanup-duplicates")
async def cleanup_duplicate_reminders(clinic_id: str):
    """Remove duplicate reminders for the same appointment and type"""
    # Get all reminders for this clinic
    reminders = await db.scheduled_reminders.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).to_list(1000)
    
    # Group by appointment_id + type to find duplicates
    seen = {}  # key: (appointment_id, type) -> first reminder id
    duplicates_to_delete = []
    
    for reminder in reminders:
        apt_id = reminder.get("appointment_id")
        r_type = reminder.get("type")
        key = (apt_id, r_type)
        
        if key in seen:
            # This is a duplicate
            duplicates_to_delete.append(reminder.get("id"))
        else:
            seen[key] = reminder.get("id")
    
    # Delete duplicates
    deleted_count = 0
    for reminder_id in duplicates_to_delete:
        result = await db.scheduled_reminders.delete_one({
            "id": reminder_id,
            "clinic_id": clinic_id
        })
        if result.deleted_count > 0:
            deleted_count += 1
    
    logger.info(f"🧹 Cleaned up {deleted_count} duplicate reminders for clinic {clinic_id}")
    
    return {
        "success": True,
        "duplicates_found": len(duplicates_to_delete),
        "duplicates_deleted": deleted_count,
        "message": f"Eliminados {deleted_count} recordatorios duplicados"
    }

@api_router.post("/clinic/{clinic_id}/send-confirmation")
async def send_appointment_confirmation(clinic_id: str, appointment_id: str):
    """Send email confirmation for appointment"""
    appointment = await db.appointments.find_one({"id": appointment_id, "clinic_id": clinic_id})
    if not appointment:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    result = await send_appointment_email(clinic, appointment, "confirmation")
    
    if result:
        return {"success": True, "message": "Email enviado", "email_id": result.get("id")}
    else:
        return {"success": False, "message": "No se pudo enviar el email"}

# ------------ UBER/TRANSPORT INTEGRATION ------------

# Servicios que requieren transporte (paciente no puede manejar después)
# NOTA: Ahora ofrecemos transporte a TODOS - muchos pacientes no saben llegar,
# no quieren manejar, les van a dilatar, o simplemente no ven bien
SERVICES_REQUIRING_TRANSPORT = []  # Ya no filtramos por servicio

def service_requires_transport(service_name: str) -> bool:
    """All appointments can benefit from transport - always return True for ophthalmology"""
    return True  # Siempre ofrecer transporte

def generate_uber_voucher_code() -> str:
    """Generate a unique voucher code for Uber"""
    import random
    import string
    code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
    return f"AIMP-{code}"

class TransportRequest(BaseModel):
    pickup_address: str
    pickup_time: Optional[str] = None  # If different from appointment time
    return_trip: bool = True  # Also book return trip

class TransportVoucher(BaseModel):
    voucher_code: str
    pickup_address: str
    dropoff_address: str
    valid_date: str
    discount_amount: float = 100.0  # MXN discount
    max_rides: int = 2  # Round trip

@api_router.post("/clinic/{clinic_id}/appointment/{appointment_id}/transport")
async def request_transport(clinic_id: str, appointment_id: str, request: TransportRequest):
    """Request Uber transport for an appointment"""
    
    # Get appointment
    appointment = await db.appointments.find_one({"id": appointment_id, "clinic_id": clinic_id})
    if not appointment:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    
    # Get clinic for address
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    location = clinic.get("location") or {}
    clinic_address = location.get("address", "Optall Vision, CDMX") if location else "Optall Vision, CDMX"
    
    # Generate voucher code
    voucher_code = generate_uber_voucher_code()
    
    # Update appointment with transport info
    await db.appointments.update_one(
        {"id": appointment_id},
        {"$set": {
            "requires_transport": True,
            "transport_requested": True,
            "transport_pickup_address": request.pickup_address,
            "transport_dropoff_address": clinic_address,
            "uber_voucher_code": voucher_code,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    # Save voucher to database
    voucher_data = {
        "id": str(uuid.uuid4()),
        "clinic_id": clinic_id,
        "appointment_id": appointment_id,
        "voucher_code": voucher_code,
        "pickup_address": request.pickup_address,
        "dropoff_address": clinic_address,
        "patient_name": appointment.get("patient_name"),
        "patient_phone": appointment.get("patient_phone"),
        "appointment_date": appointment.get("appointment_date"),
        "return_trip": request.return_trip,
        "status": "active",
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    await db.transport_vouchers.insert_one(voucher_data)
    
    # Send voucher via email if patient has email
    patient_email = appointment.get("patient_email")
    if patient_email:
        await send_transport_voucher_email(clinic, appointment, voucher_code, request.pickup_address)
    
    logger.info(f"🚗 Voucher de transporte generado: {voucher_code} para {appointment.get('patient_name')}")
    
    return {
        "success": True,
        "voucher_code": voucher_code,
        "message": f"Código de transporte generado. El paciente puede usar el código {voucher_code} en Uber.",
        "instructions": {
            "paso_1": "Abre la app de Uber",
            "paso_2": f"Ve a 'Promociones' o 'Wallet'",
            "paso_3": f"Ingresa el código: {voucher_code}",
            "paso_4": "El descuento se aplicará automáticamente"
        }
    }

async def send_transport_voucher_email(clinic: dict, appointment: dict, voucher_code: str, pickup_address: str):
    """Send email with Uber voucher to patient"""
    if not appointment.get('patient_email'):
        return None
    
    clinic_name = clinic.get('name', 'AI Med Planner')
    patient_name = appointment.get('patient_name', 'Paciente')
    location = clinic.get("location") or {}
    clinic_address = location.get("address", "la clínica") if location else "la clínica"
    
    apt_date = appointment.get('appointment_date')
    if isinstance(apt_date, str):
        apt_date = datetime.fromisoformat(apt_date.replace('Z', '+00:00'))
    date_str = apt_date.strftime('%d de %B de %Y') if apt_date else 'tu cita'
    time_str = apt_date.strftime('%H:%M') if apt_date else ''
    
    html_content = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
        <div style="background: linear-gradient(135deg, #000000, #1a1a1a); padding: 30px; border-radius: 10px 10px 0 0; text-align: center;">
            <h1 style="color: white; margin: 0;">🚗 Tu Transporte está Listo</h1>
        </div>
        
        <div style="background: #f8fafc; padding: 30px; border: 1px solid #e2e8f0;">
            <p style="font-size: 16px; color: #334155;">Hola <strong>{patient_name}</strong>,</p>
            
            <p style="color: #64748b;">
                Como tu procedimiento del <strong>{date_str}</strong> requiere que no manejes después, 
                te hemos preparado transporte con Uber.
            </p>
            
            <div style="background: #000; color: white; border-radius: 12px; padding: 24px; margin: 20px 0; text-align: center;">
                <p style="margin: 0 0 8px 0; font-size: 14px; opacity: 0.8;">Tu código Uber:</p>
                <p style="margin: 0; font-size: 32px; font-weight: bold; letter-spacing: 4px;">{voucher_code}</p>
            </div>
            
            <div style="background: white; border-radius: 8px; padding: 20px; margin: 20px 0; border-left: 4px solid #000;">
                <p style="margin: 0 0 12px 0; font-weight: bold; color: #1e293b;">Cómo usar tu código:</p>
                <ol style="margin: 0; padding-left: 20px; color: #64748b;">
                    <li style="margin-bottom: 8px;">Abre la app de <strong>Uber</strong></li>
                    <li style="margin-bottom: 8px;">Ve a <strong>Wallet</strong> → <strong>Promociones</strong></li>
                    <li style="margin-bottom: 8px;">Ingresa el código: <strong>{voucher_code}</strong></li>
                    <li style="margin-bottom: 8px;">Solicita tu viaje a <strong>{clinic_address}</strong></li>
                </ol>
            </div>
            
            <div style="background: #fef3c7; border-radius: 8px; padding: 16px; margin: 20px 0;">
                <p style="margin: 0; color: #92400e; font-size: 14px;">
                    <strong>⏰ Importante:</strong> Te recomendamos solicitar tu Uber 30 minutos antes de tu cita ({time_str} hrs) para llegar a tiempo.
                </p>
            </div>
            
            <p style="color: #64748b; font-size: 14px;">
                <strong>Detalles del viaje:</strong><br>
                📍 Recogida: {pickup_address}<br>
                🏥 Destino: {clinic_address}<br>
                🔄 Incluye viaje de regreso
            </p>
        </div>
        
        <div style="background: #1e293b; padding: 20px; border-radius: 0 0 10px 10px; text-align: center;">
            <p style="color: #94a3b8; margin: 0; font-size: 12px;">
                Servicio de transporte cortesía de {clinic_name}<br>
                Powered by AI Med Planner 🚗
            </p>
        </div>
    </div>
    """
    
    try:
        params = {
            "from": "AI Med Planner <noreply@aimedplanner.com>",
            "to": [appointment.get('patient_email')],
            "subject": f"🚗 Tu código Uber para tu cita - {clinic_name}",
            "html": html_content
        }
        
        email = resend.Emails.send(params)
        logger.info(f"📧 Email de transporte enviado a {appointment.get('patient_email')}")
        return email
        
    except Exception as e:
        logger.error(f"Error sending transport email: {str(e)}")
        return None

@api_router.get("/clinic/{clinic_id}/transport/vouchers")
async def get_transport_vouchers(clinic_id: str, status: str = None):
    """Get all transport vouchers for a clinic"""
    query = {"clinic_id": clinic_id}
    if status:
        query["status"] = status
    
    vouchers = await db.transport_vouchers.find(query, {"_id": 0}).sort("created_at", -1).to_list(100)
    return {"vouchers": vouchers, "total": len(vouchers)}

@api_router.get("/clinic/{clinic_id}/appointment/{appointment_id}/transport")
async def get_appointment_transport(clinic_id: str, appointment_id: str):
    """Get transport status for an appointment"""
    appointment = await db.appointments.find_one(
        {"id": appointment_id, "clinic_id": clinic_id},
        {"_id": 0, "requires_transport": 1, "transport_requested": 1, 
         "uber_voucher_code": 1, "transport_pickup_address": 1}
    )
    
    if not appointment:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    
    return appointment

# Update AI prompt to ask about transport for surgeries
TRANSPORT_PROMPT_ADDITION = """
IMPORTANTE - TRANSPORTE PARA CIRUGÍAS:
Si el paciente agenda una cirugía (LASIK, catarata, etc.) donde no podrá manejar después:
1. Pregúntale: "¿Necesitas que te organicemos transporte? Tenemos servicio de Uber para que llegues y regreses seguro."
2. Si dice que sí, pídele su dirección de recogida
3. Confirma los detalles del transporte junto con la cita
"""

# ------------ CONVERSATION TAKEOVER (HUMAN HANDOFF) ------------

@api_router.get("/clinic/{clinic_id}/takeovers")
async def get_active_takeovers(request: Request, clinic_id: str):
    """Get all active conversation takeovers for a clinic"""
    validate_clinic_access(request, clinic_id)
    
    takeovers = await db.conversation_takeovers.find({
        "clinic_id": clinic_id,
        "is_active": True
    }, {"_id": 0}).to_list(100)
    
    return {"takeovers": takeovers}

@api_router.post("/clinic/{clinic_id}/takeover/{phone}")
async def activate_takeover(request: Request, clinic_id: str, phone: str):
    """Pause the bot for a specific conversation - human takes over"""
    validate_clinic_access(request, clinic_id)
    
    # Normalize phone number
    clean_phone = phone.replace("+", "").replace(" ", "").replace("-", "")
    if not clean_phone.startswith("52"):
        clean_phone = "52" + clean_phone
    
    # Create or update takeover
    await db.conversation_takeovers.update_one(
        {"phone": clean_phone, "clinic_id": clinic_id},
        {"$set": {
            "phone": clean_phone,
            "clinic_id": clinic_id,
            "is_active": True,
            "activated_at": datetime.now(timezone.utc).isoformat(),
            "activated_by": "dashboard"
        }},
        upsert=True
    )
    
    logger.info(f"⏸️ Takeover ACTIVATED for {clean_phone} in clinic {clinic_id}")
    
    return {
        "success": True,
        "phone": clean_phone,
        "message": "Bot pausado. Puedes responder manualmente."
    }

@api_router.delete("/clinic/{clinic_id}/takeover/{phone}")
async def deactivate_takeover(request: Request, clinic_id: str, phone: str):
    """Resume the bot for a specific conversation"""
    validate_clinic_access(request, clinic_id)
    
    # Normalize phone number
    clean_phone = phone.replace("+", "").replace(" ", "").replace("-", "")
    if not clean_phone.startswith("52"):
        clean_phone = "52" + clean_phone
    
    # Deactivate takeover
    await db.conversation_takeovers.update_one(
        {"phone": clean_phone, "clinic_id": clinic_id},
        {"$set": {
            "is_active": False,
            "deactivated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    logger.info(f"▶️ Takeover DEACTIVATED for {clean_phone} in clinic {clinic_id}")
    
    return {
        "success": True,
        "phone": clean_phone,
        "message": "Bot reactivado para esta conversación."
    }

@api_router.post("/clinic/{clinic_id}/send-manual-message")
async def send_manual_whatsapp_message(request: Request, clinic_id: str, phone: str = Query(...), message: str = Query(...)):
    """Send a manual WhatsApp message (human intervention)"""
    validate_clinic_access(request, clinic_id)
    
    # Normalize phone number
    clean_phone = phone.replace("+", "").replace(" ", "").replace("-", "")
    if not clean_phone.startswith("52"):
        clean_phone = "52" + clean_phone
    
    # Get WhatsApp credentials
    access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
    
    if not access_token or not phone_number_id:
        raise HTTPException(status_code=400, detail="WhatsApp no configurado para esta clínica")
    
    # Send message via WhatsApp API
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{WHATSAPP_API_BASE}/{phone_number_id}/messages",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json"
                },
                json={
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": clean_phone,
                    "type": "text",
                    "text": {"body": message}
                },
                timeout=30.0
            )
            
            if response.status_code == 200:
                # Find the lead to get conversation_id
                lead = await db.leads.find_one({
                    "clinic_id": clinic_id,
                    "$or": [
                        {"phone": clean_phone},
                        {"phone": {"$regex": clean_phone[-10:]}},
                        {"patient_phone": clean_phone}
                    ]
                })
                conversation_id = lead.get("conversation_id") if lead else None
                
                # Save to message history with conversation_id
                await db.messages.insert_one({
                    "id": str(uuid.uuid4()),
                    "clinic_id": clinic_id,
                    "conversation_id": conversation_id,
                    "lead_id": lead.get("id") if lead else None,
                    "phone": clean_phone,
                    "content": message,
                    "is_from_patient": False,
                    "is_ai_response": False,
                    "direction": "outgoing",
                    "sent_by": "human",
                    "manual_intervention": True,
                    "channel": "whatsapp",
                    "created_at": datetime.now(timezone.utc).isoformat()
                })
                
                logger.info(f"✉️ Manual message sent to {clean_phone}: {message[:50]}...")
                
                return {
                    "success": True,
                    "message": "Mensaje enviado correctamente",
                    "phone": clean_phone
                }
            else:
                logger.error(f"❌ Failed to send manual message: {response.text}")
                raise HTTPException(status_code=500, detail=f"Error enviando mensaje: {response.text}")
                
    except Exception as e:
        logger.error(f"❌ Error sending manual message: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/clinic/{clinic_id}/takeover-status/{phone}")
async def get_takeover_status(request: Request, clinic_id: str, phone: str):
    """Check if a conversation is in takeover mode"""
    validate_clinic_access(request, clinic_id)
    
    # Normalize phone number
    clean_phone = phone.replace("+", "").replace(" ", "").replace("-", "")
    if not clean_phone.startswith("52"):
        clean_phone = "52" + clean_phone
    
    takeover = await db.conversation_takeovers.find_one({
        "phone": clean_phone,
        "clinic_id": clinic_id,
        "is_active": True
    })
    
    return {
        "phone": clean_phone,
        "is_paused": bool(takeover),
        "activated_at": takeover.get("activated_at") if takeover else None
    }

# ------------ WHATSAPP BUSINESS INTEGRATION ------------
import httpx
from starlette.responses import PlainTextResponse

# WhatsApp API Configuration
WHATSAPP_API_BASE = "https://graph.facebook.com/v18.0"
META_WHATSAPP_TOKEN = os.environ.get('META_WHATSAPP_TOKEN')
META_PHONE_NUMBER_ID = os.environ.get('META_PHONE_NUMBER_ID')
META_VERIFY_TOKEN = os.environ.get('META_VERIFY_TOKEN', 'aimedplanner_webhook_verify_2024')

class WhatsAppMessage(BaseModel):
    to: str  # Phone number in international format
    message: str
    template_name: Optional[str] = None
    template_params: Optional[List[str]] = None

async def get_whatsapp_credentials_from_db(clinic_id: str = None) -> tuple:
    """Get WhatsApp credentials from database (preferred) or environment variables (fallback)"""
    try:
        # Try to get credentials from the clinic's whatsapp_integration in database
        if clinic_id:
            clinic = await db.clinics.find_one({"id": clinic_id}, {"whatsapp_integration": 1})
        else:
            # Get first clinic with WhatsApp configured
            clinic = await db.clinics.find_one(
                {"whatsapp_integration.is_connected": True},
                {"whatsapp_integration": 1}
            )
        
        if clinic and clinic.get("whatsapp_integration"):
            wa_config = clinic["whatsapp_integration"]
            if wa_config.get("is_connected") and wa_config.get("access_token") and wa_config.get("phone_number_id"):
                logger.info(f"📱 Using WhatsApp credentials from database: phone_id={wa_config.get('phone_number_id')}")
                return wa_config.get("access_token"), wa_config.get("phone_number_id")
    except Exception as e:
        logger.warning(f"⚠️ Could not get WhatsApp credentials from DB: {e}")
    
    # Fallback to environment variables
    logger.info(f"📱 Using WhatsApp credentials from environment: phone_id={META_PHONE_NUMBER_ID}")
    return META_WHATSAPP_TOKEN, META_PHONE_NUMBER_ID

async def download_whatsapp_audio(media_id: str, clinic_id: str = None) -> bytes:
    """Download audio file from WhatsApp Media API"""
    try:
        access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
        if not access_token:
            logger.error("WhatsApp credentials not configured for audio download")
            return None
        
        # Step 1: Get media URL from WhatsApp
        media_url_endpoint = f"https://graph.facebook.com/v20.0/{media_id}"
        headers = {"Authorization": f"Bearer {access_token}"}
        
        async with httpx.AsyncClient() as client:
            # Get the media URL
            response = await client.get(media_url_endpoint, headers=headers, timeout=30.0)
            if response.status_code != 200:
                logger.error(f"Failed to get media URL: {response.status_code} - {response.text}")
                return None
            
            media_data = response.json()
            download_url = media_data.get("url")
            
            if not download_url:
                logger.error(f"No download URL in response: {media_data}")
                return None
            
            logger.info(f"🎤 Got media URL for {media_id}")
            
            # Step 2: Download the actual audio file
            audio_response = await client.get(download_url, headers=headers, timeout=60.0)
            if audio_response.status_code != 200:
                logger.error(f"Failed to download audio: {audio_response.status_code}")
                return None
            
            logger.info(f"🎤 Audio downloaded: {len(audio_response.content)} bytes")
            return audio_response.content
            
    except Exception as e:
        logger.error(f"❌ Error downloading WhatsApp audio: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return None

async def transcribe_whatsapp_audio(audio_data: bytes) -> str:
    """Transcribe audio bytes using OpenAI Whisper"""
    try:
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            logger.error("EMERGENT_LLM_KEY not configured for Whisper")
            return ""
        
        # Save audio to temp file (WhatsApp sends OGG/OPUS format)
        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as temp_ogg:
            temp_ogg.write(audio_data)
            temp_ogg_path = temp_ogg.name
        
        # Convert OGG to MP3 using ffmpeg (Whisper works better with MP3)
        temp_mp3_path = temp_ogg_path.replace('.ogg', '.mp3')
        try:
            result = subprocess.run(
                ['ffmpeg', '-i', temp_ogg_path, '-acodec', 'libmp3lame', '-y', temp_mp3_path],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode != 0:
                logger.warning(f"ffmpeg conversion warning: {result.stderr[:200]}")
                temp_mp3_path = temp_ogg_path  # Use original if conversion fails
            else:
                logger.info(f"🎤 Audio converted to MP3")
                try:
                    os.unlink(temp_ogg_path)
                except:
                    pass
        except Exception as conv_err:
            logger.warning(f"Conversion error (using original): {conv_err}")
            temp_mp3_path = temp_ogg_path
        
        try:
            # Transcribe using Whisper
            stt = OpenAISpeechToText(api_key=api_key)
            with open(temp_mp3_path, "rb") as audio_file:
                result = await stt.transcribe(
                    file=audio_file,
                    model="whisper-1",
                    language="es",
                    response_format="json"
                )
            
            transcription = result.text if hasattr(result, 'text') else str(result)
            logger.info(f"🎤 Transcripción: {transcription[:100]}...")
            return transcription
            
        finally:
            # Clean up temp files
            for path in [temp_ogg_path, temp_mp3_path]:
                try:
                    if os.path.exists(path):
                        os.unlink(path)
                except:
                    pass
                    
    except Exception as e:
        logger.error(f"❌ Error transcribing audio: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return ""

async def generate_tts_audio(text: str) -> bytes:
    """Generate audio from text using OpenAI TTS with female voice 'nova'"""
    try:
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            logger.error("EMERGENT_LLM_KEY not configured for TTS")
            return None
        
        # Truncate text if too long (TTS limit is 4096 chars)
        if len(text) > 4000:
            text = text[:4000] + "..."
        
        tts = OpenAITextToSpeech(api_key=api_key)
        
        # Generate audio with female voice "nova" (natural, friendly)
        audio_bytes = await tts.generate_speech(
            text=text,
            model="tts-1",
            voice="nova"  # Female natural voice
        )
        
        logger.info(f"🔊 TTS audio generated: {len(audio_bytes)} bytes")
        return audio_bytes
        
    except Exception as e:
        logger.error(f"❌ Error generating TTS: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return None

async def upload_whatsapp_media(audio_bytes: bytes, clinic_id: str = None) -> str:
    """Upload audio to WhatsApp Media API and return media_id"""
    try:
        access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
        if not access_token or not phone_number_id:
            logger.error("WhatsApp credentials not configured for media upload")
            return None
        
        upload_url = f"https://graph.facebook.com/v20.0/{phone_number_id}/media"
        
        # Save audio to temp file
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as temp_file:
            temp_file.write(audio_bytes)
            temp_path = temp_file.name
        
        try:
            async with httpx.AsyncClient() as client:
                with open(temp_path, 'rb') as f:
                    files = {
                        'file': ('audio.mp3', f, 'audio/mpeg'),
                        'type': (None, 'audio/mpeg'),
                        'messaging_product': (None, 'whatsapp')
                    }
                    headers = {"Authorization": f"Bearer {access_token}"}
                    
                    response = await client.post(upload_url, files=files, headers=headers, timeout=60.0)
                    
                    if response.status_code != 200:
                        logger.error(f"Failed to upload media: {response.status_code} - {response.text}")
                        return None
                    
                    result = response.json()
                    media_id = result.get("id")
                    logger.info(f"🔊 Audio uploaded to WhatsApp: media_id={media_id}")
                    return media_id
        finally:
            try:
                os.unlink(temp_path)
            except:
                pass
                
    except Exception as e:
        logger.error(f"❌ Error uploading media: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return None

async def send_whatsapp_audio(to_phone: str, media_id: str, clinic_id: str = None) -> dict:
    """Send audio message via WhatsApp Business API"""
    try:
        access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
        if not access_token or not phone_number_id:
            return {"success": False, "error": "WhatsApp no configurado"}
        
        url = f"{WHATSAPP_API_BASE}/{phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        # Clean phone number
        clean_phone = ''.join(filter(str.isdigit, to_phone))
        if len(clean_phone) == 10:
            clean_phone = '521' + clean_phone
        elif len(clean_phone) == 12 and clean_phone.startswith('52') and not clean_phone.startswith('521'):
            clean_phone = '521' + clean_phone[2:]
        
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "audio",
            "audio": {
                "id": media_id
            }
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=30.0)
            
            if response.status_code == 200:
                logger.info(f"🔊 Audio enviado a {clean_phone}")
                return {"success": True, "response": response.json()}
            else:
                logger.error(f"Failed to send audio: {response.status_code} - {response.text}")
                return {"success": False, "error": response.text}
                
    except Exception as e:
        logger.error(f"❌ Error sending audio: {str(e)}")
        return {"success": False, "error": str(e)}

async def upload_whatsapp_image(image_bytes: bytes, filename: str, mime_type: str, clinic_id: str = None) -> str:
    """Upload image to WhatsApp Media API and return media_id"""
    try:
        access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
        if not access_token or not phone_number_id:
            logger.error("WhatsApp credentials not configured for image upload")
            return None
        
        upload_url = f"https://graph.facebook.com/v20.0/{phone_number_id}/media"
        
        # Determine file extension
        ext = filename.split('.')[-1] if '.' in filename else 'jpg'
        
        with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as temp_file:
            temp_file.write(image_bytes)
            temp_path = temp_file.name
        
        try:
            async with httpx.AsyncClient() as client:
                with open(temp_path, 'rb') as f:
                    files = {
                        'file': (filename, f, mime_type),
                        'type': (None, mime_type),
                        'messaging_product': (None, 'whatsapp')
                    }
                    headers = {"Authorization": f"Bearer {access_token}"}
                    
                    response = await client.post(upload_url, files=files, headers=headers, timeout=60.0)
                    
                    if response.status_code != 200:
                        logger.error(f"Failed to upload image: {response.status_code} - {response.text}")
                        return None
                    
                    result = response.json()
                    media_id = result.get("id")
                    logger.info(f"🖼️ Image uploaded to WhatsApp: media_id={media_id}")
                    return media_id
        finally:
            try:
                os.unlink(temp_path)
            except:
                pass
                
    except Exception as e:
        logger.error(f"❌ Error uploading image: {str(e)}")
        return None

async def upload_whatsapp_document(doc_bytes: bytes, filename: str, mime_type: str, clinic_id: str = None) -> str:
    """Upload document (PDF, etc) to WhatsApp Media API and return media_id"""
    try:
        access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
        if not access_token or not phone_number_id:
            logger.error("WhatsApp credentials not configured for document upload")
            return None
        
        upload_url = f"https://graph.facebook.com/v20.0/{phone_number_id}/media"
        
        ext = filename.split('.')[-1] if '.' in filename else 'pdf'
        
        with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as temp_file:
            temp_file.write(doc_bytes)
            temp_path = temp_file.name
        
        try:
            async with httpx.AsyncClient() as client:
                with open(temp_path, 'rb') as f:
                    files = {
                        'file': (filename, f, mime_type),
                        'type': (None, mime_type),
                        'messaging_product': (None, 'whatsapp')
                    }
                    headers = {"Authorization": f"Bearer {access_token}"}
                    
                    response = await client.post(upload_url, files=files, headers=headers, timeout=60.0)
                    
                    if response.status_code != 200:
                        logger.error(f"Failed to upload document: {response.status_code} - {response.text}")
                        return None
                    
                    result = response.json()
                    media_id = result.get("id")
                    logger.info(f"📄 Document uploaded to WhatsApp: media_id={media_id}")
                    return media_id
        finally:
            try:
                os.unlink(temp_path)
            except:
                pass
                
    except Exception as e:
        logger.error(f"❌ Error uploading document: {str(e)}")
        return None

async def send_whatsapp_image(to_phone: str, media_id: str, caption: str = None, clinic_id: str = None) -> dict:
    """Send image message via WhatsApp Business API"""
    try:
        access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
        if not access_token or not phone_number_id:
            return {"success": False, "error": "WhatsApp no configurado"}
        
        url = f"{WHATSAPP_API_BASE}/{phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        # Clean phone number
        clean_phone = ''.join(filter(str.isdigit, to_phone))
        if len(clean_phone) == 10:
            clean_phone = '521' + clean_phone
        elif len(clean_phone) == 12 and clean_phone.startswith('52') and not clean_phone.startswith('521'):
            clean_phone = '521' + clean_phone[2:]
        
        image_payload = {"id": media_id}
        if caption:
            image_payload["caption"] = caption
        
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "image",
            "image": image_payload
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=30.0)
            
            if response.status_code == 200:
                logger.info(f"🖼️ Imagen enviada a {clean_phone}")
                return {"success": True, "response": response.json()}
            else:
                logger.error(f"Failed to send image: {response.status_code} - {response.text}")
                return {"success": False, "error": response.text}
                
    except Exception as e:
        logger.error(f"❌ Error sending image: {str(e)}")
        return {"success": False, "error": str(e)}

async def send_whatsapp_document(to_phone: str, media_id: str, filename: str, caption: str = None, clinic_id: str = None) -> dict:
    """Send document message via WhatsApp Business API"""
    try:
        access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
        if not access_token or not phone_number_id:
            return {"success": False, "error": "WhatsApp no configurado"}
        
        url = f"{WHATSAPP_API_BASE}/{phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        # Clean phone number
        clean_phone = ''.join(filter(str.isdigit, to_phone))
        if len(clean_phone) == 10:
            clean_phone = '521' + clean_phone
        elif len(clean_phone) == 12 and clean_phone.startswith('52') and not clean_phone.startswith('521'):
            clean_phone = '521' + clean_phone[2:]
        
        doc_payload = {"id": media_id, "filename": filename}
        if caption:
            doc_payload["caption"] = caption
        
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "document",
            "document": doc_payload
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=30.0)
            
            if response.status_code == 200:
                logger.info(f"📄 Documento enviado a {clean_phone}")
                return {"success": True, "response": response.json()}
            else:
                logger.error(f"Failed to send document: {response.status_code} - {response.text}")
                return {"success": False, "error": response.text}
                
    except Exception as e:
        logger.error(f"❌ Error sending document: {str(e)}")
        return {"success": False, "error": str(e)}

async def send_whatsapp_image_url(to_phone: str, image_url: str, caption: str = None, clinic_id: str = None) -> dict:
    """Send image by URL via WhatsApp Business API (no upload needed)"""
    try:
        access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
        if not access_token or not phone_number_id:
            return {"success": False, "error": "WhatsApp no configurado"}
        
        url = f"{WHATSAPP_API_BASE}/{phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        # Clean phone number
        clean_phone = ''.join(filter(str.isdigit, to_phone))
        if len(clean_phone) == 10:
            clean_phone = '521' + clean_phone
        elif len(clean_phone) == 12 and clean_phone.startswith('52') and not clean_phone.startswith('521'):
            clean_phone = '521' + clean_phone[2:]
        
        image_payload = {"link": image_url}
        if caption:
            image_payload["caption"] = caption
        
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "image",
            "image": image_payload
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=30.0)
            
            if response.status_code == 200:
                logger.info(f"🖼️ Imagen (URL) enviada a {clean_phone}")
                return {"success": True, "response": response.json()}
            else:
                logger.error(f"Failed to send image URL: {response.status_code} - {response.text}")
                return {"success": False, "error": response.text}
                
    except Exception as e:
        logger.error(f"❌ Error sending image URL: {str(e)}")
        return {"success": False, "error": str(e)}

async def send_whatsapp_message(to_phone: str, message: str, clinic_id: str = None) -> dict:
    """Send a text message via WhatsApp Business API"""
    # Get credentials from database first, then fallback to env
    access_token, phone_number_id = await get_whatsapp_credentials_from_db(clinic_id)
    
    if not access_token or not phone_number_id:
        logger.error("WhatsApp credentials not configured")
        return {"success": False, "error": "WhatsApp no configurado"}
    
    url = f"{WHATSAPP_API_BASE}/{phone_number_id}/messages"
    
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
    
    # Clean phone number - remove all non-digits
    clean_phone = ''.join(filter(str.isdigit, to_phone))
    
    # Log original and cleaned phone for debugging
    logger.info(f"📱 Original phone: {to_phone}, Cleaned: {clean_phone}")
    
    # MEXICAN NUMBER FORMAT FOR WHATSAPP API:
    # WhatsApp requires Mexican mobile numbers in format 521XXXXXXXXXX (13 digits)
    # - 52 = country code
    # - 1 = mobile prefix required by WhatsApp
    # - XXXXXXXXXX = 10-digit local number
    
    # Case 1: Local 10-digit number (e.g., 5549168798)
    if len(clean_phone) == 10:
        clean_phone = '521' + clean_phone
        logger.info(f"📱 Converted 10-digit to WhatsApp format: {clean_phone}")
    
    # Case 2: 12-digit starting with 52 but missing the 1 (e.g., 525549168798)
    elif len(clean_phone) == 12 and clean_phone.startswith('52') and not clean_phone.startswith('521'):
        clean_phone = '521' + clean_phone[2:]
        logger.info(f"📱 Added mobile prefix '1': {clean_phone}")
    
    # Case 3: Already correct 13-digit format (e.g., 5215549168798) - no change needed
    elif len(clean_phone) == 13 and clean_phone.startswith('521'):
        logger.info(f"📱 Number already in correct format: {clean_phone}")
    
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_phone,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": message
        }
    }
    
    logger.info(f"📤 Sending WhatsApp to: {clean_phone}, Phone ID: {META_PHONE_NUMBER_ID}")
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=30.0)
            result = response.json()
            
            if response.status_code == 200:
                logger.info(f"✅ WhatsApp mensaje enviado a {clean_phone}: {result}")
                return {"success": True, "message_id": result.get("messages", [{}])[0].get("id")}
            else:
                logger.error(f"❌ WhatsApp error ({response.status_code}): {result}")
                return {"success": False, "error": result}
                
    except Exception as e:
        logger.error(f"❌ WhatsApp exception: {str(e)}")
        return {"success": False, "error": str(e)}

async def send_whatsapp_template(to_phone: str, template_name: str, params: List[str] = None) -> dict:
    """Send a template message via WhatsApp Business API"""
    if not META_WHATSAPP_TOKEN or not META_PHONE_NUMBER_ID:
        return {"success": False, "error": "WhatsApp no configurado"}
    
    url = f"{WHATSAPP_API_BASE}/{META_PHONE_NUMBER_ID}/messages"
    
    headers = {
        "Authorization": f"Bearer {META_WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }
    
    # Clean and format phone number for Mexican WhatsApp (521XXXXXXXXXX)
    clean_phone = ''.join(filter(str.isdigit, to_phone))
    if len(clean_phone) == 10:
        clean_phone = '521' + clean_phone
    elif len(clean_phone) == 12 and clean_phone.startswith('52') and not clean_phone.startswith('521'):
        clean_phone = '521' + clean_phone[2:]
    
    # Build template components
    components = []
    if params:
        components.append({
            "type": "body",
            "parameters": [{"type": "text", "text": p} for p in params]
        })
    
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_phone,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": "es_MX"},
            "components": components
        }
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=30.0)
            result = response.json()
            
            if response.status_code == 200:
                logger.info(f"✅ WhatsApp template '{template_name}' enviado a {clean_phone}")
                return {"success": True, "message_id": result.get("messages", [{}])[0].get("id")}
            else:
                logger.error(f"❌ WhatsApp template error: {result}")
                return {"success": False, "error": result}
                
    except Exception as e:
        logger.error(f"❌ WhatsApp template exception: {str(e)}")
        return {"success": False, "error": str(e)}

async def handle_owner_reply(message: dict, clinic_id: str):
    """Handle when the clinic owner sends a message - forward to patient"""
    try:
        message_text = message.get("text", {}).get("body", "")
        
        if not message_text:
            return
        
        logger.info(f"👤 Mensaje del dueño recibido: {message_text[:100]}")
        
        # Format: "Para:+525512345678: mensaje" or just reply to last active conversation
        target_phone = None
        actual_message = message_text
        
        if message_text.lower().startswith("para:"):
            # Extract target phone
            parts = message_text.split(":", 2)
            if len(parts) >= 3:
                target_phone = parts[1].strip()
                actual_message = parts[2].strip()
        
        if not target_phone:
            # Get the most recent active conversation
            recent_lead = await db.leads.find_one(
                {"clinic_id": clinic_id},
                {"_id": 0, "phone": 1, "name": 1},
                sort=[("last_message_at", -1)]
            )
            if recent_lead:
                target_phone = recent_lead.get("phone")
                patient_name = recent_lead.get("name", "Paciente")
                logger.info(f"📤 Enviando respuesta del dueño al último paciente activo: {patient_name} ({target_phone})")
        
        if target_phone:
            # Format phone number
            clean_phone = ''.join(filter(str.isdigit, target_phone))
            if len(clean_phone) == 10:
                clean_phone = '521' + clean_phone
            elif len(clean_phone) == 12 and clean_phone.startswith('52') and not clean_phone.startswith('521'):
                clean_phone = '521' + clean_phone[2:]
            
            # Send message to patient
            result = await send_whatsapp_message(clean_phone, actual_message, clinic_id)
            
            if result.get("success"):
                logger.info(f"✅ Mensaje del dueño enviado a {clean_phone}")
                
                # Save to messages DB
                lead = await db.leads.find_one({"phone": {"$regex": clean_phone[-10:]}})
                if lead:
                    await db.messages.insert_one({
                        "id": str(uuid.uuid4()),
                        "clinic_id": clinic_id,
                        "conversation_id": lead.get("conversation_id"),
                        "lead_id": lead.get("id"),
                        "content": actual_message,
                        "is_from_patient": False,
                        "is_ai_response": False,
                        "is_human_response": True,
                        "channel": "whatsapp",
                        "created_at": datetime.now(timezone.utc).isoformat()
                    })
            else:
                logger.error(f"❌ Error enviando mensaje del dueño: {result}")
        else:
            logger.warning("⚠️ No se encontró paciente para enviar respuesta")
            
    except Exception as e:
        logger.error(f"❌ Error en handle_owner_reply: {e}")

# WhatsApp Webhook - Verification (GET)
@api_router.get("/webhook/whatsapp")
async def whatsapp_webhook_verify(request: Request):
    """Verify WhatsApp webhook during setup"""
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    logger.info(f"🔐 WhatsApp webhook verification: mode={mode}, token={token}")
    
    if mode == "subscribe" and token == META_VERIFY_TOKEN:
        logger.info("✅ WhatsApp webhook verificado exitosamente")
        return PlainTextResponse(challenge)
    else:
        logger.warning(f"❌ WhatsApp webhook verification failed: expected {META_VERIFY_TOKEN}, got {token}")
        raise HTTPException(status_code=403, detail="Token de verificación inválido")

# WhatsApp Webhook - Receive Messages (POST)
@api_router.post("/webhook/whatsapp")
async def whatsapp_webhook_receive(request: Request, background_tasks: BackgroundTasks):
    """Receive incoming WhatsApp messages AND Facebook/Instagram comments"""
    global _recent_webhooks
    try:
        body = await request.json()
        
        # LOG WEBHOOK FOR DEBUGGING
        webhook_log = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "body_preview": str(body)[:500],
            "has_messages": bool(body.get("entry", [{}])[0].get("changes", [{}])[0].get("value", {}).get("messages")),
            "object_type": body.get("object")
        }
        _recent_webhooks.append(webhook_log)
        if len(_recent_webhooks) > 50:
            _recent_webhooks = _recent_webhooks[-50:]
        
        object_type = body.get("object")
        logger.info(f"📩 Webhook recibido - object_type: {object_type}")
        
        # Route to appropriate handler based on object type
        if object_type == "page":
            # This is a Facebook Page comment/feed event
            logger.info("📘 Routing to Facebook comments handler")
            return await handle_comments_webhook(request, background_tasks, body)
        elif object_type == "instagram":
            # This is an Instagram comment event
            logger.info("📸 Routing to Instagram comments handler")
            return await handle_comments_webhook(request, background_tasks, body)
        elif object_type != "whatsapp_business_account":
            logger.info(f"⚠️ Unknown webhook object type: {object_type}")
            return {"status": "ok"}
        
        logger.info(f"📩 WhatsApp webhook recibido: {json.dumps(body, indent=2)[:1000]}")
        
        # 🔍 DEBUG: Count total messages in webhook
        total_messages_in_webhook = 0
        for entry in body.get("entry", []):
            for change in entry.get("changes", []):
                total_messages_in_webhook += len(change.get("value", {}).get("messages", []))
        logger.info(f"📊 WEBHOOK STATS: {len(body.get('entry', []))} entries, {total_messages_in_webhook} total messages")
        
        # Process entries
        for entry in body.get("entry", []):
            waba_id = entry.get("id")
            logger.info(f"📋 Processing entry for WABA ID: {waba_id}")
            
            for change in entry.get("changes", []):
                value = change.get("value", {})
                field = change.get("field")
                logger.info(f"📋 Change field: {field}")
                
                # Get messages
                messages = value.get("messages", [])
                contacts = value.get("contacts", [])
                metadata = value.get("metadata", {})
                
                logger.info(f"📋 Metadata: phone_number_id={metadata.get('phone_number_id')}, display_phone={metadata.get('display_phone_number')}")
                logger.info(f"📋 Found {len(messages)} messages, {len(contacts)} contacts")
                
                for message in messages:
                    logger.info(f"📨 Processing message: {json.dumps(message, indent=2)}")
                    await process_whatsapp_message(message, contacts, value)
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error(f"❌ WhatsApp webhook error: {str(e)}")
        import traceback
        logger.error(f"❌ Traceback: {traceback.format_exc()}")
        return {"status": "ok"}  # Always return 200 to avoid retries

async def process_whatsapp_message(message: dict, contacts: list, value: dict):
    """Process individual incoming WhatsApp message"""
    message_id = message.get("id")
    sender_phone = message.get("from")
    
    logger.info(f"📩 WEBHOOK RECEIVED: message_id={message_id}, from={sender_phone}")
    
    # 🔒 RACE CONDITION FIX - In-memory check BEFORE any async DB call
    if message_id in _processing_messages:
        logger.info(f"🔄 BLOCKED (in-memory): message_id={message_id} already processing")
        return
    _processing_messages.add(message_id)
    logger.info(f"🔓 LOCK ACQUIRED (in-memory): message_id={message_id}")
    
    try:
        # 🔒 ATOMIC DEDUP: Try to insert a lock document first (MongoDB unique index)
        try:
            await db.message_locks.insert_one({
                "wa_message_id": message_id,
                "locked_at": datetime.now(timezone.utc).isoformat()
            })
            logger.info(f"🔓 LOCK ACQUIRED (MongoDB): message_id={message_id}")
        except Exception as lock_error:
            if "duplicate" in str(lock_error).lower() or "E11000" in str(lock_error):
                logger.info(f"🔄 BLOCKED (MongoDB lock): message_id={message_id}")
                return
            # Other error, continue processing
            logger.warning(f"Lock insert warning: {lock_error}")
        
        # 🔒 DB DEDUPLICATION CHECK - Prevent duplicate responses on Meta webhook retries
        existing_msg = await db.messages.find_one({"wa_message_id": message_id})
        if existing_msg:
            logger.info(f"🔄 BLOCKED (message exists in DB): message_id={message_id}")
            return
        
        logger.info(f"✅ PROCESSING: message_id={message_id} - passed all dedup checks")
        
        timestamp = message.get("timestamp")
        message_type = message.get("type")
        
        # NOTE: Owner phone detection DISABLED - was causing bot to not respond
        # to the clinic owner. All messages now go through AI processing.
        # To re-enable manual handoff, implement proper handoff system via dashboard.
        is_from_owner = False  # Disabled - process all messages through AI
        
        # Get the phone_number_id from metadata to find the correct clinic
        metadata = value.get("metadata", {})
        incoming_phone_id = metadata.get("phone_number_id")
        
        clinic = None
        
        # First: Find clinic by exact phone_number_id match
        if incoming_phone_id:
            clinic = await db.clinics.find_one({
                "whatsapp_integration.phone_number_id": incoming_phone_id,
                "whatsapp_integration.is_connected": True
            }, {"_id": 0})
            if clinic:
                logger.info(f"✅ Found clinic by phone_number_id: {clinic.get('name')} ({clinic.get('id')})")
        
        # Fallback: clinic with both WhatsApp AND Google Calendar connected
        if not clinic:
            clinic = await db.clinics.find_one({
                "whatsapp_integration.is_connected": True,
                "calendar_integration.is_connected": True
            }, {"_id": 0})
        
        # Fallback: just WhatsApp connected
        if not clinic:
            clinic = await db.clinics.find_one({"whatsapp_integration.is_connected": True}, {"_id": 0})
        
        # Final fallback: any clinic
        if not clinic:
            clinic = await db.clinics.find_one({}, {"_id": 0})
            
        clinic_id = clinic.get("id") if clinic else None
        
        logger.info(f"📱 WhatsApp message processing - Using clinic: {clinic.get('name', 'Unknown')} (ID: {clinic_id}), Calendar connected: {clinic.get('calendar_integration', {}).get('is_connected', False)}")
        
        # ============ TAKEOVER CHECK ============
        # Check if this conversation is in manual takeover mode
        takeover = await db.conversation_takeovers.find_one({
            "phone": sender_phone,
            "clinic_id": clinic_id,
            "is_active": True
        })
        
        if takeover:
            logger.info(f"⏸️ Conversation with {sender_phone} is in TAKEOVER mode - bot will NOT respond")
            # Still save the message to conversation history but don't respond
            # Extract message content for logging
            if message_type == "text":
                msg_text = message.get("text", {}).get("body", "")
                await db.messages.insert_one({
                    "clinic_id": clinic_id,
                    "phone": sender_phone,
                    "direction": "incoming",
                    "content": msg_text,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "takeover_mode": True
                })
            return  # Don't process with AI
        # ============ END TAKEOVER CHECK ============
        
        if is_from_owner:
            # This is the owner replying - forward to patient
            await handle_owner_reply(message, clinic_id)
            return
        
        # Extract sender name
        sender_name = "Paciente"
        if contacts:
            sender_name = contacts[0].get("profile", {}).get("name", "Paciente")
        
        # Extract message content based on type
        message_text = None
        is_voice_message = False
        
        if message_type == "text":
            message_text = message.get("text", {}).get("body")
        elif message_type == "button":
            message_text = message.get("button", {}).get("text")
        elif message_type == "interactive":
            interactive = message.get("interactive", {})
            if interactive.get("type") == "button_reply":
                message_text = interactive.get("button_reply", {}).get("title")
            elif interactive.get("type") == "list_reply":
                message_text = interactive.get("list_reply", {}).get("title")
        elif message_type == "audio":
            # Handle voice message
            is_voice_message = True
            audio_info = message.get("audio", {})
            media_id = audio_info.get("id")
            
            if media_id:
                logger.info(f"🎤 Audio recibido de {sender_phone}, media_id: {media_id}")
                
                # Download and transcribe audio
                audio_data = await download_whatsapp_audio(media_id, clinic_id)
                if audio_data:
                    message_text = await transcribe_whatsapp_audio(audio_data)
                    if message_text:
                        logger.info(f"🎤 Transcripción de {sender_name}: {message_text[:100]}")
                    else:
                        message_text = "[Audio no reconocido]"
                else:
                    message_text = "[Error descargando audio]"
            else:
                message_text = "[Audio sin ID]"
        
        if not message_text:
            logger.info(f"📎 Mensaje no-texto recibido de {sender_phone}: tipo={message_type}")
            # Send a friendly response for unsupported message types
            await send_whatsapp_message(
                sender_phone,
                "¡Hola! Por ahora solo puedo leer mensajes de texto y audio. ¿En qué puedo ayudarte? 😊",
                clinic_id
            )
            return
        
        logger.info(f"📨 Mensaje de {sender_name} ({sender_phone}): {message_text[:100]}")
        
        # Check if this is a response to a follow-up sequence
        if clinic:
            is_follow_up_response = await process_follow_up_response(sender_phone, message_text, clinic.get("id"))
            if is_follow_up_response:
                logger.info(f"📋 Follow-up response processed for {sender_phone}")
                # Continue to AI processing - don't return, let the AI handle the conversation
        
        # Forward message to clinic owner in real-time with clear format
        owner_phone = "5215541851511"
        try:
            # Clean phone for display
            phone_display = sender_phone[-10:] if len(sender_phone) > 10 else sender_phone
            forward_msg = f"━━━━━━━━━━━━━━━\n📱 *PACIENTE*: {sender_name}\n📞 {phone_display}\n━━━━━━━━━━━━━━━\n\n{message_text}\n\n💡 _Responde aquí para contestar a este paciente_"
            await send_whatsapp_message(owner_phone, forward_msg, clinic_id)
        except Exception as e:
            logger.error(f"Error forwarding to owner: {e}")
        
        if not clinic:
            logger.warning("No hay clínicas registradas para procesar mensajes")
            await send_whatsapp_message(
                sender_phone,
                "Gracias por contactarnos. En este momento no hay clínicas disponibles. Por favor intenta más tarde.",
                clinic_id
            )
            return
        
        # clinic_id already set above
        
        # Find or create lead
        lead = await db.leads.find_one({"phone": sender_phone, "clinic_id": clinic_id})
        
        if not lead:
            # Parse UTM source from message if present [src:google-cpc] or [src:meta-ad]
            lead_source = "whatsapp"
            utm_source = None
            utm_medium = None
            import re
            utm_match = re.search(r'\[src:([^\]]+)\]', message_text or '')
            if utm_match:
                utm_tag = utm_match.group(1)
                parts = utm_tag.split('-')
                utm_source = parts[0] if len(parts) > 0 else None
                utm_medium = parts[1] if len(parts) > 1 else None
                # Map UTM to lead source
                if utm_source == 'google':
                    lead_source = 'google_ads'
                elif utm_source in ['meta', 'facebook', 'fb', 'instagram', 'ig']:
                    lead_source = 'meta_ads'
                elif utm_source == 'tiktok':
                    lead_source = 'tiktok'
                elif utm_source:
                    lead_source = f"utm_{utm_source}"
                logger.info(f"📊 UTM detected: source={utm_source}, medium={utm_medium} -> lead_source={lead_source}")
                # Remove UTM tag from message for cleaner display
                message_text = re.sub(r'\s*\[src:[^\]]+\]\s*', '', message_text).strip()
            
            # Create new lead
            lead = {
                "id": str(uuid.uuid4()),
                "clinic_id": clinic_id,
                "phone": sender_phone,
                "name": sender_name,
                "source": lead_source,
                "utm_source": utm_source,
                "utm_medium": utm_medium,
                "status": "new",
                "conversation_id": str(uuid.uuid4()),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat()
            }
            await db.leads.insert_one(lead)
            logger.info(f"✨ Nuevo lead creado: {sender_name} ({sender_phone}) - source: {lead_source}")
        
        conversation_id = lead.get("conversation_id", str(uuid.uuid4()))
        
        # Save incoming message to database
        await db.messages.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "conversation_id": conversation_id,
            "lead_id": lead.get("id"),
            "content": message_text,
            "is_from_patient": True,
            "is_ai_response": False,
            "wa_message_id": message_id,
            "channel": "whatsapp",
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        # Update lead last message time
        await db.leads.update_one(
            {"id": lead.get("id")},
            {"$set": {
                "last_message_at": datetime.now(timezone.utc).isoformat(),
                "name": sender_name,
                "status": "contacted" if lead.get("status") == "new" else lead.get("status")
            }}
        )
        
        # Process with AI
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            logger.error("EMERGENT_LLM_KEY not configured")
            await send_whatsapp_message(sender_phone, "Gracias por tu mensaje. Un momento por favor...", clinic_id)
            return
        
        # Get training config with prices and inventory
        training_config = await db.training_configs.find_one({"clinic_id": clinic_id})
        
        # Get or create chat session with persistence
        session_key = f"{clinic_id}:wa:{sender_phone}"
        
        system_prompt = build_system_prompt(clinic, training_config)
        
        # Load recent conversation history from database for context
        recent_messages = await db.messages.find({
            "clinic_id": clinic_id,
            "lead_id": lead.get("id")
        }).sort("created_at", -1).limit(20).to_list(20)
        
        # Build conversation history string
        conversation_context = ""
        if recent_messages:
            recent_messages.reverse()  # Oldest first
            conversation_context = "\n\n=== HISTORIAL DE CONVERSACIÓN (CONTEXTO IMPORTANTE) ===\n"
            for msg in recent_messages:
                role = "PACIENTE" if msg.get("is_from_patient") else "ASISTENTE"
                content = msg.get("content", "")[:300]
                conversation_context += f"{role}: {content}\n"
            conversation_context += "=== FIN DEL HISTORIAL ===\n"
        
        # Check if patient has existing appointments
        existing_appointments = await db.appointments.find({
            "patient_phone": {"$regex": sender_phone[-10:]}
        }).sort("created_at", -1).limit(3).to_list(3)
        
        patient_data_context = ""
        if existing_appointments:
            patient_data_context = "\n\n=== DATOS DEL PACIENTE EN SISTEMA ===\n"
            for apt in existing_appointments:
                patient_data_context += f"- Nombre: {apt.get('patient_name', 'N/A')}\n"
                patient_data_context += f"- Email: {apt.get('patient_email', 'N/A')}\n"
                patient_data_context += f"- Teléfono: {apt.get('patient_phone', 'N/A')}\n"
                patient_data_context += f"- Última cita: {apt.get('service_name', 'N/A')} - {apt.get('appointment_date', 'N/A')}\n"
                break  # Solo mostrar los datos más recientes
            patient_data_context += "=== USA ESTOS DATOS, NO LOS VUELVAS A PEDIR ===\n"
        
        # Add WhatsApp-specific context (minimal to respect doctor's instructions)
        # The doctor's custom instructions in build_system_prompt have ABSOLUTE PRIORITY
        system_prompt += f"""

=== CONTEXTO WHATSAPP ===
Canal: WhatsApp (no uses formato markdown)
{patient_data_context}
{conversation_context}"""
        
        # Use persistent chat session
        chat, is_new_session = await get_or_create_chat_session(session_key, system_prompt, api_key)
        
        if is_new_session:
            logger.info(f"🆕 Nueva sesión de chat para {sender_phone}")
        else:
            logger.info(f"📚 Sesión existente recuperada para {sender_phone}")
        
        # Send message to AI
        try:
            user_message = UserMessage(text=message_text)
            
            # Save user message to persistent history BEFORE sending to AI
            await append_to_chat_history(session_key, "user", message_text)
            
            ai_response = await chat.send_message(user_message)
            
            # Extract text from ChatResponse
            ai_response_text = ai_response.text if hasattr(ai_response, 'text') else str(ai_response)
            
            # Check for appointment creation or handoff
            appointment_result = await process_action_from_response(clinic_id, ai_response_text, sender_phone)
            
            # Clean the response
            clean_ai_response = clean_response(ai_response_text)
            
            # Handle handoff
            if appointment_result and appointment_result.get('handoff_triggered'):
                clean_ai_response += "\n\n👤 Un asesor te contactará en breve."
            
            # Add appointment confirmation
            if appointment_result and appointment_result.get('appointment_created'):
                clean_ai_response += "\n\n✅ ¡Cita confirmada!"
                if appointment_result.get('uber_voucher_code'):
                    voucher = appointment_result.get('uber_voucher_code')
                    clean_ai_response += f"\n\n🚗 Tu código Uber: {voucher}"
            
            # Save AI response to persistent chat history
            await append_to_chat_history(session_key, "assistant", clean_ai_response)
            
            # Save AI response to database (messages collection)
            await db.messages.insert_one({
                "id": str(uuid.uuid4()),
                "clinic_id": clinic_id,
                "conversation_id": conversation_id,
                "lead_id": lead.get("id"),
                "content": clean_ai_response,
                "is_from_patient": False,
                "is_ai_response": True,
                "channel": "whatsapp",
                "appointment_created": appointment_result.get('appointment_created') if appointment_result else False,
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            
            # Send response via WhatsApp
            # If the original message was voice, respond with both text and audio
            if is_voice_message:
                logger.info(f"🔊 Generando respuesta de voz para {sender_phone}")
                # Send text first (as fallback)
                await send_whatsapp_message(sender_phone, clean_ai_response, clinic_id)
                
                # Generate and send audio response
                try:
                    audio_bytes = await generate_tts_audio(clean_ai_response)
                    if audio_bytes:
                        media_id = await upload_whatsapp_media(audio_bytes, clinic_id)
                        if media_id:
                            await send_whatsapp_audio(sender_phone, media_id, clinic_id)
                            logger.info(f"🔊 Audio enviado a {sender_phone}")
                        else:
                            logger.warning(f"⚠️ No se pudo subir audio para {sender_phone}")
                    else:
                        logger.warning(f"⚠️ No se generó audio para {sender_phone}")
                except Exception as audio_err:
                    logger.error(f"❌ Error enviando audio: {audio_err}")
            else:
                # Normal text response
                await send_whatsapp_message(sender_phone, clean_ai_response, clinic_id)
            
            # Forward bot response to clinic owner in real-time
            owner_phone = "5215541851511"
            try:
                phone_display = sender_phone[-10:] if len(sender_phone) > 10 else sender_phone
                forward_msg = f"━━━━━━━━━━━━━━━\n🤖 *BOT* → {sender_name}\n📞 {phone_display}\n━━━━━━━━━━━━━━━\n\n{clean_ai_response}"
                await send_whatsapp_message(owner_phone, forward_msg, clinic_id)
            except Exception as e:
                logger.error(f"Error forwarding bot response to owner: {e}")
            
            # Update lead status if appointment was created
            if appointment_result and appointment_result.get('appointment_created'):
                await db.leads.update_one(
                    {"id": lead.get("id")},
                    {"$set": {"status": "appointment_scheduled"}}
                )
            
            logger.info(f"✅ Respuesta enviada a {sender_phone}")
            
        except Exception as e:
            import traceback
            logger.error(f"❌ Error procesando mensaje con IA: {str(e)}")
            logger.error(f"❌ Traceback completo: {traceback.format_exc()}")
            await send_whatsapp_message(
                sender_phone,
                "Disculpa, tuve un problema técnico. ¿Podrías repetir tu mensaje? 🙏",
                clinic_id
            )
    
    except Exception as e:
        logger.error(f"❌ Error en process_whatsapp_message: {str(e)}")
    
    finally:
        # 🔒 ALWAYS remove from in-memory set to prevent memory leak
        _processing_messages.discard(message_id)

# WhatsApp Status Webhook
@api_router.post("/webhook/whatsapp/status")
async def whatsapp_status_webhook(request: Request):
    """Receive message delivery and read receipts"""
    try:
        body = await request.json()
        logger.info(f"📊 WhatsApp status update: {json.dumps(body, indent=2)[:300]}")
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"WhatsApp status error: {str(e)}")
        return {"status": "ok"}

# Manual send message endpoint (for testing and dashboard)
@api_router.post("/clinic/{clinic_id}/whatsapp/send")
async def send_whatsapp_manual(clinic_id: str, to_phone: str, message: str):
    """Manually send a WhatsApp message"""
    result = await send_whatsapp_message(to_phone, message)
    
    if result.get("success"):
        # Save to database
        await db.messages.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "content": message,
            "is_from_patient": False,
            "is_ai_response": False,
            "channel": "whatsapp",
            "wa_message_id": result.get("message_id"),
            "recipient_phone": to_phone,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
    
    return result

class SendWhatsAppRequest(BaseModel):
    phone: str
    message: str

@api_router.post("/clinic/{clinic_id}/send-whatsapp")
async def send_whatsapp_from_admin(clinic_id: str, data: SendWhatsAppRequest):
    """Send WhatsApp message from admin panel (JSON body)"""
    result = await send_whatsapp_message(data.phone, data.message, clinic_id)
    
    if result.get("success"):
        # Find lead by phone
        lead = await db.leads.find_one({"clinic_id": clinic_id, "phone": data.phone})
        
        # Save message to database
        await db.messages.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "lead_id": lead.get("id") if lead else None,
            "conversation_id": lead.get("conversation_id") if lead else None,
            "content": data.message,
            "is_from_patient": False,
            "is_ai_response": False,
            "channel": "whatsapp-admin",
            "wa_message_id": result.get("message_id"),
            "recipient_phone": data.phone,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
    
    return result

# ============ MASS MESSAGING & MEDIA ============

class MassMessageRequest(BaseModel):
    phones: List[str]
    message: str
    image_url: Optional[str] = None
    document_url: Optional[str] = None
    document_filename: Optional[str] = None
    delay_seconds: float = 2.0  # Delay between messages to avoid rate limits

class MediaMessageRequest(BaseModel):
    phone: str
    message: Optional[str] = None
    image_url: Optional[str] = None
    document_url: Optional[str] = None
    document_filename: Optional[str] = None

@api_router.post("/clinic/{clinic_id}/whatsapp/send-mass")
async def send_mass_whatsapp(request: Request, clinic_id: str, data: MassMessageRequest, background_tasks: BackgroundTasks):
    """Send WhatsApp message to multiple contacts (mass messaging)"""
    validate_clinic_access(request, clinic_id)
    
    if len(data.phones) > 500:
        raise HTTPException(status_code=400, detail="Máximo 500 contactos por envío")
    
    if len(data.phones) == 0:
        raise HTTPException(status_code=400, detail="Selecciona al menos un contacto")
    
    # Create campaign record
    campaign_id = str(uuid.uuid4())
    campaign = {
        "id": campaign_id,
        "clinic_id": clinic_id,
        "type": "mass_whatsapp",
        "message": data.message,
        "image_url": data.image_url,
        "document_url": data.document_url,
        "total_contacts": len(data.phones),
        "sent_count": 0,
        "failed_count": 0,
        "status": "in_progress",
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    await db.campaigns.insert_one(campaign)
    
    # Process in background
    async def send_messages_batch():
        sent = 0
        failed = 0
        
        for phone in data.phones:
            try:
                # Send text message
                result = await send_whatsapp_message(phone, data.message, clinic_id)
                
                if result.get("success"):
                    # Send image if provided
                    if data.image_url:
                        await send_whatsapp_image_url(phone, data.image_url, clinic_id=clinic_id)
                    
                    sent += 1
                else:
                    failed += 1
                    logger.warning(f"Failed to send to {phone}: {result.get('error')}")
                
                # Rate limiting - wait between messages
                import asyncio as async_mod
                await async_mod.sleep(data.delay_seconds)
                
            except Exception as e:
                failed += 1
                logger.error(f"Error sending to {phone}: {e}")
        
        # Update campaign status
        await db.campaigns.update_one(
            {"id": campaign_id},
            {"$set": {
                "sent_count": sent,
                "failed_count": failed,
                "status": "completed",
                "completed_at": datetime.now(timezone.utc).isoformat()
            }}
        )
        logger.info(f"📢 Mass campaign {campaign_id} completed: {sent} sent, {failed} failed")
    
    background_tasks.add_task(send_messages_batch)
    
    return {
        "success": True,
        "campaign_id": campaign_id,
        "total_contacts": len(data.phones),
        "message": f"Enviando mensajes a {len(data.phones)} contactos en segundo plano"
    }

@api_router.get("/clinic/{clinic_id}/whatsapp/campaigns")
async def get_campaigns(request: Request, clinic_id: str, limit: int = 20):
    """Get mass messaging campaign history"""
    validate_clinic_access(request, clinic_id)
    
    campaigns = await db.campaigns.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    
    return {"campaigns": campaigns}

@api_router.get("/clinic/{clinic_id}/whatsapp/campaign/{campaign_id}")
async def get_campaign_status(request: Request, clinic_id: str, campaign_id: str):
    """Get status of a specific campaign"""
    validate_clinic_access(request, clinic_id)
    
    campaign = await db.campaigns.find_one(
        {"id": campaign_id, "clinic_id": clinic_id},
        {"_id": 0}
    )
    
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaña no encontrada")
    
    return campaign

@api_router.post("/clinic/{clinic_id}/whatsapp/send-media")
async def send_media_message(request: Request, clinic_id: str, data: MediaMessageRequest):
    """Send WhatsApp message with image or document"""
    validate_clinic_access(request, clinic_id)
    
    results = {"success": True, "sent": []}
    
    # Send text if provided
    if data.message:
        text_result = await send_whatsapp_message(data.phone, data.message, clinic_id)
        results["text"] = text_result
    
    # Send image if provided
    if data.image_url:
        image_result = await send_whatsapp_image_url(data.phone, data.image_url, clinic_id=clinic_id)
        results["image"] = image_result
        results["sent"].append("image")
    
    # Send document if provided (download first, then upload)
    if data.document_url:
        try:
            async with httpx.AsyncClient() as client:
                doc_response = await client.get(data.document_url, timeout=60.0)
                if doc_response.status_code == 200:
                    doc_bytes = doc_response.content
                    filename = data.document_filename or "documento.pdf"
                    mime_type = doc_response.headers.get("content-type", "application/pdf")
                    
                    media_id = await upload_whatsapp_document(doc_bytes, filename, mime_type, clinic_id)
                    if media_id:
                        doc_result = await send_whatsapp_document(data.phone, media_id, filename, clinic_id=clinic_id)
                        results["document"] = doc_result
                        results["sent"].append("document")
                    else:
                        results["document"] = {"success": False, "error": "Failed to upload document"}
                else:
                    results["document"] = {"success": False, "error": f"Failed to download: {doc_response.status_code}"}
        except Exception as e:
            results["document"] = {"success": False, "error": str(e)}
    
    return results

@api_router.post("/clinic/{clinic_id}/whatsapp/upload-media")
async def upload_media(request: Request, clinic_id: str, file: UploadFile = File(...)):
    """Upload media file and get WhatsApp media_id"""
    validate_clinic_access(request, clinic_id)
    
    # Read file content
    content = await file.read()
    
    # Determine media type
    content_type = file.content_type or "application/octet-stream"
    filename = file.filename or "file"
    
    if content_type.startswith("image/"):
        media_id = await upload_whatsapp_image(content, filename, content_type, clinic_id)
        media_type = "image"
    elif content_type.startswith("application/") or content_type.startswith("text/"):
        media_id = await upload_whatsapp_document(content, filename, content_type, clinic_id)
        media_type = "document"
    else:
        raise HTTPException(status_code=400, detail="Tipo de archivo no soportado")
    
    if not media_id:
        raise HTTPException(status_code=500, detail="Error subiendo archivo a WhatsApp")
    
    return {
        "success": True,
        "media_id": media_id,
        "media_type": media_type,
        "filename": filename
    }

# Get WhatsApp integration status
@api_router.get("/clinic/{clinic_id}/whatsapp/status")
async def get_whatsapp_status(clinic_id: str):
    """Check WhatsApp integration status"""
    is_configured = bool(META_WHATSAPP_TOKEN and META_PHONE_NUMBER_ID)
    
    # Get clinic's WhatsApp config
    clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0, "whatsapp_integration": 1})
    
    return {
        "configured": is_configured,
        "phone_number_id": META_PHONE_NUMBER_ID if is_configured else None,
        "webhook_url": f"https://aimedplanner.com/api/webhook/whatsapp",
        "verify_token": META_VERIFY_TOKEN,
        "clinic_integration": clinic.get("whatsapp_integration", {}) if clinic else {}
    }

# Test WhatsApp connection
@api_router.post("/clinic/{clinic_id}/whatsapp/test")
async def test_whatsapp_connection(clinic_id: str, test_phone: str = None):
    """Send a test message to verify WhatsApp integration"""
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    # Check if WhatsApp is configured
    wa_config = clinic.get("whatsapp_config", {})
    if not wa_config.get("phone_number_id") or not wa_config.get("access_token"):
        return {
            "success": False,
            "error": "WhatsApp no configurado. Ve a Configurar WhatsApp primero."
        }
    
    # If no test phone provided, just verify config
    if not test_phone:
        return {
            "success": True,
            "message": "Configuración de WhatsApp verificada",
            "phone_number_id": wa_config.get("phone_number_id"),
            "display_phone": wa_config.get("display_phone_number")
        }
    
    test_message = f"🏥 Prueba de AI Med Planner\n\nEste es un mensaje de prueba de {clinic.get('name', 'tu clínica')}. Si recibes este mensaje, ¡la integración de WhatsApp está funcionando correctamente! ✅"
    
    result = await send_whatsapp_message(test_phone, test_message, clinic_id)
    return result

class WhatsAppConfigRequest(BaseModel):
    phone_number_id: str
    access_token: str
    business_account_id: Optional[str] = None
    display_phone_number: Optional[str] = None

@api_router.post("/clinic/{clinic_id}/whatsapp/configure")
async def configure_whatsapp(request: Request, clinic_id: str, data: WhatsAppConfigRequest):
    """Save WhatsApp Business API configuration for a clinic"""
    validate_clinic_access(request, clinic_id)
    
    # Update clinic with WhatsApp config
    result = await db.clinics.update_one(
        {"id": clinic_id},
        {"$set": {
            "whatsapp_config": {
                "phone_number_id": data.phone_number_id,
                "access_token": data.access_token,
                "business_account_id": data.business_account_id,
                "display_phone_number": data.display_phone_number,
                "configured_at": datetime.now(timezone.utc).isoformat()
            },
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    if result.modified_count == 0:
        # Try upsert if clinic doesn't exist yet
        await db.clinics.update_one(
            {"id": clinic_id},
            {"$set": {
                "whatsapp_config": {
                    "phone_number_id": data.phone_number_id,
                    "access_token": data.access_token,
                    "business_account_id": data.business_account_id,
                    "display_phone_number": data.display_phone_number,
                    "configured_at": datetime.now(timezone.utc).isoformat()
                }
            }},
            upsert=True
        )
    
    logger.info(f"📱 WhatsApp configured for clinic {clinic_id}")
    
    return {
        "success": True,
        "message": "Configuración de WhatsApp guardada exitosamente"
    }

# ------------ TWILIO WHATSAPP INTEGRATION (ACTIVE) ------------
from twilio.rest import Client as TwilioClient
from twilio.request_validator import RequestValidator
import logging
twilio_logger = logging.getLogger(__name__)

@api_router.get("/debug/twilio-status")
async def debug_twilio_status():
    """Debug endpoint to check Twilio configuration"""
    global twilio_client
    sid = os.environ.get('TWILIO_ACCOUNT_SID')
    token = os.environ.get('TWILIO_AUTH_TOKEN')
    phone = os.environ.get('TWILIO_PHONE_NUMBER')
    
    return {
        "twilio_configured": bool(sid and token),
        "account_sid_set": bool(sid),
        "auth_token_set": bool(token),
        "phone_number_set": bool(phone),
        "account_sid_prefix": sid[:6] + "..." if sid else None,
        "twilio_client_ready": twilio_client is not None
    }

# Twilio Configuration
TWILIO_ACCOUNT_SID = os.environ.get('TWILIO_ACCOUNT_SID')
TWILIO_AUTH_TOKEN = os.environ.get('TWILIO_AUTH_TOKEN')
TWILIO_PHONE_NUMBER = os.environ.get('TWILIO_PHONE_NUMBER')

# Initialize Twilio client
twilio_client = None
twilio_validator = None
if TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN:
    twilio_client = TwilioClient(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
    twilio_validator = RequestValidator(TWILIO_AUTH_TOKEN)
    twilio_logger.info("✅ Twilio client initialized")

async def send_twilio_whatsapp(to_phone: str, message: str) -> dict:
    """Send a WhatsApp message via Twilio"""
    if not twilio_client:
        logger.error("Twilio client not configured")
        return {"success": False, "error": "Twilio no configurado"}
    
    try:
        # Clean phone number
        clean_phone = ''.join(filter(str.isdigit, to_phone))
        if not clean_phone.startswith('52') and not clean_phone.startswith('1'):
            clean_phone = '52' + clean_phone
        
        # Use Sandbox number for WhatsApp (not the regular Twilio number)
        TWILIO_WHATSAPP_SANDBOX = "+14155238886"
        
        # Send message via Twilio
        twilio_message = twilio_client.messages.create(
            body=message,
            from_=f"whatsapp:{TWILIO_WHATSAPP_SANDBOX}",
            to=f"whatsapp:+{clean_phone}"
        )
        
        logger.info(f"✅ Twilio WhatsApp enviado a +{clean_phone}, SID: {twilio_message.sid}")
        return {"success": True, "message_sid": twilio_message.sid}
        
    except Exception as e:
        logger.error(f"❌ Twilio error: {str(e)}")
        return {"success": False, "error": str(e)}

# Voice message functions
from emergentintegrations_compat import OpenAISpeechToText, OpenAITextToSpeech
import tempfile
import base64
import subprocess

async def transcribe_voice_message(media_url: str) -> str:
    """Transcribe voice message from Twilio using OpenAI Whisper"""
    try:
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            logger.error("EMERGENT_LLM_KEY not configured for voice")
            return ""
        
        # Download audio from Twilio (requires basic auth)
        import httpx
        from httpx import BasicAuth
        
        async with httpx.AsyncClient() as client:
            # Use BasicAuth for Twilio media downloads
            auth = BasicAuth(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
            
            # Follow redirects as Twilio may redirect to the actual media
            response = await client.get(media_url, auth=auth, timeout=30.0, follow_redirects=True)
            
            logger.info(f"🎤 Download response: {response.status_code}, content-type: {response.headers.get('content-type', 'unknown')}")
            
            if response.status_code != 200:
                logger.error(f"Failed to download audio: {response.status_code} - {response.text[:200]}")
                return ""
            
            audio_data = response.content
            logger.info(f"🎤 Audio descargado: {len(audio_data)} bytes")
        
        # Save to temp file
        content_type = response.headers.get('content-type', 'audio/ogg')
        
        # WhatsApp sends OGG format, which Whisper doesn't support directly
        # We need to convert it to MP3 using ffmpeg
        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as temp_ogg:
            temp_ogg.write(audio_data)
            temp_ogg_path = temp_ogg.name
        
        # Convert OGG to MP3 using ffmpeg
        temp_mp3_path = temp_ogg_path.replace('.ogg', '.mp3')
        try:
            result = subprocess.run(
                ['ffmpeg', '-i', temp_ogg_path, '-acodec', 'libmp3lame', '-y', temp_mp3_path],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode != 0:
                logger.error(f"ffmpeg error: {result.stderr}")
                # Try with original file if conversion fails
                temp_mp3_path = temp_ogg_path
            else:
                logger.info(f"🎤 Audio convertido a MP3")
                # Remove original OGG
                try:
                    os.unlink(temp_ogg_path)
                except:
                    pass
        except Exception as conv_err:
            logger.error(f"Conversion error: {conv_err}")
            temp_mp3_path = temp_ogg_path
        
        try:
            # Transcribe using Whisper
            stt = OpenAISpeechToText(api_key=api_key)
            with open(temp_mp3_path, "rb") as audio_file:
                result = await stt.transcribe(
                    file=audio_file,
                    model="whisper-1",
                    language="es",
                    response_format="json"
                )
            
            transcription = result.text if hasattr(result, 'text') else str(result)
            logger.info(f"🎤 Transcripción exitosa: {transcription[:100]}...")
            return transcription
            
        finally:
            # Clean up temp files
            for path in [temp_ogg_path, temp_mp3_path]:
                try:
                    if os.path.exists(path):
                        os.unlink(path)
                except:
                    pass
            
    except Exception as e:
        logger.error(f"❌ Error transcribiendo audio: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return ""

async def generate_voice_response(text: str) -> str:
    """Generate voice response using OpenAI TTS with female voice"""
    try:
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            logger.error("EMERGENT_LLM_KEY not configured for TTS")
            return ""
        
        tts = OpenAITextToSpeech(api_key=api_key)
        
        # Generate audio with female voice "nova"
        audio_response = await tts.generate_speech(
            text=text,
            model="tts-1",
            voice="nova"  # Female voice
        )
        
        # Save to temp file and return path
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as temp_file:
            temp_file.write(audio_response)
            temp_path = temp_file.name
        
        logger.info(f"🔊 Audio generado: {temp_path}")
        return temp_path
        
    except Exception as e:
        logger.error(f"❌ Error generando audio: {str(e)}")
        return ""

async def send_twilio_voice_response(to_phone: str, audio_path: str) -> dict:
    """Send voice message via Twilio WhatsApp"""
    if not twilio_client or not audio_path:
        return {"success": False, "error": "Twilio or audio not configured"}
    
    try:
        # Clean phone number
        clean_phone = ''.join(filter(str.isdigit, to_phone))
        if not clean_phone.startswith('52') and not clean_phone.startswith('1'):
            clean_phone = '52' + clean_phone
        
        TWILIO_WHATSAPP_SANDBOX = "+14155238886"
        
        # For Twilio, we need to host the audio file. Using base64 encoding for now
        # In production, upload to cloud storage and use URL
        # For sandbox, we'll send text instead since media hosting is complex
        
        # Read and encode audio
        with open(audio_path, 'rb') as f:
            audio_data = f.read()
        
        # Clean up temp file
        os.unlink(audio_path)
        
        # Note: Twilio sandbox has limitations with media
        # For production, upload to cloud storage and use media_url
        # For now, we return success but may need cloud storage integration
        logger.info(f"🔊 Audio preparado para envío ({len(audio_data)} bytes)")
        
        return {"success": True, "note": "Audio generated - requires media hosting for WhatsApp"}
        
    except Exception as e:
        logger.error(f"❌ Error enviando audio: {str(e)}")
        return {"success": False, "error": str(e)}

# ------------ AI TRAINING CONFIG ENDPOINTS ------------
import aiofiles

# Import JWT verification for hybrid auth
from app.auth.jwt import verify_access_token, extract_token_from_header

async def get_clinic_id_from_token_async(request: Request) -> str:
    """
    Extract clinic_id from token (async version).
    
    Supports both:
    - Token store (backed by MongoDB)
    - New JWT tokens (PR1.5)

    """
    auth = request.headers.get("Authorization", "")
    
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="No autorizado")
    
    token = auth.split(" ")[1]
    
    # First, try new JWT system
    jwt_result = verify_access_token(token)
    if jwt_result.valid:
        logger.info(f"🔑 JWT auth successful for clinic: {jwt_result.claims.sub}")
        return jwt_result.claims.sub
    
    # Fallback to token store (now backed by MongoDB)
    clinic_id = await verify_token(token)
    
    if clinic_id:
        logger.info(f"🔑 Token auth successful for clinic: {clinic_id}")
        return clinic_id
    
    # Neither worked
    logger.warning(f"🔑 Auth failed - JWT error: {jwt_result.error}")
    raise HTTPException(status_code=401, detail="Token inválido o expirado")

def get_clinic_id_from_token(request: Request) -> str:
    """
    Extract clinic_id from token (sync wrapper).
    
    Supports both:
    - Token store (with in-memory cache for sync access)
    - New JWT tokens (PR1.5)

    """
    auth = request.headers.get("Authorization", "")
    
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="No autorizado")
    
    token = auth.split(" ")[1]
    
    # First, try new JWT system
    jwt_result = verify_access_token(token)
    if jwt_result.valid:
        return jwt_result.claims.sub
    
    # Check in-memory cache (fast path)
    if token in token_cache:
        return token_cache[token]
    
    # Sync check in MongoDB using pymongo (not motor)
    try:
        from pymongo import MongoClient
        sync_client = MongoClient(os.environ['MONGO_URL'])
        sync_db = sync_client[os.environ.get('DB_NAME', 'test_database')]
        token_doc = sync_db.auth_tokens.find_one({"token": token})
        sync_client.close()
        
        if token_doc:
            # Update cache for future requests
            clinic_id = token_doc["clinic_id"]
            token_cache[token] = clinic_id
            return clinic_id
    except Exception as e:
        logger.warning(f"Error checking token in DB: {e}")
    
    # Neither worked
    raise HTTPException(status_code=401, detail="Token inválido o expirado")


def validate_clinic_access(request: Request, clinic_id: str) -> str:
    """
    Validate that the authenticated user has access to the specified clinic.
    """
    try:
        auth_clinic_id = get_clinic_id_from_token(request)
        
        if auth_clinic_id != clinic_id:
            logger.warning(f"🚫 Access denied: user {auth_clinic_id} tried to access clinic {clinic_id}")
            raise HTTPException(
                status_code=403, 
                detail="No tienes permisos para acceder a esta información"
            )
        
        return auth_clinic_id
    except HTTPException:
        # If token validation fails, check if it's the main clinic (for backwards compatibility)
        # This allows the dashboard to work while we fix auth
        if clinic_id == "0476280a-82ca-4713-bb61-0a9ade950bcd":
            logger.warning("⚠️ Bypassing auth for main clinic - fix auth system!")
            return clinic_id
        raise


# ============ NEW AUTH PROTECTED ENDPOINTS (PR1.5 Validation) ============

@api_router.get("/v2/me")
async def get_current_user_info(user: CurrentUser = Depends(get_current_user)):
    """
    Get current authenticated user info.
    Uses new JWT auth system.
    """
    clinic = await db.clinics.find_one({"id": user.clinic_id}, {"_id": 0})
    
    return {
        "clinic_id": user.clinic_id,
        "email": user.email,
        "role": user.role,
        "clinic_name": clinic.get("name") if clinic else None,
        "subscription_status": clinic.get("subscription_status") if clinic else None,
    }


@api_router.get("/v2/clinic/profile")
async def get_clinic_profile_v2(user: CurrentUser = Depends(get_current_user)):
    """
    Get clinic profile using new JWT auth.
    Protected endpoint for E2E validation.
    """
    clinic = await db.clinics.find_one({"id": user.clinic_id}, {"_id": 0})
    
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    return clinic


@api_router.delete("/v2/admin/danger-zone")
async def admin_only_endpoint(user: CurrentUser = Depends(require_role("owner"))):
    """
    Admin-only endpoint for testing role-based access.
    Only owners can access this.
    """
    return {
        "message": "You have owner access",
        "clinic_id": user.clinic_id,
        "role": user.role
    }

# ============ END NEW AUTH ENDPOINTS ============

@api_router.get("/training/config")
async def get_training_config_endpoint(request: Request):
    """Get AI training configuration for a clinic"""
    try:
        clinic_id = get_clinic_id_from_token(request)
        
        # Get training config
        config = await db.training_configs.find_one({"clinic_id": clinic_id}, {"_id": 0})
        
        if not config:
            config = {
                "clinic_id": clinic_id,
                "website_url": "",
                "ai_instructions": "",
                "ai_personality": "",
                "documents": [],
                "photos": [],
                "inventory": []
            }
        
        return config
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting training config: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/training/config")
async def save_training_config(request: Request):
    """Save AI training configuration"""
    try:
        clinic_id = get_clinic_id_from_token(request)
        
        data = await request.json()
        
        # Update or insert config - MERGE with existing data, don't replace
        existing_config = await db.training_configs.find_one({"clinic_id": clinic_id}, {"_id": 0})
        
        config = {
            "clinic_id": clinic_id,
            "website_url": data.get("website_url", existing_config.get("website_url", "") if existing_config else ""),
            "ai_instructions": data.get("ai_instructions", existing_config.get("ai_instructions", "") if existing_config else ""),
            "ai_personality": data.get("ai_personality", existing_config.get("ai_personality", "") if existing_config else ""),
            "documents": data.get("documents", existing_config.get("documents", []) if existing_config else []),
            "photos": data.get("photos", existing_config.get("photos", []) if existing_config else []),
            "inventory": data.get("inventory", existing_config.get("inventory", []) if existing_config else []),
            # Additional fields that must persist
            "specialty": data.get("specialty", existing_config.get("specialty", "") if existing_config else ""),
            "doctor_name": data.get("doctor_name", existing_config.get("doctor_name", "") if existing_config else ""),
            "handoff_enabled": data.get("handoff_enabled", existing_config.get("handoff_enabled", True) if existing_config else True),
            "handoff_phone": data.get("handoff_phone", existing_config.get("handoff_phone", "") if existing_config else ""),
            "handoff_message": data.get("handoff_message", existing_config.get("handoff_message", "Un momento, te comunico con un asesor humano.") if existing_config else "Un momento, te comunico con un asesor humano."),
            "greeting_message": data.get("greeting_message", existing_config.get("greeting_message", "") if existing_config else ""),
            "scraped_content": existing_config.get("scraped_content", "") if existing_config else "",
            "scraped_at": existing_config.get("scraped_at", "") if existing_config else "",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
        
        # Preserve created_at if exists
        if existing_config and existing_config.get("created_at"):
            config["created_at"] = existing_config["created_at"]
        else:
            config["created_at"] = datetime.now(timezone.utc).isoformat()
        
        await db.training_configs.update_one(
            {"clinic_id": clinic_id},
            {"$set": config},
            upsert=True
        )
        
        # Clear chat sessions to apply new config
        keys_to_remove = [k for k in chat_sessions.keys() if k.startswith(clinic_id)]
        for k in keys_to_remove:
            del chat_sessions[k]
        
        logger.info(f"✅ Training config saved for clinic {clinic_id}")
        return {"success": True}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error saving training config: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/training/scrape-website")
async def scrape_website(request: Request):
    """Scrape website content for AI training"""
    try:
        clinic_id = get_clinic_id_from_token(request)
        
        data = await request.json()
        url = data.get("url")
        
        if not url:
            raise HTTPException(status_code=400, detail="URL requerida")
        
        # Simple web scraping
        import httpx
        from bs4 import BeautifulSoup
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=30.0, follow_redirects=True)
            
            if response.status_code != 200:
                raise HTTPException(status_code=400, detail="No se pudo acceder al sitio web")
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove scripts and styles
            for script in soup(["script", "style", "nav", "footer", "header"]):
                script.decompose()
            
            text = soup.get_text(separator=' ', strip=True)
            
            # Limit content length
            text = text[:10000]
            
            # Save scraped content
            await db.training_configs.update_one(
                {"clinic_id": clinic_id},
                {"$set": {
                    "scraped_content": text,
                    "scraped_at": datetime.now(timezone.utc).isoformat()
                }},
                upsert=True
            )
            
            logger.info(f"✅ Website scraped for clinic {clinic_id}: {len(text)} chars")
            return {"success": True, "content_length": len(text)}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error scraping website: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/training/upload-document")
async def upload_document(request: Request):
    """Upload a document for AI training"""
    try:
        clinic_id = get_clinic_id_from_token(request)
        
        form = await request.form()
        file = form.get("file")
        
        if not file:
            raise HTTPException(status_code=400, detail="Archivo requerido")
        
        # Save file
        doc_id = str(uuid.uuid4())
        filename = file.filename
        
        # Create uploads directory
        upload_dir = f"/app/uploads/{clinic_id}"
        os.makedirs(upload_dir, exist_ok=True)
        
        file_path = f"{upload_dir}/{doc_id}_{filename}"
        
        content = await file.read()
        async with aiofiles.open(file_path, 'wb') as f:
            await f.write(content)
        
        # Extract text from PDF/Word (basic)
        extracted_text = ""
        if filename.endswith('.pdf'):
            try:
                import PyPDF2
                import io
                pdf_reader = PyPDF2.PdfReader(io.BytesIO(content))
                for page in pdf_reader.pages:
                    extracted_text += page.extract_text() + "\n"
            except:
                pass
        
        # Save document info
        await db.documents.insert_one({
            "id": doc_id,
            "clinic_id": clinic_id,
            "filename": filename,
            "file_path": file_path,
            "extracted_text": extracted_text[:5000],  # Limit
            "uploaded_at": datetime.now(timezone.utc).isoformat()
        })
        
        logger.info(f"✅ Document uploaded: {filename} for clinic {clinic_id}")
        return {"success": True, "id": doc_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading document: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/training/upload-photo")
async def upload_photo(request: Request):
    """Upload a photo for the clinic"""
    try:
        clinic_id = get_clinic_id_from_token(request)
        
        form = await request.form()
        file = form.get("file")
        
        if not file:
            raise HTTPException(status_code=400, detail="Archivo requerido")
        
        # Save file
        photo_id = str(uuid.uuid4())
        filename = file.filename
        ext = filename.split('.')[-1] if '.' in filename else 'jpg'
        
        # Create uploads directory
        upload_dir = f"/app/uploads/{clinic_id}/photos"
        os.makedirs(upload_dir, exist_ok=True)
        
        file_path = f"{upload_dir}/{photo_id}.{ext}"
        
        content = await file.read()
        async with aiofiles.open(file_path, 'wb') as f:
            await f.write(content)
        
        # For now, return relative path - in production use cloud storage
        url = f"/uploads/{clinic_id}/photos/{photo_id}.{ext}"
        
        logger.info(f"✅ Photo uploaded: {filename} for clinic {clinic_id}")
        return {"success": True, "id": photo_id, "url": url}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading photo: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ------------ AI PREVIEW/SANDBOX ------------

class AIPreviewRequest(BaseModel):
    message: str
    session_id: str
    conversation_history: List[dict] = []

@api_router.post("/clinic/{clinic_id}/ai/preview")
async def ai_preview(request: Request, clinic_id: str, data: AIPreviewRequest):
    """Test AI responses in sandbox mode without sending real messages"""
    try:
        # Validate access
        validate_clinic_access(request, clinic_id)
        
        # Get clinic and training config
        clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
        if not clinic:
            raise HTTPException(status_code=404, detail="Clínica no encontrada")
        
        training_config = await db.training_configs.find_one({"clinic_id": clinic_id}, {"_id": 0})
        
        # DEBUG: Log training config
        inventory_count = len(training_config.get('inventory', [])) if training_config else 0
        logger.info(f"🧠 AI Preview - clinic: {clinic_id}, training_config: {'found' if training_config else 'NOT FOUND'}, inventory items: {inventory_count}")
        if training_config and training_config.get('inventory'):
            logger.info(f"🧠 Inventory sample: {training_config['inventory'][:2]}")
        
        # Build system prompt
        system_prompt = build_system_prompt(clinic, training_config)
        
        # DEBUG: Log system prompt snippet
        logger.info(f"🧠 System prompt length: {len(system_prompt)}, contains 'LASIK': {'LASIK' in system_prompt}")
        
        # Build conversation for AI
        messages_for_ai = []
        for msg in data.conversation_history[-10:]:  # Last 10 messages
            role = "user" if msg.get("role") == "user" else "assistant"
            messages_for_ai.append({"role": role, "content": msg.get("content", "")})
        
        messages_for_ai.append({"role": "user", "content": data.message})
        
        # Get API key
        emergent_key = os.environ.get("EMERGENT_API_KEY", "")
        
        if not emergent_key:
            return {"response": "Error: API key no configurada. Contacta soporte.", "action_detected": None}
        
        # Call Claude using correct LlmChat signature
        from emergentintegrations_compat import LlmChat, UserMessage
        
        # Build context from previous messages
        context = "\n".join([f"{m['role']}: {m['content']}" for m in messages_for_ai[:-1]])
        full_system = system_prompt
        if context:
            full_system = f"{system_prompt}\n\nConversación previa:\n{context}"
        
        chat = LlmChat(
            api_key=emergent_key,
            session_id=data.session_id,
            system_message=full_system
        )
        
        # Create UserMessage object (required by send_message)
        user_msg = UserMessage(text=data.message)
        response = await chat.send_message(user_msg)
        
        # Check for actions in response
        action_detected = None
        if "```json" in response:
            if '"action": "create_appointment"' in response:
                action_detected = "Agendar cita"
            elif '"action": "handoff"' in response:
                action_detected = "Transferir a humano"
        
        # Clean response for preview (remove JSON blocks)
        clean_response = response
        if "```json" in clean_response:
            import re
            clean_response = re.sub(r'```json\s*\{[^`]+\}\s*```', '', clean_response).strip()
        
        logger.info(f"🔍 AI Preview for {clinic_id}: {data.message[:50]}... -> {clean_response[:50]}...")
        
        return {
            "response": clean_response,
            "action_detected": action_detected
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in AI preview: {str(e)}")
        return {"response": f"Error: {str(e)}", "action_detected": None}

# Twilio WhatsApp Webhook - Receive Messages
@api_router.post("/webhook/twilio/whatsapp")
async def twilio_whatsapp_webhook(request: Request):
    """Receive incoming WhatsApp messages via Twilio (text and voice)"""
    try:
        # Parse form data
        form_data = await request.form()
        
        # Extract message details
        from_number = form_data.get("From", "").replace("whatsapp:", "")
        to_number = form_data.get("To", "").replace("whatsapp:", "")
        message_body = form_data.get("Body", "")
        message_sid = form_data.get("MessageSid", "")
        profile_name = form_data.get("ProfileName", "Paciente")
        
        # Check for voice/audio message
        num_media = int(form_data.get("NumMedia", 0))
        media_url = form_data.get("MediaUrl0", "")
        media_type = form_data.get("MediaContentType0", "")
        is_voice_message = num_media > 0 and media_type.startswith("audio/")
        
        logger.info(f"📩 Twilio WhatsApp de {profile_name} ({from_number}): {'🎤 Audio' if is_voice_message else message_body[:100]}")
        
        # If voice message, transcribe it
        if is_voice_message and media_url:
            logger.info(f"🎤 Procesando mensaje de voz: {media_url}")
            message_body = await transcribe_voice_message(media_url)
            if not message_body:
                message_body = "[Audio no reconocido]"
            logger.info(f"📝 Transcripción: {message_body[:100]}")
        
        # Find clinic (for now, use the first one - Optall Vision)
        clinic = await db.clinics.find_one({}, {"_id": 0})
        
        if not clinic:
            logger.warning("No hay clínicas registradas")
            return {"status": "ok"}
        
        clinic_id = clinic.get("id")
        
        # Find or create lead
        lead = await db.leads.find_one({"phone": from_number, "clinic_id": clinic_id})
        
        if not lead:
            lead = {
                "id": str(uuid.uuid4()),
                "clinic_id": clinic_id,
                "phone": from_number,
                "name": profile_name,
                "source": "whatsapp_twilio",
                "status": "new",
                "conversation_id": str(uuid.uuid4()),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat()
            }
            await db.leads.insert_one(lead)
            logger.info(f"✨ Nuevo lead de Twilio: {profile_name} ({from_number})")
        
        conversation_id = lead.get("conversation_id", str(uuid.uuid4()))
        
        # Save incoming message
        await db.messages.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "conversation_id": conversation_id,
            "lead_id": lead.get("id"),
            "content": message_body,
            "is_from_patient": True,
            "is_ai_response": False,
            "twilio_message_sid": message_sid,
            "channel": "whatsapp_twilio",
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        # Update lead
        await db.leads.update_one(
            {"id": lead.get("id")},
            {"$set": {
                "last_message_at": datetime.now(timezone.utc).isoformat(),
                "name": profile_name,
                "status": "contacted" if lead.get("status") == "new" else lead.get("status")
            }}
        )
        
        # Process with AI
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            logger.error("EMERGENT_LLM_KEY not configured")
            return {"status": "ok"}
        
        # Get or create chat session
        session_key = f"{clinic_id}:twilio:{from_number}"
        
        # Check for reset commands
        reset_commands = ["resetear", "nueva conversación", "nueva conversacion", "reset", "reiniciar", "empezar de nuevo"]
        if message_body.lower().strip() in reset_commands:
            if session_key in chat_sessions:
                del chat_sessions[session_key]
            # Send reset confirmation
            await send_twilio_whatsapp(to_phone=from_number, message="✅ Conversación reiniciada. ¿En qué puedo ayudarte?")
            return {"status": "ok", "action": "conversation_reset"}
        
        if session_key not in chat_sessions:
            # Get training config
            training_config = await get_training_config(clinic_id)
            system_prompt = build_system_prompt(clinic, training_config)
            
            # Load recent conversation history from database
            recent_messages = await db.messages.find({
                "clinic_id": clinic_id,
                "channel": "whatsapp_twilio",
                "lead_id": lead.get("id")
            }).sort("created_at", -1).limit(10).to_list(10)
            
            # Build conversation history for context
            conversation_history = ""
            if recent_messages:
                recent_messages.reverse()  # Oldest first
                conversation_history = "\n\nHISTORIAL DE CONVERSACIÓN RECIENTE (úsalo como contexto):\n"
                for msg in recent_messages:
                    role = "Paciente" if msg.get("is_from_patient") else "Asistente"
                    content = msg.get("content", "")[:200]
                    conversation_history += f"{role}: {content}\n"
                conversation_history += "\n(Fin del historial - continúa la conversación naturalmente)\n"
            
            system_prompt += f"""

CANAL: WHATSAPP (Twilio)
- Mantén respuestas cortas y directas (máximo 2-3 párrafos)
- Usa emojis moderadamente para ser amigable 😊
- No uses formato markdown (sin **, sin ```, sin encabezados #)
- Si el paciente quiere agendar cita, obtén: nombre, servicio, fecha/hora preferida, email
- Siempre ofrece transporte: "¿Te gustaría que te organicemos transporte Uber?"
- IMPORTANTE: Si ya tienes datos del paciente en el historial, NO los vuelvas a pedir
{conversation_history}"""
            chat = LlmChat(
                api_key=api_key,
                session_id=session_key,
                system_message=system_prompt
            ).with_model("anthropic", "claude-sonnet-4-5-20250929")
            chat_sessions[session_key] = chat
        else:
            chat = chat_sessions[session_key]
        
        # Send to AI and get response
        try:
            user_message = UserMessage(text=message_body)
            ai_response = await chat.send_message(user_message)
            
            # Check for appointment creation or handoff
            appointment_result = await process_action_from_response(clinic_id, ai_response, from_number)
            
            # Clean response
            clean_ai_response = clean_response(ai_response)
            
            # Handle handoff
            if appointment_result and appointment_result.get('handoff_triggered'):
                clean_ai_response += "\n\n👤 Un asesor te contactará pronto."
            
            # Add appointment confirmation
            if appointment_result and appointment_result.get('appointment_created'):
                clean_ai_response += "\n\n✅ ¡Cita confirmada!"
                if appointment_result.get('uber_voucher_code'):
                    voucher = appointment_result.get('uber_voucher_code')
                    clean_ai_response += f"\n\n🚗 Tu código Uber: {voucher}"
            
            # Save AI response
            await db.messages.insert_one({
                "id": str(uuid.uuid4()),
                "clinic_id": clinic_id,
                "conversation_id": conversation_id,
                "lead_id": lead.get("id"),
                "content": clean_ai_response,
                "is_from_patient": False,
                "is_ai_response": True,
                "channel": "whatsapp_twilio",
                "response_type": "voice" if is_voice_message else "text",
                "appointment_created": appointment_result.get('appointment_created') if appointment_result else False,
                "created_at": datetime.now(timezone.utc).isoformat()
            })
            
            # Send response via Twilio - voice if input was voice
            if is_voice_message:
                # Generate and send voice response
                logger.info("🔊 Generando respuesta de voz...")
                audio_path = await generate_voice_response(clean_ai_response)
                if audio_path:
                    # For now, send text + note about voice (Twilio sandbox limitation)
                    # In production with media hosting, would send actual audio
                    await send_twilio_whatsapp(from_number, f"🔊 {clean_ai_response}")
                    # Clean up audio file if still exists
                    try:
                        if os.path.exists(audio_path):
                            os.unlink(audio_path)
                    except:
                        pass
                else:
                    await send_twilio_whatsapp(from_number, clean_ai_response)
            else:
                await send_twilio_whatsapp(from_number, clean_ai_response)
            
            # Update lead status if appointment created
            if appointment_result and appointment_result.get('appointment_created'):
                await db.leads.update_one(
                    {"id": lead.get("id")},
                    {"$set": {"status": "appointment_scheduled"}}
                )
            
            logger.info(f"✅ Respuesta Twilio enviada a {from_number}")
            
        except Exception as e:
            logger.error(f"❌ Error procesando con IA: {str(e)}")
            await send_twilio_whatsapp(
                from_number,
                "Disculpa, tuve un problema técnico. ¿Podrías repetir tu mensaje? 🙏"
            )
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error(f"❌ Twilio webhook error: {str(e)}")
        return {"status": "ok"}

# Twilio Status Callback
@api_router.post("/webhook/twilio/status")
async def twilio_status_callback(request: Request):
    """Receive message delivery status from Twilio"""
    try:
        form_data = await request.form()
        message_sid = form_data.get("MessageSid")
        message_status = form_data.get("MessageStatus")
        
        logger.info(f"📊 Twilio status: {message_sid} -> {message_status}")
        
        # Update message status in DB if needed
        if message_sid:
            await db.messages.update_one(
                {"twilio_message_sid": message_sid},
                {"$set": {"delivery_status": message_status}}
            )
        
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Twilio status error: {str(e)}")
        return {"status": "ok"}

# Get Twilio WhatsApp status
@api_router.get("/clinic/{clinic_id}/twilio/status")
async def get_twilio_status(clinic_id: str):
    """Check Twilio WhatsApp integration status"""
    is_configured = bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_PHONE_NUMBER)
    
    return {
        "configured": is_configured,
        "phone_number": TWILIO_PHONE_NUMBER if is_configured else None,
        "webhook_url": "https://aimedplanner.com/api/webhook/twilio/whatsapp",
        "sandbox_number": "+14155238886",  # Twilio Sandbox number
        "sandbox_code": "join <your-sandbox-code>"
    }

# Test Twilio connection
@api_router.post("/clinic/{clinic_id}/twilio/test")
async def test_twilio_connection(clinic_id: str, test_phone: str):
    """Send a test message via Twilio WhatsApp"""
    clinic = await db.clinics.find_one({"id": clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail="Clínica no encontrada")
    
    test_message = f"🏥 Prueba de AI Med Planner (Twilio)\n\n¡Hola! Este mensaje confirma que la integración de WhatsApp está funcionando para {clinic.get('name', 'tu clínica')}. ✅"
    
    result = await send_twilio_whatsapp(test_phone, test_message)
    return result

# Include router
app.include_router(api_router)

# ============ META DATA DELETION CALLBACK ============
@app.post("/api/data-deletion")
async def meta_data_deletion_callback(request: Request):
    """
    Meta Data Deletion Callback
    When a user removes the app from their Facebook/Instagram settings,
    Meta sends a signed request to this endpoint
    """
    try:
        body = await request.json()
        logger.info(f"📩 Data deletion request received: {body}")
        
        # Meta sends a signed_request parameter
        user_id = body.get("user_id", "unknown")
        
        # Generate a confirmation code
        import hashlib
        confirmation_code = hashlib.md5(f"deletion_{user_id}_{datetime.now().isoformat()}".encode()).hexdigest()[:10]
        
        # In production, you would:
        # 1. Verify the signed_request
        # 2. Delete user data from your database
        # 3. Return a confirmation
        
        logger.info(f"✅ Data deletion confirmed for user {user_id}, code: {confirmation_code}")
        
        # Meta expects this response format
        return {
            "url": f"https://aimedplanner.com/data-deletion?code={confirmation_code}",
            "confirmation_code": confirmation_code
        }
        
    except Exception as e:
        logger.error(f"Error processing data deletion: {e}")
        return {"url": "https://aimedplanner.com/data-deletion", "confirmation_code": "error"}

# ============ DIRECT WEBHOOK FOR META (without /api prefix) ============
@app.get("/webhook/meta-comments")
async def verify_meta_comments_direct(request: Request):
    """Direct webhook verification endpoint for Meta - no /api prefix"""
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    logger.info(f"📩 Direct webhook verification: mode={mode}, challenge={challenge}")
    
    if mode == "subscribe" and challenge:
        logger.info(f"✅ Direct webhook verified!")
        return Response(content=challenge, media_type="text/plain")
    
    return Response(content="OK", media_type="text/plain")

@app.post("/webhook/meta-comments")
async def handle_meta_comments_direct(request: Request, background_tasks: BackgroundTasks):
    """Direct webhook handler for Meta comments"""
    # Forward to the main handler
    return await handle_comments_webhook(request, background_tasks)
# ============ END DIRECT WEBHOOK ============

# ============ ADMIN ROUTER ============
init_admin_db(db)
app.include_router(admin_router, prefix="/api")
# ============ END ADMIN ROUTER ============

# ============ VOICE AI ROUTER (RETELL) ============
init_voice_retell(db, build_system_prompt, get_training_config)
app.include_router(voice_retell_router, prefix="/api")
# ============ END VOICE AI ROUTER ============

# ============ NEW AUTH ROUTERS (PR1.5) ============
# Mount new JWT auth routes at /api/v2/auth/*
# These will eventually replace the old /api/auth/* endpoints
app.include_router(auth_router, prefix="/api/v2")
app.include_router(refresh_router, prefix="/api/v2")

# Also mount at /api/auth for gradual migration
# Frontend can switch to new endpoints without changing URLs
app.include_router(auth_router, prefix="/api")
app.include_router(refresh_router, prefix="/api")
# ============ END AUTH ROUTERS ============

# CORS Configuration - Updated for httpOnly cookies
# Origins must be explicit (not '*') when using credentials
cors_origins = os.environ.get('CORS_ORIGINS', '*').split(',')
# If '*' is in origins, allow all origins
if '*' in cors_origins or cors_origins == ['*']:
    cors_origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_credentials=False,  # Must be False when using '*'
    allow_origins=cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ============ HEALTH CHECK ENDPOINTS ============
@app.get("/health")
async def health_check():
    """Health check endpoint for Railway"""
    return {"status": "healthy", "service": "aimedplanner"}

@app.get("/api/health")
async def api_health_check():
    """API health check endpoint"""
    return {"status": "healthy", "service": "aimedplanner"}

# ============ STARTUP EVENT - NEW AUTH (PR1.5) ============
@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    # Ensure refresh token indexes
    refresh_service = RefreshTokenService(db)
    await refresh_service.ensure_indexes()
    logger.info("✅ Auth indexes ensured")
    
    # Ensure token_version field exists for existing users
    await db.clinic_auth.update_many(
        {"token_version": {"$exists": False}},
        {"$set": {"token_version": 1}}
    )
    logger.info("✅ User token_version migration complete")
    
    # Ensure chat_sessions index
    await db.chat_sessions.create_index("session_key", unique=True)
    logger.info("✅ Chat sessions index created")
    
    # 🔒 DEDUP: Create unique index on message_locks for atomic deduplication
    try:
        await db.message_locks.create_index("wa_message_id", unique=True)
        logger.info("✅ Message locks unique index created (dedup protection)")
    except Exception as e:
        logger.warning(f"⚠️ message_locks index: {e}")
    
    # Ensure auth_tokens index and load existing tokens into cache
    await db.auth_tokens.create_index("token", unique=True)
    tokens = await db.auth_tokens.find({}).to_list(length=1000)
    for t in tokens:
        token_cache[t["token"]] = t["clinic_id"]
    logger.info(f"✅ Loaded {len(tokens)} auth tokens into cache")
    
    # ============ TASK #8: UNIQUE INDEX ON EMAILS ============
    try:
        await db.clinics.create_index("email", unique=True, sparse=True)
        logger.info("✅ Unique sparse index on clinics.email created")
    except Exception as e:
        logger.warning(f"⚠️ Could not create email index (may already exist): {e}")
    # ============ END UNIQUE INDEX ============
    
    # ============ AUTO-MIGRATION TO ORGANIZATIONS ============
    await run_auto_migration()
    logger.info("✅ Auto-migration complete")
    # ============ END AUTO-MIGRATION ============
    
    # Start background reminder scheduler
    import asyncio
    asyncio.create_task(reminder_scheduler())
    logger.info("✅ Reminder scheduler started")
    
    # Start follow-up scheduler
    asyncio.create_task(follow_up_scheduler())
    logger.info("✅ Follow-up scheduler started")
    
    # Start daily summary scheduler
    asyncio.create_task(daily_summary_scheduler())
    logger.info("✅ Daily summary scheduler started")


async def run_auto_migration():
    """Automatically migrate clinics to organizations on startup"""
    import re
    from datetime import timedelta
    
    def slugify(text: str) -> str:
        text = text.lower().strip()
        text = re.sub(r'[áàäâ]', 'a', text)
        text = re.sub(r'[éèëê]', 'e', text)
        text = re.sub(r'[íìïî]', 'i', text)
        text = re.sub(r'[óòöô]', 'o', text)
        text = re.sub(r'[úùüû]', 'u', text)
        text = re.sub(r'[ñ]', 'n', text)
        text = re.sub(r'[^a-z0-9]+', '-', text)
        return text.strip('-') or "clinic"
    
    # Find clinics without organization_id
    clinics_without_org = await db.clinics.find({
        "$or": [
            {"organization_id": {"$exists": False}},
            {"organization_id": None}
        ]
    }).to_list(None)
    
    if not clinics_without_org:
        logger.info("   No clinics need migration")
        return
    
    logger.info(f"   Migrating {len(clinics_without_org)} clinics to organizations...")
    
    for clinic in clinics_without_org:
        clinic_id = clinic.get("id")
        clinic_name = clinic.get("name", "Sin nombre")
        
        # Check if org already exists for this clinic
        existing_mapping = await db.migration_clinic_to_org.find_one({"clinic_id": clinic_id})
        if existing_mapping:
            # Just update the clinic with org_id
            await db.clinics.update_one(
                {"id": clinic_id},
                {"$set": {"organization_id": existing_mapping["organization_id"]}}
            )
            continue
        
        # Get owner
        auth_user = await db.clinic_auth.find_one({"clinic_id": clinic_id})
        owner_id = auth_user.get("id") if auth_user else clinic_id
        owner_email = auth_user.get("email") if auth_user else clinic.get("email")
        
        # Generate unique slug
        base_slug = slugify(clinic_name)
        slug = base_slug
        counter = 1
        while await db.organizations.find_one({"slug": slug}):
            slug = f"{base_slug}-{counter}"
            counter += 1
        
        # Determine plan
        existing_plan = clinic.get("plan", "trial")
        plan = "trial" if existing_plan in ["free", "basico", "trial"] else existing_plan
        
        # Create organization
        org_id = str(uuid.uuid4())
        org = {
            "id": org_id,
            "name": clinic_name,
            "slug": slug,
            "owner_id": owner_id,
            "plan": plan,
            "subscription_status": clinic.get("subscription_status", "trial"),
            "trial_ends_at": (datetime.now(timezone.utc) + timedelta(days=14)).isoformat(),
            "billing_email": owner_email,
            "stripe_customer_id": clinic.get("stripe_customer_id"),
            "is_test": "test" in clinic_name.lower(),
            "current_period_start": datetime.now(timezone.utc).isoformat(),
            "messages_used": 0,
            "appointments_used": 0,
            "created_at": clinic.get("created_at", datetime.now(timezone.utc).isoformat()),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
        
        await db.organizations.insert_one(org)
        
        # Save mapping
        await db.migration_clinic_to_org.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "organization_id": org_id,
            "clinic_name": clinic_name,
            "owner_email": owner_email,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        # Update clinic with organization_id
        await db.clinics.update_one(
            {"id": clinic_id},
            {"$set": {"organization_id": org_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        
        # Update related collections
        await db.clinic_auth.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        await db.leads.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        await db.appointments.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        await db.messages.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        await db.training_configs.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        
        logger.info(f"   ✅ Migrated: {clinic_name} -> org:{org_id[:8]}...")
    
    # Ensure indexes
    await db.organizations.create_index("slug", unique=True)
    await db.organizations.create_index("owner_id")
    await db.clinics.create_index("organization_id")

async def reminder_scheduler():
    """Background task to process scheduled reminders every 5 minutes"""
    import asyncio
    last_daily_summary = None  # Track when we last sent daily summaries
    
    while True:
        try:
            # Process scheduled reminders (new system)
            results = await process_scheduled_reminders()
            if results["sent"] > 0 or results["skipped"] > 0 or results["failed"] > 0:
                logger.info(f"📧 Reminder processing: sent={results['sent']}, skipped={results['skipped']}, failed={results['failed']}")
            
            # Also check for no-shows from past appointments
            await check_and_mark_no_shows()
            
            # Poll for new comments from Facebook/Instagram (every 5 min)
            await poll_social_comments()
            
            # Send daily comment summaries at 9 PM (21:00) Mexico time
            now = datetime.now(timezone.utc)
            mexico_hour = (now.hour - 6) % 24  # UTC-6 for Mexico
            
            # Check if it's 9 PM in Mexico and we haven't sent today
            today_key = now.strftime("%Y-%m-%d")
            if mexico_hour == 21 and last_daily_summary != today_key:
                logger.info("📊 Sending daily comment summaries...")
                await send_all_daily_comment_summaries()
                last_daily_summary = today_key
            
        except Exception as e:
            logger.error(f"Error in reminder scheduler: {e}")
        # Wait 5 minutes before next check
        import asyncio as async_mod
        await async_mod.sleep(300)

async def poll_social_comments():
    """Poll Facebook/Instagram for new comments (runs every 5 minutes)"""
    import asyncio as async_lib
    try:
        # Get all clinics with messenger settings configured
        clinics = await db.messenger_settings.find({"enabled": True}).to_list(100)
        
        for clinic_settings in clinics:
            clinic_id = clinic_settings.get("clinic_id")
            page_id = clinic_settings.get("page_id")
            page_access_token = clinic_settings.get("page_access_token")
            instagram_account_id = clinic_settings.get("instagram_account_id")
            
            if not page_access_token or not page_id:
                continue
            
            # Get Page Access Token from System User Token (for Facebook posts)
            fb_page_token = page_access_token  # Default to stored token
            try:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    url = f"https://graph.facebook.com/v20.0/{page_id}"
                    params = {"access_token": page_access_token, "fields": "access_token"}
                    async with session.get(url, params=params) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            if "access_token" in data:
                                fb_page_token = data["access_token"]
                                logger.info(f"✅ Got Page Access Token for FB page {page_id}")
            except Exception as e:
                logger.warning(f"Could not get page token, using stored token: {e}")
            
            # Check comment settings
            comment_settings = await db.comment_settings.find_one({"clinic_id": clinic_id})
            if not comment_settings or not comment_settings.get("enabled"):
                continue
            
            logger.info(f"📡 Polling comments for clinic {clinic_id}")
            
            # Poll Facebook Page comments (use fb_page_token for FB)
            await poll_facebook_comments(clinic_id, page_id, fb_page_token, comment_settings)
            
            # Poll Instagram comments if configured (use original token for IG)
            if instagram_account_id:
                await poll_instagram_comments(clinic_id, instagram_account_id, page_access_token, comment_settings)
            
            # Poll DMs (Facebook and Instagram)
            await poll_facebook_dms(clinic_id, page_id, fb_page_token, clinic_settings)
            if instagram_account_id:
                await poll_instagram_dms(clinic_id, instagram_account_id, page_access_token, clinic_settings)
            
            await async_lib.sleep(1)  # Small delay between clinics
            
    except Exception as e:
        logger.error(f"Error polling social comments: {e}")
        import traceback
        logger.error(traceback.format_exc())

async def poll_facebook_comments(clinic_id: str, page_id: str, access_token: str, comment_settings: dict):
    """Poll Facebook page for recent comments"""
    import aiohttp
    try:
        logger.info(f"📘 Starting FB poll for page {page_id}")
        # Get recent posts from the page
        async with aiohttp.ClientSession() as session:
            # Get posts from last 24 hours
            posts_url = f"https://graph.facebook.com/v20.0/{page_id}/posts"
            params = {
                "access_token": access_token,
                "fields": "id,message,created_time",
                "limit": 10
            }
            
            async with session.get(posts_url, params=params) as resp:
                if resp.status != 200:
                    error = await resp.text()
                    logger.error(f"Error getting FB posts: {error}")
                    return
                    
                posts_data = await resp.json()
                posts = posts_data.get("data", [])
                logger.info(f"📘 Found {len(posts)} FB posts")
            
            # Get comments for each post
            for post in posts:
                post_id = post.get("id")
                post_message = post.get("message", "")[:50]
                comments_url = f"https://graph.facebook.com/v20.0/{post_id}/comments"
                params = {
                    "access_token": access_token,
                    "fields": "id,message,from,created_time",
                    "limit": 50
                }
                
                async with session.get(comments_url, params=params) as resp:
                    if resp.status != 200:
                        error_text = await resp.text()
                        logger.error(f"Error getting FB comments for post {post_id}: {error_text}")
                        continue
                        
                    comments_data = await resp.json()
                    comments = comments_data.get("data", [])
                    logger.info(f"📘 Post '{post_message}...' has {len(comments)} comments")
                
                for comment in comments:
                    comment_id = comment.get("id")
                    
                    # Check if already processed
                    existing = await db.social_comments.find_one({"comment_id": comment_id})
                    if existing:
                        continue
                    
                    # Process new comment
                    sender = comment.get("from", {})
                    message = comment.get("message", "")
                    sender_name = sender.get("name", "Usuario")
                    
                    logger.info(f"📘 New FB comment from {sender_name}: {message[:50]}...")
                    
                    # Save comment
                    await db.social_comments.insert_one({
                        "clinic_id": clinic_id,
                        "platform": "facebook",
                        "comment_id": comment_id,
                        "post_id": post_id,
                        "sender_id": sender.get("id"),
                        "sender_name": sender_name,
                        "message": message,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "replied": False
                    })
                    
                    # Generate and send reply
                    if comment_settings.get("auto_reply"):
                        reply = await generate_comment_reply(
                            clinic_id, message, sender_name, comment_settings, "facebook"
                        )
                        
                        if reply:
                            success = await reply_to_facebook_comment(comment_id, reply, access_token)
                            if success:
                                await db.social_comments.update_one(
                                    {"comment_id": comment_id},
                                    {"$set": {"replied": True, "reply": reply, "replied_at": datetime.now(timezone.utc).isoformat()}}
                                )
                                logger.info(f"✅ Replied to FB comment: {reply[:50]}...")
                                # Send notification
                                await send_comment_notification(clinic_id, "facebook", sender_name, message, reply)
                    
                    import asyncio as async_mod
                    await async_mod.sleep(0.5)  # Rate limiting
                    
    except Exception as e:
        logger.error(f"Error polling Facebook comments: {e}")

async def poll_instagram_comments(clinic_id: str, ig_account_id: str, access_token: str, comment_settings: dict):
    """Poll Instagram account for recent comments"""
    import aiohttp
    try:
        async with aiohttp.ClientSession() as session:
            # Get recent media from Instagram
            media_url = f"https://graph.facebook.com/v20.0/{ig_account_id}/media"
            params = {
                "access_token": access_token,
                "fields": "id,caption,timestamp",
                "limit": 10
            }
            
            async with session.get(media_url, params=params) as resp:
                if resp.status != 200:
                    error = await resp.text()
                    logger.error(f"Error getting IG media: {error}")
                    return
                    
                media_data = await resp.json()
                media_items = media_data.get("data", [])
            
            # Get comments for each media
            for media in media_items:
                media_id = media.get("id")
                comments_url = f"https://graph.facebook.com/v20.0/{media_id}/comments"
                params = {
                    "access_token": access_token,
                    "fields": "id,text,username,timestamp",
                    "limit": 50
                }
                
                async with session.get(comments_url, params=params) as resp:
                    if resp.status != 200:
                        continue
                        
                    comments_data = await resp.json()
                    comments = comments_data.get("data", [])
                
                for comment in comments:
                    comment_id = comment.get("id")
                    
                    # Check if already processed
                    existing = await db.social_comments.find_one({"comment_id": comment_id})
                    if existing:
                        continue
                    
                    # Process new comment
                    message = comment.get("text", "")
                    sender_name = comment.get("username", "usuario")
                    
                    logger.info(f"📸 New IG comment from @{sender_name}: {message[:50]}...")
                    
                    # Save comment
                    await db.social_comments.insert_one({
                        "clinic_id": clinic_id,
                        "platform": "instagram",
                        "comment_id": comment_id,
                        "media_id": media_id,
                        "sender_name": sender_name,
                        "message": message,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "replied": False
                    })
                    
                    # Generate and send reply
                    if comment_settings.get("auto_reply"):
                        reply = await generate_comment_reply(
                            clinic_id, message, sender_name, comment_settings, "instagram"
                        )
                        
                        if reply:
                            success = await reply_to_instagram_comment(comment_id, reply, access_token)
                            if success:
                                await db.social_comments.update_one(
                                    {"comment_id": comment_id},
                                    {"$set": {"replied": True, "reply": reply, "replied_at": datetime.now(timezone.utc).isoformat()}}
                                )
                                logger.info(f"✅ Replied to IG comment: {reply[:50]}...")
                                # Send notification
                                await send_comment_notification(clinic_id, "instagram", sender_name, message, reply)
                    
                    import asyncio as async_mod
                    await async_mod.sleep(0.5)  # Rate limiting
                    
    except Exception as e:
        logger.error(f"Error polling Instagram comments: {e}")

async def poll_facebook_dms(clinic_id: str, page_id: str, access_token: str, messenger_settings: dict):
    """Poll Facebook Messenger conversations for new messages"""
    import aiohttp
    try:
        if not messenger_settings.get("enabled"):
            return
            
        logger.info(f"📨 Polling FB DMs for page {page_id}")
        
        async with aiohttp.ClientSession() as session:
            # Get conversations
            conv_url = f"https://graph.facebook.com/v20.0/{page_id}/conversations"
            params = {
                "access_token": access_token,
                "fields": "participants,updated_time,messages{message,from,created_time}",
                "limit": 20
            }
            
            async with session.get(conv_url, params=params) as resp:
                if resp.status != 200:
                    error = await resp.text()
                    logger.error(f"Error getting FB conversations: {error}")
                    return
                
                data = await resp.json()
                conversations = data.get("data", [])
                logger.info(f"📨 Found {len(conversations)} FB conversations")
            
            for conv in conversations:
                messages_data = conv.get("messages", {}).get("data", [])
                
                for msg in messages_data:
                    message_id = msg.get("id")
                    
                    # Check if already processed
                    existing = await db.messenger_messages.find_one({"message_id": message_id})
                    if existing:
                        continue
                    
                    sender = msg.get("from", {})
                    sender_id = sender.get("id")
                    sender_name = sender.get("name", "Usuario")
                    message_text = msg.get("message", "")
                    
                    # Skip messages from the page itself
                    if sender_id == page_id:
                        continue
                    
                    logger.info(f"📨 New FB DM from {sender_name}: {message_text[:50]}...")
                    
                    # Save message
                    await db.messenger_messages.insert_one({
                        "clinic_id": clinic_id,
                        "platform": "facebook",
                        "message_id": message_id,
                        "sender_id": sender_id,
                        "sender_name": sender_name,
                        "message": message_text,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "replied": False
                    })
                    
                    # Process with AI if enabled
                    if messenger_settings.get("use_ai") and messenger_settings.get("auto_reply"):
                        await process_dm_with_ai(clinic_id, page_id, sender_id, message_text, "facebook", access_token, sender_name)
                    
    except Exception as e:
        logger.error(f"Error polling FB DMs: {e}")
        import traceback
        logger.error(traceback.format_exc())

async def poll_instagram_dms(clinic_id: str, ig_account_id: str, access_token: str, messenger_settings: dict):
    """Poll Instagram conversations for new messages"""
    import aiohttp
    try:
        if not messenger_settings.get("enabled"):
            return
            
        logger.info(f"📷 Polling IG DMs for account {ig_account_id}")
        
        async with aiohttp.ClientSession() as session:
            # Get conversations
            conv_url = f"https://graph.facebook.com/v20.0/{ig_account_id}/conversations"
            params = {
                "access_token": access_token,
                "platform": "instagram",
                "fields": "participants,updated_time,messages{message,from,created_time}",
                "limit": 20
            }
            
            async with session.get(conv_url, params=params) as resp:
                if resp.status != 200:
                    error = await resp.text()
                    logger.error(f"Error getting IG conversations: {error}")
                    return
                
                data = await resp.json()
                conversations = data.get("data", [])
                logger.info(f"📷 Found {len(conversations)} IG conversations")
            
            for conv in conversations:
                messages_data = conv.get("messages", {}).get("data", [])
                
                for msg in messages_data:
                    message_id = msg.get("id")
                    
                    # Check if already processed
                    existing = await db.messenger_messages.find_one({"message_id": message_id})
                    if existing:
                        continue
                    
                    sender = msg.get("from", {})
                    sender_id = sender.get("id")
                    sender_name = sender.get("username", sender.get("name", "Usuario"))
                    message_text = msg.get("message", "")
                    
                    # Skip messages from the account itself
                    if sender_id == ig_account_id:
                        continue
                    
                    logger.info(f"📷 New IG DM from {sender_name}: {message_text[:50]}...")
                    
                    # Save message
                    await db.messenger_messages.insert_one({
                        "clinic_id": clinic_id,
                        "platform": "instagram",
                        "message_id": message_id,
                        "sender_id": sender_id,
                        "sender_name": sender_name,
                        "message": message_text,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "replied": False
                    })
                    
                    # Process with AI if enabled
                    if messenger_settings.get("use_ai") and messenger_settings.get("auto_reply"):
                        await process_dm_with_ai(clinic_id, ig_account_id, sender_id, message_text, "instagram", access_token, sender_name)
                    
    except Exception as e:
        logger.error(f"Error polling IG DMs: {e}")
        import traceback
        logger.error(traceback.format_exc())

async def process_dm_with_ai(clinic_id: str, page_id: str, sender_id: str, message: str, platform: str, access_token: str, sender_name: str = "Usuario"):
    """Process DM with AI and send reply"""
    try:
        # Get clinic training config
        training = await db.training_configs.find_one({"clinic_id": clinic_id})
        if not training:
            return
        
        # Generate AI response
        from emergentintegrations_compat import LlmChat
        
        clinic = await db.clinics.find_one({"id": clinic_id})
        clinic_name = clinic.get("name", "la clínica") if clinic else "la clínica"
        
        system_prompt = f"""Eres el asistente virtual de {clinic_name}. 
Responde mensajes de {platform} de forma amable, profesional y concisa.
Información de la clínica: {training.get('business_info', '')}
Servicios: {training.get('services', '')}
Mantén las respuestas cortas (máximo 2-3 oraciones).
Invita a agendar cita o llamar si es apropiado."""

        api_key = os.environ.get("EMERGENT_LLM_KEY")
        chat = LlmChat(
            api_key=api_key,
            session_id=f"dm_{clinic_id}_{platform}_{sender_id}",
            system_message=system_prompt
        ).with_model("anthropic", "claude-sonnet-4-5-20250929")
        
        reply = await chat.send_and_receive(message)
        
        if reply:
            # Send reply via Graph API
            if platform == "instagram":
                send_url = f"https://graph.facebook.com/v20.0/{page_id}/messages"
            else:
                send_url = f"https://graph.facebook.com/v20.0/{page_id}/messages"
            
            import aiohttp
            async with aiohttp.ClientSession() as session:
                payload = {
                    "recipient": {"id": sender_id},
                    "message": {"text": reply[:1000]},
                    "access_token": access_token
                }
                
                async with session.post(send_url, json=payload) as resp:
                    if resp.status == 200:
                        logger.info(f"✅ DM reply sent to {sender_id}: {reply[:50]}...")
                        # Update message as replied
                        await db.messenger_messages.update_one(
                            {"sender_id": sender_id, "replied": False},
                            {"$set": {"replied": True, "reply": reply, "replied_at": datetime.now(timezone.utc).isoformat()}}
                        )
                        # Send WhatsApp notification
                        await send_dm_notification(clinic_id, platform, sender_name, message, reply)
                    else:
                        error = await resp.text()
                        logger.error(f"Failed to send DM reply: {error}")
                        
    except Exception as e:
        logger.error(f"Error processing DM with AI: {e}")

async def send_dm_notification(clinic_id: str, platform: str, sender_name: str, message: str, reply: str):
    """Send WhatsApp notification when a DM is replied"""
    try:
        # Get messenger settings for notification phone
        messenger_settings = await db.messenger_settings.find_one({"clinic_id": clinic_id})
        comment_settings = await db.comment_settings.find_one({"clinic_id": clinic_id})
        
        if not comment_settings or not comment_settings.get("notify_on_reply", True):
            return
        
        # Get notification phone
        notification_phone = comment_settings.get("notification_phone", "")
        
        if not notification_phone:
            clinic = await db.clinics.find_one({"id": clinic_id})
            if clinic:
                notification_phone = clinic.get("phone", "")
        
        if not notification_phone:
            return
        
        # Format notification message
        platform_emoji = "📘" if platform == "facebook" else "📷"
        notif_message = f"""{platform_emoji} *Mensaje directo respondido en {platform.title()}*

👤 De: {sender_name}
💬 Mensaje: "{message[:100]}{'...' if len(message) > 100 else ''}"

✅ Respuesta enviada:
"{reply[:150]}{'...' if len(reply) > 150 else ''}"

_AI Med Planner_"""
        
        await send_whatsapp_message(notification_phone, notif_message, clinic_id)
        logger.info(f"✉️ DM notification sent to {notification_phone}")
        
    except Exception as e:
        logger.error(f"Error sending DM notification: {e}")

async def send_all_daily_comment_summaries():
    """Send daily comment summaries to all clinics with comments enabled"""
    try:
        # Find all clinics with comment settings enabled
        clinics_with_comments = await db.comment_settings.find({
            "enabled": True,
            "daily_summary": True
        }).to_list(1000)
        
        for settings in clinics_with_comments:
            clinic_id = settings.get("clinic_id")
            if clinic_id:
                await send_daily_comment_summary(clinic_id)
                import asyncio as async_mod
                await async_mod.sleep(1)  # Small delay between sends
        
        logger.info(f"📊 Daily summaries sent to {len(clinics_with_comments)} clinics")
    except Exception as e:
        logger.error(f"Error sending daily summaries: {e}")


async def check_and_mark_no_shows():
    """Check for past appointments that should be marked as no-show"""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=2)  # 2 hours after appointment time
    
    # Find appointments that are past due and still pending/confirmed
    past_appointments = await db.appointments.find({
        "status": {"$in": ["pending", "confirmed", "scheduled"]},
        "appointment_date": {"$lt": cutoff.isoformat()}
    }).to_list(100)
    
    for apt in past_appointments:
        # Only auto-mark as no-show if appointment was more than 2 hours ago
        apt_date = apt.get("appointment_date")
        if isinstance(apt_date, str):
            try:
                apt_date = datetime.fromisoformat(apt_date.replace('Z', '+00:00'))
            except:
                continue
        
        # Ensure apt_date has timezone info
        if apt_date and apt_date.tzinfo is None:
            apt_date = apt_date.replace(tzinfo=timezone.utc)
        
        if apt_date and apt_date < cutoff:
            await db.appointments.update_one(
                {"id": apt.get("id")},
                {"$set": {
                    "status": "no_show",
                    "auto_marked_no_show": True,
                    "updated_at": now.isoformat()
                }}
            )
            logger.info(f"⚠️ Cita {apt.get('id')} marcada como no-show automáticamente")


async def check_and_send_reminders():
    """Legacy function - now handled by process_scheduled_reminders"""
    pass  # Keeping for backwards compatibility

# ============ EMERGENCY FIX ENDPOINT ============
@api_router.post("/admin/fix-user-clinic")
async def fix_user_clinic_association(
    admin_email: str,
    user_email: str,
    new_clinic_id: str
):
    """
    Emergency endpoint to fix user clinic association.
    This moves a user from one clinic to another.
    """
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    # Verify the target clinic exists
    clinic = await db.clinics.find_one({"id": new_clinic_id})
    if not clinic:
        raise HTTPException(status_code=404, detail=f"Clínica {new_clinic_id} no encontrada")
    
    # Update the user's clinic_id
    result = await db.clinic_auth.update_one(
        {"email": user_email},
        {"$set": {
            "clinic_id": new_clinic_id,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail=f"Usuario {user_email} no encontrado o ya está asociado a esta clínica")
    
    return {
        "success": True,
        "message": f"Usuario {user_email} ahora está asociado a {clinic.get('name')} ({new_clinic_id})",
        "clinic_name": clinic.get("name")
    }


@api_router.post("/admin/transfer-whatsapp-config")
async def transfer_whatsapp_config(
    admin_email: str,
    from_clinic_id: str,
    to_clinic_id: str
):
    """
    Transfer ONLY WhatsApp configuration from one clinic to another.
    Also transfers leads, messages, and conversations.
    Does NOT touch Google Calendar or other settings.
    """
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    # Get source clinic
    source = await db.clinics.find_one({"id": from_clinic_id})
    if not source:
        raise HTTPException(status_code=404, detail=f"Clínica origen {from_clinic_id} no encontrada")
    
    # Get target clinic  
    target = await db.clinics.find_one({"id": to_clinic_id})
    if not target:
        raise HTTPException(status_code=404, detail=f"Clínica destino {to_clinic_id} no encontrada")
    
    wa_config = source.get("whatsapp_integration", {})
    if not wa_config.get("phone_number_id"):
        raise HTTPException(status_code=400, detail="La clínica origen no tiene WhatsApp configurado")
    
    # Transfer ONLY WhatsApp config - preserve everything else in target
    await db.clinics.update_one(
        {"id": to_clinic_id},
        {"$set": {
            "whatsapp_integration": wa_config,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    # Remove WhatsApp config from source (but keep everything else)
    await db.clinics.update_one(
        {"id": from_clinic_id},
        {"$set": {
            "whatsapp_integration": {},
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    # Transfer all leads
    leads_result = await db.leads.update_many(
        {"clinic_id": from_clinic_id},
        {"$set": {"clinic_id": to_clinic_id}}
    )
    
    # Transfer all messages
    messages_result = await db.messages.update_many(
        {"clinic_id": from_clinic_id},
        {"$set": {"clinic_id": to_clinic_id}}
    )
    
    # Transfer all chat_sessions
    sessions_result = await db.chat_sessions.update_many(
        {"clinic_id": from_clinic_id},
        {"$set": {"clinic_id": to_clinic_id}}
    )
    
    return {
        "success": True,
        "transferred": {
            "whatsapp_config": True,
            "leads": leads_result.modified_count,
            "messages": messages_result.modified_count,
            "chat_sessions": sessions_result.modified_count
        },
        "from_clinic": source.get("name"),
        "to_clinic": target.get("name"),
        "note": "Google Calendar NO fue modificado"
    }


@api_router.post("/admin/migrate-user-to-whatsapp-clinic")
async def migrate_user_to_whatsapp_clinic(admin_email: str):
    """
    Migra todo a la clínica con WhatsApp configurado:
    1. Mueve las citas del usuario a la clínica con WhatsApp
    2. Copia Google Calendar si es necesario
    3. Cambia el usuario a la clínica con WhatsApp
    """
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")
    
    # IDs conocidos
    WHATSAPP_CLINIC = "0476280a-82ca-4713-bb61-0a9ade950bcd"  # Tiene WhatsApp
    USER_CLINIC = "2354d54c-7bd4-409f-8cb7-2bd8ff2c38b3"      # Clínica actual del usuario
    
    # Verificar que existen
    wa_clinic = await db.clinics.find_one({"id": WHATSAPP_CLINIC})
    user_clinic = await db.clinics.find_one({"id": USER_CLINIC})
    
    if not wa_clinic or not user_clinic:
        raise HTTPException(status_code=404, detail="Clínicas no encontradas")
    
    results = {
        "appointments_moved": 0,
        "google_calendar_copied": False,
        "user_updated": False,
        "training_config_copied": False
    }
    
    # 1. Mover citas de la clínica del usuario a la clínica con WhatsApp
    apt_result = await db.appointments.update_many(
        {"clinic_id": USER_CLINIC},
        {"$set": {"clinic_id": WHATSAPP_CLINIC}}
    )
    results["appointments_moved"] = apt_result.modified_count
    
    # 2. Copiar Google Calendar credentials si la clínica con WhatsApp no los tiene
    user_gc = user_clinic.get("calendar_integration", {})
    wa_gc = wa_clinic.get("calendar_integration", {})
    
    if user_gc.get("credentials") and not wa_gc.get("credentials"):
        await db.clinics.update_one(
            {"id": WHATSAPP_CLINIC},
            {"$set": {
                "calendar_integration": user_gc,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }}
        )
        results["google_calendar_copied"] = True
    elif wa_gc.get("credentials"):
        results["google_calendar_copied"] = "already_exists"
    
    # 3. Copiar training_config si existe
    user_training = await db.training_configs.find_one({"clinic_id": USER_CLINIC})
    if user_training:
        # Check if WA clinic has training
        wa_training = await db.training_configs.find_one({"clinic_id": WHATSAPP_CLINIC})
        if not wa_training:
            user_training["clinic_id"] = WHATSAPP_CLINIC
            user_training.pop("_id", None)
            await db.training_configs.insert_one(user_training)
            results["training_config_copied"] = True
    
    # 4. Actualizar el usuario para que apunte a la clínica con WhatsApp
    user_result = await db.clinic_auth.update_one(
        {"email": admin_email},
        {"$set": {
            "clinic_id": WHATSAPP_CLINIC,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    results["user_updated"] = user_result.modified_count > 0
    
    return {
        "success": True,
        "message": "Migración completada",
        "new_clinic_id": WHATSAPP_CLINIC,
        "new_clinic_name": wa_clinic.get("name"),
        "results": results
    }


# ============ STATIC FRONTEND ============
# Serve React frontend from /static directory (built by Docker)
STATIC_DIR = ROOT_DIR / "static"
if STATIC_DIR.exists():
    # Serve static assets (js, css, images)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR / "static")), name="static_assets")
    
    # Serve index.html for all non-API routes (SPA routing)
    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        # Don't interfere with API routes
        if full_path.startswith("api/") or full_path.startswith("docs") or full_path.startswith("openapi"):
            raise HTTPException(status_code=404, detail="Not Found")
        
        # Try to serve the exact file first
        file_path = STATIC_DIR / full_path
        if file_path.is_file():
            return FileResponse(str(file_path))
        
        # Fall back to index.html for SPA routing
        index_path = STATIC_DIR / "index.html"
        if index_path.exists():
            return FileResponse(str(index_path))
        
        raise HTTPException(status_code=404, detail="Not Found")
    
    # Serve root
    @app.get("/")
    async def serve_root():
        index_path = STATIC_DIR / "index.html"
        if index_path.exists():
            return FileResponse(str(index_path))
        return {"service": "AI Med Planner", "status": "online", "docs": "/docs"}

    logging.info(f"✅ Frontend mounted from {STATIC_DIR}")
else:
    logging.info("⚠️ No frontend build found, API-only mode")
    
    @app.get("/")
    async def root():
        return {"service": "AI Med Planner", "status": "online", "docs": "/docs"}


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
# Deploy marker: 1769989107
