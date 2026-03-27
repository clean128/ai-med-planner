"""
Admin Router - Super Admin endpoints for AI Med Planner
"""
from fastapi import APIRouter, HTTPException, Query, Request
from typing import Optional, List
from datetime import datetime, timezone, timedelta
from motor.motor_asyncio import AsyncIOMotorDatabase
import os

router = APIRouter(prefix="/admin", tags=["admin"])

# Will be set by main app
db: AsyncIOMotorDatabase = None
SUPER_ADMIN_EMAIL = os.environ.get("SUPER_ADMIN_EMAIL", "optallvision@gmail.com")

def init_db(database: AsyncIOMotorDatabase):
    global db
    db = database

def check_admin(admin_email: str):
    if admin_email != SUPER_ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Acceso no autorizado")


# ============ ORGANIZATIONS ============

@router.get("/organizations")
async def list_organizations(
    admin_email: str,
    skip: int = 0,
    limit: int = 50,
    plan: Optional[str] = None,
    status: Optional[str] = None,
    is_test: Optional[bool] = None,
    search: Optional[str] = None
):
    """Lista todas las organizaciones con filtros"""
    check_admin(admin_email)
    
    query = {}
    if plan:
        query["plan"] = plan
    if status:
        query["subscription_status"] = status
    if is_test is not None:
        query["is_test"] = is_test
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"billing_email": {"$regex": search, "$options": "i"}},
            {"slug": {"$regex": search, "$options": "i"}}
        ]
    
    total = await db.organizations.count_documents(query)
    orgs = await db.organizations.find(query, {"_id": 0}).skip(skip).limit(limit).sort("created_at", -1).to_list(limit)
    
    # Agregar stats para cada org
    for org in orgs:
        org_id = org.get("id")
        org["stats"] = {
            "clinics": await db.clinics.count_documents({"organization_id": org_id}),
            "users": await db.clinic_auth.count_documents({"organization_id": org_id}),
            "leads": await db.leads.count_documents({"organization_id": org_id}),
            "appointments": await db.appointments.count_documents({"organization_id": org_id}),
            "messages": await db.messages.count_documents({"organization_id": org_id})
        }
    
    return {
        "organizations": orgs,
        "total": total,
        "skip": skip,
        "limit": limit
    }


@router.get("/organizations/{org_id}")
async def get_organization(org_id: str, admin_email: str):
    """Detalle de una organización"""
    check_admin(admin_email)
    
    org = await db.organizations.find_one({"id": org_id}, {"_id": 0})
    if not org:
        raise HTTPException(status_code=404, detail="Organización no encontrada")
    
    # Stats detallados
    org["stats"] = {
        "clinics": await db.clinics.count_documents({"organization_id": org_id}),
        "users": await db.clinic_auth.count_documents({"organization_id": org_id}),
        "leads": {
            "total": await db.leads.count_documents({"organization_id": org_id}),
            "new": await db.leads.count_documents({"organization_id": org_id, "status": "new"}),
            "converted": await db.leads.count_documents({"organization_id": org_id, "status": "converted"})
        },
        "appointments": {
            "total": await db.appointments.count_documents({"organization_id": org_id}),
            "completed": await db.appointments.count_documents({"organization_id": org_id, "status": "completed"}),
            "ai_booked": await db.appointments.count_documents({"organization_id": org_id, "booked_via_ai": True})
        },
        "messages": await db.messages.count_documents({"organization_id": org_id})
    }
    
    # Usuarios
    org["users"] = await db.clinic_auth.find(
        {"organization_id": org_id},
        {"_id": 0, "hashed_password": 0}
    ).to_list(100)
    
    # Clínicas
    org["clinics"] = await db.clinics.find(
        {"organization_id": org_id},
        {"_id": 0, "whatsapp_integration.access_token": 0, "calendar_integration.credentials": 0}
    ).to_list(100)
    
    return org


