from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.settings import DB_URL


class Base(DeclarativeBase):
    pass


def _ensure_sqlite_dir() -> None:
    if not DB_URL.startswith("sqlite"):
        return
    # sqlite:///./data/app.db -> 确保 ./data 存在
    import os

    marker = "sqlite:///"
    if marker in DB_URL:
        path = DB_URL.split(marker, 1)[1]
        dir_path = os.path.dirname(path)
        if dir_path:
            os.makedirs(dir_path, exist_ok=True)


_ensure_sqlite_dir()

engine = create_engine(
    DB_URL,
    echo=False,
    future=True,
    # MySQL 等“服务器数据库”建议开启连接保活，避免长时间空闲导致断连
    pool_pre_ping=not DB_URL.startswith("sqlite"),
    pool_recycle=3600 if not DB_URL.startswith("sqlite") else -1,
    connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def init_db() -> None:
    # 仅用于初始化表结构（演示/课程项目够用）
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)

    # 轻量“补列迁移”：你升级了代码但库里旧表没新增列时，自动补上（适合小项目，不替代正式迁移工具）
    _light_migrate()


def _light_migrate() -> None:
    """
    在已存在的表上补充“新增列”（仅支持 ADD COLUMN 这种安全操作）。
    - MySQL / SQLite 都支持
    """
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    if not insp.has_table("products"):
        return
    cols = {c["name"] for c in insp.get_columns("products")}
    with engine.begin() as conn:
        if "tag" not in cols:
            conn.execute(text("ALTER TABLE products ADD COLUMN tag VARCHAR(20) NOT NULL DEFAULT ''"))


