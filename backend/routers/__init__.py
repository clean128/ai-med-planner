"""
Routers package for AI Med Planner
"""
from .admin import router as admin_router, init_db as init_admin_db

__all__ = ['admin_router', 'init_admin_db']
