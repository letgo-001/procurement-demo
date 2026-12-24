from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

from app.auth import AuthRequiredException
from app.routes import audit_routes, auth_routes, dashboard_routes, org_routes, request_routes
from app.seed import init_db_and_seed

app = FastAPI(title="采购演示")


@app.on_event("startup")
def on_startup():
    init_db_and_seed()


@app.exception_handler(AuthRequiredException)
async def auth_required_handler(request: Request, exc: AuthRequiredException):
    return RedirectResponse(url="/login", status_code=303)


@app.get("/")
def root():
    return RedirectResponse(url="/dashboard", status_code=303)

app.include_router(auth_routes.router)
app.include_router(dashboard_routes.router)
app.include_router(request_routes.router)
app.include_router(org_routes.router)
app.include_router(audit_routes.router)