"""
Database connection module for AI Med Planner
"""
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import MongoClient
import os

# Async MongoDB connection (for FastAPI routes)
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Sync MongoDB connection (for synchronous operations like token validation)
def get_sync_db():
    """Get synchronous MongoDB connection for use in sync functions"""
    sync_client = MongoClient(os.environ['MONGO_URL'])
    return sync_client[os.environ['DB_NAME']]
