from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

class UserRole(str, Enum):
    SUPER_ADMIN = "super_admin"  # Solo César - acceso a todo el sistema
    OWNER = "owner"              # Dueño de la Organization - control total
    ADMIN = "admin"              # Admin de org - puede todo excepto eliminar org
    MANAGER = "manager"          # Gerente - gestiona clínicas asignadas
    STAFF = "staff"              # Staff - solo opera (recepcionista)
    VIEWER = "viewer"            # Solo lectura (contador, auditor)

class UserStatus(str, Enum):
    ACTIVE = "active"
    INVITED = "invited"          # Invitación enviada, no ha aceptado
    SUSPENDED = "suspended"      # Suspendido por admin
    DELETED = "deleted"          # Soft delete

class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    
    # Auth
    email: str
    password_hash: Optional[str] = None
    
    # Perfil
    name: str
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    title: Optional[str] = None
    specialty: Optional[str] = None
    
    # Organización
    organization_id: Optional[str] = None
    role: UserRole = UserRole.STAFF
    status: UserStatus = UserStatus.ACTIVE
    
    # Acceso a clínicas
    clinic_ids: List[str] = []
    
    # Permisos granulares (para enterprise)
    permissions: List[str] = []
    
    # Invitación
    invited_by_id: Optional[str] = None
    invited_at: Optional[datetime] = None
    invite_token: Optional[str] = None
    invite_expires_at: Optional[datetime] = None
    
    # Actividad
    last_login_at: Optional[datetime] = None
    last_active_at: Optional[datetime] = None
    login_count: int = 0
    
    # Preferencias
    timezone: str = "America/Mexico_City"
    language: str = "es"
    notifications_email: bool = True
    notifications_push: bool = True
    
    # Timestamps
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    
    def has_clinic_access(self, clinic_id: str) -> bool:
        if self.role == UserRole.SUPER_ADMIN:
            return True
        if self.role in [UserRole.OWNER, UserRole.ADMIN]:
            return True
        return clinic_id in self.clinic_ids
    
    def has_permission(self, permission: str) -> bool:
        role_permissions = {
            UserRole.SUPER_ADMIN: ["*"],
            UserRole.OWNER: ["*"],
            UserRole.ADMIN: ["manage_team", "manage_clinics", "view_analytics", "export_data", "manage_billing"],
            UserRole.MANAGER: ["manage_team", "view_analytics", "export_data"],
            UserRole.STAFF: ["manage_appointments", "manage_leads", "send_messages"],
            UserRole.VIEWER: ["view_appointments", "view_leads", "view_analytics"]
        }
        
        perms = role_permissions.get(self.role, [])
        if "*" in perms:
            return True
        return permission in perms or permission in self.permissions


class UserCreate(BaseModel):
    email: str
    name: str
    password: Optional[str] = None
    role: UserRole = UserRole.STAFF
    clinic_ids: List[str] = []


class UserUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    title: Optional[str] = None
    role: Optional[UserRole] = None
    clinic_ids: Optional[List[str]] = None
    status: Optional[UserStatus] = None


class UserInvite(BaseModel):
    email: str
    name: str
    role: UserRole = UserRole.STAFF
    clinic_ids: List[str] = []
