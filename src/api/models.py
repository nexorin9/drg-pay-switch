"""
API 请求/响应 Pydantic 模型定义
FastAPI 接口的数据契约
"""

from pydantic import BaseModel, Field
from typing import Optional


class OrderItemRequest(BaseModel):
    """
    医嘱项目请求模型

    Attributes:
        item_code: 项目代码
        item_name: 项目名称
        quantity: 数量
        unit_price: 单价（元）
    """
    item_code: str = Field(..., description="项目代码")
    item_name: str = Field(..., description="项目名称")
    quantity: float = Field(..., ge=0, description="数量")
    unit_price: float = Field(..., ge=0, description="单价（元）")


class CaseDataRequest(BaseModel):
    """
    病例数据请求模型

    Attributes:
        patient_id: 患者ID
        drg_code: DRG代码
        orders: 医嘱列表
        inpatient_days: 住院天数
    """
    patient_id: str = Field(..., description="患者ID")
    drg_code: str = Field(..., description="DRG代码")
    orders: list[OrderItemRequest] = Field(default_factory=list, description="医嘱列表")
    inpatient_days: int = Field(default=1, ge=1, description="住院天数")


class StrategyResultResponse(BaseModel):
    """
    策略分析结果响应模型

    Attributes:
        patient_id: 患者ID
        drg_code: DRG代码
        drg_income: DRG结算收入（元）
        item_income: 项目付费收入（元）
        difference: 差值（元）
        difference_pct: 差值百分比
        recommended_strategy: 推荐策略
        reason: 推荐理由
        llm_explanation: LLM通俗解释
        drg_better: DRG结算是否更优
    """
    patient_id: str = Field(..., description="患者ID")
    drg_code: str = Field(..., description="DRG代码")
    drg_income: float = Field(..., description="DRG结算收入（元）")
    item_income: float = Field(..., description="项目付费收入（元）")
    difference: float = Field(..., description="差值（元）")
    difference_pct: float = Field(..., description="差值百分比")
    recommended_strategy: str = Field(..., description="推荐策略：DRG 或 项目付费")
    reason: str = Field(..., description="推荐理由")
    llm_explanation: Optional[str] = Field(None, description="LLM通俗解释")
    drg_better: bool = Field(..., description="DRG结算是否更优")


class AnalyzeRequest(BaseModel):
    """
    单病例分析请求模型

    Attributes:
        patient_id: 患者ID
        drg_code: DRG代码
        orders: 医嘱列表
        inpatient_days: 住院天数
        session_id: 可选的会话ID（用于多轮对话）
    """
    patient_id: str = Field(..., description="患者ID")
    drg_code: str = Field(..., description="DRG代码")
    orders: list[OrderItemRequest] = Field(default_factory=list, description="医嘱列表")
    inpatient_days: int = Field(default=1, ge=1, description="住院天数")
    session_id: Optional[str] = Field(None, description="会话ID（用于多轮对话）")


class AnalyzeResponse(BaseModel):
    """
    单病例分析响应模型

    Attributes:
        result: 策略分析结果
        using_fallback: 是否使用了降级模式（无LLM）
    """
    result: StrategyResultResponse
    using_fallback: bool = Field(False, description="是否使用了降级模式")


class CatalogSummary(BaseModel):
    """
    目录摘要模型

    Attributes:
        drg_count: DRG病组数量
        price_items_count: 价格项目数量
        categories: 价格项目类别列表
    """
    drg_count: int = Field(..., description="DRG病组数量")
    price_items_count: int = Field(..., description="价格项目数量")
    categories: list[str] = Field(..., description="价格项目类别列表")


class BatchAnalyzeResponse(BaseModel):
    """
    批量分析响应模型

    Attributes:
        results: 分析结果列表
        summary: 汇总统计
    """
    results: list[StrategyResultResponse]
    summary: dict = Field(..., description="汇总统计")


class HealthResponse(BaseModel):
    """
    健康检查响应模型

    Attributes:
        status: 服务状态
        service: 服务名称
        version: 版本号
    """
    status: str = Field(..., description="服务状态")
    service: str = Field(..., description="服务名称")
    version: str = Field(..., description="版本号")


class ErrorResponse(BaseModel):
    """
    错误响应模型

    Attributes:
        detail: 错误详情
    """
    detail: str = Field(..., description="错误详情")
