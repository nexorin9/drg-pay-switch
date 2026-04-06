"""
DRG-PaySwitch FastAPI 应用
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from typing import Union, Optional
import csv
import io
import json

from ..config import get_config
from ..data.models import CaseData, OrderItem
from ..data.drg_weight import DRGWeightReader
from ..data.price_catalog import PriceCatalogReader
from ..engine.drg_calculator import DRGCalculator
from ..engine.item_calculator import ItemCalculator
from ..engine.calculator import DualCalculator
from ..llm.explainer import LLMExplainer
from ..reports.decision_logger import DecisionLogger
from .models import (
    AnalyzeRequest,
    AnalyzeResponse,
    StrategyResultResponse,
    HealthResponse,
    CatalogSummary,
)
from .sessions import get_session_store, ConversationSession


# 全局计算引擎实例（通过 lifespan 初始化）
_calculator: DualCalculator | None = None
_llm_explainer: LLMExplainer | None = None
_drg_weights: DRGWeightReader | None = None
_price_catalog: PriceCatalogReader | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理：启动时初始化计算引擎"""
    global _calculator, _llm_explainer, _drg_weights, _price_catalog

    # 获取配置
    config = get_config()

    # 确定数据文件路径（相对于项目根目录）
    project_root = Path(__file__).parent.parent.parent
    drg_weight_path = project_root / config.drg_weight_file
    price_catalog_path = project_root / config.price_catalog_file

    # 初始化 DRG 权重读取器
    _drg_weights = DRGWeightReader(drg_weight_path)

    # 初始化价格目录读取器
    _price_catalog = PriceCatalogReader(price_catalog_path)

    # 初始化 DRG 计算器
    drg_calculator = DRGCalculator(
        drg_weights=_drg_weights,
        drg_rate=config.drg_rate,
        adjustment_factor=config.cmi_factor,
    )

    # 初始化项目付费计算器
    item_calculator = ItemCalculator(price_catalog=_price_catalog)

    # 初始化双模计算引擎
    _calculator = DualCalculator(
        drg_calculator=drg_calculator,
        item_calculator=item_calculator,
        threshold=0.05,
    )

    # 初始化 LLM 解释生成器
    _llm_explainer = LLMExplainer(
        api_key=config.llm_api_key or None,
        model=config.llm_model,
        base_url=config.llm_base_url if config.llm_base_url != "https://api.anthropic.com" else None,
        temperature=config.llm_temperature,
        max_tokens=config.llm_max_tokens,
    )

    yield

    # 关闭时清理（暂无需要清理的资源）
    _calculator = None
    _llm_explainer = None
    _drg_weights = None
    _price_catalog = None


