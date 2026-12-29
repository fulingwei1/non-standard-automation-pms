# -*- coding: utf-8 -*-
"""季度/半年度权限复核。"""

from datetime import datetime, timedelta
from typing import Optional, Set

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_pagination
from app.models.sod_access_review import SodAccessReviewCampaign, SodAccessReviewItem
from app.models.user import Role, User, UserRole
from app.services.sod_access_review.guard import SodGuardService


class SodReviewService:
    """权限复核任务与清单。"""

    def __init__(self, db: Session):
        self.db = db
        self.guard = SodGuardService(db)

    def generate_campaign(
        self,
        period_type: str,
        tenant_id: Optional[int],
        created_by: Optional[int],
        due_at: Optional[datetime] = None,
    ) -> SodAccessReviewCampaign:
        if period_type not in ("quarterly", "semi_annual"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="无效的周期类型")
        self.guard.ensure_rules_seeded(tenant_id)
        now = datetime.now()
        campaign = SodAccessReviewCampaign(
            tenant_id=tenant_id,
            period_type=period_type,
            period_label=self._period_label(period_type, now),
            status="in_progress",
            started_at=now,
            due_at=due_at or (now + timedelta(days=30)),
            created_by=created_by,
        )
        self.db.add(campaign)
        self.db.flush()
        self._build_items(campaign, tenant_id)
        return campaign

    def list_campaigns(self, tenant_id: Optional[int], pagination: PaginationParams) -> dict:
        query = self.db.query(SodAccessReviewCampaign)
        if tenant_id is not None:
            query = query.filter(SodAccessReviewCampaign.tenant_id == tenant_id)
        total = query.count()
        items = apply_pagination(
            query.order_by(SodAccessReviewCampaign.id.desc()),
            pagination.offset,
            pagination.limit,
        ).all()
        return pagination.to_response(items, total)

    def list_items(
        self, campaign_id: int, tenant_id: Optional[int], pagination: PaginationParams
    ) -> dict:
        self._get_campaign(campaign_id, tenant_id)
        query = self.db.query(SodAccessReviewItem).filter(
            SodAccessReviewItem.campaign_id == campaign_id
        )
        total = query.count()
        items = apply_pagination(
            query.order_by(SodAccessReviewItem.id.asc()), pagination.offset, pagination.limit
        ).all()
        return pagination.to_response(items, total)

    def confirm_item(
        self,
        campaign_id: int,
        item_id: int,
        tenant_id: Optional[int],
        reviewer_id: int,
        remark: Optional[str] = None,
    ) -> SodAccessReviewItem:
        self._get_campaign(campaign_id, tenant_id)
        item = self._get_item(campaign_id, item_id)
        item.status = "confirmed"
        item.reviewed_by = reviewer_id
        item.reviewed_at = datetime.now()
        item.remark = remark
        self.db.flush()
        self._maybe_complete_campaign(campaign_id)
        return item

    def revoke_redundant(
        self, campaign_id: int, tenant_id: Optional[int], actor_id: int
    ) -> dict:
        campaign = self._get_campaign(campaign_id, tenant_id)
        items = (
            self.db.query(SodAccessReviewItem)
            .filter(
                SodAccessReviewItem.campaign_id == campaign_id,
                SodAccessReviewItem.status == "pending",
            )
            .all()
        )
        revoked = 0
        for item in items:
            if not item.sod_conflicts:
                continue
            self._revoke_conflict_roles(item)
            item.status = "revoked"
            item.reviewed_by = actor_id
            item.reviewed_at = datetime.now()
            item.remark = "一键回收冲突侧权限对应角色"
            revoked += 1
        self.db.flush()
        self._maybe_complete_campaign(campaign.id)
        return {"campaign_id": campaign.id, "revoked_count": revoked}

    def _build_items(self, campaign: SodAccessReviewCampaign, tenant_id: Optional[int]) -> None:
        query = self.db.query(User).filter(User.is_active.is_(True))
        if tenant_id is not None:
            query = query.filter(User.tenant_id == tenant_id)
        for user in query.all():
            role_ids, perm_codes, _role_codes = self.guard.collect_user_grants(user.id)
            conflicts = self.guard.check_user_role_assignment(user.id, role_ids, tenant_id)
            self.db.add(
                SodAccessReviewItem(
                    campaign_id=campaign.id,
                    user_id=user.id,
                    role_ids=role_ids,
                    permission_codes=perm_codes,
                    sod_conflicts=conflicts,
                    status="pending",
                )
            )
        self.db.flush()

    def _revoke_conflict_roles(self, item: SodAccessReviewItem) -> None:
        right_codes: Set[str] = set()
        for conflict in item.sod_conflicts or []:
            right_codes.update(conflict.get("right_hits") or [])
        if not right_codes:
            return
        role_ids = self._roles_granting(item.user_id, right_codes)
        if not role_ids:
            return
        self.db.query(UserRole).filter(
            UserRole.user_id == item.user_id, UserRole.role_id.in_(list(role_ids))
        ).delete(synchronize_session=False)

    def _roles_granting(self, user_id: int, codes: Set[str]) -> Set[int]:
        links = self.db.query(UserRole).filter(UserRole.user_id == user_id).all()
        matched: Set[int] = set()
        for link in links:
            role = self.db.query(Role).filter(Role.id == link.role_id).first()
            if role and role.role_code in codes:
                matched.add(role.id)
                continue
            perm_codes, _ = self.guard._collect_role_grants([link.role_id])
            if perm_codes & codes:
                matched.add(link.role_id)
        return matched

    def _get_campaign(
        self, campaign_id: int, tenant_id: Optional[int]
    ) -> SodAccessReviewCampaign:
        query = self.db.query(SodAccessReviewCampaign).filter(
            SodAccessReviewCampaign.id == campaign_id
        )
        if tenant_id is not None:
            query = query.filter(SodAccessReviewCampaign.tenant_id == tenant_id)
        campaign = query.first()
        if not campaign:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="复核任务不存在")
        return campaign

    def _get_item(self, campaign_id: int, item_id: int) -> SodAccessReviewItem:
        item = (
            self.db.query(SodAccessReviewItem)
            .filter(
                SodAccessReviewItem.id == item_id,
                SodAccessReviewItem.campaign_id == campaign_id,
            )
            .first()
        )
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="复核清单项不存在")
        return item

    def _maybe_complete_campaign(self, campaign_id: int) -> None:
        pending = (
            self.db.query(SodAccessReviewItem)
            .filter(
                SodAccessReviewItem.campaign_id == campaign_id,
                SodAccessReviewItem.status == "pending",
            )
            .count()
        )
        if pending:
            return
        campaign = (
            self.db.query(SodAccessReviewCampaign)
            .filter(SodAccessReviewCampaign.id == campaign_id)
            .first()
        )
        if campaign:
            campaign.status = "completed"
            campaign.completed_at = datetime.now()
            self.db.flush()

    def _period_label(self, period_type: str, now: datetime) -> str:
        if period_type == "quarterly":
            quarter = (now.month - 1) // 3 + 1
            return f"{now.year}-Q{quarter}"
        half = 1 if now.month <= 6 else 2
        return f"{now.year}-H{half}"
