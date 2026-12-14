# -*- coding: utf-8 -*-
"""本地附件存储。同步分块读写由 FastAPI 在线程池中执行。"""
from __future__ import annotations

import hashlib
import logging
import os
import uuid
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

from fastapi import UploadFile

from ..config import BACKEND_DIR
from ..core.errors import ValidationFailed

UPLOAD_DIR = BACKEND_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".mov", ".pdf"}
MAX_BYTES = 10 * 1024 * 1024
CHUNK_BYTES = 256 * 1024
log = logging.getLogger("app.storage")


def _extension(file: UploadFile) -> str:
    if not file.filename:
        raise ValidationFailed("空文件")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValidationFailed(f"不支持的文件类型：{ext}")
    if file.size is not None and file.size > MAX_BYTES:
        raise ValidationFailed("文件超过 10MB")
    return ext


def _chunks(file: UploadFile) -> Iterator[bytes]:
    # 不依赖客户端给出的大小，实际写入前再次检查。
    total = 0
    file.file.seek(0)
    while chunk := file.file.read(CHUNK_BYTES):
        total += len(chunk)
        if total > MAX_BYTES:
            raise ValidationFailed("文件超过 10MB")
        yield chunk


def upload_digest(file: UploadFile) -> str:
    """仅启用幂等的提交需要读内容摘要；同名同尺寸不代表同一附件。"""
    _extension(file)
    digest = hashlib.sha256()
    for chunk in _chunks(file):
        digest.update(chunk)
    return digest.hexdigest()


def save_upload(file: UploadFile) -> dict[str, str]:
    ext = _extension(file)
    name = f"{uuid.uuid4().hex}{ext}"
    path = f"/uploads/{name}"
    # 只清理本请求独占创建的文件；写入或关闭失败时也不能留下半个附件。
    with ExitStack() as cleanup:
        with (UPLOAD_DIR / name).open("xb") as output:
            cleanup.callback(delete_upload, path)
            for chunk in _chunks(file):
                output.write(chunk)
        cleanup.pop_all()
    return {"filePath": path, "fileType": ext.lstrip("."),
            "originalName": os.path.basename(file.filename or "")}


def delete_upload(file_path: str) -> None:
    """清理失败保留原始异常，仅记录告警，不输出敏感文件名。"""
    if not file_path:
        return
    target = UPLOAD_DIR / os.path.basename(file_path)
    try:
        if target.is_file():
            target.unlink()
    except OSError:
        log.warning("upload_cleanup_failed")
