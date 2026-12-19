def mask_phone(phone: str) -> str:
    if not phone:
        return ""
    phone = phone.strip()
    if len(phone) >= 7:
        return phone[:3] + "****" + phone[-4:]
    return "****"


def mask_bank_account(account: str) -> str:
    if not account:
        return ""
    account = account.strip()
    if len(account) <= 4:
        return "****"
    return "**** **** " + account[-4:]


def serialize_request_for_role(req, role: str) -> dict:
    is_finance = role == "FINANCE"
    return {
        "id": req.id,
        "title": req.title,
        "item_description": req.item_description,
        "amount": str(req.amount),
        "supplier_name": req.supplier_name,
        "supplier_bank_account": (
            req.supplier_bank_account
            if is_finance
            else mask_bank_account(req.supplier_bank_account)
        ),
        "supplier_contact_phone": (
            req.supplier_contact_phone
            if is_finance
            else mask_phone(req.supplier_contact_phone)
        ),
        "base_price": str(req.base_price) if is_finance else "***",
        "status": req.status,
        "creator_id": req.creator_id,
        "department_id": req.department_id,
        "created_at": req.created_at.isoformat() if req.created_at else "",
        "updated_at": req.updated_at.isoformat() if req.updated_at else "",
    }