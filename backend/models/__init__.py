"""
Models package for AI Med Planner
"""
from .enums import (
    PlanType, CalendarProvider, LeadSource, LeadStatus,
    AppointmentStatus, SubscriptionStatus, SubscriptionPlan
)
from .clinic import (
    ClinicService, ClinicSchedule, ClinicLocation,
    AIAssistantConfig, CalendarIntegration, WhatsAppIntegration,
    Clinic, ClinicCreate, ClinicUpdate
)
from .lead import Lead, Message
from .appointment import Appointment
from .auth import ClinicAuth, LoginRequest, LoginResponse, ForgotPasswordRequest, ResetPasswordRequest
from .organization import (
    Organization, OrganizationCreate, OrganizationUpdate,
    SubscriptionPlan as OrgSubscriptionPlan, SubscriptionStatus as OrgSubscriptionStatus,
    PLAN_LIMITS
)
from .user import (
    User, UserCreate, UserUpdate, UserInvite,
    UserRole, UserStatus
)
from .audit import AuditLog, AuditLogCreate, AuditAction

__all__ = [
    # Enums
    'PlanType', 'CalendarProvider', 'LeadSource', 'LeadStatus',
    'AppointmentStatus', 'SubscriptionStatus', 'SubscriptionPlan',
    # Organization
    'Organization', 'OrganizationCreate', 'OrganizationUpdate',
    'OrgSubscriptionPlan', 'OrgSubscriptionStatus', 'PLAN_LIMITS',
    # User
    'User', 'UserCreate', 'UserUpdate', 'UserInvite',
    'UserRole', 'UserStatus',
    # Clinic
    'ClinicService', 'ClinicSchedule', 'ClinicLocation',
    'AIAssistantConfig', 'CalendarIntegration', 'WhatsAppIntegration',
    'Clinic', 'ClinicCreate', 'ClinicUpdate',
    # Lead
    'Lead', 'Message',
    # Appointment
    'Appointment',
    # Auth
    'ClinicAuth', 'LoginRequest', 'LoginResponse', 
    'ForgotPasswordRequest', 'ResetPasswordRequest',
    # Audit
    'AuditLog', 'AuditLogCreate', 'AuditAction'
]
