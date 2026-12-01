# -*- coding: utf-8 -*-
"""业务用例层：事务边界、权限判断、跨表编排都在这里。

约束：
  - 不 import fastapi（除 HTTP 无关工具），不读 Request；
  - 入参用基础类型/Pydantic，返回可直接 JSON 化的 dict 或 ORM 实体；
  - 失败抛 core.errors 的领域异常，由全局 handler 统一转码；
  - 一个函数对应一个用例，超过 60 行必须拆分。
"""
