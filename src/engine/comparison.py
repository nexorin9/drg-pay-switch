"""
策略对比引擎
计算 DRG 结算与项目付费两种方式的差值、差值百分比，
判断推荐策略，生成基础对比报告
"""

from typing import Optional
from ..data.models import ComparisonResult


class ComparisonEngine:
    """
    策略对比引擎

    输入 DRG 结算收入和项目付费收入，计算差值并生成推荐策略。
    生成的对比结果可供后续 LLM 解释生成器使用。
    """

    def __init__(self, threshold: float = 0.05):
        """
        初始化对比引擎

        Args:
            threshold: 差异阈值，默认 5%。差异率低于阈值时推荐 DRG（稳定性优先）
        """
        if not 0 <= threshold <= 1:
            raise ValueError("阈值必须在 0 到 1 之间")
        self.threshold = threshold

    def compare(
        self,
        drg_income: float,
        item_income: float,
        drg_code: Optional[str] = None
    ) -> ComparisonResult:
        """
        对比两种结算方式的收入差异

        Args:
            drg_income: DRG 结算收入
            item_income: 项目付费收入
            drg_code: DRG 代码（可选，用于生成更详细的理由）

        Returns:
            ComparisonResult: 包含差值、差值百分比、推荐策略和理由
        """
        # 计算差值
        difference = round(drg_income - item_income, 2)

        # 计算差值百分比（相对于项目付费）
        if item_income != 0:
            diff_pct = round((difference / item_income) * 100, 2)
        else:
            diff_pct = 0.0 if difference == 0 else 100.0

        # 判断推荐策略
        recommended, reason = self._generate_recommendation(
            drg_income, item_income, difference, diff_pct, drg_code
        )

        return ComparisonResult(
            drg_income=drg_income,
            item_income=item_income,
            difference=difference,
            diff_pct=diff_pct,
            recommended=recommended,
            reason=reason
        )

    def _generate_recommendation(
        self,
        drg_income: float,
        item_income: float,
        difference: float,
        diff_pct: float,
        drg_code: Optional[str] = None
    ) -> tuple[str, str]:
        """
        根据计算结果生成推荐策略和理由

        Args:
            drg_income: DRG 结算收入
            item_income: 项目付费收入
            difference: 差值
            diff_pct: 差值百分比
            drg_code: DRG 代码（可选）

        Returns:
            (推荐策略, 推荐理由) 元组
        """
        drg_info = f"（病组 {drg_code}）" if drg_code else ""

        # 差异很小时推荐 DRG（稳定性优先）
        if abs(diff_pct) < (self.threshold * 100):
            return (
                "DRG结算",
                f"两种结算方式差异率仅 {abs(diff_pct):.1f}%，"
                f"小于 {self.threshold * 100:.0f}% 阈值{drg_info}，"
                f"推荐 DRG 结算以保持收入稳定性和可预测性"
            )

        # 差异较大时推荐收益更高的方式
        if drg_income >= item_income:
            saved = drg_income - item_income
            return (
                "DRG结算",
                f"DRG 结算{drg_info}可比项目付费多获得 ¥{saved:,.2f} 元"
                f"（差异率 {diff_pct:.1f}%），推荐 DRG 结算"
            )
        else:
            lost = item_income - drg_income
            return (
                "项目付费",
                f"项目付费{drg_info}可比 DRG 结算多获得 ¥{lost:,.2f} 元"
                f"（差异率 {abs(diff_pct):.1f}%），推荐项目付费"
            )

    def compare_multiple(
        self,
        results: list[dict]
    ) -> dict:
        """
        批量对比多个病例的结算结果

        Args:
            results: 包含 drg_income 和 item_income 的字典列表

        Returns:
            汇总统计信息
        """
        if not results:
            return {
                "total": 0,
                "recommended_drg": 0,
                "recommended_item": 0,
                "avg_difference": 0.0,
                "total_difference": 0.0
            }

        recommended_drg = 0
        recommended_item = 0
        total_difference = 0.0

        for r in results:
            drg_income = r.get("drg_income", 0)
            item_income = r.get("item_income", 0)
            comparison = self.compare(drg_income, item_income)

            if comparison.recommended == "DRG结算":
                recommended_drg += 1
            else:
                recommended_item += 1

            total_difference += comparison.difference

        return {
            "total": len(results),
            "recommended_drg": recommended_drg,
            "recommended_item": recommended_item,
            "avg_difference": round(total_difference / len(results), 2),
            "total_difference": round(total_difference, 2)
        }

    def format_comparison_table(
        self,
        comparisons: list[ComparisonResult]
    ) -> str:
        """
        格式化对比结果为表格字符串

        Args:
            comparisons: ComparisonResult 列表

        Returns:
            格式化的表格字符串
        """
        if not comparisons:
            return "无对比数据"

        lines = [
            f"{'DRG结算收入':>15} | {'项目付费收入':>15} | {'差值':>12} | "
            f"{'差值%':>8} | {'推荐策略':>10}",
            "-" * 80
        ]

        for c in comparisons:
            lines.append(
                f"¥{c.drg_income:>13,.2f} | ¥{c.item_income:>13,.2f} | "
                f"¥{c.difference:>10,.2f} | {c.diff_pct:>7.1f}% | {c.recommended:>10}"
            )

        return "\n".join(lines)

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