app = FastAPI(
    title="DRG-PaySwitch API",
    description="DRG与项目付费最优策略分析器 API",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
def health_check():
    """健康检查路由"""
    return {
        "status": "ok",
        "service": "drg-pay-switch-api",
        "version": "0.1.0"
    }


@app.get("/catalogs")
def get_catalogs(format: str = "summary"):
    """
    获取当前加载的医疗服务价格目录和 DRG 权重表摘要

    用于前端下拉选项

    Query Parameters:
        format: 返回格式，summary（默认）仅返回摘要，full 返回完整列表
    """
    if _drg_weights is None or _price_catalog is None:
        raise HTTPException(status_code=500, detail="数据未初始化，请检查配置文件")

    if format == "full":
        # full 格式返回完整数据
        return {
            "drg_weights": [
                _drg_weights.get_info(code) for code in _drg_weights.list_all_codes()
            ],
            "price_catalog": [
                _price_catalog.get_info(code) for code in _price_catalog.list_all_codes()
            ],
        }

    # 返回目录摘要
    catalog_summary = CatalogSummary(
        drg_count=len(_drg_weights),
        price_items_count=len(_price_catalog),
        categories=_price_catalog.list_categories(),
    )

    return catalog_summary


@app.get("/catalogs/full")
def get_catalogs_full():
    """
    获取完整的目录数据（DRG 权重表和价格目录完整列表）

    Query Parameters:
        type: 返回类型，drg（仅DRG）、price（仅价格目录）、all（默认两者都返回）
    """
    if _drg_weights is None or _price_catalog is None:
        raise HTTPException(status_code=500, detail="数据未初始化，请检查配置文件")

    return {
        "drg_weights": [
            _drg_weights.get_info(code) for code in _drg_weights.list_all_codes()
        ],
        "price_catalog": [
            _price_catalog.get_info(code) for code in _price_catalog.list_all_codes()
        ],
    }


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze_case(request: AnalyzeRequest):
    """
    单病例策略分析接口

    接收病例数据，调用双模计算引擎计算 DRG 结算和项目付费的理论收入，
    生成推荐策略，并返回 LLM 通俗解释。

    支持多轮对话：
    - 首次请求不传 session_id 时，自动创建新会话并返回 session_id
    - 后续请求传入同一 session_id，LLM 将结合历史分析给出更有针对性的解释
    """
    if _calculator is None:
        raise HTTPException(status_code=500, detail="计算引擎未初始化，请检查配置文件")

    # 将请求数据转换为 CaseData 模型
    orders = [
        OrderItem(
            item_code=o.item_code,
            item_name=o.item_name,
            quantity=o.quantity,
            unit_price=o.unit_price,
        )
        for o in request.orders
    ]

    case_data = CaseData(
        patient_id=request.patient_id,
        drg_code=request.drg_code,
        orders=orders,
        inpatient_days=request.inpatient_days,
    )

    try:
        # 调用双模计算引擎
        strategy_result = _calculator.calculate(case_data)

        # 获取会话（多轮对话支持）
        session_store = get_session_store()
        session, is_new = session_store.get_or_create_session(request.session_id)

        # 获取对话历史（用于多轮对话上下文）
        conversation_history = session.get_messages() if session.get_turn_count() > 0 else None

        # 获取 LLM 解释（传入对话历史）
        using_fallback = not _llm_explainer.is_available()
        llm_explanation = _llm_explainer.explain(
            strategy_result,
            conversation_history=conversation_history
        )

        # 更新 LLM 解释到结果中
        strategy_result.llm_explanation = llm_explanation

        # 如果不是降级模式，更新会话历史
        if not using_fallback:
            # 获取病组名称（优先从 DRG 权重表获取）
            drg_name = strategy_result.drg_code
            if _drg_weights:
                drg_info = _drg_weights.get_info(strategy_result.drg_code)
                if drg_info:
                    drg_name = drg_info.get("drg_name", drg_name)

            session.add_case(
                patient_id=strategy_result.patient_id,
                drg_code=strategy_result.drg_code,
                drg_name=drg_name,
                drg_income=strategy_result.drg_income,
                item_income=strategy_result.item_income,
                difference=strategy_result.difference,
                diff_pct=strategy_result.difference_pct,
                recommended=strategy_result.recommended_strategy,
                reason=strategy_result.reason,
                explanation=llm_explanation
            )

        # 构建响应
        result_response = StrategyResultResponse(
            patient_id=strategy_result.patient_id,
            drg_code=strategy_result.drg_code,
            drg_income=strategy_result.drg_income,
            item_income=strategy_result.item_income,
            difference=strategy_result.difference,
            difference_pct=strategy_result.difference_pct,
            recommended_strategy=strategy_result.recommended_strategy,
            reason=strategy_result.reason,
            llm_explanation=strategy_result.llm_explanation,
            drg_better=strategy_result.drg_better,
        )

        # 记录到策略台账
        try:
            dl = DecisionLogger()
            dl.log(
                patient_id=strategy_result.patient_id,
                drg_code=strategy_result.drg_code,
                recommended_strategy=strategy_result.recommended_strategy,
                drg_income=strategy_result.drg_income,
                item_income=strategy_result.item_income,
                difference=strategy_result.difference,
                difference_pct=strategy_result.difference_pct,
                source="api"
            )
        except Exception:
            pass  # 日志失败不影响主流程

        return AnalyzeResponse(
            result=result_response,
            using_fallback=using_fallback,
        )

    except ValueError as e:
        # DRG 代码不存在等业务错误
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")


@app.post("/batch-analyze")
async def batch_analyze(
    file: Optional[UploadFile] = File(None),
    cases: Optional[str] = Form(None),
):
    """
    批量病例策略分析接口

    支持两种输入方式：
    1. multipart/form-data 上传 CSV 文件（file 参数）
    2. application/json 数组（cases 参数，JSON 格式的病例数组）

    返回批量分析结果和汇总统计
    """
    if _calculator is None:
        raise HTTPException(status_code=500, detail="计算引擎未初始化，请检查配置文件")

    results = []
    errors = []

    # 解析输入数据
    if file is not None:
        # CSV 文件上传
        try:
            content = await file.read()
            text = content.decode('utf-8')
            reader = csv.DictReader(io.StringIO(text))
            rows = list(reader)

            for i, row in enumerate(rows):
                try:
                    # 必填字段校验
                    if not row.get('patient_id') or not row.get('drg_code'):
                        errors.append({"row": i + 1, "error": "缺少必填字段 patient_id 或 drg_code"})
                        continue

                    inpatient_days = int(row.get('inpatient_days', 1)) if row.get('inpatient_days') else 1

                    # 解析医嘱
                    orders = []
                    if row.get('orders_json'):
                        orders_data = json.loads(row['orders_json'])
                        for order_data in orders_data:
                            orders.append(OrderItem(
                                item_code=order_data.get('item_code', ''),
                                item_name=order_data.get('item_name', ''),
                                quantity=float(order_data.get('quantity', 0)),
                                unit_price=float(order_data.get('unit_price', 0)),
                            ))

                    case_data = CaseData(
                        patient_id=row['patient_id'],
                        drg_code=row['drg_code'],
                        orders=orders,
                        inpatient_days=inpatient_days,
                    )

                    strategy_result = _calculator.calculate(case_data)
                    results.append(_build_strategy_response(strategy_result))

                except json.JSONDecodeError as e:
                    errors.append({"row": i + 1, "error": f"orders_json 解析失败: {e}"})
                except ValueError as e:
                    errors.append({"row": i + 1, "error": str(e)})
                except Exception as e:
                    errors.append({"row": i + 1, "error": f"处理失败: {str(e)}"})

        except Exception as e:
            raise HTTPException(status_code=400, detail=f"CSV 文件解析失败: {str(e)}")

    elif cases is not None:
        # JSON 数组
        try:
            cases_data = json.loads(cases)
            if not isinstance(cases_data, list):
                raise HTTPException(status_code=400, detail="cases 必须是数组格式")

            for i, case_dict in enumerate(cases_data):
                try:
                    # 解析医嘱
                    orders = []
                    for order_data in case_dict.get('orders', []):
                        orders.append(OrderItem(
                            item_code=order_data.get('item_code', ''),
                            item_name=order_data.get('item_name', ''),
                            quantity=float(order_data.get('quantity', 0)),
                            unit_price=float(order_data.get('unit_price', 0)),
                        ))

                    case_data = CaseData(
                        patient_id=case_dict.get('patient_id', f'P{i+1:03d}'),
                        drg_code=case_dict['drg_code'],
                        orders=orders,
                        inpatient_days=case_dict.get('inpatient_days', 1),
                    )

                    strategy_result = _calculator.calculate(case_data)
                    results.append(_build_strategy_response(strategy_result))

                except KeyError as e:
                    errors.append({"index": i, "error": f"缺少必填字段: {e}"})
                except ValueError as e:
                    errors.append({"index": i, "error": str(e)})
                except Exception as e:
                    errors.append({"index": i, "error": f"处理失败: {str(e)}"})

        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"JSON 解析失败: {e}")
    else:
        raise HTTPException(status_code=400, detail="请提供 file（CSV文件）或 cases（JSON数组）参数")

    # 计算汇总统计
    total = len(results)
    recommended_drg = sum(1 for r in results if r.recommended_strategy == "DRG结算")
    recommended_item = sum(1 for r in results if r.recommended_strategy == "项目付费")

    avg_difference = 0.0
    if results:
        avg_difference = sum(r.difference for r in results) / total

    summary = {
        "total": total,
        "recommended_drg": recommended_drg,
        "recommended_item": recommended_item,
        "avg_difference": round(avg_difference, 2),
        "errors_count": len(errors),
    }

    # 记录到策略台账
    try:
        dl = DecisionLogger()
        for r in results:
            dl.log(
                patient_id=r.patient_id,
                drg_code=r.drg_code,
                recommended_strategy=r.recommended_strategy,
                drg_income=r.drg_income,
                item_income=r.item_income,
                difference=r.difference,
                difference_pct=r.difference_pct,
                source="api"
            )
    except Exception:
        pass  # 日志失败不影响主流程

    return {
        "results": [r.model_dump() for r in results],
        "summary": summary,
        "errors": errors if errors else None,
    }


