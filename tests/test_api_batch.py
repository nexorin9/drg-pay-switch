"""
batch-analyze API 端点测试
"""

import pytest
from pathlib import Path
from fastapi.testclient import TestClient
import json
import io
import csv


# 需要从项目根目录运行测试
PROJECT_ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def client():
    """创建测试客户端"""
    # 需要先设置环境变量使用本地配置
    import os
    os.environ["CONFIG_PATH"] = str(PROJECT_ROOT / "config.yaml.example")

    from src.api.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def sample_csv_content():
    """示例 CSV 内容"""
    return """patient_id,drg_code,inpatient_days,orders_json
P001,FR01,5,"[{""item_code"": ""2001"", ""item_name"": ""血常规检查"", ""quantity"": 3, ""unit_price"": 25.0}, {""item_code"": ""5001"", ""item_name"": ""阑尾切除术"", ""quantity"": 1, ""unit_price"": 1200.0}]"
P002,MDCE,3,"[{""item_code"": ""3001"", ""item_name"": ""心电图检查"", ""quantity"": 2, ""unit_price"": 30.0}]"
"""


@pytest.fixture
def sample_json_cases():
    """示例 JSON 病例数组"""
    return [
        {
            "patient_id": "P001",
            "drg_code": "FR01",
            "inpatient_days": 5,
            "orders": [
                {"item_code": "2001", "item_name": "血常规检查", "quantity": 3, "unit_price": 25.0},
                {"item_code": "5001", "item_name": "阑尾切除术", "quantity": 1, "unit_price": 1200.0}
            ]
        },
        {
            "patient_id": "P002",
            "drg_code": "MDCE",
            "inpatient_days": 3,
            "orders": [
                {"item_code": "3001", "item_name": "心电图检查", "quantity": 2, "unit_price": 30.0}
            ]
        }
    ]


class TestBatchAnalyzeEndpoint:
    """batch-analyze 端点测试"""

    def test_batch_analyze_with_json(self, client, sample_json_cases):
        """测试 JSON 数组格式的批量分析"""
        response = client.post(
            "/batch-analyze",
            data={"cases": json.dumps(sample_json_cases)},
        )

        assert response.status_code == 200
        data = response.json()

        assert "results" in data
        assert "summary" in data
        assert len(data["results"]) == 2

        # 检查汇总统计
        summary = data["summary"]
        assert summary["total"] == 2
        assert summary["recommended_drg"] + summary["recommended_item"] == 2
        assert "avg_difference" in summary

    def test_batch_analyze_with_csv(self, client, sample_csv_content):
        """测试 CSV 文件上传的批量分析"""
        # 创建 CSV 文件（需要 BytesIO，不能用 StringIO）
        file_obj = io.BytesIO(sample_csv_content.encode('utf-8'))
        files = {"file": ("test_batch.csv", file_obj, "text/csv")}

        response = client.post("/batch-analyze", files=files)

        assert response.status_code == 200
        data = response.json()

        assert "results" in data
        assert "summary" in data
        assert len(data["results"]) == 2

        # 检查结果结构
        first_result = data["results"][0]
        assert "patient_id" in first_result
        assert "drg_code" in first_result
        assert "drg_income" in first_result
        assert "item_income" in first_result
        assert "difference" in first_result
        assert "recommended_strategy" in first_result

    def test_batch_analyze_empty_cases(self, client):
        """测试空数组"""
        response = client.post(
            "/batch-analyze",
            data={"cases": "[]"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["summary"]["total"] == 0
        assert data["summary"]["recommended_drg"] == 0
        assert data["summary"]["recommended_item"] == 0

    def test_batch_analyze_no_input(self, client):
        """测试无输入参数"""
        response = client.post("/batch-analyze")

        assert response.status_code == 400
        assert "file" in response.json()["detail"].lower() or "cases" in response.json()["detail"].lower()

    def test_batch_analyze_invalid_json(self, client):
        """测试无效 JSON"""
        response = client.post(
            "/batch-analyze",
            data={"cases": "not valid json"},
        )

        assert response.status_code == 400

    def test_batch_analyze_missing_required_fields(self, client):
        """测试缺少必填字段"""
        cases = [
            {
                "patient_id": "P001",
                # 缺少 drg_code
                "orders": []
            }
        ]

        response = client.post(
            "/batch-analyze",
            data={"cases": json.dumps(cases)},
        )

        assert response.status_code == 200
        data = response.json()
        # 应该记录错误
        assert data["summary"]["errors_count"] >= 1

    def test_batch_analyze_summary_statistics(self, client):
        """测试汇总统计的准确性"""
        cases = [
            {
                "patient_id": "P001",
                "drg_code": "FR01",  # 权重 1.30
                "inpatient_days": 5,
                "orders": [
                    {"item_code": "2001", "item_name": "血常规检查", "quantity": 1, "unit_price": 25.0}
                ]
            },
            {
                "patient_id": "P002",
                "drg_code": "FR01",  # 同一 DRG
                "inpatient_days": 5,
                "orders": [
                    {"item_code": "2001", "item_name": "血常规检查", "quantity": 1, "unit_price": 25.0}
                ]
            }
        ]

        response = client.post(
            "/batch-analyze",
            data={"cases": json.dumps(cases)},
        )

        assert response.status_code == 200
        data = response.json()

        summary = data["summary"]
        # 两个病例 DRG 收入相同，都推荐 DRG
        assert summary["total"] == 2
        assert summary["recommended_drg"] == 2
        assert summary["recommended_item"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
