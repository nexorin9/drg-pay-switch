"""
项目付费计算器
根据病例的医嘱明细和医疗服务价格目录计算项目付费理论收入
"""

import sys
from typing import Optional
from ..data.models import CaseData, OrderItem
from ..data.price_catalog import PriceCatalogReader


class ItemCalculator:
    """
    项目付费计算器

    根据病例的医嘱明细和价格目录计算项目付费收入
    逐项累加所有医嘱的收费
    """

    # 药品加成比例（供参考，实际加成已体现在价格目录中）
    DRUG_MARKUP_RATE = 0.0
    # 耗材加成比例（供参考，实际加成已体现在价格目录中）
    CONSUMABLE_MARKUP_RATE = 0.0

    def __init__(self, price_catalog: PriceCatalogReader):
        """
        初始化项目付费计算器

        Args:
            price_catalog: 医疗服务价格目录读取器
        """
        self.price_catalog = price_catalog

    def calculate(self, case_data: CaseData) -> float:
        """
        计算单个病例的项目付费总收入

        Args:
            case_data: 病例数据

        Returns:
            项目付费总收入（元）
        """
        total = 0.0
        unpriced_count = 0
        for order in case_data.orders:
            order_total = self._calculate_order_price(order)
            if order_total == 0.0 and order.unit_price == 0.0:
                # 检查是否是真的未定价（不是因为order本身单价为0）
                catalog_info = self.price_catalog.get_info(order.item_code)
                if catalog_info is None:
                    unpriced_count += 1
            total += order_total

        # 如果有未定价项目，发出警告
        if unpriced_count > 0:
            print(
                f"警告: 病例 {case_data.patient_id} 存在 {unpriced_count} 个未定价项目，"
                f"总费用可能不完整。请检查医嘱项目代码是否正确。",
                file=sys.stderr
            )

        return round(total, 2)

    def calculate_with_breakdown(self, case_data: CaseData) -> dict:
        """
        计算项目付费收入并返回详细分解

        Args:
            case_data: 病例数据

        Returns:
            包含总收入和分项明细的字典
        """
        breakdown = {
            'patient_id': case_data.patient_id,
            'drg_code': case_data.drg_code,
            'inpatient_days': case_data.inpatient_days,
            'items': [],
            'category_summary': {},
            'total': 0.0,
            'unpriced_items': [],
            'has_unpriced': False,
            'warning': None
        }

        for order in case_data.orders:
            order_info = self._calculate_order_detail(order)
            breakdown['items'].append(order_info)

            if order_info['status'] == 'priced':
                breakdown['total'] += order_info['total_price']
                category = order_info['category']
                if category not in breakdown['category_summary']:
                    breakdown['category_summary'][category] = 0.0
                breakdown['category_summary'][category] += order_info['total_price']
            else:
                breakdown['unpriced_items'].append({
                    'item_code': order.item_code,
                    'item_name': order.item_name,
                    'reason': order_info['reason']
                })
                breakdown['has_unpriced'] = True

        # 添加警告信息
        if breakdown['has_unpriced']:
            unpriced_count = len(breakdown['unpriced_items'])
            breakdown['warning'] = (
                f"存在 {unpriced_count} 个未定价项目，总费用可能不完整。"
                "请检查医嘱项目代码是否在价格目录中存在。"
            )

        breakdown['total'] = round(breakdown['total'], 2)
        for cat in breakdown['category_summary']:
            breakdown['category_summary'][cat] = round(breakdown['category_summary'][cat], 2)

        return breakdown

    def _calculate_order_price(self, order: OrderItem) -> float:
        """
        计算单个医嘱项目的价格

        Args:
            order: 医嘱项目

        Returns:
            该医嘱的总费用
        """
        # 优先使用医嘱自带的单价
        if order.unit_price > 0:
            return order.quantity * order.unit_price

        # 否则从价格目录查询
        catalog_info = self.price_catalog.get_info(order.item_code)
        if catalog_info:
            return order.quantity * catalog_info['unit_price']

        # 无法确定价格，返回0并由调用方处理
        return 0.0

    def _calculate_order_detail(self, order: OrderItem) -> dict:
        """
        计算单个医嘱项目的详细信息

        Args:
            order: 医嘱项目

        Returns:
            包含计算结果的字典
        """
        result = {
            'item_code': order.item_code,
            'item_name': order.item_name,
            'quantity': order.quantity,
            'unit_price': order.unit_price,
            'total_price': 0.0,
            'status': 'priced',
            'category': 'unknown',
            'source': 'order'
        }

        # 先从价格目录获取类别信息（即使使用医嘱自带单价，也需要类别）
        catalog_info = self.price_catalog.get_info(order.item_code)
        if catalog_info:
            result['category'] = catalog_info['category']

        # 优先使用医嘱自带的单价
        if order.unit_price > 0:
            result['unit_price'] = order.unit_price
            result['source'] = 'order'
        elif catalog_info:
            # 使用目录价格
            result['unit_price'] = catalog_info['unit_price']
            result['source'] = 'catalog'
        else:
            # 无法确定价格
            result['status'] = 'unpriced'
            result['reason'] = f"项目代码 {order.item_code} 在价格目录中不存在"
            return result

        result['total_price'] = round(result['quantity'] * result['unit_price'], 2)

        # 根据类别应用特殊处理（可扩展）
        result = self._apply_category_rules(result)

        return result

    def _apply_category_rules(self, order_detail: dict) -> dict:
        """
        根据项目类别应用特殊规则（可扩展）

        Args:
            order_detail: 订单明细

        Returns:
            处理后的订单明细
        """
        category = order_detail.get('category', '').lower()

        # 目前价格目录中的价格已经是最终价格，无需额外加成
        # 此方法预留扩展用，例如：
        # - 药品加成（如需15%加成）
        # - 耗材加成
        # - 特殊项目减免

        return order_detail

    def get_category_income(self, case_data: CaseData) -> dict[str, float]:
        """
        按类别统计收入

        Args:
            case_data: 病例数据

        Returns:
            类别 -> 收入的字典
        """
        breakdown = self.calculate_with_breakdown(case_data)
        return breakdown['category_summary']

    def validate_orders(self, case_data: CaseData) -> list[dict]:
        """
        验证医嘱列表，检查无法定价的项目

        Args:
            case_data: 病例数据

        Returns:
            无法定价的项目列表
        """
        breakdown = self.calculate_with_breakdown(case_data)
        return breakdown['unpriced_items']


def calculate_item_income(
    case_data: CaseData,
    price_catalog: PriceCatalogReader
) -> float:
    """
    便捷函数：计算项目付费收入

    Args:
        case_data: 病例数据
        price_catalog: 价格目录读取器

    Returns:
        项目付费总收入（元）
    """
    calculator = ItemCalculator(price_catalog)
    return calculator.calculate(case_data)