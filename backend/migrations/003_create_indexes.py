"""
Migración 003: Crear índices de MongoDB para escalar a 1000+ tenants
"""
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
import os

MONGO_URL = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
DB_NAME = os.environ.get('DB_NAME', 'test_database')

async def create_indexes():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    
    print("=" * 60)
    print("MIGRACIÓN 003: Crear índices para escalar")
    print("=" * 60)
    
    # Organizations
    print("\n📊 Creando índices para organizations...")
    await db.organizations.create_index("slug", unique=True)
    await db.organizations.create_index("owner_id")
    await db.organizations.create_index("stripe_customer_id", sparse=True)
    await db.organizations.create_index("subscription_status")
    await db.organizations.create_index("plan")
    await db.organizations.create_index("is_test")
    await db.organizations.create_index("created_at", background=True)
    print("   ✅ organizations: 7 índices")
    
    # Users (clinic_auth)
    print("\n📊 Creando índices para clinic_auth (users)...")
    await db.clinic_auth.create_index("email", unique=True)
    await db.clinic_auth.create_index("organization_id")
    await db.clinic_auth.create_index([("organization_id", 1), ("role", 1)])
    await db.clinic_auth.create_index([("organization_id", 1), ("status", 1)])
    await db.clinic_auth.create_index("invite_token", sparse=True)
    await db.clinic_auth.create_index("last_active_at", background=True)
    print("   ✅ clinic_auth: 6 índices")
    
    # Clinics
    print("\n📊 Creando índices para clinics...")
    await db.clinics.create_index("organization_id")
    await db.clinics.create_index([("organization_id", 1), ("slug", 1)], unique=True, sparse=True)
    await db.clinics.create_index([("organization_id", 1), ("status", 1)])
    await db.clinics.create_index("whatsapp_integration.phone_number_id", sparse=True)
    print("   ✅ clinics: 4 índices")
    
    # Leads (ALTO VOLUMEN)
    print("\n📊 Creando índices para leads...")
    await db.leads.create_index([("organization_id", 1), ("created_at", -1)])
    await db.leads.create_index([("clinic_id", 1), ("status", 1)])
    await db.leads.create_index([("clinic_id", 1), ("created_at", -1)])
    await db.leads.create_index("phone")
    await db.leads.create_index("whatsapp_id", sparse=True)
    await db.leads.create_index([("organization_id", 1), ("status", 1), ("created_at", -1)])
    await db.leads.create_index("assigned_to_id", sparse=True)
    print("   ✅ leads: 7 índices")
    
    # Appointments (ALTO VOLUMEN)
    print("\n📊 Creando índices para appointments...")
    await db.appointments.create_index([("organization_id", 1), ("appointment_date", 1)])
    await db.appointments.create_index([("clinic_id", 1), ("appointment_date", 1)])
    await db.appointments.create_index([("clinic_id", 1), ("status", 1), ("appointment_date", 1)])
    await db.appointments.create_index("lead_id")
    await db.appointments.create_index([("doctor_id", 1), ("appointment_date", 1)])
    await db.appointments.create_index("external_event_id", sparse=True)
    await db.appointments.create_index([("status", 1), ("appointment_date", 1), ("reminder_24h_sent", 1)])
    print("   ✅ appointments: 7 índices")
    
    # Messages (MUY ALTO VOLUMEN)
    print("\n📊 Creando índices para messages...")
    await db.messages.create_index([("conversation_id", 1), ("created_at", 1)])
    await db.messages.create_index([("organization_id", 1), ("created_at", -1)])
    await db.messages.create_index([("clinic_id", 1), ("created_at", -1)])
    await db.messages.create_index([("lead_id", 1), ("created_at", -1)])
    await db.messages.create_index("whatsapp_message_id", sparse=True)
    print("   ✅ messages: 5 índices")
    
    # Chat Sessions
    print("\n📊 Creando índices para chat_sessions...")
    await db.chat_sessions.create_index("session_key", unique=True)
    await db.chat_sessions.create_index("organization_id")
    await db.chat_sessions.create_index("updated_at", background=True)
    print("   ✅ chat_sessions: 3 índices")
    
    # Training Configs
    print("\n📊 Creando índices para training_configs...")
    await db.training_configs.create_index("clinic_id", unique=True)
    await db.training_configs.create_index("organization_id")
    print("   ✅ training_configs: 2 índices")
    
    # Auth Tokens
    print("\n📊 Creando índices para auth_tokens...")
    await db.auth_tokens.create_index("token", unique=True)
    await db.auth_tokens.create_index("user_id")
    await db.auth_tokens.create_index("expires_at", expireAfterSeconds=0)
    print("   ✅ auth_tokens: 3 índices")
    
    # Audit Logs
    print("\n📊 Creando índices para audit_logs...")
    await db.audit_logs.create_index([("organization_id", 1), ("created_at", -1)])
    await db.audit_logs.create_index([("user_id", 1), ("created_at", -1)])
    await db.audit_logs.create_index([("resource_type", 1), ("resource_id", 1)])
    # TTL index para limpiar logs después de 1 año
    await db.audit_logs.create_index("created_at", expireAfterSeconds=31536000)
    print("   ✅ audit_logs: 4 índices")
    
    print("\n" + "=" * 60)
    print("✅ MIGRACIÓN 003 COMPLETADA")
    print("=" * 60)
    print("Total: 48 índices creados")
    print("Base de datos lista para escalar a 1000+ tenants")

if __name__ == "__main__":
    asyncio.run(create_indexes())
