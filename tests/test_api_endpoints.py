"""
端到端 API 测试
测试所有主要 API 端点：/health、/analyze、/catalogs、/batch-analyze
"""

import pytest
import json
import io
from pathlib import Path
from fastapi.testclient import TestClient


# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def client():
    """创建测试客户端"""
    import os
    os.environ["CONFIG_PATH"] = str(PROJECT_ROOT / "config.yaml.example")

    from src.api.main import app
    with TestClient(app) as c:
        yield c


class TestHealthEndpoint:
    """健康检查端点测试"""

    def test_health_returns_200(self, client):
        """测试 /health 返回 200 状态码"""
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_response_structure(self, client):
        """测试 /health 响应结构"""
        response = client.get("/health")
        data = response.json()

        assert "status" in data
        assert "service" in data
        assert "version" in data

        assert data["status"] == "ok"
        assert data["service"] == "drg-pay-switch-api"
        assert data["version"] == "0.1.0"


class TestCatalogsEndpoint:
    """目录查询端点测试"""

    def test_catalogs_summary_format(self, client):
        """测试 /catalogs 返回目录摘要"""
        response = client.get("/catalogs")
        assert response.status_code == 200

        data = response.json()
        assert "drg_count" in data
        assert "price_items_count" in data
        assert "categories" in data

        # DRG 数量应该大于 0
        assert data["drg_count"] > 0
        # 价格项目数量应该大于 0
        assert data["price_items_count"] > 0
        # categories 应该是列表
        assert isinstance(data["categories"], list)

    def test_catalogs_full_format(self, client):
        """测试 /catalogs/full 返回完整列表"""
        response = client.get("/catalogs/full")
        assert response.status_code == 200

        data = response.json()
        assert "drg_weights" in data
        assert "price_catalog" in data

        # DRG 权重列表
        drg_weights = data["drg_weights"]
        assert isinstance(drg_weights, list)
        if len(drg_weights) > 0:
            first_drg = drg_weights[0]
            assert "drg_code" in first_drg
            assert "drg_name" in first_drg
            assert "weight" in first_drg

        # 价格目录列表
        price_catalog = data["price_catalog"]
        assert isinstance(price_catalog, list)
        if len(price_catalog) > 0:
            first_item = price_catalog[0]
            assert "item_code" in first_item
            assert "item_name" in first_item
            assert "unit_price" in first_item


class TestAnalyzeEndpoint:
    """单病例分析端点测试"""

    def test_analyze_basic_case(self, client):
        """测试基本病例分析"""
        request_data = {
            "patient_id": "TEST001",
            "drg_code": "FR01",
            "inpatient_days": 5,
            "orders": [
                {"item_code": "2001", "item_name": "血常规检查", "quantity": 3, "unit_price": 25.0},
                {"item_code": "5001", "item_name": "阑尾切除术", "quantity": 1, "unit_price": 1200.0}
            ]
        }

        response = client.post("/analyze", json=request_data)
        assert response.status_code == 200

        data = response.json()
        assert "result" in data
        assert "using_fallback" in data

        result = data["result"]
        assert result["patient_id"] == "TEST001"
        assert result["drg_code"] == "FR01"
        assert "drg_income" in result
        assert "item_income" in result
        assert "difference" in result
        assert "difference_pct" in result
        assert "recommended_strategy" in result
        assert "reason" in result
        assert "drg_better" in result

    def test_analyze_returns_valid_income_values(self, client):
        """测试分析结果返回有效的收入数值"""
        request_data = {
            "patient_id": "TEST002",
            "drg_code": "MDCE",
            "inpatient_days": 3,
            "orders": [
                {"item_code": "3001", "item_name": "心电图检查", "quantity": 2, "unit_price": 30.0}
            ]
        }

        response = client.post("/analyze", json=request_data)
        assert response.status_code == 200

        data = response.json()
        result = data["result"]

        # 收入应该是正数
        assert result["drg_income"] > 0
        assert result["item_income"] > 0
        # 差值可以是正数或负数
        assert isinstance(result["difference"], (int, float))
        assert isinstance(result["difference_pct"], (int, float))

    def test_analyze_recommended_strategy(self, client):
        """测试推荐策略是有效的"""
        request_data = {
            "patient_id": "TEST003",
            "drg_code": "FR01",
            "inpatient_days": 5,
            "orders": [
                {"item_code": "2001", "item_name": "血常规检查", "quantity": 1, "unit_price": 25.0}
            ]
        }

        response = client.post("/analyze", json=request_data)
        assert response.status_code == 200

        data = response.json()
        result = data["result"]

        # 推荐策略应该是 "DRG结算" 或 "项目付费"
        assert result["recommended_strategy"] in ["DRG结算", "项目付费"]
        # 推荐理由应该是非空字符串
        assert isinstance(result["reason"], str)
        assert len(result["reason"]) > 0

    def test_analyze_empty_orders(self, client):
        """测试空医嘱列表 - 应返回 400 Bad Request"""
        request_data = {
            "patient_id": "TEST004",
            "drg_code": "FR01",
            "inpatient_days": 5,
            "orders": []
        }

        response = client.post("/analyze", json=request_data)
        # 空医嘱列表现在会返回 400 Bad Request
        assert response.status_code == 400

    def test_analyze_invalid_drg_code(self, client):
        """测试无效的 DRG 代码 - 现在使用默认权重返回 200"""
        request_data = {
            "patient_id": "TEST005",
            "drg_code": "INVALID",
            "inpatient_days": 5,
            "orders": [
                {"item_code": "2001", "item_name": "血常规检查", "quantity": 1, "unit_price": 25.0}
            ]
        }

        response = client.post("/analyze", json=request_data)
        # 无效 DRG 代码现在会使用默认权重，返回 200
        assert response.status_code == 200


