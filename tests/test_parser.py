"""
医嘱数据解析器单元测试
"""

import json
import csv
import tempfile
from pathlib import Path

import pytest

from src.data.parser import (
    parse_case_from_csv,
    parse_case_from_json,
    parse_case,
    ParserError,
)
from src.data.models import CaseData, OrderItem


class TestParseCaseFromJson:
    """JSON 解析测试"""

    def test_parse_valid_json(self, tmp_path):
        """测试解析有效的 JSON 文件"""
        data = {
            "patient_id": "P001",
            "drg_code": "FR01",
            "inpatient_days": 5,
            "orders": [
                {"item_code": "2001", "item_name": "血常规检查", "quantity": 2, "unit_price": 25.0},
                {"item_code": "2004", "item_name": "肝功能检查", "quantity": 1, "unit_price": 80.0}
            ]
        }

        json_file = tmp_path / "case.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        case = parse_case_from_json(json_file)

        assert case.patient_id == "P001"
        assert case.drg_code == "FR01"
        assert case.inpatient_days == 5
        assert len(case.orders) == 2
        assert case.total_item_income == 130.0

    def test_parse_json_missing_required_fields(self, tmp_path):
        """测试 JSON 缺少必填字段"""
        data = {
            "patient_id": "P001"
            # 缺少 drg_code
        }

        json_file = tmp_path / "case.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        with pytest.raises(ParserError, match="缺少必填字段"):
            parse_case_from_json(json_file)

    def test_parse_json_file_not_found(self):
        """测试 JSON 文件不存在"""
        with pytest.raises(ParserError, match="文件不存在"):
            parse_case_from_json("/nonexistent/path.json")

    def test_parse_json_invalid_format(self, tmp_path):
        """测试 JSON 格式错误"""
        json_file = tmp_path / "case.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            f.write("{ invalid json }")

        with pytest.raises(ParserError, match="JSON 解析失败"):
            parse_case_from_json(json_file)

    def test_parse_json_invalid_order(self, tmp_path):
        """测试 JSON 中医嘱数据无效"""
        data = {
            "patient_id": "P001",
            "drg_code": "FR01",
            "orders": [
                {"item_code": "2001"}  # 缺少必填字段
            ]
        }

        json_file = tmp_path / "case.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        with pytest.raises(ParserError, match="医嘱缺少必填字段"):
            parse_case_from_json(json_file)


class TestParseCaseFromCsv:
    """CSV 解析测试"""

    def test_parse_valid_csv(self, tmp_path):
        """测试解析有效的 CSV 文件"""
        csv_content = """patient_id,drg_code,inpatient_days,orders_json
P001,FR01,5,"[{""item_code"": ""2001"", ""item_name"": ""血常规检查"", ""quantity"": 2, ""unit_price"": 25.0}]"
"""

        csv_file = tmp_path / "case.csv"
        with open(csv_file, 'w', encoding='utf-8') as f:
            f.write(csv_content)

        case = parse_case_from_csv(csv_file)

        assert case.patient_id == "P001"
        assert case.drg_code == "FR01"
        assert case.inpatient_days == 5
        assert len(case.orders) == 1
        assert case.orders[0].item_code == "2001"

    def test_parse_csv_missing_required_fields(self, tmp_path):
        """测试 CSV 缺少必填字段"""
        csv_content = """patient_id,drg_code
P001,
"""

        csv_file = tmp_path / "case.csv"
        with open(csv_file, 'w', encoding='utf-8') as f:
            f.write(csv_content)

        with pytest.raises(ParserError, match="缺少必填字段"):
            parse_case_from_csv(csv_file)

    def test_parse_csv_file_not_found(self):
        """测试 CSV 文件不存在"""
        with pytest.raises(ParserError, match="文件不存在"):
            parse_case_from_csv("/nonexistent/path.csv")

    def test_parse_csv_empty_file(self, tmp_path):
        """测试空 CSV 文件"""
        csv_file = tmp_path / "case.csv"
        csv_file.write_text("patient_id,drg_code\n", encoding='utf-8')

        with pytest.raises(ParserError, match="CSV 文件为空"):
            parse_case_from_csv(csv_file)

    def test_parse_csv_invalid_inpatient_days(self, tmp_path):
        """测试 CSV 中 inpatient_days 无效"""
        csv_content = """patient_id,drg_code,inpatient_days
P001,FR01,abc
"""

        csv_file = tmp_path / "case.csv"
        with open(csv_file, 'w', encoding='utf-8') as f:
            f.write(csv_content)

        with pytest.raises(ParserError, match="inpatient_days 必须是整数"):
            parse_case_from_csv(csv_file)


class TestParseCase:
    """通用解析入口测试"""

    def test_parse_from_dict(self):
        """测试从字典解析"""
        data = {
            "patient_id": "P001",
            "drg_code": "FR01",
            "orders": [
                {"item_code": "2001", "item_name": "血常规检查", "quantity": 1, "unit_price": 25.0}
            ]
        }

        case = parse_case(data)
        assert case.patient_id == "P001"
        assert case.drg_code == "FR01"

    def test_parse_auto_detect_format_by_extension(self, tmp_path):
        """测试根据文件扩展名自动判断格式"""
        data = {"patient_id": "P001", "drg_code": "FR01", "orders": []}

        # JSON 文件
        json_file = tmp_path / "case.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        case = parse_case(json_file)
        assert case.patient_id == "P001"

        # CSV 文件
        csv_file = tmp_path / "case.csv"
        with open(csv_file, 'w', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['patient_id', 'drg_code', 'inpatient_days', 'orders_json'])
            writer.writeheader()
            writer.writerow({'patient_id': 'P001', 'drg_code': 'FR01', 'inpatient_days': '1', 'orders_json': '[]'})

        case = parse_case(csv_file)
        assert case.patient_id == "P001"

    def test_parse_explicit_format(self, tmp_path):
        """测试显式指定格式"""
        data = {"patient_id": "P001", "drg_code": "FR01", "orders": []}

        json_file = tmp_path / "case.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        # 强制按 CSV 解析会失败
        with pytest.raises(ParserError):
            parse_case(json_file, format='csv')


class TestOrderItemTotalPrice:
    """医嘱项目总价计算测试"""

    def test_order_item_total_price(self):
        """测试单个医嘱总价计算"""
        order = OrderItem(
            item_code="2001",
            item_name="血常规检查",
            quantity=3,
            unit_price=25.0
        )
        assert order.total_price == 75.0


class TestCaseDataTotalIncome:
    """病例数据总收入计算测试"""

    def test_case_data_total_item_income(self):
        """测试病例项目付费总收入"""
        case = CaseData(
            patient_id="P001",
            drg_code="FR01",
            inpatient_days=5,
            orders=[
                OrderItem(item_code="2001", item_name="血常规", quantity=2, unit_price=25.0),
                OrderItem(item_code="2004", item_name="肝功能", quantity=1, unit_price=80.0),
            ]
        )
        assert case.total_item_income == 130.0

    def test_case_data_empty_orders(self):
        """测试空医嘱列表"""
        case = CaseData(
            patient_id="P001",
            drg_code="FR01",
            inpatient_days=1,
            orders=[]
        )
        assert case.total_item_income == 0.0
        assert case.get_order_count() == 0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
