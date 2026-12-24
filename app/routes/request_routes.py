from decimal import Decimal, InvalidOperation
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import require_user
from app.database import get_db
from app.masking import serialize_request_for_role
from app.models import ApprovalRecord, AuditLog, PurchaseRequest, User

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def _log(
    db: Session,
    user_id: Optional[int],
    action: str,
    target_type: str = "PurchaseRequest",
    target_id: Optional[str] = None,
    result: str = "SUCCESS",
    detail: str = "",
):
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            result=result,
            detail=detail,
        )
    )
    db.commit()


def _can_view_request(user: User, req: PurchaseRequest) -> bool:
    if user.role == "FINANCE":
        return True
    if user.role == "MANAGER":
        return req.department_id == user.department_id
    return req.creator_id == user.id


def _parse_decimal(value: str, field_name: str) -> Decimal:
    try:
        d = Decimal(value.strip())
    except (InvalidOperation, AttributeError):
        raise HTTPException(status_code=400, detail=f"{field_name}格式不正确")
    if d <= 0:
        raise HTTPException(status_code=400, detail=f"{field_name}必须大于 0")
    return d


@router.get("/requests", response_class=HTMLResponse)
def list_requests(
    request: Request,
    q: str = "",
    status: str = "",
    page: int = 1,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    page_size = 8
    if page < 1:
        page = 1

    query = db.query(PurchaseRequest)

    # 先做角色/部门数据权限过滤
    if current_user.role == "EMPLOYEE":
        query = query.filter(PurchaseRequest.creator_id == current_user.id)
    elif current_user.role == "MANAGER":
        query = query.filter(PurchaseRequest.department_id == current_user.department_id)
    # FINANCE sees all

    # 在权限范围内做关键词和状态筛选
    q_clean = q.strip()
    if q_clean:
        query = query.filter(PurchaseRequest.title.ilike(f"%{q_clean}%"))

    valid_statuses = {
        "DRAFT",
        "PENDING_MANAGER",
        "PENDING_FINANCE",
        "APPROVED",
        "REJECTED",
    }
    if status in valid_statuses:
        query = query.filter(PurchaseRequest.status == status)

    total = query.count()
    total_pages = max(1, (total + page_size - 1) // page_size)
    if page > total_pages:
        page = total_pages

    requests_db = (
        query.order_by(PurchaseRequest.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    items = [serialize_request_for_role(r, current_user.role) for r in requests_db]

    return templates.TemplateResponse(
        request=request,
        name="requests.html",
        context={
            "request": request,
            "current_user": current_user,
            "requests": items,
            "q": q_clean,
            "selected_status": status,
            "page": page,
            "total_pages": total_pages,
            "total": total,
        },
    )


@router.get("/api/requests")
def api_list_requests(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    query = db.query(PurchaseRequest)
    if current_user.role == "EMPLOYEE":
        query = query.filter(PurchaseRequest.creator_id == current_user.id)
    elif current_user.role == "MANAGER":
        query = query.filter(PurchaseRequest.department_id == current_user.department_id)

    requests_db = query.order_by(PurchaseRequest.id.desc()).all()
    return [serialize_request_for_role(r, current_user.role) for r in requests_db]


@router.get("/requests/new", response_class=HTMLResponse)
def new_request_page(
    request: Request,
    current_user: User = Depends(require_user),
):
    return templates.TemplateResponse(
        request=request,
        name="request_form.html",
        context={
            "request": request,
            "current_user": current_user,
            "req": None,
            "error": None,
        },
    )


@router.post("/requests/new")
def create_request(
    title: str = Form(...),
    item_description: str = Form(...),
    amount: str = Form(...),
    supplier_name: str = Form(...),
    supplier_bank_account: str = Form(...),
    supplier_contact_phone: str = Form(...),
    base_price: str = Form(...),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    amount_val = _parse_decimal(amount, "申请金额")
    base_price_val = _parse_decimal(base_price, "供应商底价")

    if not title.strip() or not item_description.strip() or not supplier_name.strip():
        raise HTTPException(status_code=400, detail="必填字段不能为空")

    req = PurchaseRequest(
        title=title.strip(),
        item_description=item_description.strip(),
        amount=amount_val,
        supplier_name=supplier_name.strip(),
        supplier_bank_account=supplier_bank_account.strip(),
        supplier_contact_phone=supplier_contact_phone.strip(),
        base_price=base_price_val,
        status="DRAFT",
        creator_id=current_user.id,
        department_id=current_user.department_id,
    )
    db.add(req)
    db.commit()
    db.refresh(req)

    _log(
        db,
        current_user.id,
        "CREATE_REQUEST",
        target_id=str(req.id),
        detail=f"Created draft request: {req.title}",
    )
    return RedirectResponse(
        url=f"/requests/{req.id}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/api/requests/{request_id}")
def api_request_detail(
    request_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    req = db.query(PurchaseRequest).filter(PurchaseRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="申请不存在")
    if not _can_view_request(current_user, req):
        _log(
            db,
            current_user.id,
            "FORBIDDEN_ACCESS",
            target_id=str(request_id),
            result="DENIED",
            detail="Attempted to view unauthorized request via API",
        )
        return JSONResponse(status_code=403, content={"detail": "无权访问该申请"})

    return serialize_request_for_role(req, current_user.role)


@router.get("/requests/{request_id}", response_class=HTMLResponse)
def request_detail_page(
    request_id: int,
    request: Request,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    req = db.query(PurchaseRequest).filter(PurchaseRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="申请不存在")

    if not _can_view_request(current_user, req):
        _log(
            db,
            current_user.id,
            "FORBIDDEN_ACCESS",
            target_id=str(request_id),
            result="DENIED",
            detail="Attempted to view unauthorized request page",
        )
        raise HTTPException(status_code=403, detail="无权访问该申请")

    records = (
        db.query(ApprovalRecord)
        .filter(ApprovalRecord.request_id == request_id)
        .order_by(ApprovalRecord.id.asc())
        .all()
    )
    approvers = (
        {
            u.id: u
            for u in db.query(User)
            .filter(User.id.in_([r.approver_id for r in records]))
            .all()
        }
        if records
        else {}
    )

    status_label_map = {
        "DRAFT": "员工",
        "PENDING_MANAGER": "部门经理",
        "PENDING_FINANCE": "财务",
        "APPROVED": "已完成",
        "REJECTED": "已驳回",
    }
    action_label_map = {
        "SUBMIT": "发起申请",
        "APPROVE": "审批通过",
        "REJECT": "审批驳回",
    }

    timeline = []
    for r in records:
        approver = approvers.get(r.approver_id)
        timeline.append(
            {
                "action": r.action,
                "action_label": action_label_map.get(r.action, r.action),
                "from_status": r.from_status,
                "to_status": r.to_status,
                "from_status_label": status_label_map.get(
                    r.from_status, r.from_status
                ),
                "to_status_label": status_label_map.get(r.to_status, r.to_status),
                "comment": r.comment or "",
                "approver_name": approver.name if approver else str(r.approver_id),
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )

    return templates.TemplateResponse(
        request=request,
        name="request_detail.html",
        context={
            "request": request,
            "current_user": current_user,
            "req": serialize_request_for_role(req, current_user.role),
            "raw_status": req.status,
            "raw_creator_id": req.creator_id,
            "timeline": timeline,
            "error": request.query_params.get("error"),
        },
    )

@router.get("/requests/{request_id}/edit", response_class=HTMLResponse)
def edit_request_page(
    request_id: int,
    request: Request,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    req = db.query(PurchaseRequest).filter(PurchaseRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="申请不存在")
    if req.creator_id != current_user.id or req.status != "DRAFT":
        _log(
            db,
            current_user.id,
            "FORBIDDEN_ACCESS",
            target_id=str(request_id),
            result="DENIED",
            detail="Attempted to edit non-draft or unauthorized request",
        )
        raise HTTPException(status_code=403, detail="仅创建人可编辑草稿状态的申请")

    return templates.TemplateResponse(
        request=request,
        name="request_form.html",
        context={
            "request": request,
            "current_user": current_user,
            "req": req,
            "error": None,
        },
    )


@router.post("/requests/{request_id}/edit")
def edit_request_submit(
    request_id: int,
    title: str = Form(...),
    item_description: str = Form(...),
    amount: str = Form(...),
    supplier_name: str = Form(...),
    supplier_bank_account: str = Form(...),
    supplier_contact_phone: str = Form(...),
    base_price: str = Form(...),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    req = db.query(PurchaseRequest).filter(PurchaseRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="申请不存在")
    if req.creator_id != current_user.id or req.status != "DRAFT":
        _log(
            db,
            current_user.id,
            "FORBIDDEN_ACCESS",
            target_id=str(request_id),
            result="DENIED",
            detail="Attempted to update non-draft or unauthorized request",
        )
        raise HTTPException(status_code=403, detail="仅创建人可编辑草稿状态的申请")

    req.title = title.strip()
    req.item_description = item_description.strip()
    req.amount = _parse_decimal(amount, "申请金额")
    req.supplier_name = supplier_name.strip()
    req.supplier_bank_account = supplier_bank_account.strip()
    req.supplier_contact_phone = supplier_contact_phone.strip()
    req.base_price = _parse_decimal(base_price, "供应商底价")
    db.commit()

    _log(
        db,
        current_user.id,
        "EDIT_REQUEST",
        target_id=str(req.id),
        detail="Updated draft request",
    )
    return RedirectResponse(
        url=f"/requests/{req.id}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/requests/{request_id}/submit")
def submit_request(
    request_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    req = db.query(PurchaseRequest).filter(PurchaseRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="申请不存在")
    if req.creator_id != current_user.id:
        _log(
            db,
            current_user.id,
            "FORBIDDEN_ACCESS",
            target_id=str(request_id),
            result="DENIED",
            detail="Attempted to submit other user's request",
        )
        raise HTTPException(status_code=403, detail="仅创建人可提交申请")
    if req.status != "DRAFT":
        _log(
            db,
            current_user.id,
            "SUBMIT",
            target_id=str(request_id),
            result="ERROR",
            detail=f"Invalid status transition from {req.status}",
        )
        raise HTTPException(status_code=400, detail="当前状态不可提交")

    old_status = req.status
    req.status = "PENDING_MANAGER"
    db.add(
        ApprovalRecord(
            request_id=req.id,
            approver_id=current_user.id,
            action="SUBMIT",
            from_status=old_status,
            to_status=req.status,
            comment="发起申请",
        )
    )
    db.commit()
    _log(
        db,
        current_user.id,
        "SUBMIT",
        target_id=str(req.id),
        detail="Submitted request to manager",
    )
    return RedirectResponse(
        url=f"/requests/{req.id}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/requests/{request_id}/approve")
def approve_request(
    request_id: int,
    comment: str = Form(""),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    return _do_approval(request_id, True, comment, current_user, db)


@router.post("/requests/{request_id}/reject")
def reject_request(
    request_id: int,
    comment: str = Form(""),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    return _do_approval(request_id, False, comment, current_user, db)


def _do_approval(
    request_id: int,
    is_approve: bool,
    comment: str,
    current_user: User,
    db: Session,
):
    req = db.query(PurchaseRequest).filter(PurchaseRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="申请不存在")

    old_status = req.status

    if old_status == "PENDING_MANAGER":
        if current_user.role != "MANAGER":
            _log(
                db,
                current_user.id,
                "APPROVE" if is_approve else "REJECT",
                target_id=str(request_id),
                result="DENIED",
                detail="Non-manager tried to approve manager node",
            )
            raise HTTPException(status_code=403, detail="仅部门经理可审批此节点")
        if req.department_id != current_user.department_id:
            _log(
                db,
                current_user.id,
                "FORBIDDEN_ACCESS",
                target_id=str(request_id),
                result="DENIED",
                detail="Manager from another department attempted approval",
            )
            raise HTTPException(status_code=403, detail="只能审批本部门申请")
        if req.creator_id == current_user.id:
            _log(
                db,
                current_user.id,
                "APPROVE" if is_approve else "REJECT",
                target_id=str(request_id),
                result="DENIED",
                detail="Manager attempted self-approval",
            )
            raise HTTPException(status_code=403, detail="不能审批自己发起的申请")

        new_status = "PENDING_FINANCE" if is_approve else "REJECTED"

    elif old_status == "PENDING_FINANCE":
        if current_user.role != "FINANCE":
            _log(
                db,
                current_user.id,
                "APPROVE" if is_approve else "REJECT",
                target_id=str(request_id),
                result="DENIED",
                detail="Non-finance tried to approve finance node",
            )
            raise HTTPException(status_code=403, detail="仅财务可审批此节点")

        new_status = "APPROVED" if is_approve else "REJECTED"
    else:
        _log(
            db,
            current_user.id,
            "APPROVE" if is_approve else "REJECT",
            target_id=str(request_id),
            result="ERROR",
            detail=f"Invalid status for approval: {old_status}",
        )
        raise HTTPException(status_code=400, detail="当前状态不可审批或已终结")

    # 驳回时必须填写原因
    if not is_approve and not (comment or "").strip():
        _log(
            db,
            current_user.id,
            "REJECT",
            target_id=str(request_id),
            result="ERROR",
            detail="Reject comment is required",
        )
        return RedirectResponse(
            url=f"/requests/{request_id}?error=驳回申请时必须填写驳回原因",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    req.status = new_status
    action = "APPROVE" if is_approve else "REJECT"
    db.add(
        ApprovalRecord(
            request_id=req.id,
            approver_id=current_user.id,
            action=action,
            from_status=old_status,
            to_status=new_status,
            comment=comment.strip(),
        )
    )
    db.commit()
    _log(
        db,
        current_user.id,
        action,
        target_id=str(req.id),
        detail=f"{old_status} -> {new_status}",
    )
    return RedirectResponse(
        url=f"/requests/{req.id}", status_code=status.HTTP_303_SEE_OTHER
    )