"""
Integration Example - How to use the new Auth Module

This file shows how to integrate the new JWT auth system
with the existing server.py

Steps to migrate:
1. Add routers to FastAPI app
2. Replace get_clinic_id_from_token with get_current_user
3. Ensure indexes on startup
4. Update frontend to use new endpoints
"""

# ============ INTEGRATION CODE ============

"""
Add to server.py (after imports):

from app.auth import (
    create_auth_router,
    create_refresh_router,
    RefreshTokenService,
    get_current_user,
    require_role,
    CurrentUser,
)

# After db initialization:
auth_router = create_auth_router(db)
refresh_router = create_refresh_router(db)

# Replace existing auth routes or add alongside:
# Option 1: Replace (recommended for new projects)
app.include_router(auth_router, prefix="/api")
app.include_router(refresh_router, prefix="/api")

# Option 2: Add new endpoints while keeping old ones (for gradual migration)
app.include_router(auth_router, prefix="/api/v2")
app.include_router(refresh_router, prefix="/api/v2")

# On startup - ensure indexes:
@app.on_event("startup")
async def startup():
    service = RefreshTokenService(db)
    await service.ensure_indexes()
"""

# ============ ENDPOINT MIGRATION EXAMPLES ============

"""
BEFORE (old system with token_store):
-------------------------------------

token_store = {}  # In-memory, lost on restart

@api_router.get("/clinic/{clinic_id}/profile")
async def get_profile(clinic_id: str, request: Request):
    # Manual token check
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise HTTPException(401, "No token")
    
    token = auth_header.replace("Bearer ", "")
    if token not in token_store:
        raise HTTPException(401, "Invalid token")
    
    if token_store[token] != clinic_id:
        raise HTTPException(403, "Not your clinic")
    
    # Business logic...


AFTER (new JWT system):
-----------------------

from app.auth import get_current_user, CurrentUser

@api_router.get("/clinic/{clinic_id}/profile")
async def get_profile(
    clinic_id: str,
    user: CurrentUser = Depends(get_current_user)
):
    # Token validation is automatic
    # user.clinic_id is available
    
    if user.clinic_id != clinic_id:
        raise HTTPException(403, "Not your clinic")
    
    # Business logic...
"""

# ============ ROLE-BASED ACCESS EXAMPLE ============

"""
# Only owners can delete clinic
@api_router.delete("/clinic/{clinic_id}")
async def delete_clinic(
    clinic_id: str,
    user: CurrentUser = Depends(require_role("owner"))
):
    if user.clinic_id != clinic_id:
        raise HTTPException(403)
    
    # Delete clinic...


# Owners and admins can invite team members
@api_router.post("/clinic/{clinic_id}/team")
async def invite_member(
    clinic_id: str,
    data: InviteRequest,
    user: CurrentUser = Depends(require_role("owner", "admin"))
):
    # Invite logic...
"""

# ============ FRONTEND CHANGES ============

"""
BEFORE (localStorage):
----------------------

// Login
const res = await fetch('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({email, password})
});
const {token} = await res.json();
localStorage.setItem('token', token);

// API calls
fetch('/api/clinic/123', {
    headers: {'Authorization': `Bearer ${localStorage.getItem('token')}`}
});


AFTER (memory + httpOnly cookie):
---------------------------------

// State
let accessToken = null;
let refreshPromise = null;

// Login - refresh token set automatically via httpOnly cookie
const res = await fetch('/api/auth/login', {
    method: 'POST',
    credentials: 'include',  // Important: include cookies
    body: JSON.stringify({email, password})
});
const data = await res.json();
accessToken = data.access_token;  // Store in memory only

// Refresh function with mutex
async function refreshAccessToken() {
    if (refreshPromise) return refreshPromise;
    
    refreshPromise = fetch('/api/auth/refresh', {
        method: 'POST',
        credentials: 'include'
    })
    .then(res => res.json())
    .then(data => {
        accessToken = data.access_token;
        return accessToken;
    })
    .finally(() => refreshPromise = null);
    
    return refreshPromise;
}

// Axios interceptor
axios.defaults.withCredentials = true;

axios.interceptors.request.use(config => {
    if (accessToken) {
        config.headers.Authorization = `Bearer ${accessToken}`;
    }
    return config;
});

axios.interceptors.response.use(
    response => response,
    async error => {
        if (error.response?.status === 401 && !error.config._retry) {
            error.config._retry = true;
            try {
                await refreshAccessToken();
                return axios(error.config);
            } catch {
                // Redirect to login
                window.location.href = '/login';
            }
        }
        return Promise.reject(error);
    }
);

// Logout
async function logout() {
    await fetch('/api/auth/logout', {
        method: 'POST',
        credentials: 'include'
    });
    accessToken = null;
    window.location.href = '/login';
}

// Logout from all devices
async function logoutAll() {
    await fetch('/api/auth/logout', {
        method: 'POST',
        credentials: 'include',
        body: JSON.stringify({all_sessions: true})
    });
    accessToken = null;
    window.location.href = '/login';
}
"""

# ============ MIGRATION CHECKLIST ============

"""
[ ] Add JWT_SECRET_KEY and JWT_REFRESH_PEPPER to .env
[ ] Add auth module imports to server.py
[ ] Create and include auth routers
[ ] Add startup event for ensure_indexes()
[ ] Update existing endpoints to use get_current_user
[ ] Add token_version field to clinic_auth collection
[ ] Update frontend login to use new endpoint
[ ] Update frontend to store access_token in memory
[ ] Add axios interceptor for auto-refresh
[ ] Update frontend logout
[ ] Test login flow end-to-end
[ ] Test refresh flow
[ ] Test logout (single and all sessions)
[ ] Test token expiration and auto-refresh
[ ] Remove old token_store based code
"""
