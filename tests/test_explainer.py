"""
LLM 解释生成器单元测试
"""

import pytest
from unittest.mock import patch, MagicMock

from src.data.models import StrategyResult, ComparisonResult, RecommendationResult
from src.llm.explainer import LLMExplainer


class TestLLMExplainer:
    """LLM 解释生成器测试"""

    @pytest.fixture
    def sample_strategy_result(self):
        """创建示例策略结果"""
        return StrategyResult(
            patient_id="P001",
            drg_code="GB25",
            drg_income=8500.0,
            item_income=6200.0,
            difference=2300.0,
            difference_pct=37.1,
            recommended_strategy="DRG结算",
            reason="DRG结算比项目付费多获得 ¥2,300.00 元（差异率 37.1%），推荐 DRG 结算"
        )

    @pytest.fixture
    def llm_explainer_no_key(self):
        """创建不带 API Key 的解释器（用于测试降级路径）"""
        with patch.dict("os.environ", {}, clear=True):
            return LLMExplainer(api_key="")

    def test_init_without_api_key(self):
        """测试不带 API Key 初始化"""
        with patch.dict("os.environ", {}, clear=True):
            explainer = LLMExplainer(api_key="")
            assert explainer.api_key == ""
            assert not explainer.is_available()

    def test_init_with_api_key(self):
        """测试带 API Key 初始化"""
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key-123"}):
            explainer = LLMExplainer()
            assert explainer.api_key == "test-key-123"

    def test_is_available_false_without_key(self):
        """测试无 API Key 时不可用"""
        with patch.dict("os.environ", {}, clear=True):
            explainer = LLMExplainer(api_key="")
            assert not explainer.is_available()

    def test_fallback_generate_drg_better(self, llm_explainer_no_key, sample_strategy_result):
        """测试降级模式：DRG 更划算"""
        result = llm_explainer_no_key.fallback_generate(sample_strategy_result)

        assert "DRG结算" in result
        assert "¥8,500.00" in result
        assert "¥6,200.00" in result
        assert "¥2,300.00" in result
        assert "37.1" in result
        assert "未检测到 ANTHROPIC_API_KEY" in result

    def test_fallback_generate_item_better(self, llm_explainer_no_key):
        """测试降级模式：项目付费更划算"""
        strategy_result = StrategyResult(
            patient_id="P002",
            drg_code="HC35",
            drg_income=10000.0,
            item_income=14500.0,
            difference=-4500.0,
            difference_pct=-31.0,
            recommended_strategy="项目付费",
            reason="项目付费比 DRG 结算多获得 ¥4,500.00 元"
        )

        result = llm_explainer_no_key.fallback_generate(strategy_result)

        assert "项目付费" in result
        assert "¥10,000.00" in result
        assert "¥14,500.00" in result
        assert "¥4,500.00" in result

    def test_fallback_generate_small_diff(self, llm_explainer_no_key):
        """测试降级模式：差异较小"""
        strategy_result = StrategyResult(
            patient_id="P003",
            drg_code="ET41",
            drg_income=5200.0,
            item_income=5080.0,
            difference=120.0,
            difference_pct=2.4,
            recommended_strategy="DRG结算",
            reason="差异率小于 5%，推荐 DRG 结算"
        )

        result = llm_explainer_no_key.fallback_generate(strategy_result)

        assert "DRG结算" in result
        assert "稳定性优先" in result
        assert "2.4" in result

    def test_explain_without_key_uses_fallback(self, llm_explainer_no_key, sample_strategy_result):
        """测试无 API Key 时 explain 调用降级路径"""
        result = llm_explainer_no_key.explain(sample_strategy_result)

        # 应该返回降级版本的解释
        assert "¥8,500.00" in result
        assert "未检测到 ANTHROPIC_API_KEY" in result

    def test_get_api_key_status(self, llm_explainer_no_key):
        """测试 API Key 状态查询"""
        status = llm_explainer_no_key.get_api_key_status()

        assert "has_api_key" in status
        assert "sdk_available" in status
        assert "client_initialized" in status
        assert "model" in status
        assert status["has_api_key"] is False

    def test_get_set_model(self, llm_explainer_no_key):
        """测试模型名称获取和设置"""
        assert llm_explainer_no_key.get_model() == "claude-sonnet-4-20250514"

        llm_explainer_no_key.set_model("claude-opus-4-6-20250514")
        assert llm_explainer_no_key.get_model() == "claude-opus-4-6-20250514"

    def test_fallback_with_drg_name(self, llm_explainer_no_key, sample_strategy_result):
        """测试降级模式使用自定义病组名称"""
        result = llm_explainer_no_key.fallback_generate(
            sample_strategy_result,
            drg_name="急性阑尾炎"
        )

        assert "急性阑尾炎" in result
        assert "GB25" in result  # DRG代码仍应存在

    def test_explain_comparison(self, llm_explainer_no_key):
        """测试基于 ComparisonResult 和 RecommendationResult 生成解释"""
        comparison = ComparisonResult(
            drg_income=8500.0,
            item_income=6200.0,
            difference=2300.0,
            diff_pct=37.1,
            recommended="DRG结算",
            reason="DRG结算更划算"
        )
        recommendation = RecommendationResult(
            recommended="DRG结算",
            confidence="高",
            reason="DRG结算比项目付费多获得 ¥2,300.00 元"
        )

        result = llm_explainer_no_key.explain_comparison(
            comparison,
            recommendation,
            patient_id="P001",
            drg_code="GB25",
            drg_name="阑尾炎"
        )

        assert "阑尾炎" in result
        assert "¥8,500.00" in result
        assert "¥6,200.00" in result


class TestLLMExplainerStream:
    """LLM 流式输出测试"""

    def test_stream_fallback_returns_single_value(self):
        """测试流式输出降级模式返回单个值"""
        with patch.dict("os.environ", {}, clear=True):
            explainer = LLMExplainer(api_key="")

            strategy_result = StrategyResult(
                patient_id="P001",
                drg_code="GB25",
                drg_income=8500.0,
                item_income=6200.0,
                difference=2300.0,
                difference_pct=37.1,
                recommended_strategy="DRG结算",
                reason="DRG结算更划算"
            )

            chunks = list(explainer.explain_stream(strategy_result))

            # 降级模式应该只返回一个完整的字符串
            assert len(chunks) == 1
            assert "¥8,500.00" in chunks[0]


class TestPromptBuilder:
    """Prompt 构建器测试"""

    def test_build_explanation_prompt(self):
        """测试 Prompt 构建"""
        from src.llm.prompts import build_explanation_prompt

        prompt = build_explanation_prompt(
            patient_id="P001",
            drg_code="GB25",
            drg_name="急性阑尾炎",
            drg_income=8500.0,
            item_income=6200.0,
            difference=2300.0,
            diff_pct=37.1,
            recommended="DRG结算",
            reason="DRG结算更划算"
        )

        assert "P001" in prompt
        assert "GB25" in prompt
        assert "急性阑尾炎" in prompt
        assert "8,500.00" in prompt
        assert "6,200.00" in prompt
        assert "2,300.00" in prompt
        assert "37.1" in prompt
        assert "DRG结算" in prompt
