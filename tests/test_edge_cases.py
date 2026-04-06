"""
边界情况与性能测试

测试空医嘱列表、未知DRG代码、未定价项目、
LLM超时降级、批量并发等场景
"""

import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock
import sys

from src.engine.calculator import DualCalculator
from src.engine.drg_calculator import DRGCalculator, DEFAULT_DRG_WEIGHT
from src.engine.item_calculator import ItemCalculator
from src.data.models import CaseData, OrderItem
from src.data.drg_weight import DRGWeightReader
from src.data.price_catalog import PriceCatalogReader
from src.llm.explainer import LLMExplainer


@pytest.fixture
def drg_weights():
    """加载测试用DRG权重表"""
    data_path = Path(__file__).parent.parent / "data" / "drg_weights_sample.csv"
    return DRGWeightReader(data_path)


@pytest.fixture
def price_catalog():
    """加载测试用价格目录"""
    catalog_path = Path(__file__).parent.parent / "data" / "price_catalog_sample.csv"
    return PriceCatalogReader(catalog_path)


@pytest.fixture
def drg_calculator(drg_weights):
    """创建DRG计算器"""
    return DRGCalculator(drg_weights, drg_rate=12000.0)


@pytest.fixture
def item_calculator(price_catalog):
    """创建项目付费计算器"""
    return ItemCalculator(price_catalog)


@pytest.fixture
def dual_calculator(drg_calculator, item_calculator):
    """创建双模计算引擎"""
    return DualCalculator(drg_calculator, item_calculator, threshold=0.05)


class TestEmptyOrders:
    """空医嘱列表边界情况测试"""

    def test_empty_orders_raises_error(self, dual_calculator):
        """测试空医嘱列表应抛出ValueError"""
        case = CaseData(
            patient_id="P_EMPTY",
            drg_code="FR01",
            orders=[],
            inpatient_days=5
        )
        with pytest.raises(ValueError, match="医嘱列表为空"):
            dual_calculator.calculate(case)

    def test_empty_orders_error_message_contains_patient_id(self, dual_calculator):
        """测试空医嘱错误信息应包含患者ID"""
        case = CaseData(
            patient_id="P_TEST_001",
            drg_code="FR01",
            orders=[],
            inpatient_days=5
        )
        with pytest.raises(ValueError, match="P_TEST_001"):
            dual_calculator.calculate(case)


class TestUnknownDRGCode:
    """未知DRG代码边界情况测试"""

    def test_unknown_drg_uses_default_weight(self, drg_calculator):
        """测试未知DRG代码应使用默认权重并发出警告"""
        orders = [
            OrderItem(item_code="2001", item_name="血常规", quantity=1, unit_price=25.0),
        ]
        case = CaseData(
            patient_id="P_UNKNOWN_DRG",
            drg_code="UNKNOWN_CODE_XXX",  # 不存在的DRG代码
            orders=orders,
            inpatient_days=1
        )

        # 捕获stderr输出
        import io
        old_stderr = sys.stderr
        sys.stderr = io.StringIO()

        try:
            income = drg_calculator.calculate(case)
            stderr_output = sys.stderr.getvalue()
        finally:
            sys.stderr = old_stderr

        # 验证使用了默认权重
        expected_income = DEFAULT_DRG_WEIGHT * 12000.0
        assert income == expected_income
        # 验证发出了警告
        assert "WARNING" in stderr_output.upper() or "警告" in stderr_output

    def test_unknown_drg_with_info_includes_warning(self, drg_calculator):
        """测试calculate_with_info返回的详情中包含警告信息"""
        orders = [
            OrderItem(item_code="2001", item_name="血常规", quantity=1, unit_price=25.0),
        ]
        case = CaseData(
            patient_id="P_UNKNOWN_DRG_2",
            drg_code="INVALID_DRG_CODE",
            orders=orders,
            inpatient_days=1
        )

        info = drg_calculator.calculate_with_info(case)

        assert info['used_default_weight'] is True
        assert info['warning'] is not None
        assert "INVALID_DRG_CODE" in info['warning']
        assert DEFAULT_DRG_WEIGHT == info['weight']


