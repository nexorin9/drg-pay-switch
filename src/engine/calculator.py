"""
双模计算引擎
封装DRG结算计算器和项目付费计算器，提供统一的策略分析接口
"""

import sys
from typing import Optional
from ..data.models import CaseData, StrategyResult
from .drg_calculator import DRGCalculator
from .item_calculator import ItemCalculator


class DualCalculator:
    """
    双模计算引擎

    同时封装DRG结算计算器和项目付费计算器，
    对外提供统一的策略分析接口 calculate(case_data) -> StrategyResult
    """

    def __init__(
        self,
        drg_calculator: DRGCalculator,
        item_calculator: ItemCalculator,
        threshold: float = 0.05
    ):
        """
        初始化双模计算引擎

        Args:
            drg_calculator: DRG结算计算器实例
            item_calculator: 项目付费计算器实例
            threshold: 差异阈值，默认5%。当差异小于阈值时推荐DRG（稳定性优先）
        """
        self.drg_calculator = drg_calculator
        self.item_calculator = item_calculator
        self.threshold = threshold

    def calculate(self, case_data: CaseData) -> StrategyResult:
        """
        计算双模策略分析结果

        对比同一病例按DRG结算与按项目付费的医院理论收入差异，
        生成策略推荐和理由说明。

        Args:
            case_data: 病例数据

        Returns:
            StrategyResult: 包含drg_income、item_income、difference、
            recommended_strategy、reason等字段
        """
        # 边界情况检查：空医嘱列表
        if not case_data.orders:
            raise ValueError(
                f"病例 {case_data.patient_id} 医嘱列表为空，无法计算项目付费收入。"
                "请提供有效的医嘱明细后重试。"
            )

        # 计算DRG结算收入
        drg_income = self.drg_calculator.calculate(case_data)

        # 计算项目付费收入
        item_income = self.item_calculator.calculate(case_data)

        # 计算差值
        difference = round(drg_income - item_income, 2)

        # 计算差值百分比
        if item_income != 0:
            difference_pct = round((difference / item_income) * 100, 2)
        else:
            difference_pct = 0.0 if difference == 0 else 100.0

        # 生成推荐策略
        recommended_strategy, reason = self._generate_recommendation(
            drg_income, item_income, difference, difference_pct
        )

        return StrategyResult(
            patient_id=case_data.patient_id,
            drg_code=case_data.drg_code,
            drg_income=drg_income,
            item_income=item_income,
            difference=difference,
            difference_pct=difference_pct,
            recommended_strategy=recommended_strategy,
            reason=reason,
            llm_explanation=None
        )

    def _generate_recommendation(
        self,
        drg_income: float,
        item_income: float,
        difference: float,
        difference_pct: float
    ) -> tuple[str, str]:
        """
        根据计算结果生成推荐策略和理由

        Args:
            drg_income: DRG结算收入
            item_income: 项目付费收入
            difference: 差值
            difference_pct: 差值百分比

        Returns:
            (推荐策略, 推荐理由) 元组
        """
        # 判断哪种方式更优
        if drg_income > item_income:
            better_strategy = "DRG结算"
            better_income = drg_income
        else:
            better_strategy = "项目付费"
            better_income = item_income

        # 差异很小时推荐DRG（稳定性优先）
        if abs(difference_pct) < (self.threshold * 100):
            return (
                "DRG结算",
                f"两种方式差异率仅{difference_pct:.1f}%，小于{threshold*100:.0f}%阈值，"
                f"推荐DRG结算以保持收入稳定性和可预测性"
            )

        # 差异较大时推荐收益更高的方式
        if drg_income >= item_income:
            saved = drg_income - item_income
            return (
                "DRG结算",
                f"DRG结算可比项目付费多获得{self._format_money(saved)}元"
                f"（差异率{difference_pct:.1f}%），推荐DRG结算"
            )
        else:
            lost = item_income - drg_income
            return (
                "项目付费",
                f"项目付费可比DRG结算多获得{self._format_money(lost)}元"
                f"（差异率{abs(difference_pct):.1f}%），推荐项目付费"
            )

    def _format_money(self, amount: float) -> str:
        """
        格式化金额显示

        Args:
            amount: 金额

        Returns:
            格式化后的金额字符串
        """
        return f"¥{amount:,.2f}"

    def calculate_with_details(self, case_data: CaseData) -> dict:
        """
        计算双模策略分析结果，并返回详细计算信息

        Args:
            case_data: 病例数据

        Returns:
            包含完整计算详情的字典
        """
        strategy_result = self.calculate(case_data)

        drg_details = self.drg_calculator.calculate_with_info(case_data)
        item_breakdown = self.item_calculator.calculate_with_breakdown(case_data)

        return {
            'strategy': strategy_result.model_dump(),
            'drg_details': drg_details,
            'item_breakdown': item_breakdown
        }

    def get_threshold(self) -> float:
        """获取当前差异阈值"""
        return self.threshold

    def set_threshold(self, threshold: float) -> None:
        """
        设置差异阈值

        Args:
            threshold: 新的阈值（0-1之间，如0.05表示5%）
        """
        if not 0 <= threshold <= 1:
            raise ValueError("阈值必须在0到1之间")
        self.threshold = threshold
