# -*- coding: utf-8 -*-
"""数据访问层：全项目唯一可以直接写 select()/db.add() 的地方。

约束：
  - 只做数据进出，不写业务判断、不 commit（事务由 service 控制）；
  - 返回 ORM 实体或标量，不返回 dict；
  - 过滤条件全部下推到 SQL，不在应用层全表捞出后过滤。
"""
from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import User


def by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def by_id(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def exists_any(db: Session) -> bool:
    return db.scalar(select(User.id).limit(1)) is not None


def add(db: Session, user: User) -> User:
    db.add(user)
    db.flush()
    return user
