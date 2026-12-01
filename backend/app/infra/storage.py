# -*- coding: utf-8 -*-
"""本地文件存储。多实例部署时替换为对象存储，接口保持不变。"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi import UploadFile

from ..config import BACKEND_DIR

UPLOAD_DIR = BACKEND_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".mov", ".pdf"}
MAX_BYTES = 10 * 1024 * 1024


async def save_upload(file: UploadFile) -> dict[str, str]:
    if not file.filename:
        raise ValueError("空文件")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValueError(f"不支持的文件类型：{ext}")
    raw = await file.read()
    if len(raw) > MAX_BYTES:
        raise ValueError("文件超过 10MB")
    name = f"{uuid.uuid4().hex}{ext}"
    (UPLOAD_DIR / name).write_bytes(raw)
    return {"filePath": f"/uploads/{name}", "fileType": ext.lstrip("."),
            "originalName": os.path.basename(file.filename)}


def delete_upload(file_path: str) -> None:
    """按 /uploads/xxx 的路径删除文件；失败静默（清理是尽力而为）。"""
    if not file_path:
        return
    name = os.path.basename(file_path)
    target = UPLOAD_DIR / name
    try:
        if target.is_file():
            target.unlink()
    except OSError:
        pass
