"""
DRG结算计算器
根据DRG权重和费率计算DRG结算收入
"""

import sys
from typing import Optional
from ..data.models import CaseData
from ..data.drg_weight import DRGWeightReader


# 默认DRG权重（当找不到DRG代码时使用）
DEFAULT_DRG_WEIGHT = 1.0


class DRGCalculator:
    """
    DRG结算计算器

    根据病例的DRG代码、权重表和费率计算DRG结算收入
    公式：income = weight × drg_rate × adjustment_factor
    """

    def __init__(
        self,
        drg_weights: DRGWeightReader,
        drg_rate: float,
        adjustment_factor: float = 1.0
    ):
        """
        初始化DRG计算器

        Args:
            drg_weights: DRG权重表读取器
            drg_rate: DRG付费标准费率（元/权重点）
            adjustment_factor: CMI校正系数，默认为1.0
        """
        self.drg_weights = drg_weights
        self.drg_rate = drg_rate
        self.adjustment_factor = adjustment_factor

    def calculate(self, case_data: CaseData) -> float:
        """
        计算单个病例的DRG结算收入

        Args:
            case_data: 病例数据

        Returns:
            DRG结算收入（元）
        """
        weight, used_default = self._get_weight_with_fallback(case_data.drg_code)

        income = weight * self.drg_rate * self.adjustment_factor
        return round(income, 2)

    def calculate_with_info(self, case_data: CaseData) -> dict:
        """
        计算DRG结算收入并返回详细信息

        Args:
            case_data: 病例数据

        Returns:
            包含计算结果和元数据的字典
        """
        weight, drg_info, used_default = self._get_weight_info_with_fallback(case_data.drg_code)

        income = weight * self.drg_rate * self.adjustment_factor

        return {
            'patient_id': case_data.patient_id,
            'drg_code': case_data.drg_code,
            'drg_name': drg_info.get('drg_name', '') if drg_info else '',
            'weight': weight,
            'drg_rate': self.drg_rate,
            'adjustment_factor': self.adjustment_factor,
            'drg_income': round(income, 2),
            'inpatient_days': case_data.inpatient_days,
            'used_default_weight': used_default,
            'warning': f"DRG代码 {case_data.drg_code} 未找到，使用默认权重 {DEFAULT_DRG_WEIGHT}" if used_default else None
        }

    def _get_weight_with_fallback(self, drg_code: str) -> tuple[float, bool]:
        """
        获取DRG权重，找不到时使用默认值并发出警告

        Args:
            drg_code: DRG代码

        Returns:
            (权重值, 是否使用了默认权重) 元组
        """
        weight = self.drg_weights.get_weight(drg_code)
        if weight is not None:
            return weight, False

        # 使用默认权重并发出警告
        print(f"警告: 未找到DRG代码 {drg_code}，使用默认权重 {DEFAULT_DRG_WEIGHT}", file=sys.stderr)
        return DEFAULT_DRG_WEIGHT, True

    def _get_weight_info_with_fallback(self, drg_code: str) -> tuple[float, Optional[dict], bool]:
        """
        获取DRG完整信息，找不到时使用默认值并发出警告

        Args:
            drg_code: DRG代码

        Returns:
            (权重值, DRG信息字典, 是否使用了默认权重) 元组
        """
        drg_info = self.drg_weights.get_info(drg_code)
        if drg_info is not None:
            return drg_info['weight'], drg_info, False

        # 使用默认权重并发出警告
        print(f"警告: 未找到DRG代码 {drg_code}，使用默认权重 {DEFAULT_DRG_WEIGHT}", file=sys.stderr)
        return DEFAULT_DRG_WEIGHT, None, True

    def get_cmi(self) -> float:
        """
        获取当前CMI校正系数

        Returns:
            CMI校正系数
        """
        return self.adjustment_factor

    def set_cmi(self, cmi: float) -> None:
        """
        设置CMI校正系数

        Args:
            cmi: 新的CMI校正系数
        """
        if cmi <= 0:
            raise ValueError("CMI校正系数必须大于0")
        self.adjustment_factor = cmi


def calculate_drg_income(
    case_data: CaseData,
    drg_weights: DRGWeightReader,
    drg_rate: float,
    adjustment_factor: float = 1.0
) -> float:
    """
    便捷函数：计算DRG结算收入

    Args:
        case_data: 病例数据
        drg_weights: DRG权重表读取器
        drg_rate: DRG付费标准费率
        adjustment_factor: CMI校正系数

    Returns:
        DRG结算收入（元）
    """
    calculator = DRGCalculator(drg_weights, drg_rate, adjustment_factor)
    return calculator.calculate(case_data)