@router.patch("/organizations/{org_id}")
async def update_organization(org_id: str, updates: dict, admin_email: str):
    """Actualizar organización (plan, status, notas)"""
    check_admin(admin_email)
    
    allowed_fields = ["plan", "subscription_status", "notes", "is_test", "custom_max_clinics", "custom_max_seats", "custom_max_messages"]
    filtered_updates = {k: v for k, v in updates.items() if k in allowed_fields}
    filtered_updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    result = await db.organizations.update_one({"id": org_id}, {"$set": filtered_updates})
    
    # Log audit
    await db.audit_logs.insert_one({
        "organization_id": org_id,
        "user_id": "super_admin",
        "user_email": admin_email,
        "action": "update",
        "resource_type": "organization",
        "resource_id": org_id,
        "changes": filtered_updates,
        "created_at": datetime.now(timezone.utc).isoformat()
    })
    
    return {"success": result.modified_count > 0}


@router.post("/organizations/{org_id}/suspend")
async def suspend_organization(org_id: str, admin_email: str, reason: str = None):
    """Suspender organización"""
    check_admin(admin_email)
    
    await db.organizations.update_one(
        {"id": org_id},
        {"$set": {
            "subscription_status": "suspended",
            "suspended_at": datetime.now(timezone.utc).isoformat(),
            "suspension_reason": reason,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    await db.audit_logs.insert_one({
        "organization_id": org_id,
        "user_id": "super_admin",
        "user_email": admin_email,
        "action": "update",
        "resource_type": "organization",
        "resource_id": org_id,
        "changes": {"subscription_status": "suspended", "reason": reason},
        "created_at": datetime.now(timezone.utc).isoformat()
    })
    
    return {"success": True}


@router.post("/organizations/{org_id}/activate")
async def activate_organization(org_id: str, admin_email: str):
    """Activar organización"""
    check_admin(admin_email)
    
    await db.organizations.update_one(
        {"id": org_id},
        {"$set": {
            "subscription_status": "active",
            "updated_at": datetime.now(timezone.utc).isoformat()
        },
        "$unset": {
            "suspended_at": "",
            "suspension_reason": ""
        }}
    )
    
    return {"success": True}


@router.delete("/organizations/{org_id}")
async def delete_organization(org_id: str, admin_email: str, confirm: bool = False):
    """Eliminar organización y todos sus datos"""
    check_admin(admin_email)
    
    if not confirm:
        raise HTTPException(status_code=400, detail="Debes confirmar con confirm=true")
    
    # Eliminar todo
    deleted = {
        "organization": (await db.organizations.delete_one({"id": org_id})).deleted_count,
        "clinics": (await db.clinics.delete_many({"organization_id": org_id})).deleted_count,
        "users": (await db.clinic_auth.delete_many({"organization_id": org_id})).deleted_count,
        "leads": (await db.leads.delete_many({"organization_id": org_id})).deleted_count,
        "appointments": (await db.appointments.delete_many({"organization_id": org_id})).deleted_count,
        "messages": (await db.messages.delete_many({"organization_id": org_id})).deleted_count,
        "training_configs": (await db.training_configs.delete_many({"organization_id": org_id})).deleted_count
    }
    
    return {"success": True, "deleted": deleted}


# ============ GLOBAL STATS ============

@router.get("/stats")
async def get_global_stats(admin_email: str):
    """Estadísticas globales del sistema"""
    check_admin(admin_email)
    
    # Organizaciones
    total_orgs = await db.organizations.count_documents({})
    active_orgs = await db.organizations.count_documents({"subscription_status": "active"})
    trial_orgs = await db.organizations.count_documents({"subscription_status": "trial"})
    test_orgs = await db.organizations.count_documents({"is_test": True})
    
    # Por plan
    starter = await db.organizations.count_documents({"plan": "starter", "is_test": False})
    professional = await db.organizations.count_documents({"plan": "professional", "is_test": False})
    enterprise = await db.organizations.count_documents({"plan": "enterprise", "is_test": False})
    
    # Usuarios totales
    total_users = await db.clinic_auth.count_documents({})
    
    # Clínicas totales
    total_clinics = await db.clinics.count_documents({})
    
    # Actividad
    total_leads = await db.leads.count_documents({})
    total_appointments = await db.appointments.count_documents({})
    ai_appointments = await db.appointments.count_documents({"booked_via_ai": True})
    total_messages = await db.messages.count_documents({})
    
    # Este mes
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    leads_this_month = await db.leads.count_documents({"created_at": {"$gte": month_start.isoformat()}})
    appointments_this_month = await db.appointments.count_documents({"created_at": {"$gte": month_start.isoformat()}})
    messages_this_month = await db.messages.count_documents({"created_at": {"$gte": month_start.isoformat()}})
    
    # MRR estimado
    mrr = (starter * 1499) + (professional * 2499) + (enterprise * 4999)
    
    return {
        "organizations": {
            "total": total_orgs,
            "active": active_orgs,
            "trial": trial_orgs,
            "test": test_orgs,
            "paying": starter + professional + enterprise
        },
        "by_plan": {
            "trial": trial_orgs,
            "starter": starter,
            "professional": professional,
            "enterprise": enterprise
        },
        "users": total_users,
        "clinics": total_clinics,
        "activity": {
            "leads": {"total": total_leads, "this_month": leads_this_month},
            "appointments": {"total": total_appointments, "this_month": appointments_this_month, "ai_booked": ai_appointments},
            "messages": {"total": total_messages, "this_month": messages_this_month}
        },
        "revenue": {
            "mrr_mxn": mrr,
            "mrr_usd": round(mrr / 17.5, 2),
            "arr_mxn": mrr * 12,
            "arr_usd": round((mrr * 12) / 17.5, 2)
        }
    }


@router.get("/stats/revenue")
async def get_revenue_stats(admin_email: str):
    """Estadísticas de revenue detalladas"""
    check_admin(admin_email)
    
    # Por plan
    plans = {
        "trial": {"count": 0, "price": 0},
        "starter": {"count": 0, "price": 1499},
        "professional": {"count": 0, "price": 2499},
        "enterprise": {"count": 0, "price": 4999}
    }
    
    for plan in plans.keys():
        plans[plan]["count"] = await db.organizations.count_documents({
            "plan": plan,
            "is_test": False
        })
    
    mrr = sum(p["count"] * p["price"] for p in plans.values())
    
    return {
        "by_plan": plans,
        "mrr_mxn": mrr,
        "mrr_usd": round(mrr / 17.5, 2),
        "arr_mxn": mrr * 12,
        "arr_usd": round((mrr * 12) / 17.5, 2),
        "average_revenue_per_customer": round(mrr / max(1, sum(p["count"] for p in plans.values() if p["price"] > 0)), 2)
    }


# ============ AUDIT LOGS ============

@router.get("/audit-logs")
async def get_audit_logs(
    admin_email: str,
    org_id: Optional[str] = None,
    user_id: Optional[str] = None,
    action: Optional[str] = None,
    resource_type: Optional[str] = None,
    skip: int = 0,
    limit: int = 100
):
    """Ver logs de auditoría"""
    check_admin(admin_email)
    
    query = {}
    if org_id:
        query["organization_id"] = org_id
    if user_id:
        query["user_id"] = user_id
    if action:
        query["action"] = action
    if resource_type:
        query["resource_type"] = resource_type
    
    total = await db.audit_logs.count_documents(query)
    logs = await db.audit_logs.find(query, {"_id": 0}).skip(skip).limit(limit).sort("created_at", -1).to_list(limit)
    
    return {
        "logs": logs,
        "total": total,
        "skip": skip,
        "limit": limit
    }


# ============ SYSTEM HEALTH ============

@router.get("/health")
async def get_system_health(admin_email: str):
    """Estado del sistema"""
    check_admin(admin_email)
    
    # Verificar conexión a DB
    try:
        await db.command("ping")
        db_status = "healthy"
    except:
        db_status = "unhealthy"
    
    # Contar colecciones
    collections = await db.list_collection_names()
    
    return {
        "status": "healthy" if db_status == "healthy" else "degraded",
        "database": db_status,
        "collections": len(collections),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
