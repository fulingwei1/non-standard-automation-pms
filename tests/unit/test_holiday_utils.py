# -*- coding: utf-8 -*-
"""假日与拼音工具单元测试"""

from datetime import date
from unittest.mock import MagicMock

from app.utils.holiday_utils import (
    get_holiday_name,
    get_work_type,
    is_holiday,
    is_workday_adjustment,
)
from app.utils.pinyin_utils import (
    batch_generate_pinyin_for_employees,
    generate_initial_password,
    name_to_pinyin,
    name_to_pinyin_initials,
)


class TestIsHoliday:
    """测试是否为节假日"""

    def test_spring_festival_2025(self):
        assert is_holiday(date(2025, 1, 29)) is True

    def test_qingming_festival_2025(self):
        assert is_holiday(date(2025, 4, 4)) is True

    def test_labor_day_2025(self):
        assert is_holiday(date(2025, 5, 1)) is True

    def test_dragon_boat_festival_2025(self):
        assert is_holiday(date(2025, 5, 31)) is True

    def test_national_day_2025(self):
        assert is_holiday(date(2025, 10, 1)) is True

    def test_regular_workday(self):
        assert is_holiday(date(2025, 3, 10)) is False

    def test_weekend(self):
        assert is_holiday(date(2025, 3, 8)) is False


class TestGetHolidayName:
    """测试获取节假日名称"""

    def test_spring_festival_name(self):
        assert get_holiday_name(date(2025, 1, 29)) == "春节"

    def test_new_year_day_name(self):
        assert get_holiday_name(date(2025, 1, 1)) == "元旦"

    def test_qingming_festival_name(self):
        assert get_holiday_name(date(2025, 4, 4)) == "清明节"

    def test_labor_day_name(self):
        assert get_holiday_name(date(2025, 5, 1)) == "劳动节"

    def test_dragon_boat_festival_name(self):
        assert get_holiday_name(date(2025, 5, 31)) == "端午节"

    def test_national_day_name(self):
        assert get_holiday_name(date(2025, 10, 1)) == "国庆节"

    def test_non_holiday(self):
        assert get_holiday_name(date(2025, 3, 10)) is None


class TestGetWorkType:
    """测试获取工作类型"""

    def test_holiday_type(self):
        assert get_work_type(date(2025, 1, 1)) == "HOLIDAY"

    def test_weekend_type(self):
        assert get_work_type(date(2025, 3, 8)) == "WEEKEND"

    def test_regular_workday_type(self):
        assert get_work_type(date(2025, 3, 10)) == "NORMAL"


class TestIsWorkdayAdjustment:
    """测试是否为调休工作日"""

    def test_spring_festival_adjustment_2025(self):
        assert is_workday_adjustment(date(2025, 1, 26)) is True

    def test_labor_day_adjustment_2025(self):
        assert is_workday_adjustment(date(2025, 4, 27)) is True

    def test_national_day_adjustment_2025(self):
        assert is_workday_adjustment(date(2025, 10, 11)) is True

    def test_non_adjustment(self):
        assert is_workday_adjustment(date(2025, 3, 10)) is False

    def test_saturday(self):
        assert is_workday_adjustment(date(2025, 3, 8)) is False


class TestNameToPinyin:
    """测试姓名转拼音"""

    def test_chinese_name(self):
        assert name_to_pinyin("张三") == "zhangsan"

    def test_chinese_name_multi_char(self):
        result = name_to_pinyin("李四光")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_empty_name(self):
        assert name_to_pinyin("") == ""

    def test_english_name(self):
        result = name_to_pinyin("Alice")
        assert isinstance(result, str)


class TestNameToPinyinInitials:
    """测试姓名转拼音首字母"""

    def test_chinese_name_initials(self):
        assert name_to_pinyin_initials("王五") == "WW"

    def test_empty_name_initials(self):
        assert name_to_pinyin_initials("") == ""


class TestGenerateInitialPassword:
    """测试生成初始密码"""

    def test_password_meets_strength_rules(self):
        result = generate_initial_password()
        assert len(result) >= 12
        assert any(c.isupper() for c in result)
        assert any(c.islower() for c in result)
        assert any(c.isdigit() for c in result)

    def test_multiple_passwords_unique(self):
        passwords = {generate_initial_password() for _ in range(5)}
        assert len(passwords) == 5


class TestBatchGeneratePinyinForEmployees:
    """测试批量生成拼音"""

    def test_updates_employees(self):
        mock_emp = MagicMock()
        mock_emp.name = "张三"
        mock_emp.pinyin_name = None

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = [mock_emp]

        result = batch_generate_pinyin_for_employees(mock_db)

        assert result == 1
        assert mock_emp.pinyin_name == "zhangsan"
        mock_db.commit.assert_called_once()

    def test_empty_employees(self):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []

        result = batch_generate_pinyin_for_employees(mock_db)

        assert result == 0
        mock_db.commit.assert_not_called()
