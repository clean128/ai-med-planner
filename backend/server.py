"""
Crash-safe wrapper for AI Med Planner backend.
Always responds to health checks, even if the main server fails to import.
"""
import sys
import traceback
from fastapi import FastAPI
from fastapi.responses import JSONResponse

# Store startup error if any
_startup_error = None
_startup_traceback = None
_is_recovery_mode = False

try:
    # Try to import the actual server
    from _server_core import app as core_app
    app = core_app
    print("[WRAPPER] Successfully imported _server_core.app")
    
except Exception as e:
    # Capture the error
    _startup_error = str(e)
    _startup_traceback = traceback.format_exc()
    _is_recovery_mode = True
    print(f"[WRAPPER] Failed to import _server_core: {e}")
    print(_startup_traceback)
    
    # Create minimal fallback app
    app = FastAPI(
        title="AI Med Planner - Recovery Mode",
        description="Server is in recovery mode due to startup error"
    )
    
    @app.get("/")
    async def root():
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "mode": "recovery",
                "message": "Server failed to start. Check /health for details.",
                "error": _startup_error
            }
        )

# ALWAYS add health endpoint (whether recovery mode or not)
@app.get("/health")
async def health():
    if _is_recovery_mode:
        return JSONResponse(
            status_code=200,  # Always 200 so container stays up
            content={
                "status": "unhealthy",
                "mode": "recovery",
                "error": _startup_error,
                "traceback": _startup_traceback,
                "hint": "Check environment variables and dependencies"
            }
        )
    else:
        return JSONResponse(
            status_code=200,
            content={
                "status": "healthy",
                "mode": "normal"
            }
        )

@app.get("/api/health")
async def api_health():
    return await health()

# Add catch-all only in recovery mode (after the fact, via startup event)
if _is_recovery_mode:
    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    async def catch_all(path: str):
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "mode": "recovery",
                "message": f"Server in recovery mode. Route /{path} unavailable.",
                "error": _startup_error
            }
        )

# Export app for uvicorn
__all__ = ["app"]
