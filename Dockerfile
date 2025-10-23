# --- STAGE 1: Builder ---
# 使用完整的Python镜像作为构建环境，安装依赖
FROM python:3.9 as builder

WORKDIR /build

# 仅复制requirements.txt并安装，以利用Docker的层缓存
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- STAGE 2: Final ---
# 使用轻量的slim镜像作为最终的生产环境
FROM python:3.9-slim

WORKDIR /app

# 从构建环境中复制已安装的依赖包
COPY --from=builder /usr/local/lib/python3.9/site-packages /usr/local/lib/python3.9/site-packages

# 复制应用代码
COPY . .

# 安装curl用于健康检查
RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*

# 声明应用将在5000端口运行
EXPOSE 5000

# 健康检查：每30秒检查一次/health端点，超时5秒
# 启动延迟15秒，给应用足够的时间启动
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -f http://localhost:5000/health || exit 1

# 容器启动命令
CMD ["python", "app.py"]