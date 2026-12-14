# -*- coding: utf-8 -*-
"""运行配置：全部可用 .env 覆盖。"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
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
    # 单独升级负责证据整理与工具选择的规划器，不连带替换语言润色模型。
    llm_agent_model: str = ""
    llm_agent_reasoning_effort: Literal["", "low", "high", "max"] = ""
    llm_agent_max_tokens: int | None = Field(default=None, ge=128, le=32768)
    llm_timeout: float = 15.0
    llm_agent: bool = True
    llm_agent_max_steps: int = 20
    # 规划推理的留存方式：full=原文 / summary=首行 / off=不保存
    llm_trace_reasoning: str = "full"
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

    @model_validator(mode="after")
    def _guard_agent_reasoning(self):
        if self.llm_agent_reasoning_effort:
            url = urlsplit(self.llm_base_url)
            if (url.scheme, url.netloc) != ("https", "api.deepseek.com"):
                raise ValueError("工具规划的思考模式仅支持已适配的 DeepSeek 官方 API")
            if self.llm_agent_model not in ("deepseek-flash", "deepseek-v4-pro"):
                raise ValueError("思考模式须配置 LLM_AGENT_MODEL 为 deepseek-flash 或 deepseek-v4-pro")
        return self

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key.strip())

    @property
    def cors_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


settings = Settings()
os.makedirs((BACKEND_DIR / "data"), exist_ok=True)
