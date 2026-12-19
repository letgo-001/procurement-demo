# 轻量采购申请与审批系统（AI Builder MVP）

基于 FastAPI + SQLAlchemy + Jinja2 构建的企业内部采购申请与审批系统垂直切片 MVP，用于验证企业信息化系统核心能力：真实登录、角色/数据权限隔离、后端字段脱敏、两级审批状态机、越权拦截与审计日志。

## 功能特性

- **真实认证**：bcrypt 密码哈希 + JWT HttpOnly Cookie；未登录自动跳转 `/login`
- **三类角色与部门隔离**：
  - 员工（EMPLOYEE）：仅查看自己创建的申请
  - 部门经理（MANAGER）：仅查看并审批本部门申请（不能审批自己发起的单）
  - 财务（FINANCE）：查看全部申请、敏感字段明文、查看审计日志并做终审
- **后端字段级脱敏**：
  - 员工/经理查看：底价 `***`、银行账号仅后 4 位、手机号中间 4 位掩码
  - 财务查看：敏感字段明文
  - 列表与详情接口均由后端序列化返回脱敏值，不依赖前端隐藏
- **BPM 审批状态机**：
  - `DRAFT → PENDING_MANAGER → PENDING_FINANCE → APPROVED / REJECTED`
  - 拦截越级审批、重复审批、已终结单据修改、跨部门审批、自审批
- **越权防护与审计日志**：
  - 手动修改 URL/ID 访问他人或其他部门单据返回 `403`
  - 登录、创建、提交、审批/驳回、越权尝试全部记录 `AuditLog`，财务可在 `/audit-logs` 查看

## 测试账号

密码统一为：`Demo@123456`

| 角色 | 姓名 | 部门 | 邮箱 |
|---|---|---|---|
| 员工 | 张员工A | 研发部 | `employee_a@demo.com` |
| 员工 | 李员工B | 市场部 | `employee_b@demo.com` |
| 部门经理 | 王经理A | 研发部 | `manager_a@demo.com` |
| 财务 | 赵财务 | 研发部 | `finance@demo.com` |

## 本地启动

```bash
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.seed
python -m uvicorn app.main:app --reload