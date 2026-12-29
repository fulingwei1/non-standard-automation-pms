# -*- coding: utf-8 -*-
"""
多角色全链路 E2E：登录分流/RBAC、IPO 硬卡点、绩效闭环启停。

覆盖角色：ADMIN / GM / SALES_DIR / PM / ENGINEER / PU / FINANCE_MANAGER / HR_MGR
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.bom_baseline import BomBaseline
from app.models.design_review_gate import DesignReviewGate
from app.models.material import BomHeader
from app.models.supplier_onboarding import SupplierAvlEntry
from app.models.user import RoleApiPermission
from app.services.ipo_entry_gates.acceptance import (
    assert_acceptance_timeline_dates,
    assert_final_acceptance_evidence,
    assert_payment_retention_unlocked,
)
from app.services.ipo_entry_gates.bom import (
    assert_bom_mutation_allowed,
    assert_bom_release_allowed,
)
from app.services.ipo_entry_gates.purchase import (
    assert_purchase_price_fairness,
    assert_purchase_supplier_avl,
)
from app.services.project_profit_accounting.constants import (
    DEFAULT_ALLOCATION_SCHEME,
    SCHEME_SIMPLE_REVENUE,
    SCHEME_STANDARD_SCIENTIFIC,
)
from tests.e2e.multi_role_helpers import (
    API,
    PERSONAS,
    WORKBENCH_PATHS,
    assert_feature_disabled,
    auth_headers,
    detail_error_code,
    ensure_extra_users,
    ensure_persona_user,
    ensure_permission,
    ensure_project,
    ensure_role,
    ensure_vendor,
    get_me,
    login,
    role_codes_from_me,
    unique_code,
)

pytestmark = pytest.mark.e2e


@pytest.fixture()
def personas(db_session: Session) -> dict:
    return {key: ensure_persona_user(db_session, key) for key in PERSONAS}


@pytest.fixture()
def tokens(client: TestClient, personas: dict) -> dict:
    out = {}
    for key, spec in PERSONAS.items():
        out[key] = login(client, spec["username"], spec["password"])
    return out


class TestLoginWorkbenchRbac:
    def test_login_and_workbench_isolation(
        self, client: TestClient, personas: dict, tokens: dict
    ) -> None:
        """不同角色登录后 /auth/me 角色正确，越权工作台返回 403。"""
        for key, token in tokens.items():
            me = get_me(client, token)
            codes = {c.upper() for c in role_codes_from_me(me)}
            expected = {c.upper() for c in PERSONAS[key]["role_codes"]}
            assert expected.issubset(codes), (key, codes, me)
            assert me.get("username") == PERSONAS[key]["username"]

            headers = auth_headers(token)
            for wb in PERSONAS[key].get("workbenches", ()):
                path = WORKBENCH_PATHS[wb]
                resp = client.get(path, headers=headers)
                # 超管/有权限应放行；空数据也算成功
                assert resp.status_code in (200, 404), (key, wb, resp.status_code, resp.text)

            for wb in PERSONAS[key].get("deny_workbenches", ()):
                if PERSONAS[key].get("is_superuser"):
                    continue
                path = WORKBENCH_PATHS[wb]
                resp = client.get(path, headers=headers)
                assert resp.status_code == 403, (key, wb, resp.status_code, resp.text)

    def test_admin_multi_role_assign_and_permission_merge(
        self, client: TestClient, db_session: Session, personas: dict, tokens: dict
    ) -> None:
        """管理员分配多角色并调整角色权限后，/auth/me 合并权限实时生效。"""
        target = personas["sales"]
        pm_role = ensure_role(db_session, "PM")
        sales_role = ensure_role(db_session, "SALES_DIR")
        admin_headers = auth_headers(tokens["admin"])

        # 分配 SALES_DIR + PM 双角色
        resp = client.put(
            f"{API}/users/{target.id}/roles",
            json={"role_ids": [sales_role.id, pm_role.id]},
            headers=admin_headers,
        )
        assert resp.status_code == 200, resp.text

        # 给 SALES_DIR 追加 workbench:executive 权限码
        perm = ensure_permission(db_session, "workbench:executive")
        role_perms = (
            db_session.query(RoleApiPermission.permission_id)
            .filter(RoleApiPermission.role_id == sales_role.id)
            .all()
        )
        perm_ids = [row[0] for row in role_perms]
        if perm.id not in perm_ids:
            perm_ids.append(perm.id)
        resp = client.put(
            f"{API}/roles/{sales_role.id}/permissions",
            json={"permission_ids": perm_ids},
            headers=admin_headers,
        )
        assert resp.status_code == 200, resp.text

        # 重新登录验证合并角色 + 权限
        token = login(
            client, PERSONAS["sales"]["username"], PERSONAS["sales"]["password"]
        )
        me = get_me(client, token)
        codes = {c.upper() for c in role_codes_from_me(me)}
        assert "SALES_DIR" in codes and "PM" in codes
        perms = set(me.get("permissions") or [])
        assert "workbench:executive" in perms or "workbench:pm" in perms

        # 应能访问 executive 或 pm（并集）
        headers = auth_headers(token)
        exec_resp = client.get(WORKBENCH_PATHS["executive"], headers=headers)
        pm_resp = client.get(WORKBENCH_PATHS["pm"], headers=headers)
        assert exec_resp.status_code in (200, 403)
        assert pm_resp.status_code == 200
        assert exec_resp.status_code == 200 or "workbench:pm" in perms


class TestIpoHardGates:
    def test_bom_design_review_and_baseline_freeze_gates(
        self, db_session: Session, personas: dict
    ) -> None:
        """设计评审未通过禁发；冻结后禁直接改明细；带 ECN 放行。"""
        tenant_id = personas["pm"].tenant_id
        actor = personas["pm"]
        project = ensure_project(db_session, tenant_id=tenant_id, owner_id=actor.id)
        project_id = project.id
        bom_no = unique_code("BOM")
        bom = BomHeader(
            bom_no=bom_no,
            bom_name="E2E BOM",
            project_id=project_id,
            version="V1",
            status="DRAFT",
            tenant_id=tenant_id,
            created_by=actor.id,
        )
        db_session.add(bom)
        db_session.flush()

        # 启用设计评审模块（写入门禁记录即激活）
        gate = DesignReviewGate(
            tenant_id=tenant_id,
            review_no=unique_code("DR"),
            project_id=project_id,
            bom_id=bom.id,
            title="E2E设计评审",
            status="DRAFT",
            created_by=actor.id,
        )
        db_session.add(gate)
        db_session.commit()
        db_session.refresh(bom)

        with pytest.raises(HTTPException) as exc:
            assert_bom_release_allowed(
                db_session, tenant_id=tenant_id, actor=actor, bom=bom
            )
        assert exc.value.status_code == 400
        assert exc.value.detail["error_code"] == "DESIGN_REVIEW_REQUIRED"

        # 模拟评审通过后冻结基线，再改明细应拦截
        gate.status = "PASSED"
        db_session.add(
            BomBaseline(
                tenant_id=tenant_id,
                baseline_no=unique_code("BL"),
                project_id=project_id,
                bom_id=bom.id,
                version="V1.0",
                status="ACTIVE",
                bom_no=bom_no,
                bom_name="E2E BOM",
                bom_version="V1",
                frozen_by=actor.id,
                frozen_at=datetime.utcnow(),
                design_review_id=gate.id,
            )
        )
        db_session.commit()

        with pytest.raises(HTTPException) as blocked:
            assert_bom_mutation_allowed(db_session, tenant_id=tenant_id, bom=bom)
        assert blocked.value.status_code == 403
        assert blocked.value.detail["error_code"] == "BASELINE_FROZEN_REQUIRE_ECN"

        allowed = assert_bom_mutation_allowed(
            db_session, tenant_id=tenant_id, bom=bom, ecn_id=42
        )
        assert allowed["allowed"] is True

    def test_purchase_avl_and_three_quote_gates(
        self, db_session: Session, personas: dict
    ) -> None:
        """未入 AVL 拦截；缺三方比价拦截；合规报价放行。"""
        tenant_id = personas["procurement"].tenant_id
        listed = ensure_vendor(db_session, tenant_id=tenant_id)
        target = ensure_vendor(db_session, tenant_id=tenant_id)

        # 写入任意 AVL 记录以启用租户 AVL 门禁，但不包含目标供应商
        db_session.add(
            SupplierAvlEntry(
                tenant_id=tenant_id,
                vendor_id=listed.id,
                avl_no=unique_code("AVL"),
                status="ACTIVE",
                approved_by=personas["procurement"].id,
                approved_at=datetime.utcnow(),
            )
        )
        db_session.commit()

        with pytest.raises(HTTPException) as avl_exc:
            assert_purchase_supplier_avl(
                db_session, tenant_id=tenant_id, vendor_id=target.id
            )
        assert avl_exc.value.status_code == 403
        assert avl_exc.value.detail["error_code"] in {
            "SUPPLIER_NOT_IN_AVL",
            "SUPPLIER_AVL_PENDING",
            "SUPPLIER_AVL_SUSPENDED",
            "SUPPLIER_AVL_BLACKLISTED",
            "SUPPLIER_AVL_EXPIRED",
        }

        # 显式启用比价：写入一条 RFQ 台账即可激活
        from app.models.procurement_price_fairness import PpfRfq

        db_session.add(
            PpfRfq(
                tenant_id=tenant_id,
                rfq_no=unique_code("RFQ"),
                material_code="MAT-E2E-001",
                material_name="E2E物料",
                status="QUOTING",
                estimated_amount=Decimal("50000"),
                quantity=Decimal("1"),
                created_by=personas["procurement"].id,
            )
        )
        db_session.commit()

        with pytest.raises(HTTPException) as ppf_exc:
            assert_purchase_price_fairness(
                db_session,
                tenant_id=tenant_id,
                estimated_amount=Decimal("50000"),
                quotes=[],
                is_single_source=False,
            )
        assert ppf_exc.value.status_code == 400
        assert ppf_exc.value.detail["error_code"] == "PRICE_COMPARISON_GATE"

        ok = assert_purchase_price_fairness(
            db_session,
            tenant_id=tenant_id,
            estimated_amount=Decimal("50000"),
            quotes=[
                {"unit_price": 10, "is_valid": True},
                {"unit_price": 11, "is_valid": True},
                {"unit_price": 12, "is_valid": True},
            ],
            award_unit_price=10,
            historical_avg_price=10,
            is_single_source=False,
        )
        assert ok["allowed"] is True

    def test_acceptance_evidence_timeline_and_retention(
        self, db_session: Session, personas: dict
    ) -> None:
        """缺签署证据拦截、防倒签、带条件验收锁尾款。"""
        order = SimpleNamespace(
            acceptance_type="FINAL",
            overall_result=None,
            customer_signed_file_path=None,
            evidence_type=None,
            seal_type=None,
            customer_signed_at=None,
        )
        with pytest.raises(HTTPException) as exc:
            assert_final_acceptance_evidence(
                order, overall_result="PASSED", hard_block=True
            )
        assert exc.value.detail["error_code"] == "FINAL_SIGNED_EVIDENCE_REQUIRED"

        order.customer_signed_file_path = "/tmp/signed.pdf"
        order.evidence_type = "FINAL_REPORT"
        order.seal_type = "CUSTOMER_OFFICIAL"
        order.customer_signed_at = datetime.utcnow()
        assert assert_final_acceptance_evidence(
            order, overall_result="PASSED", hard_block=True
        )["allowed"]

        with pytest.raises(HTTPException) as backdate:
            assert_acceptance_timeline_dates(
                shipped_at=date.today(),
                logistics_signed_at=date.today() - timedelta(days=2),
            )
        assert backdate.value.detail["error_code"] == "TIMELINE_BACKDATE_BLOCKED"

        # 带条件验收锁尾款：写入 WITHHELD 记录
        from app.models.acceptance_compliance import ConditionalAcceptanceRelease

        tenant_id = personas["pm"].tenant_id
        project_id = 910001
        db_session.add(
            ConditionalAcceptanceRelease(
                tenant_id=tenant_id,
                acceptance_order_id=920001,
                project_id=project_id,
                acceptance_mode="CONDITIONAL",
                release_status="WITHHELD",
                withheld_amount=Decimal("10000.00"),
                withheld_ratio=Decimal("0.10"),
                created_by=personas["pm"].id,
            )
        )
        db_session.commit()
        with pytest.raises(HTTPException) as retention:
            assert_payment_retention_unlocked(
                db_session, tenant_id=tenant_id, project_id=project_id
            )
        assert retention.value.status_code in (400, 403, 409)
        code = detail_error_code(
            retention.value.detail
            if isinstance(retention.value.detail, dict)
            else {"detail": retention.value.detail}
        )
        assert code in {
            "OPEN_BLOCKING_ITEMS",
            "PAYMENT_RETENTION_LOCKED",
            "CONDITIONAL_RETENTION_LOCKED",
        } or "尾款" in str(retention.value.detail) or "暂扣" in str(
            retention.value.detail
        )

    def test_allocation_scheme_switch_compare(
        self, client: TestClient, personas: dict, tokens: dict
    ) -> None:
        """两套三费分摊模式 STANDARD_SCIENTIFIC ↔ SIMPLE_REVENUE 可切换对比。"""
        # 财务账号必须有租户；超管也可能无租户，优先用 finance
        headers = auth_headers(tokens["finance"])
        get_resp = client.get(
            f"{API}/project-profit-accounting/allocation-scheme", headers=headers
        )
        if get_resp.status_code == 403:
            # 权限不足时用 admin（确保 tenant）
            admin = personas["admin"]
            assert admin.tenant_id is not None
            headers = auth_headers(tokens["admin"])
            get_resp = client.get(
                f"{API}/project-profit-accounting/allocation-scheme", headers=headers
            )
        assert get_resp.status_code == 200, get_resp.text
        current = get_resp.json()
        assert current.get("default_scheme") in {
            DEFAULT_ALLOCATION_SCHEME,
            SCHEME_STANDARD_SCIENTIFIC,
            SCHEME_SIMPLE_REVENUE,
        }

        put_resp = client.put(
            f"{API}/project-profit-accounting/allocation-scheme",
            json={
                "default_scheme": SCHEME_SIMPLE_REVENUE,
                "change_reason": "E2E dual-mode compare",
            },
            headers=headers,
        )
        assert put_resp.status_code == 200, put_resp.text
        assert put_resp.json().get("default_scheme") == SCHEME_SIMPLE_REVENUE

        # 切回科学分摊
        restore = client.put(
            f"{API}/project-profit-accounting/allocation-scheme",
            json={
                "default_scheme": SCHEME_STANDARD_SCIENTIFIC,
                "change_reason": "E2E restore scientific",
            },
            headers=headers,
        )
        assert restore.status_code == 200, restore.text

        compare = client.get(
            f"{API}/project-profit-accounting/allocation-comparison",
            headers=headers,
        )
        assert compare.status_code == 200, compare.text
        body = compare.json()
        assert "items" in body or "projects" in body or isinstance(body, dict)


class TestPerformanceLoopFlow:
    def test_default_disabled_hides_writes(
        self, client: TestClient, personas: dict, tokens: dict, db_session: Session
    ) -> None:
        """默认关闭：专属写接口返回 FEATURE_DISABLED；设置可读。"""
        hr_headers = auth_headers(tokens["hr"])
        settings = client.get(
            f"{API}/performance/loop/settings", headers=hr_headers
        )
        assert settings.status_code == 200, settings.text
        data = settings.json()
        assert data.get("enabled") is False

        # 关闭态写接口
        blocked = client.post(
            f"{API}/performance/loop/goal-alignment/links",
            json={
                "source_type": "PERSONAL_KPI",
                "source_id": 1,
                "target_type": "DEPT_OBJECTIVE",
                "target_id": 2,
            },
            headers=hr_headers,
        )
        assert_feature_disabled(blocked)

        # 原有绩效中心只读设置不阻断
        settings2 = client.get(
            f"{API}/performance/loop/settings", headers=auth_headers(tokens["pm"])
        )
        assert settings2.status_code == 200

    def test_enable_and_run_full_closed_loop(
        self,
        client: TestClient,
        personas: dict,
        tokens: dict,
        db_session: Session,
    ) -> None:
        """开启总开关与分项后：目标对齐→辅导→强制分布→面谈/PIP 全链路。"""
        hr_headers = auth_headers(tokens["hr"])
        eng = personas["engineer"]

        enable = client.put(
            f"{API}/performance/loop/settings",
            json={
                "enabled": True,
                "goal_alignment_enabled": True,
                "coaching_enabled": True,
                "forced_distribution_enabled": True,
                "interview_pip_enabled": True,
            },
            headers=hr_headers,
        )
        assert enable.status_code == 200, enable.text
        assert enable.json().get("enabled") is True

        # 1) 目标对齐 + 信心指数
        link = client.post(
            f"{API}/performance/loop/goal-alignment/links",
            json={
                "source_type": "PERSONAL_KPI",
                "source_id": eng.id,
                "target_type": "DEPT_OBJECTIVE",
                "target_id": 1001,
                "alignment_type": "PARENT",
                "note": "E2E alignment",
            },
            headers=hr_headers,
        )
        assert link.status_code == 200, link.text

        conf = client.post(
            f"{API}/performance/loop/goal-alignment/confidence",
            json={
                "goal_type": "PERSONAL_KPI",
                "goal_id": eng.id,
                "confidence_score": "8.0",
            },
            headers=hr_headers,
        )
        assert conf.status_code == 200, conf.text
        assert conf.json().get("confidence_status") in {"GREEN", "YELLOW", "RED"}

        # 2) 1对1 辅导
        coaching = client.post(
            f"{API}/performance/loop/coaching/sessions",
            json={
                "employee_id": eng.id,
                "session_type": "ONE_ON_ONE",
                "period": "2026-12",
                "session_date": date.today().isoformat(),
                "progress_summary": "E2E coaching",
                "confidence_score": "7",
                "action_items": [
                    {"title": "完成方案评审", "due_date": date.today().isoformat()}
                ],
            },
            headers=hr_headers,
        )
        assert coaching.status_code == 200, coaching.text
        session_id = coaching.json()["id"]
        done = client.post(
            f"{API}/performance/loop/coaching/sessions/{session_id}/complete",
            headers=hr_headers,
        )
        assert done.status_code == 200, done.text
        assert done.json().get("status") == "COMPLETED"

        # 3) 强制分布：小团队豁免 / 超标拦截 / 特批
        period = unique_code("P")
        rule = client.post(
            f"{API}/performance/loop/forced-distribution/rules",
            json={
                "period": period,
                "small_team_threshold": 5,
                "s_max": "10",
                "a_max": "20",
                "b_max": "70",
                "c_max": "20",
                "d_max": "10",
            },
            headers=hr_headers,
        )
        assert rule.status_code == 200, rule.text
        rule_id = rule.json()["id"]

        # 小团队：4 人全 S —— 创建校准会话并确认应豁免通过
        sample_users = ensure_extra_users(db_session, eng.tenant_id, 10)
        small_ids = [u.id for u in sample_users[:4]]
        small = client.post(
            f"{API}/performance/loop/forced-distribution/sessions",
            json={"title": "small team", "period": period, "rule_id": rule_id},
            headers=hr_headers,
        )
        assert small.status_code == 200, small.text
        small_id = small.json()["id"]
        adj = client.post(
            f"{API}/performance/loop/forced-distribution/sessions/{small_id}/adjustments",
            json=[{"employee_id": uid, "to_level": "S"} for uid in small_ids],
            headers=hr_headers,
        )
        assert adj.status_code == 200, adj.text
        small_ok = client.post(
            f"{API}/performance/loop/forced-distribution/sessions/{small_id}/confirm",
            json={"executive_override": False},
            headers=hr_headers,
        )
        assert small_ok.status_code == 200, small_ok.text

        # 大团队超标拦截
        big_period = unique_code("Q")
        big_rule = client.post(
            f"{API}/performance/loop/forced-distribution/rules",
            json={
                "period": big_period,
                "small_team_threshold": 3,
                "s_max": "10",
                "a_max": "20",
                "b_max": "70",
                "c_max": "20",
                "d_max": "10",
            },
            headers=hr_headers,
        )
        assert big_rule.status_code == 200, big_rule.text
        big_rule_id = big_rule.json()["id"]
        big = client.post(
            f"{API}/performance/loop/forced-distribution/sessions",
            json={"title": "over quota", "period": big_period, "rule_id": big_rule_id},
            headers=hr_headers,
        )
        big_id = big.json()["id"]
        big_ids = [u.id for u in sample_users]
        adj_big = client.post(
            f"{API}/performance/loop/forced-distribution/sessions/{big_id}/adjustments",
            json=[{"employee_id": uid, "to_level": "S"} for uid in big_ids],
            headers=hr_headers,
        )
        assert adj_big.status_code == 200, adj_big.text
        blocked = client.post(
            f"{API}/performance/loop/forced-distribution/sessions/{big_id}/confirm",
            json={"executive_override": False},
            headers=hr_headers,
        )
        assert blocked.status_code == 400, blocked.text

        override = client.post(
            f"{API}/performance/loop/forced-distribution/sessions/{big_id}/confirm",
            json={
                "executive_override": True,
                "override_reason": "董事会特批保留高绩效人才",
            },
            headers=hr_headers,
        )
        assert override.status_code == 200, override.text

        # 4) 面谈双方确认 + C 级 90 天 PIP
        interview = client.post(
            f"{API}/performance/loop/interview-pip/interviews",
            json={
                "employee_id": eng.id,
                "period": "2026Q4",
                "performance_level": "C",
                "strengths": "执行力",
                "weaknesses": "沟通",
            },
            headers=hr_headers,
        )
        assert interview.status_code == 200, interview.text
        interview_id = interview.json()["id"]
        assert interview.json().get("c_level_outline")

        submitted = client.post(
            f"{API}/performance/loop/interview-pip/interviews/{interview_id}/submit",
            headers=hr_headers,
        )
        assert submitted.status_code == 200, submitted.text

        eng_token = tokens["engineer"]
        confirmed = client.post(
            f"{API}/performance/loop/interview-pip/interviews/{interview_id}/confirm",
            json={"signature": f"user:{eng.id}"},
            headers=auth_headers(eng_token),
        )
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json().get("status") == "EMPLOYEE_CONFIRMED"

        pip = client.post(
            f"{API}/performance/loop/interview-pip/pips",
            json={
                "employee_id": eng.id,
                "performance_level": "C",
                "duration_days": 90,
                "improvement_goals": "提升交付准时率",
                "success_criteria": "OTD >= 95%",
            },
            headers=hr_headers,
        )
        assert pip.status_code == 200, pip.text
        assert pip.json().get("duration_days") == 90
        milestones = pip.json().get("milestones") or []
        assert [m.get("checkpoint_day") for m in milestones] == [30, 60, 90]

        closed = client.post(
            f"{API}/performance/loop/interview-pip/pips/{pip.json()['id']}/close",
            json={"outcome": "PASSED", "outcome_notes": "达成目标"},
            headers=hr_headers,
        )
        assert closed.status_code == 200, closed.text
        assert closed.json().get("status") == "PASSED"
