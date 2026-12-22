import hmac

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from routes.comment_reports import router as comment_reports_router
from routes.comment_follows import router as comment_follows_router
from routes.admin import router as admin_router
from routes.analytics import router as analytics_router
from services import analytics_service
from core.analytics_body_limit import AnalyticsBodyLimit
from core.notification_email import notification_email_lifespan
from routes.protagonist_votes import router as protagonist_votes_router
from routes.auth import router as auth_router
from routes.friendships import router as friendships_router
from routes.inbox import router as inbox_router
from routes.home import router as home_router
from routes.team import router as team_router
from routes.novels import router as novels_router
from routes.profile import router as profile_router
from routes.presence import router as presence_router
from routes.search import router as search_router
from routes.reading_lists import router as reading_lists_router
from routes.reading_progress import router as reading_progress_router
from routes.users import router as users_router
from routes.reviews import router as reviews_router
from routes.review_likes import router as review_likes_router
from routes.reading_list_reviews import router as reading_list_reviews_router
from core.config import FRONTEND_ORIGINS


app = FastAPI(title="Axiom Backend", lifespan=notification_email_lifespan)


@app.middleware("http")
async def count_api_requests(request: Request, call_next):
    secret = analytics_service.EDGE_SECRET
    edge = bool(secret and hmac.compare_digest(secret.encode(), request.headers.get("x-axiom-edge-secret", "").encode()))
    location = {"country": request.headers.get("x-axiom-country", "XX"),
                "ip": request.headers.get("x-axiom-client-ip")} if edge else {}
    try:
        response = await call_next(request)
    except Exception:
        if request.url.path.startswith("/api/") and not request.url.path.startswith(("/api/analytics", "/api/admin/analytics", "/api/health")):
            route = request.scope.get("route")
            analytics_service.submit({"event": "request", "source": "backend", "kind": "api",
                                      "path": getattr(route, "path", "/api/other"), "status": 500, **location})
        raise
    if request.url.path.startswith("/api/") and not request.url.path.startswith(("/api/analytics", "/api/admin/analytics", "/api/health")):
        route = request.scope.get("route")
        analytics_service.submit({"event": "request", "source": "backend", "kind": "api",
                                  "path": getattr(route, "path", "/api/other"), "status": response.status_code, **location})
    if request.url.path.startswith("/api/admin/analytics"):
        response.headers["Cache-Control"] = "no-store"
    return response

# Both addresses refer to the local frontend, but browsers treat them as
# different origins. Supporting both avoids a confusing CORS failure when the
# frontend is opened with the numeric loopback address.
frontend_origins = list(dict.fromkeys([
    *FRONTEND_ORIGINS,
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]))

app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(AnalyticsBodyLimit)

# Field names -> a friendly, human-readable description, used to build
# specific "please enter X" messages instead of FastAPI's raw, generic
# validation output (e.g. "field required").
FIELD_LABELS = {
    "identifier": "your email or username",
    "email": "your email",
    "username": "a username",
    "password": "your password",
}


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """Turn FastAPI's raw validation error list into one clear sentence.

    Without this, any missing or invalid form field on signup or login
    surfaces to the user as a cryptic "field required" message with no
    indication of which field, or which page, it came from.
    """
    errors = exc.errors()
    first_error = errors[0] if errors else {}
    location = first_error.get("loc", [])
    field = location[-1] if location else None
    label = FIELD_LABELS.get(field, "the required information")
    error_type = first_error.get("type", "")

    if error_type == "missing":
        message = f"Please enter {label}."
    elif field == "email":
        message = "Please enter a valid email address."
    else:
        # Our own field validators (e.g. the username format check) raise
        # ValueError with a specific message; pydantic prefixes it with
        # "Value error, " which isn't meant for end users, so strip it.
        message = first_error.get("msg", "Please check the form and try again.")
        message = message.removeprefix("Value error, ")

    return JSONResponse(status_code=422, content={"detail": message})


app.include_router(admin_router)
app.include_router(comment_reports_router)
app.include_router(comment_follows_router)
app.include_router(analytics_router)
app.include_router(protagonist_votes_router)
app.include_router(auth_router)
app.include_router(reviews_router)
app.include_router(novels_router)
app.include_router(profile_router)
app.include_router(presence_router)
app.include_router(search_router)
app.include_router(reading_lists_router)
app.include_router(reading_progress_router)
app.include_router(users_router)
app.include_router(inbox_router)
app.include_router(home_router)
app.include_router(team_router)
app.include_router(friendships_router)
app.include_router(review_likes_router)
app.include_router(reading_list_reviews_router)


@app.get("/", include_in_schema=False)
def finish_backend_wake(return_origin: str = ""):
    if return_origin not in FRONTEND_ORIGINS:
        raise HTTPException(status_code=404)
    return RedirectResponse(
        f"{return_origin}/?__axiom_woke=1",
        status_code=303,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/health")
def health():
    return {"status": "ok"}