def _build_strategy_response(strategy_result) -> StrategyResultResponse:
    """
    构建 StrategyResultResponse 对象
    """
    return StrategyResultResponse(
        patient_id=strategy_result.patient_id,
        drg_code=strategy_result.drg_code,
        drg_income=strategy_result.drg_income,
        item_income=strategy_result.item_income,
        difference=strategy_result.difference,
        difference_pct=strategy_result.difference_pct,
        recommended_strategy=strategy_result.recommended_strategy,
        reason=strategy_result.reason,
        llm_explanation=strategy_result.llm_explanation,
        drg_better=strategy_result.drg_better,
    )


@app.post("/sessions")
def create_session():
    """
    创建新的会话

    用于多轮对话场景。创建会话后，在后续 /analyze 请求中传入返回的 session_id。
    """
    session_store = get_session_store()
    session_id = session_store.create_session()
    return {
        "session_id": session_id,
        "message": "会话已创建，请在后续请求中传入 session_id"
    }


@app.get("/sessions/{session_id}")
def get_session_info(session_id: str):
    """
    获取会话信息

    返回指定会话的统计信息，包括已分析的病例数量。
    """
    session_store = get_session_store()
    session = session_store.get_session(session_id)

    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在或已过期")

    return {
        "session_id": session.session_id,
        "case_count": session.get_turn_count(),
        "message_count": len(session.messages),
    }


@app.delete("/sessions/{session_id}")
def delete_session(session_id: str):
    """
    删除会话

    删除指定的会话，释放内存资源。
    """
    session_store = get_session_store()
    deleted = session_store.delete_session(session_id)

    if not deleted:
        raise HTTPException(status_code=404, detail="会话不存在或已过期")

    return {
        "message": "会话已删除",
        "session_id": session_id
    }


@app.get("/sessions")
def list_sessions():
    """
    列出所有活跃会话

    返回当前所有活跃会话的ID列表（仅返回ID，不含详细内容）。
    """
    session_store = get_session_store()
    session_ids = session_store.list_sessions()
    return {
        "count": len(session_ids),
        "sessions": session_ids
    }
