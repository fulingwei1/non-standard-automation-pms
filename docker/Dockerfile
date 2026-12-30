# 多阶段构建 Dockerfile
FROM python:3.11-slim AS builder

WORKDIR /app

# 安装构建依赖
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    make \
    libffi-dev \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY api/requirements.txt ./requirements.txt

# 安装 Python 依赖
RUN pip install --no-cache-dir --user -r requirements.txt

# 生产阶段
FROM python:3.11-slim

WORKDIR /app

# 安装运行时依赖
RUN apt-get update && apt-get install -y \
    curl \
    poppler-utils \
    tesseract-ocr \
    tesseract-ocr-chi-sim \
    tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

# 从 builder 阶段复制已安装的包
COPY --from=builder /root/.local /root/.local

# 确保脚本在 PATH 中
ENV PATH=/root/.local/bin:$PATH

# 复制应用代码（uploads/logs 常被 gitignore，目录在镜像内创建）
COPY app/ ./app/
COPY migrations/ ./migrations/
COPY scripts/ ./scripts/
# 可选种子/样例数据；编排会挂载 volume 覆盖 /app/data
COPY data/ ./data/

# uploads、logs 不入库；compose 挂载 volume 时仍需保证路径存在
RUN mkdir -p data uploads logs && \
    chmod 755 data uploads logs

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# 暴露端口
EXPOSE 8000

# 健康检查（应用导入路由较多，冷启动 start-period 需留足）
HEALTHCHECK --interval=15s --timeout=10s --start-period=120s --retries=10 \
    CMD curl -f http://localhost:8000/health || exit 1

# 默认单 worker；生产可设 UVICORN_WORKERS=2/4
ENV UVICORN_WORKERS=1
ENTRYPOINT ["/entrypoint.sh"]
