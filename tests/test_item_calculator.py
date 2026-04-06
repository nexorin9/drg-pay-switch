"""
项目付费计算器单元测试
"""

import pytest
import sys
from pathlib import Path

# 添加项目根目录到 path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.data.models import CaseData, OrderItem
from src.data.price_catalog import PriceCatalogReader
from src.engine.item_calculator import ItemCalculator, calculate_item_income


@pytest.fixture
def price_catalog():
    """加载测试用价格目录"""
    catalog_path = project_root / "data" / "price_catalog_sample.csv"
    return PriceCatalogReader(catalog_path)


@pytest.fixture
def sample_case():
    """创建测试用病例数据"""
    orders = [
        OrderItem(item_code="2001", item_name="血常规检查", quantity=3, unit_price=25.0),
        OrderItem(item_code="3001", item_name="心电图检查", quantity=1, unit_price=30.0),
        OrderItem(item_code="5001", item_name="阑尾切除术", quantity=1, unit_price=1200.0),
        OrderItem(item_code="7001", item_name="一次性注射器", quantity=5, unit_price=1.5),
    ]
    return CaseData(
        patient_id="P001",
        drg_code="GB29",
        orders=orders,
        inpatient_days=5
    )


class TestItemCalculator:
    """ItemCalculator 单元测试"""

    def test_calculate_basic(self, price_catalog, sample_case):
        """测试基本计算功能"""
        calculator = ItemCalculator(price_catalog)
        result = calculator.calculate(sample_case)

        # 血常规: 3 * 25 = 75
        # 心电图: 1 * 30 = 30
        # 阑尾切除术: 1 * 1200 = 1200
        # 一次性注射器: 5 * 1.5 = 7.5
        expected = 75 + 30 + 1200 + 7.5
        assert result == expected

    def test_calculate_with_catalog_prices(self, price_catalog):
        """测试使用价格目录中的价格计算"""
        # 医嘱不提供单价，从目录查询
        orders = [
            OrderItem(item_code="2001", item_name="血常规检查", quantity=1, unit_price=0),
        ]
        case = CaseData(
            patient_id="P002",
            drg_code="GB29",
            orders=orders,
            inpatient_days=1
        )
        calculator = ItemCalculator(price_catalog)
        result = calculator.calculate(case)

        # 2001 血常规检查: 1 * 25 = 25
        assert result == 25.0

    def test_calculate_with_mixed_prices(self, price_catalog):
        """测试混合使用医嘱单价和目录价格"""
        orders = [
            OrderItem(item_code="2001", item_name="血常规检查", quantity=2, unit_price=30.0),  # 使用医嘱单价
            OrderItem(item_code="3001", item_name="心电图检查", quantity=1, unit_price=0),   # 使用目录价格
        ]
        case = CaseData(
            patient_id="P003",
            drg_code="GB29",
            orders=orders,
            inpatient_days=1
        )
        calculator = ItemCalculator(price_catalog)
        result = calculator.calculate(case)

        # 2 * 30 + 1 * 30 = 90
        assert result == 90.0

    def test_calculate_with_unpriced_item(self, price_catalog):
        """测试包含无法定价项目的情况"""
        orders = [
            OrderItem(item_code="2001", item_name="血常规检查", quantity=1, unit_price=25.0),
            OrderItem(item_code="XXXX", item_name="未知项目", quantity=1, unit_price=0),
        ]
        case = CaseData(
            patient_id="P004",
            drg_code="GB29",
            orders=orders,
            inpatient_days=1
        )
        calculator = ItemCalculator(price_catalog)
        result = calculator.calculate(case)

        # 只有血常规被计入: 1 * 25 = 25
        assert result == 25.0

    def test_calculate_empty_orders(self, price_catalog):
        """测试空医嘱列表"""
        case = CaseData(
            patient_id="P005",
            drg_code="GB29",
            orders=[],
            inpatient_days=1
        )
        calculator = ItemCalculator(price_catalog)
        result = calculator.calculate(case)

        assert result == 0.0

    def test_calculate_with_breakdown(self, price_catalog, sample_case):
        """测试带明细的计算"""
        calculator = ItemCalculator(price_catalog)
        breakdown = calculator.calculate_with_breakdown(sample_case)

        assert breakdown['patient_id'] == "P001"
        assert breakdown['drg_code'] == "GB29"
        assert breakdown['inpatient_days'] == 5
        assert len(breakdown['items']) == 4
        assert breakdown['total'] == 1312.5

    def test_category_summary(self, price_catalog):
        """测试按类别统计收入"""
        orders = [
            OrderItem(item_code="2001", item_name="血常规检查", quantity=2, unit_price=25.0),  # 检验
            OrderItem(item_code="3001", item_name="心电图检查", quantity=1, unit_price=30.0),   # 检查
            OrderItem(item_code="5001", item_name="阑尾切除术", quantity=1, unit_price=1200.0), # 手术
        ]
        case = CaseData(
            patient_id="P006",
            drg_code="GB29",
            orders=orders,
            inpatient_days=1
        )
        calculator = ItemCalculator(price_catalog)
        breakdown = calculator.calculate_with_breakdown(case)

        assert breakdown['category_summary']['检验'] == 50.0
        assert breakdown['category_summary']['检查'] == 30.0
        assert breakdown['category_summary']['手术'] == 1200.0

    def test_validate_orders(self, price_catalog):
        """测试医嘱验证功能"""
        orders = [
            OrderItem(item_code="2001", item_name="血常规检查", quantity=1, unit_price=25.0),
            OrderItem(item_code="XXXX", item_name="未知项目", quantity=1, unit_price=0),
        ]
        case = CaseData(
            patient_id="P007",
            drg_code="GB29",
            orders=orders,
            inpatient_days=1
        )
        calculator = ItemCalculator(price_catalog)
        unpriced = calculator.validate_orders(case)

        assert len(unpriced) == 1
        assert unpriced[0]['item_code'] == "XXXX"

    def test_convenience_function(self, price_catalog, sample_case):
        """测试便捷函数"""
        result = calculate_item_income(sample_case, price_catalog)
        assert result == 1312.5

    def test_decimal_rounding(self, price_catalog):
        """测试小数舍入"""
        orders = [
            OrderItem(item_code="2001", item_name="血常规检查", quantity=3, unit_price=25.0),
        ]
        case = CaseData(
            patient_id="P008",
            drg_code="GB29",
            orders=orders,
            inpatient_days=1
        )
        calculator = ItemCalculator(price_catalog)
        result = calculator.calculate(case)

        assert result == 75.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])