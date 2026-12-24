from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import require_user
from app.database import get_db
from app.masking import serialize_request_for_role
from app.models import PurchaseRequest, User

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def _visible_query(db: Session, user: User):
    query = db.query(PurchaseRequest)
    if user.role == "EMPLOYEE":
        query = query.filter(PurchaseRequest.creator_id == user.id)
    elif user.role == "MANAGER":
        query = query.filter(PurchaseRequest.department_id == user.department_id)
    return query


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    visible_q = _visible_query(db, current_user)
    all_visible = visible_q.order_by(PurchaseRequest.id.desc()).all()

    total_count = len(all_visible)
    approved_count = sum(1 for r in all_visible if r.status == "APPROVED")
    rejected_count = sum(1 for r in all_visible if r.status == "REJECTED")

    if current_user.role == "MANAGER":
        pending_my_count = sum(
            1
            for r in all_visible
            if r.status == "PENDING_MANAGER" and r.creator_id != current_user.id
        )
        pending_label = "待我审批"
    elif current_user.role == "FINANCE":
        pending_my_count = sum(1 for r in all_visible if r.status == "PENDING_FINANCE")
        pending_label = "待我终审"
    else:
        pending_my_count = sum(1 for r in all_visible if r.status == "DRAFT")
        pending_label = "我的草稿"

    recent_requests = [
        serialize_request_for_role(r, current_user.role) for r in all_visible[:5]
    ]

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "request": request,
            "current_user": current_user,
            "total_count": total_count,
            "pending_my_count": pending_my_count,
            "pending_label": pending_label,
            "approved_count": approved_count,
            "rejected_count": rejected_count,
            "recent_requests": recent_requests,
        },
    )