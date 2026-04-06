# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/lang/zh-CN/).

## [0.1.0] - 2026-04-06

### Added
- DRG结算与项目付费双模计算引擎
- 策略对比与推荐生成器（阈值可配置）
- LLM解释生成器（支持 Claude API，含本地降级路径）
- CLI 命令行工具（analyze、batch、serve、reports）
- FastAPI Web 服务（/analyze、/catalogs、/batch-analyze）
- Streamlit Web UI（深色主题、价格目录搜索、批量上传）
- 策略效果追踪与历史分析报告（季度报告、matplotlib 图表）
- 策略台账导出（HIS 兼容 JSON/CSV 格式）
- Docker 部署支持（Dockerfile + docker-compose）
- 116 个单元测试用例，核心模块覆盖率 >= 94%
- 13 个边界情况测试用例
- 完整样例数据（3 个单病例 + 10 个批量病例）
