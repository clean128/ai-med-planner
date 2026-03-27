"""
Migración 001: Crear Organizations desde Clinics existentes
IMPORTANTE: Este script NO modifica datos existentes, solo crea nuevos documentos.
"""
import asyncio
from datetime import datetime, timezone, timedelta
from uuid import uuid4
import re
from motor.motor_asyncio import AsyncIOMotorClient
import os

# Conexión a MongoDB
MONGO_URL = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
DB_NAME = os.environ.get('DB_NAME', 'test_database')

def slugify(text: str) -> str:
    """Convierte texto a slug URL-friendly"""
    text = text.lower().strip()
    text = re.sub(r'[áàäâ]', 'a', text)
    text = re.sub(r'[éèëê]', 'e', text)
    text = re.sub(r'[íìïî]', 'i', text)
    text = re.sub(r'[óòöô]', 'o', text)
    text = re.sub(r'[úùüû]', 'u', text)
    text = re.sub(r'[ñ]', 'n', text)
    text = re.sub(r'[^a-z0-9]+', '-', text)
    text = text.strip('-')
    return text

async def run_migration(auto_confirm: bool = False):
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    
    print("=" * 60)
    print("MIGRACIÓN 001: Crear Organizations desde Clinics")
    print("=" * 60)
    print(f"Database: {DB_NAME}")
    print()
    
    # Verificar si ya se corrió la migración
    existing_orgs = await db.organizations.count_documents({})
    if existing_orgs > 0:
        print(f"⚠️  Ya existen {existing_orgs} organizations.")
        if not auto_confirm:
            print("¿Continuar y agregar nuevas? (s/n)")
            response = input().strip().lower()
            if response != 's':
                print("Migración cancelada.")
                return
    
    # Obtener todas las clínicas
    clinics = await db.clinics.find({}, {"_id": 0}).to_list(None)
    print(f"📋 Encontradas {len(clinics)} clínicas para migrar")
    
    created_count = 0
    skipped_count = 0
    mapping_count = 0
    
    for clinic in clinics:
        clinic_id = clinic.get("id")
        clinic_name = clinic.get("name", "Sin nombre")
        
        # Buscar owner_id en clinic_auth
        auth_user = await db.clinic_auth.find_one({"clinic_id": clinic_id})
        owner_id = auth_user.get("id") if auth_user else clinic_id
        owner_email = auth_user.get("email") if auth_user else clinic.get("email")
        
        # Verificar si ya existe una org para esta clínica
        existing_mapping = await db.migration_clinic_to_org.find_one({"clinic_id": clinic_id})
        if existing_mapping:
            print(f"⏭️  Clínica '{clinic_name}' ya tiene org, saltando...")
            skipped_count += 1
            continue
        
        # Generar slug único
        base_slug = slugify(clinic_name)
        if not base_slug:
            base_slug = "clinic"
        slug = base_slug
        counter = 1
        while await db.organizations.find_one({"slug": slug}):
            slug = f"{base_slug}-{counter}"
            counter += 1
        
        # Determinar plan basado en datos existentes
        existing_plan = clinic.get("plan", "trial")
        if existing_plan in ["free", "basico"]:
            plan = "trial"
        elif existing_plan == "professional":
            plan = "professional"
        elif existing_plan == "enterprise":
            plan = "enterprise"
        else:
            plan = "trial"
        
        # Crear Organization
        org_id = str(uuid4())
        org = {
            "id": org_id,
            "name": clinic_name,
            "slug": slug,
            "owner_id": owner_id,
            
            # Copiar datos de suscripción si existen
            "plan": plan,
            "subscription_status": clinic.get("subscription_status", "trial"),
            "trial_ends_at": clinic.get("trial_ends_at") or (datetime.now(timezone.utc) + timedelta(days=14)).isoformat(),
            
            # Billing
            "billing_email": owner_email,
            
            # Copiar Stripe si existe
            "stripe_customer_id": clinic.get("stripe_customer_id") or clinic.get("customer_id"),
            "stripe_subscription_id": clinic.get("stripe_subscription_id") or clinic.get("subscription_id"),
            
            # Metadata
            "is_test": "test" in clinic_name.lower(),
            "notes": None,
            
            # Usage (empezar en 0)
            "current_period_start": datetime.now(timezone.utc).isoformat(),
            "messages_used": 0,
            "appointments_used": 0,
            
            # Timestamps
            "created_at": clinic.get("created_at", datetime.now(timezone.utc).isoformat()),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
        
        await db.organizations.insert_one(org)
        created_count += 1
        print(f"✅ Creada org: {org['name']} (slug: {org['slug']}, plan: {plan})")
        
        # Guardar mapping para el siguiente paso de migración
        mapping = {
            "id": str(uuid4()),
            "clinic_id": clinic_id,
            "organization_id": org_id,
            "clinic_name": clinic_name,
            "owner_email": owner_email,
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        await db.migration_clinic_to_org.insert_one(mapping)
        mapping_count += 1
    
    # Crear índices para organizations
    print("\n📊 Creando índices para organizations...")
    await db.organizations.create_index("slug", unique=True)
    await db.organizations.create_index("owner_id")
    await db.organizations.create_index("stripe_customer_id", sparse=True)
    await db.organizations.create_index("subscription_status")
    await db.organizations.create_index("plan")
    await db.organizations.create_index("is_test")
    await db.organizations.create_index("created_at")
    
    print("\n" + "=" * 60)
    print(f"✅ MIGRACIÓN COMPLETADA")
    print(f"   - Organizations creadas: {created_count}")
    print(f"   - Clínicas saltadas (ya migradas): {skipped_count}")
    print(f"   - Mappings guardados: {mapping_count}")
    print(f"   - Tabla de mapping: migration_clinic_to_org")
    print("=" * 60)
    print("\n⚠️  SIGUIENTE PASO: Correr migración 002 para agregar organization_id a todas las colecciones")

if __name__ == "__main__":
    import sys
    auto_confirm = "--yes" in sys.argv or "-y" in sys.argv
    asyncio.run(run_migration(auto_confirm))
