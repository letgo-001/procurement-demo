from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import (
    COOKIE_NAME,
    create_access_token,
    get_current_user,
    verify_password,
)
from app.database import get_db
from app.models import AuditLog, User

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str = None):
    return templates.TemplateResponse(
    request=request, name="login.html", context={"request": request, "error": error}
    )
@router.post("/login")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    normalized_email = email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()

    if not user or not verify_password(password, user.password_hash):
        db.add(
            AuditLog(
                user_id=user.id if user else None,
                action="LOGIN",
                target_type="User",
                target_id=normalized_email,
                result="DENIED",
                detail="Invalid email or password",
            )
        )
        db.commit()
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"request": request, "error": "邮箱或密码错误"},
            status_code=400,
        )
    token = create_access_token({"sub": str(user.id), "role": user.role})
    db.add(
        AuditLog(
            user_id=user.id,
            action="LOGIN",
            target_type="User",
            target_id=str(user.id),
            result="SUCCESS",
            detail="Login successful",
        )
    )
    db.commit()

    response = RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=86400,
    )
    return response


@router.get("/logout")
def logout(request: Request):
    response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(COOKIE_NAME)
    return response


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    if not current_user:
        return JSONResponse(status_code=401, content={"detail": "未登录"})
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "role": current_user.role,
        "department_id": current_user.department_id,
    }