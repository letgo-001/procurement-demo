import os
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# 从环境变量获取数据库连接串
DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL:
    # 如果是 Render/Neon 提供的默认连接串，强制加上 psycopg2 驱动前缀
    if DATABASE_URL.startswith("postgresql://"):
        DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)
    elif DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
else:
    # 本地开发默认使用 SQLite
    DATABASE_URL = "sqlite:///./demo.db"

# SQLite 需要特殊配置，PostgreSQL 不需要
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()