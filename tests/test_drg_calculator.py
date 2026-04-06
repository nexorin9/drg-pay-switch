"""
DRG结算计算器单元测试
"""

import pytest
from pathlib import Path

from src.engine.drg_calculator import DRGCalculator, calculate_drg_income
from src.data.models import CaseData, OrderItem
from src.data.drg_weight import DRGWeightReader


class TestDRGCalculator:
    """DRG计算器测试"""

    @pytest.fixture
    def drg_weights(self):
        """加载测试用DRG权重表"""
        # 使用项目自带的示例数据
        data_path = Path(__file__).parent.parent / "data" / "drg_weights_sample.csv"
        return DRGWeightReader(data_path)

    @pytest.fixture
    def case_data(self):
        """测试用病例数据"""
        return CaseData(
            patient_id="P001",
            drg_code="FR01",
            inpatient_days=5,
            orders=[
                OrderItem(item_code="2001", item_name="血常规", quantity=2, unit_price=25.0),
                OrderItem(item_code="2004", item_name="肝功能", quantity=1, unit_price=80.0),
            ]
        )

    def test_basic_calculation(self, drg_weights, case_data):
        """测试基本DRG结算计算"""
        calculator = DRGCalculator(drg_weights, drg_rate=10000.0)
        # FR01权重为1.30，费率10000，CMI=1.0
        # income = 1.30 * 10000 * 1.0 = 13000
        income = calculator.calculate(case_data)
        assert income == 13000.0

    def test_calculation_with_cmi(self, drg_weights, case_data):
        """测试带CMI校正系数的计算"""
        calculator = DRGCalculator(drg_weights, drg_rate=10000.0, adjustment_factor=1.2)
        # income = 1.30 * 10000 * 1.2 = 15600
        income = calculator.calculate(case_data)
        assert income == 15600.0

    def test_calculation_different_drg(self, drg_weights):
        """测试不同DRG代码的计算"""
        case = CaseData(
            patient_id="P002",
            drg_code="FR13",  # 冠脉搭桥术，权重2.50
            inpatient_days=10,
            orders=[]
        )
        calculator = DRGCalculator(drg_weights, drg_rate=12000.0)
        # income = 2.50 * 12000 * 1.0 = 30000
        income = calculator.calculate(case)
        assert income == 30000.0

    def test_unknown_drg_code(self, drg_weights):
        """测试未知DRG代码 - 现在使用默认权重"""
        case = CaseData(
            patient_id="P999",
            drg_code="UNKNOWN",
            inpatient_days=1,
            orders=[OrderItem(item_code="2001", item_name="血常规", quantity=1, unit_price=25.0)]
        )
        calculator = DRGCalculator(drg_weights, drg_rate=10000.0)
        # 现在未知DRG代码会使用默认权重（1.0），不再抛出异常
        income = calculator.calculate(case)
        assert income == 10000.0  # 默认权重 1.0 * 10000 = 10000

    def test_calculate_with_info(self, drg_weights, case_data):
        """测试带详细信息的计算"""
        calculator = DRGCalculator(drg_weights, drg_rate=10000.0)
        info = calculator.calculate_with_info(case_data)

        assert info['patient_id'] == "P001"
        assert info['drg_code'] == "FR01"
        assert info['drg_name'] == "阑尾切除术"
        assert info['weight'] == 1.30
        assert info['drg_rate'] == 10000.0
        assert info['adjustment_factor'] == 1.0
        assert info['drg_income'] == 13000.0
        assert info['inpatient_days'] == 5

    def test_get_cmi(self, drg_weights):
        """测试获取CMI系数"""
        calculator = DRGCalculator(drg_weights, drg_rate=10000.0, adjustment_factor=1.5)
        assert calculator.get_cmi() == 1.5

    def test_set_cmi(self, drg_weights):
        """测试设置CMI系数"""
        calculator = DRGCalculator(drg_weights, drg_rate=10000.0)
        calculator.set_cmi(1.3)
        assert calculator.get_cmi() == 1.3

        # 验证新的CMI生效
        case = CaseData(
            patient_id="P001",
            drg_code="FR01",
            inpatient_days=1,
            orders=[]
        )
        income = calculator.calculate(case)
        # income = 1.30 * 10000 * 1.3 = 16900
        assert income == 16900.0

    def test_set_invalid_cmi(self, drg_weights):
        """测试设置无效CMI系数"""
        calculator = DRGCalculator(drg_weights, drg_rate=10000.0)
        with pytest.raises(ValueError, match="CMI校正系数必须大于0"):
            calculator.set_cmi(-0.5)
        with pytest.raises(ValueError, match="CMI校正系数必须大于0"):
            calculator.set_cmi(0)


class TestCalculateDrgIncomeFunction:
    """便捷函数测试"""

    def test_calculate_drg_income_convenience_function(self):
        """测试便捷函数"""
        data_path = Path(__file__).parent.parent / "data" / "drg_weights_sample.csv"
        drg_weights = DRGWeightReader(data_path)

        case = CaseData(
            patient_id="P001",
            drg_code="FR01",
            inpatient_days=1,
            orders=[]
        )

        income = calculate_drg_income(case, drg_weights, drg_rate=12000.0)
        # income = 1.30 * 12000 * 1.0 = 15600
        assert income == 15600.0

    def test_calculate_drg_income_with_cmi(self):
        """测试带CMI的便捷函数"""
        data_path = Path(__file__).parent.parent / "data" / "drg_weights_sample.csv"
        drg_weights = DRGWeightReader(data_path)

        case = CaseData(
            patient_id="P001",
            drg_code="FR01",
            inpatient_days=1,
            orders=[]
        )

        income = calculate_drg_income(
            case, drg_weights, drg_rate=12000.0, adjustment_factor=0.9
        )
        # income = 1.30 * 12000 * 0.9 = 14040
        assert income == 14040.0


class TestRounding:
    """精度测试"""

    def test_income_rounding(self):
        """测试收入四舍五入到两位小数"""
        data_path = Path(__file__).parent.parent / "data" / "drg_weights_sample.csv"
        drg_weights = DRGWeightReader(data_path)

        case = CaseData(
            patient_id="P001",
            drg_code="MDCZ",  # 权重2.00
            inpatient_days=1,
            orders=[]
        )

        calculator = DRGCalculator(drg_weights, drg_rate=9999.0)
        income = calculator.calculate(case)
        # income = 2.00 * 9999 * 1.0 = 19998.0
        assert income == 19998.0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])