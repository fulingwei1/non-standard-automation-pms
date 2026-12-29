# -*- coding: utf-8 -*-
"""车间异常现场照片：安全上传、列表、下载"""
from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Set

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.mobile_workshop import MobileExceptionPhoto
from app.models.production.production_exception import ProductionException
from app.models.user import User
from app.schemas.mobile_workshop import ExceptionPhotoResponse

ALLOWED_EXTENSIONS: Set[str] = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_CONTENT_TYPES: Set[str] = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
}
MAX_PHOTO_BYTES = min(getattr(settings, "MAX_UPLOAD_SIZE", 10 * 1024 * 1024), 5 * 1024 * 1024)
UPLOAD_SUBDIR = "mobile_workshop/exceptions"


class MobileExceptionPhotoService:
    """异常照片安全上传与回显"""

    def __init__(self, db: Session, tenant_id: Optional[int] = None):
        self.db = db
        self.tenant_id = tenant_id
        self.upload_root = Path(settings.UPLOAD_DIR).expanduser().resolve()

    def preupload(
        self, file: UploadFile, current_user: User, exception_id: Optional[int] = None
    ) -> ExceptionPhotoResponse:
        if exception_id is not None:
            self._get_exception(exception_id)
        return self._store_photo(file, current_user, exception_id=exception_id)

    def upload_for_exception(
        self, exception_id: int, files: List[UploadFile], current_user: User
    ) -> List[ExceptionPhotoResponse]:
        self._get_exception(exception_id)
        results = []
        for file in files:
            results.append(
                self._store_photo(file, current_user, exception_id=exception_id)
            )
        return results

    def bind_photos(
        self, exception_id: int, photo_ids: List[int], current_user: User
    ) -> List[ExceptionPhotoResponse]:
        self._get_exception(exception_id)
        photos = []
        for photo_id in photo_ids:
            photo = self._get_photo(photo_id)
            if photo.exception_id and photo.exception_id != exception_id:
                raise HTTPException(
                    status_code=400, detail=f"照片 {photo_id} 已绑定其他异常单"
                )
            if (
                photo.uploaded_by != current_user.id
                and not getattr(current_user, "is_superuser", False)
            ):
                raise HTTPException(status_code=403, detail="无权绑定该照片")
            photo.exception_id = exception_id
            photos.append(photo)
        self.db.commit()
        return [self._to_response(p) for p in photos]

    def list_photos(self, exception_id: int) -> List[ExceptionPhotoResponse]:
        self._get_exception(exception_id)
        query = self.db.query(MobileExceptionPhoto).filter(
            MobileExceptionPhoto.exception_id == exception_id,
            MobileExceptionPhoto.is_active == 1,
        )
        if self.tenant_id is not None:
            query = query.filter(
                or_(
                    MobileExceptionPhoto.tenant_id == self.tenant_id,
                    MobileExceptionPhoto.tenant_id.is_(None),
                )
            )
        rows = query.order_by(MobileExceptionPhoto.id.asc()).all()
        return [self._to_response(row) for row in rows]

    def resolve_download_path(self, photo_id: int) -> Path:
        photo = self._get_photo(photo_id)
        return self._safe_resolve(photo.relative_path)

    def get_photo(self, photo_id: int) -> MobileExceptionPhoto:
        return self._get_photo(photo_id)

    def _store_photo(
        self,
        file: UploadFile,
        current_user: User,
        exception_id: Optional[int],
    ) -> ExceptionPhotoResponse:
        original = file.filename or "upload.bin"
        self._validate_filename(original)
        ext = Path(original).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"不支持的图片类型，仅允许: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
            )

        content_type = (file.content_type or "").lower()
        if content_type and content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="不支持的 Content-Type",
            )

        data = file.file.read()
        if not data:
            raise HTTPException(status_code=400, detail="空文件")
        if len(data) > MAX_PHOTO_BYTES:
            raise HTTPException(
                status_code=400,
                detail=f"单图大小不得超过 {MAX_PHOTO_BYTES // (1024 * 1024)}MB",
            )

        tenant_part = str(self.tenant_id or getattr(current_user, "tenant_id", None) or 0)
        stored_name = f"{uuid.uuid4().hex}{ext}"
        relative = f"{UPLOAD_SUBDIR}/{tenant_part}/{stored_name}"
        abs_path = self._safe_resolve(relative, must_exist=False)
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        abs_path.write_bytes(data)

        photo = MobileExceptionPhoto(
            tenant_id=self.tenant_id or getattr(current_user, "tenant_id", None),
            exception_id=exception_id,
            original_filename=Path(original).name,
            stored_filename=stored_name,
            relative_path=relative.replace("\\", "/"),
            content_type=content_type or f"image/{ext.lstrip('.')}",
            file_size=len(data),
            uploaded_by=current_user.id,
            uploaded_at=datetime.now(),
            is_active=1,
        )
        self.db.add(photo)
        self.db.commit()
        self.db.refresh(photo)
        return self._to_response(photo)

    def _validate_filename(self, filename: str) -> None:
        name = (filename or "").replace("\\", "/")
        if not name:
            raise HTTPException(status_code=400, detail="文件名不能为空")
        if (
            ".." in name
            or name.startswith("/")
            or name.startswith("\\")
            or ".." in Path(name).parts
        ):
            raise HTTPException(status_code=400, detail="非法文件名：禁止路径遍历")

    def _safe_resolve(self, relative_path: str, must_exist: bool = True) -> Path:
        if not relative_path or ".." in Path(relative_path).parts:
            raise HTTPException(status_code=403, detail="访问被拒绝：文件路径不合法")
        candidate = (self.upload_root / relative_path).resolve()
        try:
            candidate.relative_to(self.upload_root)
        except ValueError as exc:
            raise HTTPException(
                status_code=403, detail="访问被拒绝：文件路径不合法"
            ) from exc
        if must_exist and not candidate.is_file():
            raise HTTPException(status_code=404, detail="附件文件不存在")
        return candidate

    def _get_exception(self, exception_id: int) -> ProductionException:
        query = self.db.query(ProductionException).filter(
            ProductionException.id == exception_id
        )
        if self.tenant_id is not None:
            query = query.filter(
                or_(
                    ProductionException.tenant_id == self.tenant_id,
                    ProductionException.tenant_id.is_(None),
                )
            )
        exc = query.first()
        if not exc:
            raise HTTPException(status_code=404, detail="异常单不存在")
        return exc

    def _get_photo(self, photo_id: int) -> MobileExceptionPhoto:
        query = self.db.query(MobileExceptionPhoto).filter(
            MobileExceptionPhoto.id == photo_id,
            MobileExceptionPhoto.is_active == 1,
        )
        if self.tenant_id is not None:
            query = query.filter(
                or_(
                    MobileExceptionPhoto.tenant_id == self.tenant_id,
                    MobileExceptionPhoto.tenant_id.is_(None),
                )
            )
        photo = query.first()
        if not photo:
            raise HTTPException(status_code=404, detail="照片不存在")
        return photo

    def _to_response(self, photo: MobileExceptionPhoto) -> ExceptionPhotoResponse:
        return ExceptionPhotoResponse(
            id=photo.id,
            exception_id=photo.exception_id,
            original_filename=photo.original_filename,
            content_type=photo.content_type,
            file_size=photo.file_size,
            relative_path=photo.relative_path,
            download_url=f"/api/v1/mobile-workshop/photos/{photo.id}/download",
            uploaded_by=photo.uploaded_by,
            uploaded_at=photo.uploaded_at,
            tenant_id=photo.tenant_id,
        )
