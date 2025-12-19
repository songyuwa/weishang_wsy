from __future__ import annotations

import os

from dotenv import load_dotenv


def _load_env() -> None:
    # 某些环境会屏蔽创建 .env；如果你能创建 .env，这里会自动加载
    # 否则也可直接使用系统环境变量设置 APP_SECRET/ADMIN_USERNAME/ADMIN_PASSWORD/DB_URL
    load_dotenv(override=False)


_load_env()


def get_setting(name: str, default: str | None = None) -> str:
    v = os.getenv(name)
    if v is None or v == "":
        if default is None:
            raise RuntimeError(f"Missing required env var: {name}")
        return default
    return v


APP_SECRET = get_setting("APP_SECRET", "dev-secret-change-me")
ADMIN_USERNAME = get_setting("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = get_setting("ADMIN_PASSWORD", "admin123")
DB_URL = get_setting("DB_URL", "sqlite:///./data/app.db")