class TestBatchAnalyzeEndpoint:
    """批量分析端点测试"""

    def test_batch_analyze_json_array(self, client):
        """测试 JSON 数组格式的批量分析"""
        cases = [
            {
                "patient_id": "BATCH001",
                "drg_code": "FR01",
                "inpatient_days": 5,
                "orders": [
                    {"item_code": "2001", "item_name": "血常规检查", "quantity": 3, "unit_price": 25.0},
                    {"item_code": "5001", "item_name": "阑尾切除术", "quantity": 1, "unit_price": 1200.0}
                ]
            },
            {
                "patient_id": "BATCH002",
                "drg_code": "MDCE",
                "inpatient_days": 3,
                "orders": [
                    {"item_code": "3001", "item_name": "心电图检查", "quantity": 2, "unit_price": 30.0}
                ]
            }
        ]

        response = client.post(
            "/batch-analyze",
            data={"cases": json.dumps(cases)}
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

    def test_batch_analyze_csv_upload(self, client):
        """测试 CSV 文件上传"""
        csv_content = """patient_id,drg_code,inpatient_days,orders_json
BATCH003,FR01,5,"[{""item_code"": ""2001"", ""item_name"": ""血常规检查"", ""quantity"": 3, ""unit_price"": 25.0}]"
BATCH004,MDCE,3,"[{""item_code"": ""3001"", ""item_name"": ""心电图检查"", ""quantity"": 2, ""unit_price"": 30.0}]"
"""
        file_obj = io.BytesIO(csv_content.encode('utf-8'))
        files = {"file": ("test_batch.csv", file_obj, "text/csv")}

        response = client.post("/batch-analyze", files=files)
        assert response.status_code == 200

        data = response.json()
        assert "results" in data
        assert len(data["results"]) == 2

    def test_batch_analyze_empty_array(self, client):
        """测试空数组"""
        response = client.post(
            "/batch-analyze",
            data={"cases": "[]"}
        )

        assert response.status_code == 200
        data = response.json()

        assert data["summary"]["total"] == 0

    def test_batch_analyze_no_input(self, client):
        """测试无输入参数"""
        response = client.post("/batch-analyze")
        assert response.status_code == 400


class TestAPIIntegration:
    """API 集成测试"""

    def test_catalogs_before_analyze(self, client):
        """测试可以先获取目录再进行分析"""
        # 先获取 DRG 目录
        catalogs_response = client.get("/catalogs")
        assert catalogs_response.status_code == 200
        catalogs_data = catalogs_response.json()
        drg_count = catalogs_data["drg_count"]

        # 使用目录中的 DRG 代码进行分析
        first_drg_response = client.get("/catalogs/full")
        assert first_drg_response.status_code == 200
        full_data = first_drg_response.json()

        if len(full_data["drg_weights"]) > 0:
            first_drg_code = full_data["drg_weights"][0]["drg_code"]

            analyze_response = client.post("/analyze", json={
                "patient_id": "INTEG001",
                "drg_code": first_drg_code,
                "inpatient_days": 1,
                "orders": [
                    {"item_code": "2001", "item_name": "血常规检查", "quantity": 1, "unit_price": 25.0}
                ]
            })
            assert analyze_response.status_code == 200

    def test_multiple_analyze_calls(self, client):
        """测试多次分析调用"""
        for i in range(3):
            response = client.post("/analyze", json={
                "patient_id": f"MULTI{i:03d}",
                "drg_code": "FR01",
                "inpatient_days": 5,
                "orders": [
                    {"item_code": "2001", "item_name": "血常规检查", "quantity": 1, "unit_price": 25.0}
                ]
            })
            assert response.status_code == 200


if __name__ == "__main__":
    pytest.main([__file__, "-v"])