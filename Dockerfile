# DRG-PaySwitch Dockerfile
# 基于 python:3.11-slim 构建

FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 安装系统依赖（用于某些 Python 包的编译）
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件并安装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制应用代码
COPY . .

# 创建必要目录
RUN mkdir -p data logs

# 暴露端口
# API 服务: 8000
# Streamlit Web UI: 8501
EXPOSE 8000 8501

# 启动命令
# 默认启动 API 服务
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]