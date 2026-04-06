"""
策略对比引擎单元测试
"""

import pytest
from src.engine.comparison import ComparisonEngine
from src.data.models import ComparisonResult


class TestComparisonEngine:
    """ComparisonEngine 单元测试"""

    def test_compare_drg_better(self):
        """测试 DRG 结算更优的情况"""
        engine = ComparisonEngine(threshold=0.05)
        result = engine.compare(15000, 12000)

        assert isinstance(result, ComparisonResult)
        assert result.drg_income == 15000
        assert result.item_income == 12000
        assert result.difference == 3000
        assert result.diff_pct == 25.0
        assert result.recommended == "DRG结算"
        assert "多获得" in result.reason
        assert "DRG 结算" in result.reason

    def test_compare_item_better(self):
        """测试项目付费更优的情况"""
        engine = ComparisonEngine(threshold=0.05)
        result = engine.compare(10000, 14000)

        assert isinstance(result, ComparisonResult)
        assert result.difference == -4000
        assert result.diff_pct == -28.57
        assert result.recommended == "项目付费"
        assert "多获得" in result.reason
        assert "项目付费" in result.reason

    def test_compare_threshold_recommends_drg(self):
        """测试差异小于阈值时推荐 DRG（稳定性优先）"""
        engine = ComparisonEngine(threshold=0.05)
        # 差异率 = 4% < 5%，应推荐 DRG
        result = engine.compare(10400, 10000)

        assert result.diff_pct == 4.0
        assert result.recommended == "DRG结算"
        assert "稳定性" in result.reason

    def test_compare_equal_incomes(self):
        """测试两种方式收入相等的情况"""
        engine = ComparisonEngine(threshold=0.05)
        result = engine.compare(10000, 10000)

        assert result.difference == 0
        assert result.diff_pct == 0.0
        assert result.recommended == "DRG结算"
        assert "差异率仅 0.0%" in result.reason

    def test_compare_zero_item_income(self):
        """测试项目付费收入为 0 的情况"""
        engine = ComparisonEngine(threshold=0.05)
        result = engine.compare(10000, 0)

        assert result.diff_pct == 100.0
        assert result.recommended == "DRG结算"

    def test_compare_custom_threshold(self):
        """测试自定义阈值"""
        engine = ComparisonEngine(threshold=0.10)  # 10% 阈值
        # 差异率 = 8% < 10%，应推荐 DRG
        result = engine.compare(10800, 10000)

        assert result.diff_pct == 8.0
        assert result.recommended == "DRG结算"
        assert "10%" in result.reason

    def test_compare_with_drg_code(self):
        """测试带 DRG 代码的对比"""
        engine = ComparisonEngine(threshold=0.05)
        result = engine.compare(15000, 12000, drg_code="RU35")

        assert "RU35" in result.reason

    def test_compare_multiple(self):
        """测试批量对比"""
        engine = ComparisonEngine(threshold=0.05)
        results = [
            {"drg_income": 15000, "item_income": 12000},
            {"drg_income": 10000, "item_income": 14000},
            {"drg_income": 10500, "item_income": 10000},
        ]

        summary = engine.compare_multiple(results)

        assert summary["total"] == 3
        assert summary["recommended_drg"] == 2  # 前两个推荐 DRG
        assert summary["recommended_item"] == 1
        assert "avg_difference" in summary
        assert "total_difference" in summary

    def test_compare_multiple_empty(self):
        """测试空批量对比"""
        engine = ComparisonEngine(threshold=0.05)
        summary = engine.compare_multiple([])

        assert summary["total"] == 0
        assert summary["recommended_drg"] == 0
        assert summary["recommended_item"] == 0

    def test_format_comparison_table(self):
        """测试格式化表格输出"""
        engine = ComparisonEngine(threshold=0.05)
        comparisons = [
            engine.compare(15000, 12000),
            engine.compare(10000, 14000),
        ]

        table = engine.format_comparison_table(comparisons)

        assert "DRG结算收入" in table
        assert "项目付费收入" in table
        assert "15,000.00" in table
        assert "12,000.00" in table

    def test_format_comparison_table_empty(self):
        """测试空表格格式化"""
        engine = ComparisonEngine(threshold=0.05)
        table = engine.format_comparison_table([])
        assert table == "无对比数据"

    def test_invalid_threshold(self):
        """测试无效阈值"""
        with pytest.raises(ValueError):
            ComparisonEngine(threshold=-0.1)

        with pytest.raises(ValueError):
            ComparisonEngine(threshold=1.5)

    def test_set_threshold(self):
        """测试设置阈值"""
        engine = ComparisonEngine(threshold=0.05)
        assert engine.get_threshold() == 0.05

        engine.set_threshold(0.10)
        assert engine.get_threshold() == 0.10

        with pytest.raises(ValueError):
            engine.set_threshold(-0.1)

    def test_threshold_boundary(self):
        """测试阈值边界情况"""
        engine = ComparisonEngine(threshold=0.05)

        # 差异率正好 5%，DRG 收入更高(10500>10000)，应推荐 DRG
        # diff_pct = (10500-10000)/10000*100 = 5%, abs(5) < 5 is False, so it goes to second branch
        result = engine.compare(10500, 10000)
        assert result.recommended == "DRG结算"
        assert "5.0%" in result.reason

        # 差异率正好 -5%，项目付费更高，应推荐项目付费
        # diff_pct = (9500-10000)/10000*100 = -5%, abs(-5) < 5 is False, so it goes to second branch
        result2 = engine.compare(9500, 10000)
        assert result2.recommended == "项目付费"

    def test_large_difference(self):
        """测试大额差异"""
        engine = ComparisonEngine(threshold=0.05)
        result = engine.compare(50000, 20000)

        assert result.difference == 30000
        assert result.diff_pct == 150.0
        assert result.recommended == "DRG结算"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])