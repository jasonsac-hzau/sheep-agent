# -*- coding: utf-8 -*-
"""运行配置：全部可用 .env 覆盖。"""
from __future__ import annotations

import os
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # 知识图谱：默认指向项目里已交付的 final_csv
    kb_dir: str = str(PROJECT_DIR / "sheep_d" / "final_csv")

    # 业务库
    db_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'sheep.db').as_posix()}"

    # 鉴权
    jwt_secret: str = "change-me-in-production"
    jwt_expire_minutes: int = 60 * 24 * 7
    open_stage: bool = True

    # LLM：OpenAI 兼容协议，留空则纯规则模式
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_timeout: float = 15.0
    llm_agent: bool = True
    llm_agent_max_steps: int = 20
    # 规划推理的留存方式：full=原文(截断 400 字) / summary=首行 / off=不保存
    llm_trace_reasoning: str = "summary"
    llm_max_tokens: int = 1600

    # 服务
    app_env: str = "dev"                 # dev / test / prod
    log_level: str = "INFO"
    rate_limit_rpm: int = 240            # 单 IP 每分钟请求数
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @model_validator(mode="after")
    def _guard_production(self):
        if self.app_env.lower() in ("prod", "production"):
            if self.jwt_secret in ("change-me-in-production", "change-me-to-a-random-string"):
                raise RuntimeError("生产环境必须显式设置 JWT_SECRET，禁止使用默认值")
            if self.open_stage:
                raise RuntimeError("生产环境必须将 OPEN_STAGE 置为 false")
        return self

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key.strip())

    @property
    def cors_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


settings = Settings()
os.makedirs((BACKEND_DIR / "data"), exist_ok=True)
