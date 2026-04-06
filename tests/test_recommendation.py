"""
推荐生成器单元测试
"""

import pytest
import sys
import os

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from src.engine.recommendation import RecommendationEngine
from src.data.models import RecommendationResult


class TestRecommendationEngine:
    """推荐引擎测试类"""

    def setup_method(self):
        """每个测试方法前创建新的引擎实例"""
        self.engine = RecommendationEngine(threshold=0.05, high_confidence_threshold=0.15)

    def test_threshold_validation(self):
        """测试阈值参数验证"""
        with pytest.raises(ValueError):
            RecommendationEngine(threshold=-0.1)

        with pytest.raises(ValueError):
            RecommendationEngine(threshold=1.5)

        with pytest.raises(ValueError):
            RecommendationEngine(high_confidence_threshold=-0.1)

        with pytest.raises(ValueError):
            RecommendationEngine(threshold=0.1, high_confidence_threshold=0.05)

    def test_small_difference_recommends_drg(self):
        """差异很小时推荐 DRG（稳定性优先）"""
        result = self.engine.generate(drg_income=10000, item_income=10200, drg_code="GB25")

        assert result.recommended == "DRG结算"
        assert "稳定性" in result.reason
        assert "GB25" in result.reason
        assert result.confidence == "低"

    def test_large_drg_difference_recommends_drg(self):
        """DRG 收益明显更高时推荐 DRG"""
        result = self.engine.generate(drg_income=15000, item_income=10000, drg_code="FB35")

        assert result.recommended == "DRG结算"
        assert "多获得 ¥5,000.00 元" in result.reason
        assert "FB35" in result.reason
        assert result.confidence == "高"

    def test_item_payment_better(self):
        """项目付费收益更高时推荐项目付费"""
        result = self.engine.generate(drg_income=8000, item_income=12000, drg_code="IK15")

        assert result.recommended == "项目付费"
        assert "多获得 ¥4,000.00 元" in result.reason
        assert "IK15" in result.reason
        assert result.confidence == "高"

    def test_medium_confidence(self):
        """中等差异时置信度为中"""
        # 差异 10%，介于 threshold*2(10%) 和 high_confidence_threshold(15%) 之间
        result = self.engine.generate(drg_income=11000, item_income=10000)

        assert result.recommended == "DRG结算"
        assert result.confidence == "中"

    def test_threshold_override(self):
        """测试阈值覆盖功能"""
        # 默认阈值 0.05，差异率 6%
        result1 = self.engine.generate(drg_income=10600, item_income=10000)
        assert result1.recommended == "DRG结算"  # 差异 6% > 5%，选高收益

        # 用更大的阈值 0.10 覆盖，差异率 6% < 10%，选 DRG 稳定性
        result2 = self.engine.generate(drg_income=10600, item_income=10000, threshold=0.10)
        assert result2.recommended == "DRG结算"
        assert "稳定性" in result2.reason

    def test_zero_income_edge_case(self):
        """零收入边界情况"""
        # 两个都是零，差异为 0
        result = self.engine.generate(drg_income=0, item_income=0)
        assert result.recommended == "DRG结算"
        assert result.confidence == "低"

    def test_zero_item_income(self):
        """项目付费收入为零"""
        result = self.engine.generate(drg_income=10000, item_income=0)
        # item_income=0 时 diff_pct 视为 100%，远超阈值
        assert result.recommended == "DRG结算"
        assert result.confidence == "高"

    def test_exact_threshold_boundary(self):
        """恰好在阈值边界上的情况"""
        # 差异率恰好 5%
        result = self.engine.generate(drg_income=10500, item_income=10000)
        # diff_pct = 0.05 = threshold，不满足 < threshold，所以选高收益
        assert result.recommended == "DRG结算"
        assert "多获得" in result.reason

    def test_just_below_threshold(self):
        """恰好在阈值以下的情况"""
        # 差异率恰好 4.9%
        result = self.engine.generate(drg_income=10490, item_income=10000)
        assert result.recommended == "DRG结算"
        assert "稳定性" in result.reason
        assert result.confidence == "低"

    def test_get_set_threshold(self):
        """测试阈值获取和设置"""
        assert self.engine.get_threshold() == 0.05

        self.engine.set_threshold(0.10)
        assert self.engine.get_threshold() == 0.10

        with pytest.raises(ValueError):
            self.engine.set_threshold(1.5)

    def test_set_high_confidence_threshold(self):
        """测试高置信度阈值设置"""
        self.engine.set_high_confidence_threshold(0.20)
        # 差异 18%，ratio=0.18/0.05=3.6 >= 3.0 → 高置信度
        result = self.engine.generate(drg_income=11800, item_income=10000)
        assert result.confidence == "高"

    def test_result_is_recommendation_result(self):
        """验证返回类型是 RecommendationResult"""
        result = self.engine.generate(drg_income=15000, item_income=10000)
        assert isinstance(result, RecommendationResult)

    def test_no_drg_code_in_reason(self):
        """无 DRG 代码时不包含病组信息"""
        result = self.engine.generate(drg_income=15000, item_income=10000)
        assert "病组" not in result.reason

    def test_high_confidence_large_difference(self):
        """大差异时高置信度"""
        # 差异 20%，大于 high_confidence_threshold 15%
        result = self.engine.generate(drg_income=12000, item_income=10000)
        assert result.confidence == "高"
        assert result.recommended == "DRG结算"

    def test_negative_difference(self):
        """负差值情况（项目付费更高）"""
        result = self.engine.generate(drg_income=9000, item_income=10000)
        assert result.difference < 0 if hasattr(result, 'difference') else True
        assert result.recommended == "项目付费"


class TestRecommendationEngineEdgeCases:
    """推荐引擎边界情况测试"""

    def test_custom_thresholds(self):
        """测试自定义阈值"""
        engine = RecommendationEngine(threshold=0.03, high_confidence_threshold=0.10)

        # 差异 4%，大于 3% 阈值但 ratio=1.33 < 1.5 → 低置信度
        result = engine.generate(drg_income=10400, item_income=10000)
        assert result.recommended == "DRG结算"
        assert result.confidence == "低"

    def test_very_small_threshold(self):
        """测试非常小的阈值"""
        engine = RecommendationEngine(threshold=0.001)

        # 差异 2%，ratio=20 >= 3 → 高置信度
        result = engine.generate(drg_income=10200, item_income=10000)
        assert result.recommended == "DRG结算"
        assert result.confidence == "高"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])