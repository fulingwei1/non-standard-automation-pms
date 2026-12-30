# -*- coding: utf-8 -*-
"""销售排名服务测试，对齐现行配置模型与方法签名。"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.sales import SalesRankingConfig
from app.services.sales_ranking_service import SalesRankingService


@pytest.fixture
def sales_ranking_service(db_session: Session):
    return SalesRankingService(db_session)


@pytest.fixture
def test_config(db_session: Session):
    config = SalesRankingConfig(metrics=SalesRankingService.DEFAULT_METRICS)
    db_session.add(config)
    db_session.commit()
    db_session.refresh(config)
    return config


class TestSalesRankingService:
    def test_init(self, db_session: Session):
        service = SalesRankingService(db_session)
        assert service.db == db_session
        assert len(service.PRIMARY_METRIC_KEYS) == 3
        assert service.PRIMARY_WEIGHT_TARGET == 0.8

    def test_get_active_config_creates_default(self, sales_ranking_service):
        result = sales_ranking_service.get_active_config()
        assert result is not None
        assert result.metrics

    def test_get_active_config_success(self, sales_ranking_service, test_config):
        result = sales_ranking_service.get_active_config()
        assert result.id == test_config.id
        assert result.metrics == test_config.metrics

    def test_save_config_new(self, sales_ranking_service, db_session):
        result = sales_ranking_service.save_config(
            metrics=SalesRankingService.DEFAULT_METRICS
        )
        assert result.id is not None
        saved = db_session.query(SalesRankingConfig).filter_by(id=result.id).first()
        assert saved is not None
        assert saved.metrics

    def test_save_config_invalid_weights(self, sales_ranking_service):
        metrics = [
            {
                "key": "contract_amount",
                "label": "合同金额",
                "weight": 0.5,
                "data_source": "contract_amount",
                "is_primary": True,
            },
            {
                "key": "acceptance_amount",
                "label": "验收金额",
                "weight": 0.6,
                "data_source": "acceptance_amount",
                "is_primary": True,
            },
        ]
        with pytest.raises(ValueError, match="权重"):
            sales_ranking_service.save_config(metrics=metrics)

    def test_save_config_primary_weight_invalid(self, sales_ranking_service):
        metrics = [
            {
                "key": "contract_amount",
                "label": "合同金额",
                "weight": 1.0,
                "data_source": "contract_amount",
                "is_primary": True,
            }
        ]
        with pytest.raises(ValueError, match="0.8"):
            sales_ranking_service.save_config(metrics=metrics)

    def test_calculate_rankings_empty_users(self, sales_ranking_service):
        result = sales_ranking_service.calculate_rankings(
            users=[],
            start_datetime=datetime.now() - timedelta(days=30),
            end_datetime=datetime.now(),
        )
        assert result["rankings"] == []
        assert result["ranking_type"] == "score"

    def test_validate_metrics_valid(self, sales_ranking_service):
        result = sales_ranking_service._validate_metrics(SalesRankingService.DEFAULT_METRICS)
        assert len(result) == len(SalesRankingService.DEFAULT_METRICS)

    def test_validate_metrics_invalid_source(self, sales_ranking_service):
        metrics = [
            {
                "key": "invalid_metric",
                "label": "无效指标",
                "weight": 1.0,
                "data_source": "invalid_source",
                "is_primary": False,
            }
        ]
        with pytest.raises(ValueError, match="数据来源"):
            sales_ranking_service._validate_metrics(metrics)
