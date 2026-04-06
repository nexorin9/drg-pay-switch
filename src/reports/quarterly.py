"""
季度/年度策略效果报告生成器

读取 decision_log.jsonl，统计推荐准确率、总节省金额，
生成柱状图（推荐 DRG vs 推荐项目付费的实际执行比例）。
"""

import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import matplotlib
matplotlib.use('Agg')  # 非交互式后端
import matplotlib.pyplot as plt

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from .decision_logger import DecisionLogger, DecisionLogEntry


@dataclass
class PeriodStats:
    """期间统计数据"""
    total_cases: int
    recommended_drg_count: int
    recommended_item_count: int
    actual_drg_count: int  # 实际采用DRG结算的数量
    actual_item_count: int  # 实际采用项目付费的数量
    total_saved_drg: float  # DRG比项目多获得的金额（推荐DRG且实际执行DRG）
    total_saved_item: float  # 项目比DRG多获得的金额（推荐项目付费且实际执行项目）
    total_wasted_drg: float  # 推荐DRG但实际用了项目的损失
    total_wasted_item: float  # 推荐项目但实际用了DRG的损失
    accuracy_drg: float  # 推荐DRG的准确率
    accuracy_item: float  # 推荐项目付费的准确率
    overall_accuracy: float  # 总体准确率
    cases_with_actual: int  # 已录入实际结算方式的病例数
    avg_difference: float  # 平均差值
    drg_revenue_total: float
    item_revenue_total: float


