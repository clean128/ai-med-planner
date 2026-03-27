"""
Migración 002: Agregar organization_id a todas las colecciones
IMPORTANTE: Este script AGREGA campos, no modifica ni elimina nada existente.
"""
import asyncio
from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorClient
import os

MONGO_URL = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
DB_NAME = os.environ.get('DB_NAME', 'test_database')

async def run_migration():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    
    print("=" * 60)
    print("MIGRACIÓN 002: Agregar organization_id a todas las colecciones")
    print("=" * 60)
    
    # Obtener mappings
    mappings = await db.migration_clinic_to_org.find().to_list(None)
    
    if not mappings:
        print("❌ No hay mappings. ¿Corriste la migración 001 primero?")
        return
    
    print(f"📋 Encontrados {len(mappings)} mappings clinic → organization")
    
    stats = {
        "clinics": 0,
        "clinic_auth": 0,
        "leads": 0,
        "appointments": 0,
        "messages": 0,
        "training_configs": 0,
        "chat_sessions": 0,
        "reminders_log": 0,
        "transport_vouchers": 0
    }
    
    for mapping in mappings:
        clinic_id = mapping["clinic_id"]
        org_id = mapping["organization_id"]
        clinic_name = mapping.get("clinic_name", "Unknown")
        
        print(f"\n🏥 Procesando: {clinic_name}")
        print(f"   Clinic ID: {clinic_id}")
        print(f"   Org ID: {org_id}")
        
        # 1. Actualizar Clinic
        result = await db.clinics.update_one(
            {"id": clinic_id},
            {"$set": {"organization_id": org_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        if result.modified_count:
            stats["clinics"] += 1
            print(f"   ✅ Clinic actualizada")
        else:
            # Intentar con _id
            result = await db.clinics.update_one(
                {"_id": clinic_id},
                {"$set": {"organization_id": org_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
            )
            if result.modified_count:
                stats["clinics"] += 1
                print(f"   ✅ Clinic actualizada (by _id)")
        
        # 2. Actualizar clinic_auth (users)
        result = await db.clinic_auth.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        stats["clinic_auth"] += result.modified_count
        print(f"   ✅ {result.modified_count} users actualizados")
        
        # 3. Actualizar Leads
        result = await db.leads.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        stats["leads"] += result.modified_count
        print(f"   ✅ {result.modified_count} leads actualizados")
        
        # 4. Actualizar Appointments
        result = await db.appointments.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        stats["appointments"] += result.modified_count
        print(f"   ✅ {result.modified_count} appointments actualizados")
        
        # 5. Actualizar Messages
        result = await db.messages.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        stats["messages"] += result.modified_count
        print(f"   ✅ {result.modified_count} messages actualizados")
        
        # 6. Actualizar training_configs
        result = await db.training_configs.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        stats["training_configs"] += result.modified_count
        print(f"   ✅ {result.modified_count} training_configs actualizados")
        
        # 7. Actualizar chat_sessions
        result = await db.chat_sessions.update_many(
            {"session_key": {"$regex": f"^{clinic_id}:"}},
            {"$set": {"organization_id": org_id}}
        )
        stats["chat_sessions"] += result.modified_count
        print(f"   ✅ {result.modified_count} chat_sessions actualizados")
        
        # 8. Actualizar reminders_log
        result = await db.reminders_log.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        stats["reminders_log"] += result.modified_count
        print(f"   ✅ {result.modified_count} reminders_log actualizados")
        
        # 9. Actualizar transport_vouchers
        result = await db.transport_vouchers.update_many(
            {"clinic_id": clinic_id},
            {"$set": {"organization_id": org_id}}
        )
        stats["transport_vouchers"] += result.modified_count
        print(f"   ✅ {result.modified_count} transport_vouchers actualizados")
    
    # Crear índices nuevos
    print("\n📊 Creando índices nuevos...")
    
    # Clinics
    await db.clinics.create_index("organization_id")
    await db.clinics.create_index([("organization_id", 1), ("slug", 1)], unique=True, sparse=True)
    print("   ✅ Índices de clinics")
    
    # clinic_auth (Users)
    await db.clinic_auth.create_index("organization_id")
    await db.clinic_auth.create_index([("organization_id", 1), ("role", 1)])
    print("   ✅ Índices de clinic_auth")
    
    # Leads
    await db.leads.create_index([("organization_id", 1), ("created_at", -1)])
    await db.leads.create_index([("organization_id", 1), ("status", 1)])
    print("   ✅ Índices de leads")
    
    # Appointments
    await db.appointments.create_index([("organization_id", 1), ("appointment_date", 1)])
    await db.appointments.create_index([("organization_id", 1), ("status", 1)])
    print("   ✅ Índices de appointments")
    
    # Messages
    await db.messages.create_index([("organization_id", 1), ("created_at", -1)])
    print("   ✅ Índices de messages")
    
    print("\n" + "=" * 60)
    print("✅ MIGRACIÓN 002 COMPLETADA")
    print("=" * 60)
    for key, value in stats.items():
        print(f"   {key}: {value}")
    print("=" * 60)
    print("\n⚠️  SIGUIENTE PASO: Actualizar los modelos Pydantic para incluir organization_id")

if __name__ == "__main__":
    asyncio.run(run_migration())
