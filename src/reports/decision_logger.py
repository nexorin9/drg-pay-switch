"""
策略决策日志记录器

将每次分析的病例、推荐策略追加到 data/decision_log.jsonl
支持事后录入实际结算方式，用于生成季度/年度策略效果报告。
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import pydantic
from pydantic import BaseModel


class DecisionLogEntry(BaseModel):
    """
    单条决策日志条目

    Attributes:
        timestamp: 记录时间（ISO 格式）
        patient_id: 患者ID
        drg_code: DRG代码
        recommended_strategy: 推荐策略（DRG结算 或 项目付费）
        actual_strategy: 实际结算方式（事后录入，可为空）
        drg_income: DRG结算收入
        item_income: 项目付费收入
        difference: 差值（DRG - 项目）
        difference_pct: 差值百分比
        source: 数据来源（cli / api / batch）
    """
    timestamp: str
    patient_id: str
    drg_code: str
    recommended_strategy: str
    actual_strategy: Optional[str] = None
    drg_income: float
    item_income: float
    difference: float
    difference_pct: float
    source: str = "cli"

    def model_dump(self, **kwargs):
        data = super().model_dump(**kwargs)
        return data


class DecisionLogger:
    """
    决策日志记录器

    将每次分析的策略决策追加到 JSONL 文件，
    支持后续生成季度/年度效果报告。
    """

    def __init__(self, log_path: Optional[Path] = None):
        """
        初始化决策日志记录器

        Args:
            log_path: 日志文件路径，默认使用 data/decision_log.jsonl
        """
        if log_path is None:
            # 相对于项目根目录
            project_root = Path(__file__).parent.parent.parent
            log_path = project_root / "data" / "decision_log.jsonl"
        self.log_path = Path(log_path)
        # 确保目录存在
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def log(
        self,
        patient_id: str,
        drg_code: str,
        recommended_strategy: str,
        drg_income: float,
        item_income: float,
        difference: float,
        difference_pct: float,
        actual_strategy: Optional[str] = None,
        source: str = "cli"
    ) -> None:
        """
        追加一条决策日志

        Args:
            patient_id: 患者ID
            drg_code: DRG代码
            recommended_strategy: 推荐策略
            drg_income: DRG结算收入
            item_income: 项目付费收入
            difference: 差值
            difference_pct: 差值百分比
            actual_strategy: 实际结算方式（可选，事后录入）
            source: 数据来源（cli / api / batch）
        """
        entry = DecisionLogEntry(
            timestamp=datetime.now().isoformat(),
            patient_id=patient_id,
            drg_code=drg_code,
            recommended_strategy=recommended_strategy,
            actual_strategy=actual_strategy,
            drg_income=drg_income,
            item_income=item_income,
            difference=difference,
            difference_pct=difference_pct,
            source=source
        )
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry.model_dump(), ensure_ascii=False) + "\n")

    def update_actual_strategy(
        self,
        patient_id: str,
        actual_strategy: str,
        timestamp: Optional[str] = None
    ) -> bool:
        """
        更新某条日志的实际结算方式（事后录入）

        Args:
            patient_id: 患者ID
            actual_strategy: 实际结算方式（DRG结算 或 项目付费）
            timestamp: 指定时间戳（可选，默认匹配最新一条）

        Returns:
            是否更新成功
        """
        if not self.log_path.exists():
            return False

        # 读取所有条目
        entries = []
        with open(self.log_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(json.loads(line))

        if not entries:
            return False

        # 找到匹配 patient_id 的最新条目
        # 如果指定了 timestamp，则优先匹配
        matched_idx = -1
        if timestamp:
            for i, e in enumerate(entries):
                if e["patient_id"] == patient_id and e["timestamp"] == timestamp:
                    matched_idx = i
                    break
        else:
            # 找最新一条
            for i in range(len(entries) - 1, -1, -1):
                if entries[i]["patient_id"] == patient_id:
                    matched_idx = i
                    break

        if matched_idx == -1:
            return False

        entries[matched_idx]["actual_strategy"] = actual_strategy

        # 重写文件
        with open(self.log_path, "w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")

        return True

    def read_logs(self) -> list[DecisionLogEntry]:
        """
        读取所有决策日志

        Returns:
            决策日志条目列表
        """
        if not self.log_path.exists():
            return []

        entries = []
        with open(self.log_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(DecisionLogEntry(**json.loads(line)))
        return entries

    def count(self) -> int:
        """返回日志条目总数"""
        if not self.log_path.exists():
            return 0
        with open(self.log_path, "r", encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
