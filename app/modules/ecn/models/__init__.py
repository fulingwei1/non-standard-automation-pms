# -*- coding: utf-8 -*-
"""
ECN模型模块

聚合所有ECN相关的模型，保持向后兼容
"""
from .config import EcnApprovalMatrix, EcnType
from .core import Ecn
from .evaluation_approval import EcnApproval, EcnEvaluation
from .execution import EcnTask
from .execution_checklist import EcnExecutionChecklistItem
from .impact import EcnAffectedMaterial, EcnAffectedOrder, EcnBomChange, EcnBomImpact
from .cost_record import EcnCostRecord
from .log import EcnLog
from .material_impact import EcnExecutionProgress, EcnMaterialDisposition, EcnStakeholder
from .responsibility_template import EcnResponsibility, EcnSolutionTemplate
from .linked_impact import EcnCustomerVisa, EcnLinkedImpactAssessment
from .supplier_notice import EcnSupplierChangeNotice
from .variation_order import EcnVariationOrder, EcnVoAuditLog

__all__ = [
    "EcnType",
    "EcnApprovalMatrix",
    "Ecn",
    "EcnEvaluation",
    "EcnApproval",
    "EcnTask",
    "EcnAffectedMaterial",
    "EcnAffectedOrder",
    "EcnBomImpact",
    "EcnBomChange",
    "EcnResponsibility",
    "EcnSolutionTemplate",
    "EcnCostRecord",
    "EcnLog",
    "EcnMaterialDisposition",
    "EcnExecutionProgress",
    "EcnStakeholder",
    "EcnLinkedImpactAssessment",
    "EcnCustomerVisa",
    "EcnVariationOrder",
    "EcnVoAuditLog",
    "EcnSupplierChangeNotice",
    "EcnExecutionChecklistItem",
]