class QuarterlyReportGenerator:
    """
    季度/年度策略效果报告生成器

    支持按季度（如 2024-Q1）或年度（如 2024）生成报告。
    """

    def __init__(self, logger: Optional[DecisionLogger] = None):
        """
        初始化报告生成器

        Args:
            logger: 决策日志记录器实例
        """
        self.logger = logger or DecisionLogger()

    def _parse_period(self, period: str) -> tuple[Optional[int], Optional[int]]:
        """
        解析 period 字符串

        Args:
            period: 如 "2024-Q1", "2024-Q2", "2024"

        Returns:
            (year, quarter): year 和 quarter（quarter 为 None 表示全年）
        """
        match_q = re.match(r"(\d{4})-Q(\d)", period.strip())
        if match_q:
            return int(match_q.group(1)), int(match_q.group(2))

        match_y = re.match(r"(\d{4})", period.strip())
        if match_y:
            return int(match_y.group(1)), None

        return None, None

    def _filter_by_period(
        self,
        entries: list[DecisionLogEntry],
        period: str
    ) -> list[DecisionLogEntry]:
        """
        按时间段过滤条目

        Args:
            entries: 所有日志条目
            period: 时间段字符串（如 2024-Q1, 2024）

        Returns:
            过滤后的条目列表
        """
        year, quarter = self._parse_period(period)
        if year is None:
            raise ValueError(f"无法解析时间段: {period}，格式应为 2024-Q1 或 2024")

        filtered = []
        for e in entries:
            try:
                dt = datetime.fromisoformat(e.timestamp)
            except (ValueError, TypeError):
                continue

            if dt.year != year:
                continue

            if quarter is not None:
                # 季度：Q1=1-3, Q2=4-6, Q3=7-9, Q4=10-12
                q = (dt.month - 1) // 3 + 1
                if q != quarter:
                    continue

            filtered.append(e)

        return filtered

    def calculate_stats(self, entries: list[DecisionLogEntry]) -> PeriodStats:
        """
        计算统计指标

        Args:
            entries: 决策日志条目列表

        Returns:
            PeriodStats 统计数据
        """
        total = len(entries)
        if total == 0:
            return PeriodStats(
                total_cases=0,
                recommended_drg_count=0,
                recommended_item_count=0,
                actual_drg_count=0,
                actual_item_count=0,
                total_saved_drg=0.0,
                total_saved_item=0.0,
                total_wasted_drg=0.0,
                total_wasted_item=0.0,
                accuracy_drg=0.0,
                accuracy_item=0.0,
                overall_accuracy=0.0,
                cases_with_actual=0,
                avg_difference=0.0,
                drg_revenue_total=0.0,
                item_revenue_total=0.0
            )

        recommended_drg = sum(1 for e in entries if e.recommended_strategy == "DRG结算")
        recommended_item = sum(1 for e in entries if e.recommended_strategy == "项目付费")

        # 统计有实际结算方式的病例
        with_actual = [e for e in entries if e.actual_strategy is not None]
        cases_with_actual = len(with_actual)

        actual_drg = sum(1 for e in with_actual if e.actual_strategy == "DRG结算")
        actual_item = sum(1 for e in with_actual if e.actual_strategy == "项目付费")

        # 计算节省/损失金额
        total_saved_drg = 0.0  # 推荐DRG且执行DRG：DRG比项目多获得的
        total_saved_item = 0.0  # 推荐项目且执行项目：项目比DRG多获得的
        total_wasted_drg = 0.0  # 推荐DRG但执行项目：损失
        total_wasted_item = 0.0  # 推荐项目但执行DRG：损失

        drg_revenue_total = sum(e.drg_income for e in entries)
        item_revenue_total = sum(e.item_income for e in entries)

        for e in with_actual:
            diff = e.difference  # DRG - item，正值表示DRG更高
            if e.recommended_strategy == "DRG结算" and e.actual_strategy == "DRG结算":
                # 正确执行DRG
                if diff > 0:
                    total_saved_drg += diff
            elif e.recommended_strategy == "DRG结算" and e.actual_strategy == "项目付费":
                # 推荐DRG但用了项目付费，损失
                total_wasted_drg += abs(diff)
            elif e.recommended_strategy == "项目付费" and e.actual_strategy == "项目付费":
                # 正确执行项目付费
                if diff < 0:
                    total_saved_item += abs(diff)
            elif e.recommended_strategy == "项目付费" and e.actual_strategy == "DRG结算":
                # 推荐项目但用了DRG，损失
                total_wasted_item += abs(diff)

        # 准确率
        accuracy_drg = (actual_drg / recommended_drg * 100) if recommended_drg > 0 else 0.0
        accuracy_item = (actual_item / recommended_item * 100) if recommended_item > 0 else 0.0

        # 总体准确率（推荐与实际一致的比例）
        correct = sum(
            1 for e in with_actual
            if (e.recommended_strategy == "DRG结算" and e.actual_strategy == "DRG结算")
            or (e.recommended_strategy == "项目付费" and e.actual_strategy == "项目付费")
        )
        overall_accuracy = (correct / cases_with_actual * 100) if cases_with_actual > 0 else 0.0

        avg_diff = sum(e.difference for e in entries) / total if total > 0 else 0.0

        return PeriodStats(
            total_cases=total,
            recommended_drg_count=recommended_drg,
            recommended_item_count=recommended_item,
            actual_drg_count=actual_drg,
            actual_item_count=actual_item,
            total_saved_drg=total_saved_drg,
            total_saved_item=total_saved_item,
            total_wasted_drg=total_wasted_drg,
            total_wasted_item=total_wasted_item,
            accuracy_drg=accuracy_drg,
            accuracy_item=accuracy_item,
            overall_accuracy=overall_accuracy,
            cases_with_actual=cases_with_actual,
            avg_difference=avg_diff,
            drg_revenue_total=drg_revenue_total,
            item_revenue_total=item_revenue_total
        )

    def generate_text_report(self, period: str, stats: PeriodStats) -> str:
        """
        生成文本格式的报告

        Args:
            period: 时间段
            stats: 统计数据

        Returns:
            格式化的文本报告
        """
        lines = []
        lines.append(f"{'='*50}")
        lines.append(f"DRG-PaySwitch 策略效果报告 - {period}")
        lines.append(f"{'='*50}")
        lines.append("")

        lines.append("【一、基本统计】")
        lines.append(f"  总分析病例数：{stats.total_cases}")
        lines.append(f"  推荐 DRG 结算：{stats.recommended_drg_count} 例")
        lines.append(f"  推荐项目付费：{stats.recommended_item_count} 例")
        lines.append(f"  DRG 理论总收入：¥{stats.drg_revenue_total:,.2f}")
        lines.append(f"  项目付费理论总收入：¥{stats.item_revenue_total:,.2f}")
        lines.append(f"  平均差值（DRG - 项目）：¥{stats.avg_difference:+,.2f}")
        lines.append("")

        if stats.cases_with_actual > 0:
            lines.append("【二、实际执行情况（已录入）】")
            lines.append(f"  已录入实际结算方式：{stats.cases_with_actual} 例")
            lines.append(f"  实际执行 DRG 结算：{stats.actual_drg_count} 例")
            lines.append(f"  实际执行项目付费：{stats.actual_item_count} 例")
            lines.append("")

            lines.append("【三、推荐准确率】")
            lines.append(f"  推荐 DRG 准确率：{stats.accuracy_drg:.1f}% "
                         f"（{stats.actual_drg_count}/{stats.recommended_drg_count}）")
            lines.append(f"  推荐项目付费准确率：{stats.accuracy_item:.1f}% "
                         f"（{stats.actual_item_count}/{stats.recommended_item_count}）")
            lines.append(f"  总体准确率：{stats.overall_accuracy:.1f}% "
                         f"（{int(stats.overall_accuracy * stats.cases_with_actual / 100)}/{stats.cases_with_actual}）")
            lines.append("")

            lines.append("【四、策略收益分析】")
            lines.append(f"  推荐 DRG → 实际执行 DRG（收益）：¥{stats.total_saved_drg:+,.2f}")
            lines.append(f"  推荐 DRG → 实际执行项目付费（损失）：¥{stats.total_wasted_drg:+,.2f}")
            lines.append(f"  推荐项目付费 → 实际执行项目付费（收益）：¥{stats.total_saved_item:+,.2f}")
            lines.append(f"  推荐项目付费 → 实际执行 DRG（损失）：¥{stats.total_wasted_item:+,.2f}")

            net = stats.total_saved_drg + stats.total_saved_item - stats.total_wasted_drg - stats.total_wasted_item
            lines.append("")
            lines.append(f"  净收益：¥{net:+,.2f}")
        else:
            lines.append("【二、实际执行情况】")
            lines.append("  尚无病例录入实际结算方式，无法计算准确率和收益。")
            lines.append("  请使用以下命令录入实际结算方式：")
            lines.append("  python -m src reports --update <patient_id> --actual <DRG结算|项目付费>")
            lines.append("")

        lines.append("")
        lines.append(f"{'='*50}")
        return "\n".join(lines)

    def generate_chart(
        self,
        period: str,
        stats: PeriodStats,
        output_path: Optional[Path] = None
    ) -> Path:
        """
        生成柱状图

        Args:
            period: 时间段
            stats: 统计数据
            output_path: 输出路径（可选）

        Returns:
            图表文件路径
        """
        if output_path is None:
            project_root = Path(__file__).parent.parent.parent
            output_path = project_root / "data" / f"report_{period.replace('-', '_')}.png"

        # 中文字体支持
        plt.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans', 'Arial Unicode MS', 'sans-serif']
        plt.rcParams['axes.unicode_minus'] = False

        fig, axes = plt.subplots(1, 2, figsize=(14, 6))

        # 图1：推荐策略分布
        ax1 = axes[0]
        labels = ['推荐 DRG', '推荐项目付费']
        values = [stats.recommended_drg_count, stats.recommended_item_count]
        colors = ['#4472C4', '#ED7D31']
        bars1 = ax1.bar(labels, values, color=colors, width=0.5)
        ax1.set_title(f'{period} 推荐策略分布', fontsize=14, fontweight='bold')
        ax1.set_ylabel('病例数')
        for bar, val in zip(bars1, values):
            ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5,
                     str(val), ha='center', va='bottom', fontsize=12)

        # 图2：实际执行比例（如果有数据）
        ax2 = axes[1]
        if stats.cases_with_actual > 0:
            x = ['推荐DRG\n实际DRG', '推荐DRG\n实际项目', '推荐项目\n实际DRG', '推荐项目\n实际项目']
            # 计算各项
            recommended_drg_exec_drg = sum(
                1 for e in self.logger.read_logs()
                if e.recommended_strategy == "DRG结算" and e.actual_strategy == "DRG结算"
            )
            recommended_drg_exec_item = sum(
                1 for e in self.logger.read_logs()
                if e.recommended_strategy == "DRG结算" and e.actual_strategy == "项目付费"
            )
            recommended_item_exec_drg = sum(
                1 for e in self.logger.read_logs()
                if e.recommended_strategy == "项目付费" and e.actual_strategy == "DRG结算"
            )
            recommended_item_exec_item = sum(
                1 for e in self.logger.read_logs()
                if e.recommended_strategy == "项目付费" and e.actual_strategy == "项目付费"
            )
            exec_values = [
                recommended_drg_exec_drg,
                recommended_drg_exec_item,
                recommended_item_exec_drg,
                recommended_item_exec_item
            ]
            exec_colors = ['#4472C4', '#9DC3E6', '#F4B183', '#ED7D31']
            bars2 = ax2.bar(x, exec_values, color=exec_colors, width=0.5)
            ax2.set_title(f'{period} 推荐 vs 实际执行对比', fontsize=14, fontweight='bold')
            ax2.set_ylabel('病例数')
            for bar, val in zip(bars2, exec_values):
                if val > 0:
                    ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.3,
                             str(val), ha='center', va='bottom', fontsize=11)
        else:
            ax2.text(0.5, 0.5, '尚无实际执行数据\n（请先录入 actual_strategy）',
                     ha='center', va='center', fontsize=12,
                     transform=ax2.transAxes, color='gray')
            ax2.set_title(f'{period} 推荐 vs 实际执行对比', fontsize=14, fontweight='bold')
            ax2.set_ylim(0, 10)

        plt.tight_layout()
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()

        return output_path

    def generate_report(self, period: str, output_dir: Optional[Path] = None) -> dict:
        """
        生成完整报告（文本 + 图表）

        Args:
            period: 时间段（如 2024-Q1）
            output_dir: 输出目录（可选）

        Returns:
            包含报告文本和图表路径的字典
        """
        entries = self.logger.read_logs()
        period_entries = self._filter_by_period(entries, period)
        stats = self.calculate_stats(period_entries)

        text_report = self.generate_text_report(period, stats)

        # 生成图表
        chart_path = None
        if output_dir:
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            chart_path = output_dir / f"report_{period.replace('-', '_')}.png"
        else:
            project_root = Path(__file__).parent.parent.parent
            chart_path = project_root / "data" / f"report_{period.replace('-', '_')}.png"

        chart_path = self.generate_chart(period, stats, chart_path)

        return {
            "period": period,
            "text_report": text_report,
            "chart_path": str(chart_path),
            "stats": {
                "total_cases": stats.total_cases,
                "recommended_drg_count": stats.recommended_drg_count,
                "recommended_item_count": stats.recommended_item_count,
                "cases_with_actual": stats.cases_with_actual,
                "overall_accuracy": round(stats.overall_accuracy, 1),
                "net_benefit": round(
                    stats.total_saved_drg + stats.total_saved_item
                    - stats.total_wasted_drg - stats.total_wasted_item,
                    2
                )
            }
        }
