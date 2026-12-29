"""售前流程动作分发（从 lifecycle 路由拆出，控制文件行数）。"""

from __future__ import annotations

from app.modules.presale.services.lifecycle import (
    access,
    commerce,
    config_tiers,
    delivery,
    engineering,
)
from app.modules.presale.services.project_library import require_modules as _modules


def _contract_from_quote(db, user, quote, version, cmd):
    from app.api.v1.endpoints.sales.contracts.basic import (
        ContractFromQuoteRequest,
        build_contract_from_quote,
    )
    from app.models.sales import Contract

    result = build_contract_from_quote(
        db=db,
        current_user=user,
        skip_g3_validation=False,
        request=ContractFromQuoteRequest(
            quote_id=quote.id,
            quote_version_id=version.id,
            contract_name=cmd.name,
            payment_terms=cmd.payment_terms,
        ),
    )
    return db.get(Contract, result.id)


def apply(db, user, ticket, flow, cmd):
    action = cmd.action
    if action in (
        "cost",
        "review-submit",
        "quote",
        "quote-submit",
        "handover",
        "clone-tier",
        "select-tier",
        "activate-tier",
    ):
        _modules(db, user, "project", "cost-finance", "bom-material")
    if action in (
        "contract",
        "contract-submit",
        "register-signature",
        "withdraw",
        "decision",
    ):
        _modules(db, user, "project", "cost-finance")
    if action == "engineering":
        _modules(db, user, "bom-material")
    if action == "confirm":
        access.demand(db, user, "quote:create")
        engineering.confirm(db, user, ticket, flow, cmd)
    elif action == "link-opportunity":
        engineering.link_opportunity(db, user, ticket, flow, cmd)
    elif action == "plan":
        _modules(db, user, "project", "bom-material", "acceptance", "cost-finance")
        engineering.plan(db, user, ticket, flow, cmd)
    elif action == "cost":
        engineering.cost(db, user, ticket, flow, cmd)
    elif action == "clone-tier":
        config_tiers.clone_tier(db, user, flow, cmd)
    elif action == "select-tier":
        config_tiers.select_tier(db, user, flow, cmd)
    elif action == "activate-tier":
        config_tiers.activate_tier(db, user, flow, cmd)
    elif action == "review-submit":
        engineering.submit_engineering(db, user, ticket, flow)
    elif action == "engineering":
        from .proposals import complete_sales_assessment_for_solution

        s = engineering.review(db, user, ticket, flow, cmd)
        if cmd.decision == "approve":
            complete_sales_assessment_for_solution(db, s, user)
    elif action == "quote":
        commerce.create_quote(db, user, ticket, flow, cmd)
    elif action in ("quote-submit", "contract-submit"):
        commerce.submit(
            db, user, ticket, flow, "QUOTE" if action == "quote-submit" else "CONTRACT"
        )
    elif action == "decision":
        commerce.decision(db, user, ticket, flow, cmd)
    elif action == "contract":
        commerce.create_contract(db, user, ticket, flow, cmd, _contract_from_quote)
    elif action == "register-signature":
        commerce.register_signature(db, user, ticket, flow, cmd)
    elif action == "handover":
        from app.api.v1.endpoints.sales.utils.gate_validation import (
            validate_g4_contract_to_project,
        )

        delivery.handover(db, user, ticket, flow, cmd, validate_g4_contract_to_project)
    elif action == "feedback":
        _modules(db, user, "project", "acceptance", "cost-finance", "performance-hr")
        delivery.publish(db, user, ticket, flow, cmd)
    elif action == "withdraw":
        commerce.withdraw(db, user, flow, cmd)
    elif action == "reopen":
        if flow.status in ("QUOTE_REVIEW", "CONTRACT_REVIEW", "QUOTED"):
            commerce.reopen(db, user, flow)
        else:
            engineering.reopen(db, user, ticket, flow, cmd)
    else:
        raise ValueError("不支持的流程操作")