class TestUnpricedItems:
    """未定价项目边界情况测试"""

    def test_unpriced_item_in_calculate(self, item_calculator):
        """测试计算时遇到未定价项目"""
        orders = [
            OrderItem(item_code="UNKNOWN_ITEM_XXX", item_name="未知项目", quantity=1, unit_price=0.0),
        ]
        case = CaseData(
            patient_id="P_UNPRICED",
            drg_code="FR01",
            orders=orders,
            inpatient_days=1
        )

        # 捕获stderr输出
        import io
        old_stderr = sys.stderr
        sys.stderr = io.StringIO()

        try:
            total = item_calculator.calculate(case)
            stderr_output = sys.stderr.getvalue()
        finally:
            sys.stderr = old_stderr

        # 未定价项目价格为0，总费用应为0
        assert total == 0.0
        # 验证发出了警告
        assert "警告" in stderr_output or "WARNING" in stderr_output.upper()

    def test_unpriced_item_in_breakdown(self, item_calculator):
        """测试calculate_with_breakdown正确追踪未定价项目"""
        orders = [
            OrderItem(item_code="UNKNOWN_ITEM_XXX", item_name="未知项目", quantity=2, unit_price=0.0),
            OrderItem(item_code="2001", item_name="血常规", quantity=1, unit_price=25.0),
        ]
        case = CaseData(
            patient_id="P_MIXED",
            drg_code="FR01",
            orders=orders,
            inpatient_days=1
        )

        breakdown = item_calculator.calculate_with_breakdown(case)

        # 验证未定价项目被追踪
        assert breakdown['has_unpriced'] is True
        assert len(breakdown['unpriced_items']) == 1
        assert breakdown['unpriced_items'][0]['item_code'] == "UNKNOWN_ITEM_XXX"
        # 验证总费用只包含定价项目
        assert breakdown['total'] == 25.0
        # 验证警告信息存在
        assert breakdown['warning'] is not None
        assert "未定价" in breakdown['warning']

    def test_all_unpriced_items(self, item_calculator):
        """测试所有项目都未定价的情况"""
        orders = [
            OrderItem(item_code="ITEM_A", item_name="项目A", quantity=1, unit_price=0.0),
            OrderItem(item_code="ITEM_B", item_name="项目B", quantity=2, unit_price=0.0),
        ]
        case = CaseData(
            patient_id="P_ALL_UNPRICED",
            drg_code="FR01",
            orders=orders,
            inpatient_days=1
        )

        breakdown = item_calculator.calculate_with_breakdown(case)

        assert breakdown['has_unpriced'] is True
        assert len(breakdown['unpriced_items']) == 2
        assert breakdown['total'] == 0.0


class TestNegativeDifference:
    """负差值边界情况测试"""

    def test_negative_difference_formatting(self, dual_calculator):
        """测试差值为负数时的输出格式"""
        orders = [
            OrderItem(item_code="5005", item_name="高价手术", quantity=1, unit_price=50000.0),
        ]
        case = CaseData(
            patient_id="P_NEGATIVE_DIFF",
            drg_code="MDCX",  # 低权重病种
            orders=orders,
            inpatient_days=1
        )

        result = dual_calculator.calculate(case)

        # 项目付费应该更高，所以差值为负
        assert result.difference < 0
        assert result.item_income > result.drg_income
        # 推荐应该是项目付费
        assert result.recommended_strategy == "项目付费"
        # 差值百分比应为负数
        assert result.difference_pct < 0


