# -*- coding: utf-8 -*-
"""
车间移动端辅助接口

前缀: /api/v1/mobile-workshop
"""
from typing import List, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.mobile_workshop import (
    ExceptionPhotoListResponse,
    ExceptionPhotoResponse,
    ExpediteProgressItem,
    QRContentResponse,
    ScanResolveRequest,
    ScanResolveResponse,
    ShortageExpediteRequest,
    ShortageExpediteResponse,
)
from app.services.mobile_workshop import (
    MobileExceptionPhotoService,
    MobileShortageExpediteService,
    MobileWorkshopQRService,
)

router = APIRouter()


def _tenant_id(current_user: User) -> Optional[int]:
    if getattr(current_user, "is_superuser", False):
        return None
    return getattr(current_user, "tenant_id", None)


@router.post("/scan/resolve", response_model=ScanResolveResponse)
def resolve_scan(
    body: ScanResolveRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> ScanResolveResponse:
    """统一解析工单/工位/物料二维码（兼容 WO:/WS:/MAT:/纯单号/JSON）"""
    service = MobileWorkshopQRService(db, tenant_id=_tenant_id(current_user))
    return service.resolve(body.raw)


@router.get("/qr/work-order/{work_order_id}", response_model=QRContentResponse)
def get_work_order_qr(
    work_order_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> QRContentResponse:
    """生成工单二维码内容"""
    service = MobileWorkshopQRService(db, tenant_id=_tenant_id(current_user))
    return service.build_work_order_qr(work_order_id)


@router.get("/qr/workstation/{workstation_id}", response_model=QRContentResponse)
def get_workstation_qr(
    workstation_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> QRContentResponse:
    """生成工位二维码内容"""
    service = MobileWorkshopQRService(db, tenant_id=_tenant_id(current_user))
    return service.build_workstation_qr(workstation_id)


@router.post(
    "/shortage/expedite",
    response_model=ShortageExpediteResponse,
    status_code=status.HTTP_201_CREATED,
)
def shortage_expedite(
    body: ShortageExpediteRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> ShortageExpediteResponse:
    """一键缺料上报并联动采购催料"""
    service = MobileShortageExpediteService(db, tenant_id=_tenant_id(current_user))
    return service.expedite(body, current_user)


@router.get("/shortage/expedite/my", response_model=List[ExpediteProgressItem])
def list_my_expedites(
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> List[ExpediteProgressItem]:
    """我的催料进度列表"""
    service = MobileShortageExpediteService(db, tenant_id=_tenant_id(current_user))
    return service.list_my_expedites(current_user, status_filter=status_filter)


@router.get("/shortage/expedite/{request_id}", response_model=ExpediteProgressItem)
def get_expedite(
    request_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> ExpediteProgressItem:
    """催料进度详情"""
    service = MobileShortageExpediteService(db, tenant_id=_tenant_id(current_user))
    return service.get_expedite(request_id, current_user)


@router.post(
    "/photos/preupload",
    response_model=ExceptionPhotoResponse,
    status_code=status.HTTP_201_CREATED,
)
async def preupload_photo(
    file: UploadFile = File(...),
    exception_id: Optional[int] = Form(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> ExceptionPhotoResponse:
    """通用预上传（可稍后绑定异常单）"""
    service = MobileExceptionPhotoService(db, tenant_id=_tenant_id(current_user))
    return service.preupload(file, current_user, exception_id=exception_id)


@router.post(
    "/exceptions/{exception_id}/photos",
    response_model=List[ExceptionPhotoResponse],
    status_code=status.HTTP_201_CREATED,
)
async def upload_exception_photos(
    exception_id: int,
    files: List[UploadFile] = File(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> List[ExceptionPhotoResponse]:
    """异常单多图上传"""
    if not files:
        raise HTTPException(status_code=400, detail="请至少上传一张图片")
    service = MobileExceptionPhotoService(db, tenant_id=_tenant_id(current_user))
    return service.upload_for_exception(exception_id, files, current_user)


@router.post(
    "/exceptions/{exception_id}/photos/bind",
    response_model=List[ExceptionPhotoResponse],
)
def bind_exception_photos(
    exception_id: int,
    photo_ids: List[int],
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> List[ExceptionPhotoResponse]:
    """将预上传照片绑定到异常单"""
    service = MobileExceptionPhotoService(db, tenant_id=_tenant_id(current_user))
    return service.bind_photos(exception_id, photo_ids, current_user)


@router.get(
    "/exceptions/{exception_id}/photos",
    response_model=ExceptionPhotoListResponse,
)
def list_exception_photos(
    exception_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> ExceptionPhotoListResponse:
    """异常现场照片列表"""
    service = MobileExceptionPhotoService(db, tenant_id=_tenant_id(current_user))
    items = service.list_photos(exception_id)
    return ExceptionPhotoListResponse(items=items, total=len(items))


@router.get("/photos/{photo_id}/download")
def download_photo(
    photo_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """安全下载/预览照片（防路径遍历、租户隔离）"""
    service = MobileExceptionPhotoService(db, tenant_id=_tenant_id(current_user))
    photo = service.get_photo(photo_id)
    path = service.resolve_download_path(photo_id)
    return FileResponse(
        path=str(path),
        media_type=photo.content_type or "application/octet-stream",
        filename=photo.original_filename,
    )
