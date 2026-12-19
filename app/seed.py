from app.database import Base, engine, SessionLocal
from app.models import Department, User, PurchaseRequest
from app.auth import hash_password


def init_db_and_seed():
    # 创建所有表
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # 如果已经有用户数据，说明已经初始化过，直接跳过
        if db.query(User).first():
            return

        # 1. 创建两个部门
        dev_dept = Department(name="研发部")
        market_dept = Department(name="市场部")
        db.add_all([dev_dept, market_dept])
        db.commit()
        db.refresh(dev_dept)
        db.refresh(market_dept)

        # 2. 创建 4 个测试账号，密码统一 Demo@123456
        pwd_hash = hash_password("Demo@123456")

        employee_a = User(
            name="张员工A",
            email="employee_a@demo.com",
            password_hash=pwd_hash,
            role="EMPLOYEE",
            department_id=dev_dept.id,
        )
        employee_b = User(
            name="李员工B",
            email="employee_b@demo.com",
            password_hash=pwd_hash,
            role="EMPLOYEE",
            department_id=market_dept.id,
        )
        manager_a = User(
            name="王经理A",
            email="manager_a@demo.com",
            password_hash=pwd_hash,
            role="MANAGER",
            department_id=dev_dept.id,
        )
        finance = User(
            name="赵财务",
            email="finance@demo.com",
            password_hash=pwd_hash,
            role="FINANCE",
            department_id=dev_dept.id,
        )
        db.add_all([employee_a, employee_b, manager_a, finance])
        db.commit()
        db.refresh(employee_a)
        db.refresh(employee_b)

        # 3. 预置两条示例采购申请，方便登录后立即看到数据和权限隔离效果
        req_a = PurchaseRequest(
            title="研发部测试服务器采购",
            item_description="购买 2 台开发测试服务器",
            amount=25000.00,
            supplier_name="星云科技有限公司",
            supplier_bank_account="6222021234567890",
            supplier_contact_phone="13812345678",
            base_price=21000.00,
            status="PENDING_MANAGER",
            creator_id=employee_a.id,
            department_id=dev_dept.id,
        )
        req_b = PurchaseRequest(
            title="市场部活动物料制作",
            item_description="展会背景板与宣传册印刷",
            amount=8000.00,
            supplier_name="晨光广告有限公司",
            supplier_bank_account="6217009876543210",
            supplier_contact_phone="13987654321",
            base_price=6500.00,
            status="DRAFT",
            creator_id=employee_b.id,
            department_id=market_dept.id,
        )
        db.add_all([req_a, req_b])
        db.commit()

    finally:
        db.close()


if __name__ == "__main__":
    init_db_and_seed()
    print("seed.py OK: database initialized and seeded")