class TestLLMTimeout:
    """LLM超时降级测试"""

    def test_explainer_has_default_timeout(self):
        """测试LLM解释器有默认超时设置"""
        explainer = LLMExplainer(api_key="")
        assert explainer.timeout == LLMExplainer.LLM_TIMEOUT_SECONDS
        assert explainer.timeout == 30.0

    def test_explainer_custom_timeout(self):
        """测试LLM解释器支持自定义超时"""
        explainer = LLMExplainer(api_key="", timeout=60.0)
        assert explainer.timeout == 60.0

    def test_explainer_fallback_when_no_api_key(self):
        """测试无API Key时使用降级路径"""
        explainer = LLMExplainer(api_key="")

        orders = [
            OrderItem(item_code="2001", item_name="血常规", quantity=1, unit_price=25.0),
        ]
        case = CaseData(
            patient_id="P_FALLBACK",
            drg_code="FR01",
            orders=orders,
            inpatient_days=1
        )

        # 创建模拟 StrategyResult 对象（包含 drg_better 属性）
        class MockStrategyResult:
            def __init__(self):
                self.patient_id = 'P001'
                self.drg_code = 'FR01'
                self.drg_income = 15600.0
                self.item_income = 25.0
                self.difference = 15575.0
                self.difference_pct = 62300.0
                self.recommended_strategy = 'DRG结算'
                self.reason = 'DRG结算更划算'

            @property
            def drg_better(self):
                return self.drg_income >= self.item_income

        result = MockStrategyResult()

        explanation = explainer.explain(result)
        assert explanation is not None
        assert "DRG结算" in explanation or "结算策略" in explanation


class TestConcurrency:
    """并发处理测试"""

    def test_calculator_thread_safety(self, dual_calculator):
        """测试计算器在多线程环境下可以正常工作"""
        import threading
        from concurrent.futures import ThreadPoolExecutor

        orders = [
            OrderItem(item_code="2001", item_name="血常规", quantity=1, unit_price=25.0),
        ]

        def calculate_case(case_id):
            case = CaseData(
                patient_id=f"P_CONCURRENT_{case_id}",
                drg_code="FR01",
                orders=orders,
                inpatient_days=1
            )
            return dual_calculator.calculate(case)

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(calculate_case, i) for i in range(10)]
            results = [f.result() for f in futures]

        assert len(results) == 10
        # 所有结果应该都是相同的（因为输入相同）
        for r in results:
            assert r.drg_income == 15600.0
            assert r.item_income == 25.0


class TestEdgeCaseSummary:
    """边界情况汇总验证"""

    def test_all_edge_cases_do_not_crash(self, dual_calculator, drg_calculator, item_calculator):
        """测试所有边界情况都不会导致程序崩溃"""
        # 空医嘱 - 应该抛异常
        empty_case = CaseData(
            patient_id="P_EMPTY_ASSERT",
            drg_code="FR01",
            orders=[],
            inpatient_days=1
        )
        with pytest.raises(ValueError):
            dual_calculator.calculate(empty_case)

        # 未知DRG - 应该使用默认权重
        unknown_drg_case = CaseData(
            patient_id="P_UNKNOWN_ASSERT",
            drg_code="DEFINITELY_NOT_EXIST",
            orders=[OrderItem(item_code="2001", item_name="x", quantity=1, unit_price=25.0)],
            inpatient_days=1
        )
        income = drg_calculator.calculate(unknown_drg_case)
        assert income == DEFAULT_DRG_WEIGHT * 12000.0

        # 未定价项目 - 应该警告
        unpriced_case = CaseData(
            patient_id="P_UNPRICED_ASSERT",
            drg_code="FR01",
            orders=[OrderItem(item_code="NOT_EXIST", item_name="x", quantity=1, unit_price=0.0)],
            inpatient_days=1
        )
        import io
        old_stderr = sys.stderr
        sys.stderr = io.StringIO()
        try:
            item_calculator.calculate(unpriced_case)
            output = sys.stderr.getvalue()
        finally:
            sys.stderr = old_stderr
        assert "警告" in output or "WARNING" in output.upper()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])