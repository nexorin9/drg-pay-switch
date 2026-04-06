"""
推荐生成器（确定性规则引擎）

根据 DRG 结算收入与项目付费收入的差值大小，
生成推荐结论和置信度，支持自定义阈值配置。
"""

from dataclasses import dataclass
from typing import Optional

from ..data.models import RecommendationResult


@dataclass
class RecommendationEngine:
    """
    确定性推荐规则引擎

    根据 drg_income vs item_income 差值大小，生成推荐结论。
    阈值：差异<threshold 时推荐 DRG（稳定性优先），
         差异>=threshold 时推荐收益更高的方式。

    Attributes:
        threshold: 差异率阈值（默认 0.05，即 5%）
        high_confidence_threshold: 高置信度阈值（默认 0.15，即 15%）
    """

    threshold: float = 0.05
    high_confidence_threshold: float = 0.15

    def __post_init__(self):
        """验证阈值参数"""
        if not 0 <= self.threshold <= 1:
            raise ValueError("阈值必须在 0 到 1 之间")
        if not 0 <= self.high_confidence_threshold <= 1:
            raise ValueError("高置信度阈值必须在 0 到 1 之间")
        if self.high_confidence_threshold < self.threshold:
            raise ValueError("高置信度阈值应大于等于差异阈值")

    def generate(
        self,
        drg_income: float,
        item_income: float,
        drg_code: Optional[str] = None,
        threshold: Optional[float] = None
    ) -> RecommendationResult:
        """
        生成推荐策略结果

        Args:
            drg_income: DRG 结算收入
            item_income: 项目付费收入
            drg_code: DRG 代码（可选，用于生成更详细的理由）
            threshold: 覆盖默认阈值（可选）

        Returns:
            RecommendationResult: 包含推荐策略、置信度和推荐理由
        """
        # 使用覆盖阈值或默认阈值
        effective_threshold = threshold if threshold is not None else self.threshold

        if not 0 <= effective_threshold <= 1:
            raise ValueError("阈值必须在 0 到 1 之间")

        # 计算差值和差值百分比
        difference = drg_income - item_income

        if item_income != 0:
            diff_pct = abs(difference / item_income)
        else:
            diff_pct = 0.0 if difference == 0 else 1.0

        # 生成推荐结论
        recommended, reason, confidence = self._determine_recommendation(
            drg_income, item_income, difference, diff_pct, effective_threshold, drg_code
        )

        return RecommendationResult(
            recommended=recommended,
            confidence=confidence,
            reason=reason
        )

    def _determine_recommendation(
        self,
        drg_income: float,
        item_income: float,
        difference: float,
        diff_pct: float,
        threshold: float,
        drg_code: Optional[str] = None
    ) -> tuple[str, str, str]:
        """
        根据计算结果确定推荐策略、置信度和理由

        Args:
            drg_income: DRG 结算收入
            item_income: 项目付费收入
            difference: 差值（drg - item）
            diff_pct: 差值百分比（绝对值）
            threshold: 差异阈值
            drg_code: DRG 代码（可选）

        Returns:
            (推荐策略, 推荐理由, 置信度) 元组
        """
        drg_info = f"（病组 {drg_code}）" if drg_code else ""

        # 情况1：差异小于阈值，推荐 DRG（稳定性优先）
        if diff_pct < threshold:
            confidence = self._get_confidence(diff_pct, threshold)
            return (
                "DRG结算",
                f"两种结算方式差异率仅 {diff_pct * 100:.1f}%，"
                f"小于 {threshold * 100:.0f}% 阈值{drg_info}，"
                f"推荐 DRG 结算以保持收入稳定性和可预测性",
                confidence
            )

        # 情况2：差异大于等于阈值，选择收益更高的方式
        if drg_income >= item_income:
            saved = drg_income - item_income
            confidence = self._get_confidence(diff_pct, threshold)
            return (
                "DRG结算",
                f"DRG 结算{drg_info}可比项目付费多获得 ¥{saved:,.2f} 元"
                f"（差异率 {diff_pct * 100:.1f}%），推荐 DRG 结算",
                confidence
            )
        else:
            lost = item_income - drg_income
            confidence = self._get_confidence(diff_pct, threshold)
            return (
                "项目付费",
                f"项目付费{drg_info}可比 DRG 结算多获得 ¥{lost:,.2f} 元"
                f"（差异率 {diff_pct * 100:.1f}%），推荐项目付费",
                confidence
            )

    def _get_confidence(self, diff_pct: float, threshold: float) -> str:
        """
        根据差异百分比确定置信度

        置信度基于差异百分比相对于 threshold 的倍数：
        - 差异 >= 3× threshold：高置信度（差异显著）
        - 差异 >= 1.5× threshold：中置信度
        - 差异 < 1.5× threshold：低置信度

        Args:
            diff_pct: 差异百分比（绝对值，0-1之间）
            threshold: 差异阈值

        Returns:
            置信度等级：高/中/低
        """
        # 计算差异是阈值的多少倍
        if threshold > 0:
            ratio = diff_pct / threshold
        else:
            ratio = float('inf') if diff_pct > 0 else 0

        # 根据倍数确定置信度
        if ratio >= 3.0:
            return "高"
        elif ratio >= 1.5:
            return "中"
        else:
            return "低"

    def get_threshold(self) -> float:
        """获取当前差异阈值"""
        return self.threshold

    def set_threshold(self, threshold: float) -> None:
        """
        设置差异阈值

        Args:
            threshold: 新的阈值（0-1 之间，如 0.05 表示 5%）
        """
        if not 0 <= threshold <= 1:
            raise ValueError("阈值必须在 0 到 1 之间")
        self.threshold = threshold

    def set_high_confidence_threshold(self, threshold: float) -> None:
        """
        设置高置信度阈值

        Args:
            threshold: 新的高置信度阈值（0-1 之间）
        """
        if not 0 <= threshold <= 1:
            raise ValueError("阈值必须在 0 到 1 之间")
        self.high_confidence_threshold = threshold