from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import require_user
from app.database import get_db
from app.models import AuditLog, User

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def _ensure_finance(current_user: User, db: Session):
    if current_user.role != "FINANCE":
        db.add(
            AuditLog(
                user_id=current_user.id,
                action="FORBIDDEN_ACCESS",
                target_type="AuditLog",
                target_id="audit-logs",
                result="DENIED",
                detail="Non-finance attempted to access audit logs",
            )
        )
        db.commit()
        raise HTTPException(status_code=403, detail="仅财务可查看审计日志")


@router.get("/audit-logs", response_class=HTMLResponse)
def audit_logs_page(
    request: Request,
    action: str = "",
    result: str = "",
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    _ensure_finance(current_user, db)

    query = db.query(AuditLog)
    action_clean = action.strip()
    result_clean = result.strip()

    if action_clean:
        query = query.filter(AuditLog.action == action_clean)
    if result_clean:
        query = query.filter(AuditLog.result == result_clean)

    logs = query.order_by(AuditLog.id.desc()).limit(200).all()
    user_ids = {log.user_id for log in logs if log.user_id}
    users = (
        {
            u.id: u
            for u in db.query(User).filter(User.id.in_(user_ids)).all()
        }
        if user_ids
        else {}
    )

    log_items = []
    for log in logs:
        u = users.get(log.user_id)
        log_items.append(
            {
                "id": log.id,
                "user_name": u.name if u else "未登录/未知",
                "user_email": u.email if u else "-",
                "action": log.action,
                "target_type": log.target_type or "-",
                "target_id": log.target_id or "-",
                "result": log.result,
                "detail": log.detail or "",
                "created_at": log.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )

    return templates.TemplateResponse(
        request=request,
        name="audit_logs.html",
        context={
            "request": request,
            "current_user": current_user,
            "logs": log_items,
            "selected_action": action_clean,
            "selected_result": result_clean,
        },
    )

@router.get("/api/audit-logs")
def api_audit_logs(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "FINANCE":
        db.add(
            AuditLog(
                user_id=current_user.id,
                action="FORBIDDEN_ACCESS",
                target_type="AuditLog",
                target_id="api/audit-logs",
                result="DENIED",
                detail="Non-finance attempted to access audit logs API",
            )
        )
        db.commit()
        return JSONResponse(status_code=403, content={"detail": "仅财务可查看审计日志"})

    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(200).all()
    return [
        {
            "id": log.id,
            "user_id": log.user_id,
            "action": log.action,
            "target_type": log.target_type,
            "target_id": log.target_id,
            "result": log.result,
            "detail": log.detail,
            "created_at": log.created_at.isoformat() if log.created_at else "",
        }
        for log in logs
    ]