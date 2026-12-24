from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import require_user
from app.database import get_db
from app.models import Department, User

router = APIRouter()
templates = Jinja2Templates(directory="templates")

ROLE_LABELS = {
    "EMPLOYEE": "员工",
    "MANAGER": "部门经理",
    "FINANCE": "财务",
}


@router.get("/org", response_class=HTMLResponse)
def org_members_page(
    request: Request,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    # 按角色控制可见成员和部门范围
    if current_user.role == "FINANCE":
        users = db.query(User).order_by(User.id.asc()).all()
        departments = db.query(Department).order_by(Department.id.asc()).all()
        scope_desc = "当前财务角色：可查看全公司成员与部门"
    elif current_user.role == "MANAGER":
        users = (
            db.query(User)
            .filter(User.department_id == current_user.department_id)
            .order_by(User.id.asc())
            .all()
        )
        departments = (
            db.query(Department)
            .filter(Department.id == current_user.department_id)
            .all()
        )
        scope_desc = "当前部门经理角色：仅可查看本部门成员"
    else:
        users = db.query(User).filter(User.id == current_user.id).all()
        departments = (
            db.query(Department)
            .filter(Department.id == current_user.department_id)
            .all()
        )
        scope_desc = "当前员工角色：仅可查看本人信息"

    dept_map = {d.id: d.name for d in departments}
    all_depts = {
        d.id: d.name
        for d in db.query(Department).all()
    }

    members = []
    for u in users:
        members.append(
            {
                "id": u.id,
                "name": u.name,
                "email": u.email,
                "role": u.role,
                "role_label": ROLE_LABELS.get(u.role, u.role),
                "department_id": u.department_id,
                "department_name": all_depts.get(u.department_id, "未知部门"),
            }
        )

    dept_items = [
        {
            "id": d.id,
            "name": d.name,
            "member_count": sum(
                1 for m in members if m["department_id"] == d.id
            ),
        }
        for d in departments
    ]

    return templates.TemplateResponse(
        request=request,
        name="org_members.html",
        context={
            "request": request,
            "current_user": current_user,
            "members": members,
            "departments": dept_items,
            "scope_desc": scope_desc,
        },
    )