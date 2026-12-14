# Frontend-Backend Integration Guide (Phase 3)

Do not hardcode API credentials in React. All API URLs are configured via environment variables.

## 1. Environment Configuration
Frontend (`d:\TravelCreative\.env.example` / `d:\TravelCreative\.env`):
```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```
- Centralized in `src/config/api.js` (`API_BASE_URL` and `API_ENDPOINTS`).
- Backend CORS in `backend/config/settings.py` allows `http://localhost:5173` and `http://127.0.0.1:5173` with `CORS_ALLOW_CREDENTIALS = True`.

## 2. Authentication Flow
1. Unauthenticated users visiting any protected route (`/`, `/bookings`, `/calendar`, `/reminders`, `/employees`, `/organization`, `/settings`) are redirected by `ProtectedRoute` to `/login`.
2. On `/login`, `LoginPage` validates email/password and calls `AuthContext.login(email, password)` -> `POST /api/auth/login/`.
3. On success, `access` and `refresh` tokens are stored, `user` and `organization` (`GET /api/organization/`) are loaded into `AuthContext`, and the user is redirected to `/`.
4. On page refresh, `AuthProvider` checks for a refresh token, silently refreshes the access token via `POST /api/auth/token/refresh/`, and loads `GET /api/auth/me/` before rendering protected routes (`isLoading` prevents flashing protected UI).
5. Signing out clears tokens and `AuthContext` state, redirecting to `/login`.

## 3. Token Handling Strategy
- **Access Token (In-Memory):** Stored in a module-level variable inside `src/services/tokenStorage.js` (never in `localStorage`).
- **Refresh Token (Development MVP):** Stored in `sessionStorage` so active-tab refreshes preserve the session without persisting across browser restarts.
- **Single-Flight Refresh:** `src/services/apiClient.js` shares a single `refreshPromise` when concurrent requests receive `401 Unauthorized`, preventing duplicate refresh calls. If refresh fails, tokens are cleared and `AuthContext` resets to unauthenticated.
- **Production Recommendation:** Move the refresh token to an `HttpOnly`, `Secure`, `SameSite=Lax` (or `Strict`) cookie set by the Django backend so JavaScript cannot read the refresh token at all.

## 4. Connected API Endpoints
| Endpoint | Method | Purpose | Auth |
| --- | --- | --- | --- |
| `/api/auth/login/` | `POST` | Email + password login (`access`, `refresh`, `user`) | Public |
| `/api/auth/token/refresh/` | `POST` | Exchange `refresh` token for new `access` token | Public (with refresh token) |
| `/api/auth/me/` | `GET` | Fetch current authenticated user profile & role | `Bearer <access>` |
| `/api/organization/` | `GET` | Fetch authenticated user's organization details | `Bearer <access>` |

## 5. How to Run Frontend & Backend Together
**Backend (`http://127.0.0.1:8000`):**
```powershell
cd d:\TravelCreative\backend
.\.venv\Scripts\python.exe manage.py runserver 8000
```

**Frontend (`http://localhost:5173`):**
```powershell
cd d:\TravelCreative
npm.cmd run dev -- --port 5173
```

## 6. Known Limitations (Phase 3 Scope)
- Overview dashboard metrics/tables still use `src/data/sampleData.js` (real bookings, calendar, and reminders APIs belong to later phases).
- Refresh token uses `sessionStorage` in local development rather than an `HttpOnly` cookie; closing the tab ends the session.
- Employee management UI (`/employees`) and organization editing UI are deferred to future phases.
