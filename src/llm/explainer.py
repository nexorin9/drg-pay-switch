"""
LLM 解释生成器
调用 Claude API 将策略对比结果转化为通俗易懂的解释
"""

import os
import sys
from typing import Optional, Generator

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

from ..data.models import StrategyResult, ComparisonResult, RecommendationResult
from .prompts import SYSTEM_PROMPT, FEW_SHOT_EXAMPLES, build_explanation_prompt


class LLMExplainer:
    """
    LLM 解释生成器

    调用 Claude API，将策略对比结果转化为通俗易懂的解释。
    支持流式输出，当 API Key 不存在或调用失败时自动降级到本地模板。
    """

    # LLM API 超时时间（秒）
    LLM_TIMEOUT_SECONDS = 30.0

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        timeout: Optional[float] = None
    ):
        """
        初始化 LLM 解释生成器

        Args:
            api_key: Anthropic API Key（默认从环境变量 ANTHROPIC_API_KEY 读取）
            model: 模型名称（默认 claude-sonnet-4-20250514）
            base_url: API 地址（默认 https://api.anthropic.com）
            temperature: 温度参数
            max_tokens: 最大 token 数
            timeout: API 超时时间（秒），默认 30 秒
        """
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = model or "claude-sonnet-4-20250514"
        self.base_url = base_url or "https://api.anthropic.com"
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout if timeout is not None else self.LLM_TIMEOUT_SECONDS

        self._client: Optional[anthropic.Anthropic] = None
        if ANTHROPIC_AVAILABLE and self.api_key:
            self._init_client()

    def _init_client(self) -> None:
        """初始化 Anthropic 客户端"""
        if not ANTHROPIC_AVAILABLE:
            raise ImportError(
                "anthropic SDK 未安装，请运行：pip install anthropic"
            )

        if self.api_key:
            self._client = anthropic.Anthropic(
                api_key=self.api_key,
                base_url=self.base_url if self.base_url != "https://api.anthropic.com" else None
            )

    def is_available(self) -> bool:
        """检查 LLM 是否可用（API Key 已配置）"""
        return bool(self.api_key) and ANTHROPIC_AVAILABLE

    def explain(
        self,
        strategy_result: StrategyResult,
        drg_name: Optional[str] = None,
        conversation_history: Optional[list[dict]] = None
    ) -> str:
        """
        生成策略解释（非流式）

        Args:
            strategy_result: 策略分析结果
            drg_name: 病组名称（可选）
            conversation_history: 对话历史（可选，用于多轮对话）

        Returns:
            LLM 生成的通俗解释
        """
        if not self.is_available():
            return self.fallback_generate(strategy_result, drg_name)

        try:
            prompt = build_explanation_prompt(
                patient_id=strategy_result.patient_id,
                drg_code=strategy_result.drg_code,
                drg_name=drg_name or strategy_result.drg_code,
                drg_income=strategy_result.drg_income,
                item_income=strategy_result.item_income,
                difference=strategy_result.difference,
                diff_pct=strategy_result.difference_pct,
                recommended=strategy_result.recommended_strategy,
                reason=strategy_result.reason
            )

            # 构建消息列表
            messages = []

            # 如果有对话历史，添加到消息列表
            if conversation_history:
                messages.extend(conversation_history)

            # 添加当前病例分析请求
            messages.append({
                "role": "user",
                "content": FEW_SHOT_EXAMPLES + "\n\n" + prompt
            })

            response = self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                system=SYSTEM_PROMPT,
                messages=messages,
                timeout=self.timeout
            )

            return response.content[0].text

        except Exception as e:
            print(f"LLM API 调用失败: {e}，使用本地降级解释", file=sys.stderr)
            return self.fallback_generate(strategy_result, drg_name)

    def explain_stream(
        self,
        strategy_result: StrategyResult,
        drg_name: Optional[str] = None,
        conversation_history: Optional[list[dict]] = None
    ) -> Generator[str, None, None]:
        """
        生成策略解释（流式输出）

        Args:
            strategy_result: 策略分析结果
            drg_name: 病组名称（可选）
            conversation_history: 对话历史（可选，用于多轮对话）

        Yields:
            LLM 生成的解释文本片段
        """
        if not self.is_available():
            # 降级模式不提供流式输出，直接返回
            explanation = self.fallback_generate(strategy_result, drg_name)
            yield explanation
            return

        try:
            prompt = build_explanation_prompt(
                patient_id=strategy_result.patient_id,
                drg_code=strategy_result.drg_code,
                drg_name=drg_name or strategy_result.drg_code,
                drg_income=strategy_result.drg_income,
                item_income=strategy_result.item_income,
                difference=strategy_result.difference,
                diff_pct=strategy_result.difference_pct,
                recommended=strategy_result.recommended_strategy,
                reason=strategy_result.reason
            )

            # 构建消息列表
            messages = []

            # 如果有对话历史，添加到消息列表
            if conversation_history:
                messages.extend(conversation_history)

            # 添加当前病例分析请求
            messages.append({
                "role": "user",
                "content": FEW_SHOT_EXAMPLES + "\n\n" + prompt
            })

            with self._client.messages.stream(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                system=SYSTEM_PROMPT,
                messages=messages,
                timeout=self.timeout
            ) as stream:
                for text in stream.text_stream:
                    yield text

        except Exception as e:
            print(f"LLM API 流式调用失败: {e}，使用本地降级解释", file=sys.stderr)
            explanation = self.fallback_generate(strategy_result, drg_name)
            yield explanation

    def fallback_generate(
        self,
        strategy_result: StrategyResult,
        drg_name: Optional[str] = None
    ) -> str:
        """
        本地降级解释生成器（当 LLM 不可用时）

        使用预定义模板生成简化解释，无需 LLM API。

        Args:
            strategy_result: 策略分析结果
            drg_name: 病组名称（可选）

        Returns:
            简化版解释文本
        """
        drg_display = drg_name or strategy_result.drg_code

        # 基础信息
        lines = [
            f"【结算策略分析结果】",
            f"",
            f"患者ID：{strategy_result.patient_id}",
            f"病组：{drg_display}（{strategy_result.drg_code}）",
            f"",
            f"收入对比：",
            f"  • DRG结算：¥{strategy_result.drg_income:,.2f} 元",
            f"  • 项目付费：¥{strategy_result.item_income:,.2f} 元",
            f"  • 差值：¥{abs(strategy_result.difference):,.2f} 元",
            f"    （{strategy_result.difference_pct:+.1f}%）",
            f"",
        ]

        # 推荐策略
        if strategy_result.difference_pct < 5 and strategy_result.difference_pct > -5:
            # 差异较小
            lines.append(f"推荐策略：DRG结算（稳定性优先）")
            lines.append(f"")
            lines.append(f"说明：两种结算方式差异较小（小于5%），属于正常波动范围。")
            lines.append(f"DRG结算方式更简单、收入可预测性强，建议优先采用。")
        elif strategy_result.drg_better:
            # DRG 更划算
            lines.append(f"推荐策略：DRG结算")
            lines.append(f"")
            lines.append(f"说明：DRG结算比项目付费多获得 ¥{strategy_result.difference:,.2f} 元")
            lines.append(f"（差异率 {strategy_result.difference_pct:.1f}%），推荐采用DRG结算方式。")
        else:
            # 项目付费更划算
            lines.append(f"推荐策略：项目付费")
            lines.append(f"")
            lines.append(f"说明：项目付费比DRG结算多获得 ¥{abs(strategy_result.difference):,.2f} 元")
            lines.append(f"（差异率 {abs(strategy_result.difference_pct):.1f}%），推荐采用项目付费方式。")

        lines.append(f"")
        lines.append(f"推荐理由：{strategy_result.reason}")

        # 提示信息
        if not self.is_available():
            lines.append(f"")
            lines.append(f"---")
            lines.append(f"注：未检测到 ANTHROPIC_API_KEY，以上为简化版解释。")
            lines.append(f"配置 API Key 后可获得更详细的 LLM 智能解读。")

        return "\n".join(lines)

    def explain_comparison(
        self,
        comparison_result: ComparisonResult,
        recommendation_result: RecommendationResult,
        patient_id: str,
        drg_code: str,
        drg_name: Optional[str] = None
    ) -> str:
        """
        基于 ComparisonResult 和 RecommendationResult 生成解释

        Args:
            comparison_result: 对比引擎结果
            recommendation_result: 推荐引擎结果
            patient_id: 患者ID
            drg_code: DRG代码
            drg_name: 病组名称（可选）

        Returns:
            LLM 生成的通俗解释
        """
        # 构建 StrategyResult
        strategy_result = StrategyResult(
            patient_id=patient_id,
            drg_code=drg_code,
            drg_income=comparison_result.drg_income,
            item_income=comparison_result.item_income,
            difference=comparison_result.difference,
            difference_pct=comparison_result.diff_pct,
            recommended_strategy=recommendation_result.recommended,
            reason=recommendation_result.reason
        )

        return self.explain(strategy_result, drg_name)

    def get_model(self) -> str:
        """获取当前使用的模型名称"""
        return self.model

    def set_model(self, model: str) -> None:
        """设置模型名称"""
        self.model = model
        if self._client and self.api_key:
            self._init_client()

    def get_api_key_status(self) -> dict:
        """
        获取 API Key 状态

        Returns:
            包含状态信息的字典
        """
        return {
            "has_api_key": bool(self.api_key),
            "sdk_available": ANTHROPIC_AVAILABLE,
            "client_initialized": self._client is not None,
            "model": self.model,
            "base_url": self.base_url
        }
