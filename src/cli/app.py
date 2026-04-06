"""
DRG-PaySwitch CLI 应用
使用 Typer 实现命令行接口
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich import print as rprint

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from ..config import get_config
from ..data.parser import parse_case, ParserError
from ..data.drg_weight import DRGWeightReader
from ..data.price_catalog import PriceCatalogReader
from ..engine.calculator import DualCalculator
from ..engine.drg_calculator import DRGCalculator
from ..engine.item_calculator import ItemCalculator
from ..llm.explainer import LLMExplainer
from .formatters import (
    format_strategy_result,
    format_batch_summary,
    format_error,
    format_warning,
    format_success,
    format_info
)
from ..reports.decision_logger import DecisionLogger
from ..reports.quarterly import QuarterlyReportGenerator


def version_callback(version: bool):
    """显示版本号的回调函数"""
    if version:
        from .. import __version__
        console.print(f"[blue]DRG-PaySwitch[/blue] 版本: [green]{__version__}[/green]")
        raise typer.Exit()


app = typer.Typer(
    name="drg-payswitch",
    help="DRG与项目付费最优策略分析器",
    add_completion=False,
    invoke_without_command=True,
    no_args_is_help=True,
)


@app.callback()
def main_callback(
    version: bool = typer.Option(
        False,
        "--version",
        "-v",
        help="显示版本信息",
        is_eager=True,
        callback=version_callback,
    )
):
    """
    DRG与项目付费最优策略分析器 - 对比同一病例按DRG结算与按项目付费的医院理论收入差异。
    """
    pass


reports_app = typer.Typer(help="策略效果追踪与历史分析报告")
app.add_typer(reports_app, name="reports")
console = Console()


def load_calculator(config) -> DualCalculator:
    """加载并初始化计算引擎"""
    # 获取项目根目录
    project_root = Path(__file__).parent.parent.parent

    # 加载 DRG 权重表
    drg_weight_path = project_root / config.drg_weight_file
    drg_weights = DRGWeightReader(drg_weight_path)

    # 加载价格目录
    price_catalog_path = project_root / config.price_catalog_file
    price_catalog = PriceCatalogReader(price_catalog_path)

    # 创建计算器
    drg_calc = DRGCalculator(drg_weights, config.drg_rate, config.cmi_factor)
    item_calc = ItemCalculator(price_catalog)

    return DualCalculator(drg_calc, item_calc)


def load_explainer(config, no_llm: bool = False) -> tuple[LLMExplainer, bool]:
    """加载 LLM 解释器"""
    if no_llm:
        explainer = LLMExplainer(api_key="")
        return explainer, False

    explainer = LLMExplainer(
        api_key=config.llm_api_key,
        model=config.llm_model,
        base_url=config.llm_base_url,
        temperature=config.llm_temperature,
        max_tokens=config.llm_max_tokens
    )
    return explainer, explainer.is_available()


@app.command()
def analyze(
    case_file: str = typer.Option(..., "--case-file", "-f", help="病例数据文件路径 (CSV 或 JSON)"),
    format: Optional[str] = typer.Option(None, "--format", help="文件格式: csv 或 json (默认自动判断)"),
    drg_rate: Optional[float] = typer.Option(None, "--drg-rate", "-r", help="DRG 付费标准费率 (元)"),
    threshold: float = typer.Option(0.05, "--threshold", "-t", help="差异阈值 (默认 0.05 即 5%)"),
    no_llm: bool = typer.Option(False, "--no-llm", help="禁用 LLM，使用本地降级解释"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="输出结果到 JSON 文件"),
    config_path: Optional[str] = typer.Option(None, "--config", help="配置文件路径"),
    log: bool = typer.Option(True, "--log/--no-log", help="是否记录到策略台账（默认记录）"),
):
    """
    分析单病例的 DRG 结算与项目付费最优策略
    """
    try:
        # 加载配置
        config = get_config(config_path)

        # 命令行参数覆盖配置
        if drg_rate is not None:
            config._config["drg_rate"] = drg_rate

        console.print(format_info("正在加载配置和数据..."))

        # 加载计算引擎
        calculator = load_calculator(config)
        calculator.set_threshold(threshold)

        # 加载 LLM 解释器
        explainer, llm_available = load_explainer(config, no_llm)

        if no_llm:
            console.print(format_warning("LLM 已禁用，使用本地降级解释"))
        elif not llm_available:
            console.print(format_warning("未检测到 ANTHROPIC_API_KEY，使用本地降级解释"))
        else:
            console.print(format_success(f"LLM 解释已启用 (模型: {explainer.get_model()})"))

        # 解析病例数据
        console.print(format_info(f"正在解析病例文件: {case_file}"))
        try:
            case_data = parse_case(case_file, format)
        except ParserError as e:
            console.print(format_error(f"病例解析失败: {e}"))
            raise typer.Exit(code=1)

        console.print(format_success(f"病例解析成功: {case_data.patient_id}"))

        # 计算策略
        console.print(format_info("正在计算结算策略..."))
        result = calculator.calculate(case_data)

        # 生成 LLM 解释
        if llm_available and not no_llm:
            console.print(format_info("正在生成 LLM 解释..."))
            explanation = explainer.explain(result)
            result.llm_explanation = explanation
        else:
            explanation = explainer.fallback_generate(result)
            result.llm_explanation = explanation

        # 输出结果
        console.print(format_strategy_result(result, use_llm=llm_available and not no_llm))

        # 记录到策略台账
        if log:
            try:
                dl = DecisionLogger()
                dl.log(
                    patient_id=result.patient_id,
                    drg_code=result.drg_code,
                    recommended_strategy=result.recommended_strategy,
                    drg_income=result.drg_income,
                    item_income=result.item_income,
                    difference=result.difference,
                    difference_pct=result.difference_pct,
                    source="cli"
                )
                console.print(format_info(f"已记录到策略台账（当前共 {dl.count()} 条）"))
            except Exception as log_err:
                console.print(format_warning(f"策略台账记录失败（不影响分析结果）: {log_err}"))

        # 保存到文件
        if output:
            output_path = Path(output)
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(result.model_dump(), f, ensure_ascii=False, indent=2)
            console.print(format_success(f"结果已保存到: {output}"))

    except Exception as e:
        console.print(format_error(f"分析失败: {e}"))
        raise typer.Exit(code=1)


@app.command()
def batch(
    input_file: str = typer.Option(..., "--input", "-i", help="批量病例 CSV 文件路径"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="输出汇总结果到 CSV 文件"),
    export_mode: str = typer.Option("full", "--export-mode", "-e", help="导出模式: full (全部病例) 或 compact (仅差值>=threshold的病例)"),
    drg_rate: Optional[float] = typer.Option(None, "--drg-rate", "-r", help="DRG 付费标准费率 (元)"),
    threshold: float = typer.Option(0.05, "--threshold", "-t", help="差异阈值 (默认 0.05 即 5%)"),
    no_llm: bool = typer.Option(False, "--no-llm", help="禁用 LLM，使用本地降级解释"),
    config_path: Optional[str] = typer.Option(None, "--config", help="配置文件路径"),
    workers: int = typer.Option(4, "--workers", "-w", help="并发工作线程数（默认 4）"),
    log: bool = typer.Option(True, "--log/--no-log", help="是否记录到策略台账（默认记录）"),
):
    """
    批量分析多个病例的结算策略
    """
    try:
        # 加载配置
        config = get_config(config_path)

        # 命令行参数覆盖配置
        if drg_rate is not None:
            config._config["drg_rate"] = drg_rate

        console.print(format_info("正在加载配置和数据..."))

        # 加载计算引擎
        calculator = load_calculator(config)
        calculator.set_threshold(threshold)

        # 加载 LLM 解释器
        explainer, llm_available = load_explainer(config, no_llm)

        # 读取批量文件
        console.print(format_info(f"正在读取批量文件: {input_file}"))
        input_path = Path(input_file)
        if not input_path.exists():
            console.print(format_error(f"文件不存在: {input_file}"))
            raise typer.Exit(code=1)

        import csv
        results = []
        recommended_drg = 0
        recommended_item = 0
        total_difference = 0.0

        with open(input_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        console.print(format_info(f"共 {len(rows)} 个病例，开始并发分析（workers={workers})..."))

        # 并发处理函数
        def process_row(args):
            """处理单个病例行"""
            i, row, iid = args
            try:
                from ..data.models import CaseData, OrderItem
                if row.get('orders_json'):
                    orders_data = json.loads(row['orders_json'])
                    orders = [OrderItem(**o) for o in orders_data]
                else:
                    orders = []
                case_data = CaseData(
                    patient_id=row.get('patient_id', f'P{i+1:04d}'),
                    drg_code=row['drg_code'],
                    inpatient_days=int(row.get('inpatient_days', 1)),
                    orders=orders
                )
                result = calculator.calculate(case_data)
                return {
                    'success': True,
                    'result': {
                        'patient_id': result.patient_id,
                        'drg_code': result.drg_code,
                        'drg_income': result.drg_income,
                        'item_income': result.item_income,
                        'difference': result.difference,
                        'difference_pct': result.difference_pct,
                        'recommended_strategy': result.recommended_strategy
                    }
                }
            except Exception as e:
                return {
                    'success': False,
                    'patient_id': row.get('patient_id', f'P{i+1:04d}'),
                    'error': str(e)
                }

        # 使用 ThreadPoolExecutor 并发处理
        args_list = [(i, row, i) for i, row in enumerate(rows)]
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(process_row, args): args for args in args_list}
            for future in as_completed(futures):
                result = future.result()
                if result['success']:
                    r = result['result']
                    # 统计
                    if r['recommended_strategy'] == "DRG结算":
                        recommended_drg += 1
                    else:
                        recommended_item += 1
                    total_difference += r['difference']
                    results.append(r)
                else:
                    console.print(format_warning(
                        f"病例 {result['patient_id']} 分析失败: {result['error']}"
                    ))

        # 记录到策略台账
        if log and results:
            try:
                dl = DecisionLogger()
                for r in results:
                    dl.log(
                        patient_id=r['patient_id'],
                        drg_code=r['drg_code'],
                        recommended_strategy=r['recommended_strategy'],
                        drg_income=r['drg_income'],
                        item_income=r['item_income'],
                        difference=r['difference'],
                        difference_pct=r['difference_pct'],
                        source="batch"
                    )
                console.print(format_info(f"已将 {len(results)} 条记录写入策略台账（当前共 {dl.count()} 条）"))
            except Exception as log_err:
                console.print(format_warning(f"策略台账记录失败（不影响分析结果）: {log_err}"))

        # 输出汇总报告
        avg_difference = total_difference / len(results) if results else 0
        console.print(format_batch_summary(
            len(results),
            recommended_drg,
            recommended_item,
            avg_difference
        ))

        # 创建结果表格
        table = Table(title="批量分析明细")
        table.add_column("患者ID", style="cyan")
        table.add_column("DRG代码", style="blue")
        table.add_column("DRG收入", justify="right", style="green")
        table.add_column("项目收入", justify="right", style="yellow")
        table.add_column("差值", justify="right")
        table.add_column("推荐", style="magenta")

        for r in results:
            diff_str = f"¥{r['difference']:,.2f} ({r['difference_pct']:+.1f}%)"
            table.add_row(
                r['patient_id'],
                r['drg_code'],
                f"¥{r['drg_income']:,.2f}",
                f"¥{r['item_income']:,.2f}",
                diff_str,
                r['recommended_strategy']
            )

        console.print(table)

        # 根据导出模式过滤结果
        if export_mode == "compact":
            filtered_results = [
                r for r in results
                if abs(r['difference_pct']) >= threshold * 100
            ]
            console.print(format_info(f"精简模式: 筛除 {len(results) - len(filtered_results)} 个低差异病例，保留 {len(filtered_results)} 个"))
        else:
            filtered_results = results

        # 保存到文件
        if output:
            output_path = Path(output)
            if output_path.suffix.lower() == '.json':
                # HIS兼容JSON格式导出
                his_export = {
                    "export_time": __import__('datetime').datetime.now().isoformat(),
                    "export_mode": export_mode,
                    "threshold_pct": threshold * 100,
                    "total_cases": len(filtered_results),
                    "summary": {
                        "recommended_drg_count": recommended_drg,
                        "recommended_item_count": recommended_item,
                        "avg_difference": avg_difference,
                        "compact_filtered": len(results) - len(filtered_results) if export_mode == "compact" else 0
                    },
                    "cases": [
                        {
                            "patient_id": r['patient_id'],
                            "drg_code": r['drg_code'],
                            "drg_income": r['drg_income'],
                            "item_income": r['item_income'],
                            "difference": r['difference'],
                            "difference_pct": r['difference_pct'],
                            "recommended_strategy": r['recommended_strategy'],
                            "action_flag": "REVIEW" if abs(r['difference_pct']) >= threshold * 100 else "AUTO"
                        }
                        for r in filtered_results
                    ]
                }
                with open(output_path, 'w', encoding='utf-8') as f:
                    json.dump(his_export, f, ensure_ascii=False, indent=2)
                console.print(format_success(f"HIS兼容JSON已保存到: {output}"))
            else:
                # CSV格式导出
                with open(output_path, 'w', encoding='utf-8', newline='') as f:
                    if filtered_results:
                        writer = csv.DictWriter(f, fieldnames=filtered_results[0].keys())
                        writer.writeheader()
                        writer.writerows(filtered_results)
                console.print(format_success(f"汇总结果已保存到: {output}"))

    except Exception as e:
        console.print(format_error(f"批量分析失败: {e}"))
        raise typer.Exit(code=1)


@app.command()
def serve(
    port: int = typer.Option(8000, "--port", "-p", help="API 服务端口"),
    host: str = typer.Option("0.0.0.0", "--host", help="API 服务地址"),
    config_path: Optional[str] = typer.Option(None, "--config", help="配置文件路径"),
):
    """
    启动 FastAPI Web 服务
    """
    import uvicorn
    from ..config import get_config

    config = get_config(config_path)

    console.print(format_info("启动 DRG-PaySwitch API 服务..."))
    console.print(f"  地址: http://{host}:{port}")
    console.print(f"  文档: http://{host}:{port}/docs")
    console.print("")
    console.print("[yellow]按 Ctrl+C 停止服务[/yellow]")

    uvicorn.run(
        "src.api.main:app",
        host=host,
        port=port,
        reload=False,
        log_level=config.log_level.lower(),
    )


@app.command()
def version():
    """
    显示版本信息
    """
    from .. import __version__
    console.print(f"[blue]DRG-PaySwitch[/blue] 版本: [green]{__version__}[/green]")


@reports_app.command()
def generate(
    period: str = typer.Option(..., "--period", "-p", help="报表期间，格式：2024-Q1 或 2024"),
    output_dir: Optional[str] = typer.Option(None, "--output-dir", "-o", help="图表输出目录"),
):
    """
    生成季度或年度策略效果报告

    示例：
        python -m src reports generate --period 2024-Q1
        python -m src reports generate --period 2024 --output-dir data/
    """
    try:
        logger = DecisionLogger()
        generator = QuarterlyReportGenerator(logger)

        entries = logger.read_logs()
        if not entries:
            console.print(format_warning("决策日志为空，请先运行分析命令生成数据"))
            raise typer.Exit(code=0)

        console.print(format_info(f"正在生成 {period} 策略效果报告..."))
        result = generator.generate_report(period, Path(output_dir) if output_dir else None)

        console.print("\n" + result["text_report"])
        console.print(format_success(f"\n图表已保存至: {result['chart_path']}"))

        stats = result["stats"]
        console.print(f"\n[bold]摘要指标[/bold]")
        console.print(f"  总病例：{stats['total_cases']}")
        console.print(f"  推荐DRG：{stats['recommended_drg_count']}，推荐项目付费：{stats['recommended_item_count']}")
        console.print(f"  已录入实际执行：{stats['cases_with_actual']}")
        if stats['cases_with_actual'] > 0:
            console.print(f"  总体准确率：{stats['overall_accuracy']}%")
            console.print(f"  净收益：¥{stats['net_benefit']:+,.2f}")

    except ValueError as e:
        console.print(format_error(f"参数错误: {e}"))
        raise typer.Exit(code=1)
    except Exception as e:
        console.print(format_error(f"生成报告失败: {e}"))
        raise typer.Exit(code=1)


@reports_app.command()
def list_entries(
    period: Optional[str] = typer.Option(None, "--period", "-p", help="按时间段过滤（可选）"),
    limit: int = typer.Option(20, "--limit", "-n", help="显示条数"),
):
    """
    查看决策日志条目

    示例：
        python -m src reports list --limit 10
        python -m src reports list --period 2024-Q1 --limit 50
    """
    try:
        logger = DecisionLogger()
        entries = logger.read_logs()

        if not entries:
            console.print(format_warning("决策日志为空"))
            raise typer.Exit(code=0)

        # 按时间段过滤
        if period:
            generator = QuarterlyReportGenerator(logger)
            _, q = generator._parse_period(period)
            if q is None:
                console.print(format_error(f"无法解析时间段: {period}"))
                raise typer.Exit(code=1)
            entries = generator._filter_by_period(entries, period)

        total = len(entries)
        console.print(format_info(f"共 {total} 条日志（显示前 {min(limit, total)} 条）："))

        from rich.table import Table
        table = Table(title="决策日志")
        table.add_column("时间", style="dim", width=19)
        table.add_column("患者ID", style="cyan")
        table.add_column("DRG", style="blue")
        table.add_column("推荐", style="magenta")
        table.add_column("实际", style="yellow")
        table.add_column("差值", justify="right")

        for e in entries[:limit]:
            actual = e.actual_strategy or "-"
            diff_str = f"¥{e.difference:+,.0f}"
            table.add_row(
                e.timestamp[:19],
                e.patient_id,
                e.drg_code,
                e.recommended_strategy,
                actual,
                diff_str
            )

        console.print(table)

    except Exception as e:
        console.print(format_error(f"查看日志失败: {e}"))
        raise typer.Exit(code=1)


@reports_app.command()
def update_actual(
    patient_id: str = typer.Argument(..., help="患者ID"),
    actual: str = typer.Option(..., "--actual", "-a", help="实际结算方式：DRG结算 或 项目付费"),
):
    """
    录入某病例的实际结算方式（事后追踪）

    示例：
        python -m src reports update-actual P0001 --actual DRG结算
        python -m src reports update-actual P0002 --actual 项目付费
    """
    valid_strategies = {"DRG结算", "项目付费"}
    if actual not in valid_strategies:
        console.print(format_error(f"实际结算方式必须是：{', '.join(valid_strategies)}"))
        raise typer.Exit(code=1)

    try:
        logger = DecisionLogger()
        success = logger.update_actual_strategy(patient_id, actual)

        if success:
            console.print(format_success(
                f"已更新患者 {patient_id} 的实际结算方式为：{actual}"
            ))
        else:
            console.print(format_warning(
                f"未找到患者 {patient_id} 的日志条目，请检查患者ID是否正确"
            ))
            raise typer.Exit(code=1)

    except Exception as e:
        console.print(format_error(f"更新失败: {e}"))
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()