# -*- coding: utf-8 -*-
"""
Tests for number_generator utils
Covers: app/utils/number_generator.py
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

from app.utils.number_generator import (
    NumberGenerator,
    generate_calculation_code,
    generate_customer_code,
    generate_employee_code,
    generate_machine_code,
    generate_material_code,
    generate_monthly_no,
    generate_sequential_no,
)

FIXED_NOW = datetime(2025, 1, 20)


class _Col:
    """模拟 SQLAlchemy 列，支持 order_by(...desc())。"""

    def desc(self):
        return self

    def like(self, _pattern):
        return self


class MockModel:
    """测试用模型：提供编号字段与可选 tenant_id。"""

    ecn_no = _Col()
    code = _Col()
    lead_code = _Col()
    tenant_id = _Col()


def _db_with_first(first_value=None):
    """构造与当前查询链一致的 db mock。

    实际链路：db.query -> 可选 filter -> _safe_apply_like_filter -> order_by().first()
    filter 返回同一 query，保证 LIKE 过滤成功或降级后都能取到 first。
    """
    db = MagicMock()
    query = db.query.return_value
    query.filter.return_value = query
    query.order_by.return_value.first.return_value = first_value
    return db


def _record(**fields):
    rec = MagicMock()
    for key, value in fields.items():
        setattr(rec, key, value)
    return rec


class TestGenerateSequentialNo:
    """测试 generate_sequential_no 函数"""

    @patch("app.utils.number_generator.datetime")
    def test_basic_sequential_no_with_date(self, mock_dt):
        """测试带日期的基本顺序编号"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(None)

        result = generate_sequential_no(
            db,
            MockModel,
            "ecn_no",
            "ECN",
            date_format="%y%m%d",
            separator="-",
            seq_length=3,
            use_date=True,
        )

        assert result == "ECN-250120-001"

    def test_basic_sequential_no_without_date(self):
        """测试不带日期的顺序编号"""
        db = _db_with_first(None)

        result = generate_sequential_no(
            db, MockModel, "code", "PJ", use_date=False, separator="", seq_length=3
        )

        assert result == "PJ001"

    @patch("app.utils.number_generator.datetime")
    def test_sequential_no_with_existing_records(self, mock_dt):
        """测试存在记录时递增序号"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(_record(ecn_no="ECN-250120-010"))

        result = generate_sequential_no(
            db,
            MockModel,
            "ecn_no",
            "ECN",
            date_format="%y%m%d",
            separator="-",
            seq_length=3,
            use_date=True,
        )

        assert result == "ECN-250120-011"

    @patch("app.utils.number_generator.datetime")
    def test_sequential_no_invalid_format_handling(self, mock_dt):
        """测试无效格式时的处理"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(_record(ecn_no="ECN-invalid"))

        result = generate_sequential_no(
            db,
            MockModel,
            "ecn_no",
            "ECN",
            date_format="%y%m%d",
            separator="-",
            seq_length=3,
            use_date=True,
        )

        assert result == "ECN-250120-001"

    @patch("app.utils.number_generator.datetime")
    def test_sequential_no_without_separator(self, mock_dt):
        """测试不带分隔符的编号"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(None)

        result = generate_sequential_no(
            db, MockModel, "code", "PJ", use_date=True, separator="", seq_length=3
        )

        assert result == "PJ250120001"

    @patch("app.utils.number_generator.datetime")
    def test_sequential_no_increment_without_separator(self, mock_dt):
        """测试不带分隔符时从已有编号递增"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(_record(code="PJ250120010"))

        result = generate_sequential_no(
            db, MockModel, "code", "PJ", use_date=True, separator="", seq_length=3
        )

        assert result == "PJ250120011"

    def test_sequential_no_without_date_with_separator(self):
        """测试不带日期但带分隔符的编号"""
        db = _db_with_first(None)

        result = generate_sequential_no(
            db, MockModel, "code", "TASK", use_date=False, separator="-", seq_length=4
        )

        assert result == "TASK-0001"

    @patch("app.utils.number_generator.datetime")
    def test_sequential_no_with_tenant_id(self, mock_dt):
        """测试传入 tenant_id 时按租户过滤后生成编号"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(None)

        result = generate_sequential_no(
            db,
            MockModel,
            "ecn_no",
            "ECN",
            date_format="%y%m%d",
            separator="-",
            seq_length=3,
            use_date=True,
            tenant_id=7,
        )

        assert result == "ECN-250120-001"
        db.query.return_value.filter.assert_called()


class TestGenerateMonthlyNo:
    """测试 generate_monthly_no 函数"""

    @patch("app.utils.number_generator.datetime")
    def test_monthly_no_first_record(self, mock_dt):
        """测试月编号第一个记录"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(None)

        result = generate_monthly_no(db, MockModel, "lead_code", "L")

        assert result == "L2501-001"

    @patch("app.utils.number_generator.datetime")
    def test_monthly_no_with_existing(self, mock_dt):
        """测试月编号已有记录"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(_record(lead_code="L2501-015"))

        result = generate_monthly_no(db, MockModel, "lead_code", "L")

        assert result == "L2501-016"

    @patch("app.utils.number_generator.datetime")
    def test_monthly_no_invalid_format(self, mock_dt):
        """测试月编号遇到无效格式时回退到 001"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(_record(lead_code="L2501-invalid"))

        result = generate_monthly_no(db, MockModel, "lead_code", "L")

        assert result == "L2501-001"


