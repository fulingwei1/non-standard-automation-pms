# -*- coding: utf-8 -*-
"""
毛利率预警服务

提供毛利率预警的触发、审批和管理功能（租户隔离）。
毛利率统一使用百分数口径（0–100），与 QuoteVersion / 审批 form_data 一致。
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.sales import (
    MarginAlertConfig,
    MarginAlertLevelEnum,
    MarginAlertRecord,
    MarginAlertStatusEnum,
    Quote,
    QuoteVersion,
)
from app.utils.decimal_helpers import parse_decimal
from app.utils.status_helpers import assert_status_allows

logger = logging.getLogger(__name__)


def normalize_margin_percent(value: Any) -> Optional[float]:
    """
    将毛利率规范为百分数（0–100）。

    兼容历史小数口径：当 0 < value <= 1 时按比例转换（0.18 → 18）。
    已是百分数（>1）或 0/负数保持原值。逐行核价版本本身已存百分数，
    极低毛利（如 0.8%）也会被乘 100 变成 80——调用方若已知是百分数应直接传入。
    审批路由侧优先使用适配器归一化后的 entity.gross_margin。
    """
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if 0 < number <= 1:
        return round(number * 100, 4)
    return number


class MarginAlertService:
    """毛利率预警服务"""

    def __init__(self, db: Session, tenant_id: Optional[int] = None):
        self.db = db
        self.tenant_id = tenant_id

    def _apply_tenant(self, query, model):
        if self.tenant_id is None:
            return query
        return query.filter(
            or_(model.tenant_id == self.tenant_id, model.tenant_id.is_(None))
        )

    # ==================== 配置管理 ====================

    def get_applicable_config(
        self,
        customer_level: Optional[str] = None,
        project_type: Optional[str] = None,
        industry: Optional[str] = None,
    ) -> Optional[MarginAlertConfig]:
        """按优先级匹配：精确匹配 > 客户等级 > 默认配置。"""
        base = self._apply_tenant(
            self.db.query(MarginAlertConfig).filter(
                MarginAlertConfig.is_active.is_(True),
            ),
            MarginAlertConfig,
        )

        if customer_level and project_type and industry:
            config = (
                base.filter(
                    MarginAlertConfig.customer_level == customer_level,
                    MarginAlertConfig.project_type == project_type,
                    MarginAlertConfig.industry == industry,
                )
                .order_by(desc(MarginAlertConfig.priority))
                .first()
            )
            if config:
                return config

        if customer_level:
            config = (
                base.filter(
                    MarginAlertConfig.customer_level == customer_level,
                    or_(
                        MarginAlertConfig.project_type.is_(None),
                        MarginAlertConfig.industry.is_(None),
                    ),
                )
                .order_by(desc(MarginAlertConfig.priority))
                .first()
            )
            if config:
                return config

        return base.filter(MarginAlertConfig.is_default.is_(True)).first()

    def create_config(
        self,
        name: str,
        code: str,
        created_by: int,
        customer_level: Optional[str] = None,
        project_type: Optional[str] = None,
        industry: Optional[str] = None,
        standard_margin: float = 25.0,
        warning_margin: float = 20.0,
        alert_margin: float = 15.0,
        minimum_margin: float = 10.0,
        approval_rules: Optional[Dict] = None,
        is_default: bool = False,
        description: Optional[str] = None,
    ) -> MarginAlertConfig:
        """创建毛利率预警配置"""
        config = MarginAlertConfig(
            tenant_id=self.tenant_id,
            name=name,
            code=code,
            description=description,
            customer_level=customer_level,
            project_type=project_type,
            industry=industry,
            standard_margin=parse_decimal(standard_margin),
            warning_margin=parse_decimal(warning_margin),
            alert_margin=parse_decimal(alert_margin),
            minimum_margin=parse_decimal(minimum_margin),
            approval_rules=approval_rules or {},
            is_active=True,
            is_default=is_default,
            created_by=created_by,
        )
        self.db.add(config)
        self.db.commit()
        self.db.refresh(config)
        logger.info("创建毛利率预警配置: %s", code)
        return config

    def get_config(self, config_id: int) -> Optional[MarginAlertConfig]:
        query = self.db.query(MarginAlertConfig).filter(MarginAlertConfig.id == config_id)
        if self.tenant_id is not None:
            query = query.filter(
                or_(
                    MarginAlertConfig.tenant_id == self.tenant_id,
                    MarginAlertConfig.tenant_id.is_(None),
                )
            )
        return query.first()

    def update_config(self, config_id: int, **fields: Any) -> MarginAlertConfig:
        config = self.get_config(config_id)
        if not config:
            raise ValueError(f"配置不存在: {config_id}")
        if self.tenant_id is not None and config.tenant_id not in (None, self.tenant_id):
            raise ValueError(f"配置不存在: {config_id}")
        allowed = {
            "name",
            "description",
            "customer_level",
            "project_type",
            "industry",
            "standard_margin",
            "warning_margin",
            "alert_margin",
            "minimum_margin",
            "approval_rules",
            "is_active",
            "is_default",
            "priority",
        }
        for key, value in fields.items():
            if key not in allowed or value is None and key not in ("description", "customer_level", "project_type", "industry"):
                if key not in allowed:
                    continue
            if key.endswith("_margin") and value is not None:
                value = parse_decimal(value)
            setattr(config, key, value)
        self.db.commit()
        self.db.refresh(config)
        return config

    def soft_delete_config(self, config_id: int) -> MarginAlertConfig:
        config = self.get_config(config_id)
        if not config:
            raise ValueError(f"配置不存在: {config_id}")
        if self.tenant_id is not None and config.tenant_id not in (None, self.tenant_id):
            raise ValueError(f"配置不存在: {config_id}")
        config.is_active = False
        self.db.commit()
        self.db.refresh(config)
        return config

    def list_configs(
        self, is_active: Optional[bool] = True
    ) -> List[MarginAlertConfig]:
        """列出所有配置"""
        query = self._apply_tenant(
            self.db.query(MarginAlertConfig), MarginAlertConfig
        )
        if is_active is not None:
            query = query.filter(MarginAlertConfig.is_active == is_active)
        return query.order_by(desc(MarginAlertConfig.priority)).all()

    # ==================== 预警检查 ====================

    def _default_thresholds(self) -> Dict[str, float]:
        warning = float(settings.SALES_GROSS_MARGIN_WARNING)
        minimum = float(settings.SALES_GROSS_MARGIN_THRESHOLD)
        return {
            "standard": warning,
            "warning": minimum,
            "alert": max(minimum - 5, 0),
            "minimum": max(minimum - 5, 0),
        }

    def check_margin_alert(
        self,
        quote_id: int,
        quote_version_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """检查报价的毛利率是否触发预警。"""
        quote = (
            self.db.query(Quote)
            .options(
                joinedload(Quote.current_version),
                joinedload(Quote.customer),
            )
            .filter(Quote.id == quote_id)
            .first()
        )
        if not quote:
            raise ValueError(f"报价不存在: {quote_id}")
        if self.tenant_id is not None and getattr(quote, "tenant_id", None) not in (
            None,
            self.tenant_id,
        ):
            raise ValueError(f"报价不存在: {quote_id}")

        if quote_version_id:
            version = (
                self.db.query(QuoteVersion)
                .filter(QuoteVersion.id == quote_version_id)
                .first()
            )
        else:
            version = quote.current_version

        if not version:
            raise ValueError("报价版本不存在")

        total_price = float(version.total_price or 0)
        total_cost = float(version.cost_total or 0)

        if total_price <= 0:
            return {
                "quote_id": quote_id,
                "alert_required": False,
                "message": "报价金额无效",
            }

        gross_margin = None
        raw_margin = getattr(version, "gross_margin", None)
        if isinstance(raw_margin, (int, float, Decimal)) or (
            raw_margin is not None and type(raw_margin).__name__ == "Decimal"
        ):
            try:
                gross_margin = float(raw_margin)
            except (TypeError, ValueError):
                gross_margin = None
        if gross_margin is None:
            gross_margin = ((total_price - total_cost) / total_price) * 100

        config = self.get_applicable_config(
            customer_level=getattr(quote.customer, "level", None)
            if quote.customer
            else None,
        )

        if not config:
            # 无租户配置时：仍返回计算毛利率，但不强制预警（兼容旧行为）；
            # 生命周期门禁走 evaluate_policy_level（系统阈值）。
            return {
                "quote_id": quote_id,
                "quote_version_id": version.id,
                "total_price": total_price,
                "total_cost": total_cost,
                "gross_margin": round(gross_margin, 2),
                "alert_required": False,
                "message": "无适用的预警配置",
                "thresholds": self._default_thresholds(),
            }

        thresholds = {
            "standard": float(config.standard_margin),
            "warning": float(config.warning_margin),
            "alert": float(config.alert_margin),
            "minimum": float(config.minimum_margin),
        }
        standard = thresholds["standard"]
        warning = thresholds["warning"]
        minimum = thresholds["minimum"]

        if gross_margin >= standard:
            level = MarginAlertLevelEnum.GREEN
            alert_required = False
        elif gross_margin >= warning:
            level = MarginAlertLevelEnum.YELLOW
            alert_required = True
        else:
            level = MarginAlertLevelEnum.RED
            alert_required = True

        below_minimum = gross_margin < minimum

        return {
            "quote_id": quote_id,
            "quote_version_id": version.id,
            "total_price": total_price,
            "total_cost": total_cost,
            "gross_margin": round(gross_margin, 2),
            "alert_level": level.value,
            "alert_required": alert_required,
            "below_minimum": below_minimum,
            "config_id": config.id,
            "thresholds": thresholds,
        }

    # ==================== 预警记录管理 ====================

    def create_alert_record(
        self,
        quote_id: int,
        requested_by: int,
        justification: str,
        quote_version_id: Optional[int] = None,
        *,
        commit: bool = True,
        check_result: Optional[Dict[str, Any]] = None,
    ) -> MarginAlertRecord:
        """创建毛利率预警/特批记录。"""
        if not justification or not str(justification).strip():
            raise ValueError("提交低毛利特批必须填写战略/商务理由")

        if check_result is None:
            check_result = self.check_margin_alert(quote_id, quote_version_id)

        if not check_result.get("alert_required"):
            # 无配置时仍允许按策略黄/红灯创建特批
            level = check_result.get("alert_level")
            if level in (
                MarginAlertLevelEnum.YELLOW.value,
                MarginAlertLevelEnum.RED.value,
            ):
                pass
            elif check_result.get("gross_margin") is not None:
                policy = self.evaluate_policy_level(check_result["gross_margin"])
                if policy["level"] == "normal":
                    raise ValueError("毛利率正常，无需创建预警记录")
                check_result = {
                    **check_result,
                    "alert_required": True,
                    "alert_level": policy["alert_level"],
                    "thresholds": check_result.get("thresholds")
                    or {
                        "standard": policy["warning"],
                        "warning": policy["minimum"],
                        "alert": policy["minimum"],
                        "minimum": policy["minimum"],
                    },
                }
            else:
                raise ValueError("毛利率正常，无需创建预警记录")

        quote = self.db.query(Quote).filter(Quote.id == quote_id).first()
        if not quote:
            raise ValueError(f"报价不存在: {quote_id}")

        thresholds = check_result.get("thresholds") or self._default_thresholds()
        record = MarginAlertRecord(
            tenant_id=self.tenant_id or getattr(quote, "tenant_id", None),
            quote_id=quote_id,
            quote_version_id=check_result.get("quote_version_id") or quote_version_id,
            opportunity_id=quote.opportunity_id,
            customer_id=quote.customer_id,
            config_id=check_result.get("config_id"),
            alert_level=check_result["alert_level"],
            alert_reason=f"毛利率 {check_result.get('gross_margin')}% 低于阈值",
            total_price=parse_decimal(check_result.get("total_price") or 0),
            total_cost=parse_decimal(check_result.get("total_cost") or 0),
            gross_margin=parse_decimal(check_result.get("gross_margin") or 0),
            threshold_margin=parse_decimal(thresholds["warning"]),
            margin_gap=parse_decimal(
                thresholds["standard"] - float(check_result.get("gross_margin") or 0)
            ),
            requested_by=requested_by,
            justification=str(justification).strip(),
            status=MarginAlertStatusEnum.PENDING.value,
        )

        self.db.add(record)
        if commit:
            self.db.commit()
            self.db.refresh(record)
        else:
            self.db.flush()

        logger.info(
            "创建毛利率预警记录: 报价 %s, 毛利率 %s%%, 级别 %s",
            quote_id,
            check_result.get("gross_margin"),
            check_result.get("alert_level"),
        )
        return record

    def get_record(self, record_id: int) -> Optional[MarginAlertRecord]:
        query = self.db.query(MarginAlertRecord).filter(
            MarginAlertRecord.id == record_id
        )
        if self.tenant_id is not None:
            query = query.filter(MarginAlertRecord.tenant_id == self.tenant_id)
        return query.first()

    def get_valid_approved_alert(
        self, quote_id: int
    ) -> Optional[MarginAlertRecord]:
        """返回报价上仍有效的已批准特批记录。"""
        today = date.today()
        query = (
            self.db.query(MarginAlertRecord)
            .filter(
                MarginAlertRecord.quote_id == quote_id,
                MarginAlertRecord.status == MarginAlertStatusEnum.APPROVED.value,
                or_(
                    MarginAlertRecord.valid_until.is_(None),
                    MarginAlertRecord.valid_until >= today,
                ),
            )
            .order_by(desc(MarginAlertRecord.approved_at), desc(MarginAlertRecord.id))
        )
        if self.tenant_id is not None:
            query = query.filter(MarginAlertRecord.tenant_id == self.tenant_id)
        return query.first()

    def approve_alert(
        self,
        record_id: int,
        approved_by: int,
        comment: str,
        valid_days: int = 30,
    ) -> MarginAlertRecord:
        """审批通过预警记录。"""
        record = self.get_record(record_id)
        if not record:
            raise ValueError(f"预警记录不存在: {record_id}")

        assert_status_allows(
            record,
            MarginAlertStatusEnum.PENDING.value,
            f"记录状态不允许审批: {record.status}",
        )

        record.status = MarginAlertStatusEnum.APPROVED.value
        record.approved_by = approved_by
        record.approved_at = datetime.now()
        record.approval_comment = comment
        record.valid_until = datetime.now().date() + timedelta(days=valid_days)

        history = list(record.approval_history or [])
        history.append(
            {
                "approver_id": approved_by,
                "action": "APPROVE",
                "comment": comment,
                "at": datetime.now().isoformat(),
            }
        )
        record.approval_history = history

        self.db.commit()
        self.db.refresh(record)
        logger.info("审批通过毛利率预警: 记录 %s", record_id)
        return record

    def reject_alert(
        self,
        record_id: int,
        rejected_by: int,
        comment: str,
    ) -> MarginAlertRecord:
        """驳回预警记录。"""
        record = self.get_record(record_id)
        if not record:
            raise ValueError(f"预警记录不存在: {record_id}")

        assert_status_allows(
            record,
            MarginAlertStatusEnum.PENDING.value,
            f"记录状态不允许驳回: {record.status}",
        )

        record.status = MarginAlertStatusEnum.REJECTED.value
        record.approved_by = rejected_by
        record.approved_at = datetime.now()
        record.approval_comment = comment

        history = list(record.approval_history or [])
        history.append(
            {
                "approver_id": rejected_by,
                "action": "REJECT",
                "comment": comment,
                "at": datetime.now().isoformat(),
            }
        )
        record.approval_history = history

        self.db.commit()
        self.db.refresh(record)
        logger.info("驳回毛利率预警: 记录 %s", record_id)
        return record

    def list_pending_alerts(
        self,
        approver_id: Optional[int] = None,
    ) -> List[MarginAlertRecord]:
        """列出待审批的预警记录。"""
        query = self.db.query(MarginAlertRecord).filter(
            MarginAlertRecord.status == MarginAlertStatusEnum.PENDING.value
        )
        if self.tenant_id is not None:
            query = query.filter(MarginAlertRecord.tenant_id == self.tenant_id)
        if approver_id:
            query = query.filter(MarginAlertRecord.current_approver_id == approver_id)
        return query.order_by(desc(MarginAlertRecord.requested_at)).all()

    def list_records(
        self,
        status: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[MarginAlertRecord], int]:
        """分页列出预警记录。"""
        query = self.db.query(MarginAlertRecord)
        if self.tenant_id is not None:
            query = query.filter(MarginAlertRecord.tenant_id == self.tenant_id)
        if status:
            query = query.filter(MarginAlertRecord.status == status)
        total = query.count()
        records = (
            query.order_by(desc(MarginAlertRecord.requested_at))
            .offset(offset)
            .limit(limit)
            .all()
        )
        return records, total

    def get_quote_alert_history(self, quote_id: int) -> List[MarginAlertRecord]:
        """获取报价的预警历史。"""
        query = self.db.query(MarginAlertRecord).filter(
            MarginAlertRecord.quote_id == quote_id
        )
        if self.tenant_id is not None:
            query = query.filter(MarginAlertRecord.tenant_id == self.tenant_id)
        return query.order_by(desc(MarginAlertRecord.requested_at)).all()

    def get_statistics(self) -> Dict[str, Any]:
        """预警统计概览。"""
        base = self.db.query(MarginAlertRecord)
        if self.tenant_id is not None:
            base = base.filter(MarginAlertRecord.tenant_id == self.tenant_id)

        def _count(status_value: str) -> int:
            return (
                base.filter(MarginAlertRecord.status == status_value).with_entities(
                    func.count(MarginAlertRecord.id)
                ).scalar()
                or 0
            )

        avg_gap = base.with_entities(func.avg(MarginAlertRecord.margin_gap)).scalar() or 0
        return {
            "pending_count": _count(MarginAlertStatusEnum.PENDING.value),
            "approved_count": _count(MarginAlertStatusEnum.APPROVED.value),
            "rejected_count": _count(MarginAlertStatusEnum.REJECTED.value),
            "avg_margin_gap": float(avg_gap),
        }

    def evaluate_policy_level(self, gross_margin: Any) -> Dict[str, Any]:
        """
        按系统阈值评估绿灯/黄灯/红灯（不依赖报价记录）。

        - green/normal: >= warning
        - yellow/warning: >= threshold 且 < warning
        - red/below: < threshold
        """
        percent = Decimal(str(gross_margin if gross_margin is not None else 0))
        minimum = Decimal(str(settings.SALES_GROSS_MARGIN_THRESHOLD))
        warning = Decimal(str(settings.SALES_GROSS_MARGIN_WARNING))
        if percent < minimum:
            level = "below"
            alert_level = MarginAlertLevelEnum.RED.value
        elif percent < warning:
            level = "warning"
            alert_level = MarginAlertLevelEnum.YELLOW.value
        else:
            level = "normal"
            alert_level = MarginAlertLevelEnum.GREEN.value
        return {
            "minimum": float(minimum),
            "warning": float(warning),
            "level": level,
            "alert_level": alert_level,
            "gross_margin": float(percent),
        }
