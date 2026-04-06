# DRG-PaySwitch

DRG与项目付费最优策略分析器 — 对比同一病例按DRG结算与按项目付费的医院理论收入差异，输出最优结算策略建议和策略台账，LLM辅助生成通俗解释。

## 核心功能

- **数据适配层**：支持加载DRG权重表和医疗服务价格目录
- **双模计算引擎**：同时计算DRG结算收入和项目付费理论收入
- **策略对比与推荐**：根据差值阈值智能推荐最优结算方式
- **LLM解释生成**：调用Claude API生成通俗易懂的策略解释
- **CLI+Web双接口**：支持命令行批量分析和Web界面交互

## 技术栈

- Python 3.11+
- FastAPI + Streamlit（Web服务）
- Typer（CLI）
- Pydantic（数据校验）
- Rich（美化输出）
- Anthropic API（LLM解释）

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置

复制并编辑配置文件：

```bash
cp config.yaml.example config.yaml
```

在 `config.yaml` 中配置：
- `drg_rate`: DRG付费标准费率
- `drg_weight_file`: DRG权重表路径
- `price_catalog_file`: 医疗服务价格目录路径
- `llm_api_key`: Anthropic API Key

### CLI 使用

#### 全局参数

```bash
python -m src --help
```

输出：
```
╭──────────────────────────────────────────────────────────╮
│  DRG与项目付费最优策略分析器                               │
╰──────────────────────────────────────────────────────────╯

 Usage: python -m src [OPTIONS] COMMAND [ARGS]...

 Options:
   --install-completion  安装命令补全
   --show-completion     显示命令补全
   --help               显示帮助信息

 Commands:
   analyze   分析单病例的 DRG 结算与项目付费最优策略
   batch     批量分析多个病例的结算策略
   serve     启动 FastAPI Web 服务
   version   显示版本信息
```

#### 单病例分析

```bash
python -m src analyze --case-file data/sample_case_1.json --drg-rate 12000
```

输出示例：
```
✅ 正在加载配置和数据...
✅ LLM 解释已启用 (模型: claude-sonnet-4-20250514)
✅ 病例解析成功: P001
🔄 正在计算结算策略...
🔄 正在生成 LLM 解释...

╔══════════════════════════════════════════════════════════════════╗
║                    DRG-PaySwitch 分析结果                          ║
╠══════════════════════════════════════════════════════════════════╣
║ 患者ID: P001          病组: ES31-FL-31 (阑尾炎伴复杂性阑尾炎)       ║
║ 住院天数: 7天                                                  ║
╠══════════════════════════════════════════════════════════════════╣
║ DRG结算收入:        ¥9,600.00                                   ║
║ 项目付费收入:       ¥25.00                                       ║
║ 差值:               ¥9,575.00 (+38,200.0%)                      ║
╠══════════════════════════════════════════════════════════════════╣
║ 💡 推荐策略: DRG结算                                             ║
╠══════════════════════════════════════════════════════════════════╣
║ 📋 解释:                                                       ║
║ 本病例DRG结算收入显著高于项目付费，医院选择DRG结算方式可获得更高...   ║
╚══════════════════════════════════════════════════════════════════╝
```

**常用选项：**

| 选项 | 说明 | 示例 |
|------|------|------|
| `--case-file`, `-f` | 病例文件路径 (JSON/CSV) | `-f data/sample_case_1.json` |
| `--drg-rate`, `-r` | DRG付费标准费率 (元) | `-r 12000` |
| `--threshold`, `-t` | 差异阈值 (默认0.05即5%) | `-t 0.1` |
| `--no-llm` | 禁用LLM，使用本地降级解释 | `--no-llm` |
| `--output`, `-o` | 输出结果到JSON文件 | `-o result.json` |
| `--config` | 配置文件路径 | `--config my-config.yaml` |

#### 批量分析

```bash
python -m src batch --input data/sample_batch.csv --output batch_result.csv
```

输出示例：
```
✅ 正在加载配置和数据...
📂 共 10 个病例，开始分析...

╔═══════════════════════════════════════════════════════════════╗
║                    批量分析汇总报告                              ║
╠═══════════════════════════════════════════════════════════════╣
║ 总病例数:          10                                          ║
║ 推荐DRG结算:       8 (80.0%)                                    ║
║ 推荐项目付费:       2 (20.0%)                                    ║
║ 平均差值:          ¥4,832.50                                    ║
╚═══════════════════════════════════════════════════════════════╝

╔════════════════════╦═══════════════╦═════════════╦═════════════╦══════════════╦════════════════╗
║ 患者ID            ║ DRG代码        ║ DRG收入     ║ 项目收入     ║ 差值         ║ 推荐          ║
╠════════════════════╬═══════════════╬═════════════╬═════════════╬══════════════╬════════════════╣
║ P0001             ║ ES31-FL-31     ║ ¥9,600.00   ║ ¥25.00      ║ ¥9,575.00    ║ DRG结算       ║
║ P0002             ║ IJ39-FL-21     ║ ¥8,000.00   ║ ¥6,500.00   ║ ¥1,500.00    ║ DRG结算       ║
║ P0003             ║ FM41-FL-11     ║ ¥12,500.00  ║ ¥18,000.00  ║ ¥-5,500.00   ║ 项目付费       ║
║ ...               ║ ...            ║ ...         ║ ...         ║ ...          ║ ...           ║
╚════════════════════╩═══════════════╩═════════════╩═════════════╩══════════════╩════════════════╝

✅ 汇总结果已保存到: batch_result.csv
```

