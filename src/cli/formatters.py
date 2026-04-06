"""输出格式化器 - 使用 Rich 美化 CLI 输出"""

from typing import Optional
from ..data.models import StrategyResult


def format_strategy_result(result: StrategyResult, use_llm: bool = True) -> str:
    """
    格式化策略分析结果

    Args:
        result: 策略分析结果
        use_llm: 是否使用 LLM 解释

    Returns:
        格式化后的字符串
    """
    lines = []
    lines.append("")
    lines.append("=" * 60)
    lines.append("                   结算策略分析报告")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"  患者ID    ：{result.patient_id}")
    lines.append(f"  DRG代码   ：{result.drg_code}")
    lines.append("")
    lines.append("-" * 60)
    lines.append("  收入对比")
    lines.append("-" * 60)
    lines.append(f"  DRG结算收入 ：¥{result.drg_income:>12,.2f} 元")
    lines.append(f"  项目付费收入 ：¥{result.item_income:>12,.2f} 元")
    lines.append(f"  差值        ：¥{abs(result.difference):>12,.2f} 元")
    lines.append(f"               ({result.difference_pct:+.1f}%)")
    lines.append("")
    lines.append("-" * 60)
    lines.append("  推荐策略")
    lines.append("-" * 60)
    lines.append(f"  推荐方式   ：{result.recommended_strategy}")
    lines.append(f"  推荐理由   ：{result.reason}")
    lines.append("")

    if result.llm_explanation and use_llm:
        lines.append("-" * 60)
        lines.append("  LLM 解读")
        lines.append("-" * 60)
        lines.append(f"  {result.llm_explanation}")
        lines.append("")

    lines.append("=" * 60)
    return "\n".join(lines)


def format_batch_summary(
    total: int,
    recommended_drg: int,
    recommended_item: int,
    avg_difference: float
) -> str:
    """
    格式化批量分析摘要

    Args:
        total: 总病例数
        recommended_drg: 推荐DRG结算的数量
        recommended_item: 推荐项目付费的数量
        avg_difference: 平均差值

    Returns:
        格式化后的字符串
    """
    lines = []
    lines.append("")
    lines.append("=" * 60)
    lines.append("                   批量分析汇总报告")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"  总病例数       ：{total}")
    lines.append(f"  推荐DRG结算   ：{recommended_drg} ({recommended_drg*100//max(total,1)}%)")
    lines.append(f"  推荐项目付费   ：{recommended_item} ({recommended_item*100//max(total,1)}%)")
    lines.append(f"  平均差值       ：¥{avg_difference:,.2f} 元")
    lines.append("=" * 60)
    return "\n".join(lines)


def format_error(message: str) -> str:
    """格式化错误消息"""
    return f"\n[red]错误[/red]: {message}\n"


def format_warning(message: str) -> str:
    """格式化警告消息"""
    return f"\n[yellow]警告[/yellow]: {message}\n"


def format_success(message: str) -> str:
    """格式化成功消息"""
    return f"\n[green]成功[/green]: {message}\n"


def format_info(message: str) -> str:
    """格式化信息消息"""
    return f"\n[blue]信息[/blue]: {message}\n"