class TestGenerateEmployeeCode:
    """测试 generate_employee_code 函数"""

    def test_generate_employee_code_first(self):
        """测试员工编号第一个记录"""
        db = _db_with_first(None)

        result = generate_employee_code(db)

        assert result == "EMP-00001"

    def test_generate_employee_code_with_existing(self):
        """测试员工编号已有记录"""
        db = _db_with_first(_record(employee_code="EMP-00050"))

        result = generate_employee_code(db)

        assert result == "EMP-00051"

    def test_generate_employee_code_invalid_format(self):
        """测试员工编号格式无效时回退到 00001"""
        db = _db_with_first(_record(employee_code="EMP"))

        result = generate_employee_code(db)

        assert result == "EMP-00001"


class TestGenerateCustomerCode:
    """测试 generate_customer_code 函数"""

    def test_generate_customer_code(self):
        """测试客户编号生成"""
        db = _db_with_first(None)

        result = generate_customer_code(db)

        assert result == "CUS-0000001"

    def test_generate_customer_code_with_existing(self):
        """测试客户编号已有记录时递增"""
        db = _db_with_first(_record(customer_code="CUS-0000099"))

        result = generate_customer_code(db)

        assert result == "CUS-0000100"

    def test_generate_customer_code_invalid_format(self):
        """测试客户编号格式无效时回退到 0000001"""
        db = _db_with_first(_record(customer_code="CUS"))

        result = generate_customer_code(db)

        assert result == "CUS-0000001"


class TestGenerateMaterialCode:
    """测试 generate_material_code 函数"""

    def test_generate_material_code(self):
        """测试物料编号生成"""
        db = _db_with_first(None)

        result = generate_material_code(db, category_code="ME-01-01")

        assert result == "MAT-ME-00001"

    def test_generate_material_code_default_category(self):
        """测试物料编号默认类别"""
        db = _db_with_first(None)

        result = generate_material_code(db)

        assert result == "MAT-OT-00001"

    def test_generate_material_code_with_existing(self):
        """测试物料编号已有记录时递增"""
        db = _db_with_first(_record(material_code="MAT-ME-00005"))

        result = generate_material_code(db, category_code="ME-01-01")

        assert result == "MAT-ME-00006"

    def test_generate_material_code_invalid_existing(self):
        """测试已有物料编号格式不匹配时回退到 00001"""
        db = _db_with_first(_record(material_code="MAT-EL-00009"))

        result = generate_material_code(db, category_code="ME-01-01")

        assert result == "MAT-ME-00001"


class TestGenerateMachineCode:
    """测试 generate_machine_code 函数"""

    def test_generate_machine_code(self):
        """测试机台编号生成"""
        db = _db_with_first(None)

        result = generate_machine_code(db, "PJ250708001")

        assert result == "PJ250708001-PN001"

    def test_generate_machine_code_with_existing(self):
        """测试机台编号已有记录"""
        db = _db_with_first(_record(machine_code="PJ250708001-PN099"))

        result = generate_machine_code(db, "PJ250708001")

        assert result == "PJ250708001-PN100"

    def test_generate_machine_code_invalid_format(self):
        """测试机台编号格式无效时回退到 PN001"""
        db = _db_with_first(_record(machine_code="PN099"))

        result = generate_machine_code(db, "PJ250708001")

        assert result == "PJ250708001-PN001"


class TestGenerateCalculationCode:
    """测试 generate_calculation_code 函数"""

    @patch("app.utils.number_generator.datetime")
    def test_generate_calculation_code(self, mock_dt):
        """测试计算编号生成"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(None)

        result = generate_calculation_code(db)

        assert result == "BC-250120-001"

    @patch("app.utils.number_generator.datetime")
    def test_generate_calculation_code_with_existing(self, mock_dt):
        """测试计算编号已有记录时递增"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(_record(calculation_code="BC-250120-005"))

        result = generate_calculation_code(db)

        assert result == "BC-250120-006"

    @patch("app.utils.number_generator.datetime")
    def test_generate_calculation_code_invalid_format(self, mock_dt):
        """测试计算编号格式无效时回退到 001"""
        mock_dt.now.return_value = FIXED_NOW
        db = _db_with_first(_record(calculation_code="BC-INVALID"))

        result = generate_calculation_code(db)

        assert result == "BC-250120-001"


class TestNumberGenerator:
    """测试 NumberGenerator 类的三个真实方法"""

    def setup_method(self):
        self.generator = NumberGenerator()

    def test_generate_project_number(self):
        """测试项目编号格式化"""
        result = self.generator.generate_project_number("PRJ", "20250120", 42)

        assert result == "PRJ-20250120-0042"

    def test_generate_unique_number(self):
        """测试基于时间戳的唯一编号"""
        result = self.generator.generate_unique_number("UNQ")

        assert result.startswith("UNQ-")
        parts = result.split("-")
        assert len(parts) == 3
        assert parts[1].isdigit()
        assert len(parts[2]) == 3

    def test_parse_project_number(self):
        """测试解析标准项目编号"""
        info = self.generator.parse_project_number("PRJ-20250120-0042")

        assert info == {"prefix": "PRJ", "date_str": "20250120", "sequence": 42}

    def test_parse_project_number_invalid(self):
        """测试无法按三段解析时返回原始前缀"""
        info = self.generator.parse_project_number("NODASH")

        assert info == {"prefix": "NODASH", "date_str": "", "sequence": 0}