**批量分析输入 CSV 格式：**

```csv
patient_id,drg_code,inpatient_days,orders_json
P001,ES31-FL-31,7,"[{""item_code"":""001"",""item_name"":""阑尾切除术"",""quantity"":1,""unit_price"":1200}]"
P002,IJ39-FL-21,5,"[{""item_code"":""002"",""item_name"":""心梗介入治疗"",""quantity"":1,""unit_price"":6500}]"
```

#### 启动 Web 服务

```bash
# 启动 API 服务（默认端口 8000）
python -m src serve

# 指定端口和地址
python -m src serve --port 9000 --host 127.0.0.1
```

输出：
```
🔄 启动 DRG-PaySwitch API 服务...
  地址: http://0.0.0.0:8000
  文档: http://0.0.0.0:8000/docs

按 Ctrl+C 停止服务
```

### Web UI

启动 API 服务后，另开终端启动 Streamlit 界面：

```bash
streamlit run web_app/main.py --server.port 8501
```

然后访问 http://localhost:8501 使用 Web 界面。

![DRG-PaySwitch Web UI](web_app/screenshot.png)

Web UI 功能：
- 左侧输入病例信息（患者ID、DRG代码、住院天数、医嘱明细）
- 右侧实时展示分析结果（DRG收入、项目付费收入、差值、推荐策略）
- 支持批量 CSV 上传
- 支持价格目录关键词搜索
- 深色/浅色主题切换

## 项目结构

```
drg-pay-switch/
├── README.md
├── requirements.txt
├── config.yaml.example
├── .gitignore
├── buymeacoffee.png
├── data/
│   ├── drg_weights_sample.csv
│   ├── price_catalog_sample.csv
│   └── sample_*.json/csv
├── src/
│   ├── __init__.py
│   ├── __main__.py
│   ├── config.py
│   ├── api/
│   ├── cli/
│   ├── data/
│   ├── engine/
│   ├── llm/
│   └── reports/
└── templates/
```

## 配置说明

`config.yaml` 完整字段说明：

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `drg_rate` | float | DRG付费标准费率（元） | `12000` |
| `drg_weight_file` | string | DRG权重表CSV文件路径 | `data/drg_weights_sample.csv` |
| `price_catalog_file` | string | 医疗服务价格目录CSV路径 | `data/price_catalog_sample.csv` |
| `cmi_factor` | float | CMI校正系数（默认1.0） | `1.0` |
| `llm_api_key` | string | Anthropic API密钥 | `sk-...` |
| `llm_model` | string | LLM模型名称 | `claude-sonnet-4-20250514` |
| `llm_base_url` | string | LLM API地址（支持自定义） | `https://api.anthropic.com` |
| `llm_temperature` | float | LLM温度参数（0-1） | `0.7` |
| `llm_max_tokens` | int | LLM最大输出token数 | `1024` |
| `log_level` | string | 日志级别 | `INFO` |

**环境变量覆盖**：可设置 `ANTHROPIC_API_KEY` 环境变量覆盖配置文件中的 `llm_api_key`。

## Docker 部署

### 快速启动

```bash
# 构建并启动所有服务
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f
```

服务启动后：
- API 服务：http://localhost:8000
- API 文档：http://localhost:8000/docs
- Web UI：http://localhost:8501

### 环境变量配置

创建 `.env` 文件：

```bash
ANTHROPIC_API_KEY=your_key_here
DRG_RATE=12000
CONFIG_PATH=/app/config.yaml
```

### 手动 Docker 构建

```bash
# 构建镜像
docker build -t drg-payswitch .

# 运行 API 服务
docker run -p 8000:8000 \
  -e ANTHROPIC_API_KEY=your_key \
  drg-payswitch python -m src serve

# 运行 Web UI
docker run -p 8501:8501 \
  -e ANTHROPIC_API_KEY=your_key \
  drg-payswitch streamlit run web_app/main.py
```

## 常见问题

**Q: 运行提示 `ANTHROPIC_API_KEY` 未设置？**
A: LLM解释功能需要API密钥。可在`config.yaml`中配置`llm_api_key`，或设置环境变量`ANTHROPIC_API_KEY`。如不使用LLM，可加`--no-llm`参数运行。

**Q: 批量分析时提示文件格式错误？**
A: 确保CSV包含必需列：`patient_id`、`drg_code`、`inpatient_days`、`orders_json`。`orders_json`列应为JSON格式的医嘱数组。

**Q: DRG结算收入与预期不符？**
A: 检查`config.yaml`中`drg_rate`（费率）和`drg_weight_file`（权重表路径）配置是否正确。可用`--drg-rate`参数临时覆盖。

**Q: 医嘱项目未计入项目付费？**
A: 确保医嘱的`item_code`在价格目录`price_catalog_sample.csv`中存在。如不存在，该项目会被标记为"未定价"。

**Q: Docker服务无法启动？**
A: 检查端口占用：`lsof -i :8000`和`lsof -i :8501`。确保`.env`文件中API Key配置正确。

**Q: 如何调整推荐策略的阈值？**
A: 使用`--threshold`参数，如`--threshold 0.1`表示10%差异阈值。也可在`config.yaml`中配置`default_threshold`。

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
