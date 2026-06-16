# ============ 阶段一：构建前端（产物进 /src/webapp/static） ============
FROM node:20-alpine AS web
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
# vite.config 的 outDir 是 ../src/webapp/static → 容器内即 /src/webapp/static
RUN npm run build

# ============ 阶段二：运行时 ============
FROM python:3.12-slim
# 时区必须设：调度任务(17:30提醒/07:00同步)按本地时间跑，容器默认 UTC 会差 8 小时
ENV TZ=Asia/Shanghai PYTHONUNBUFFERED=1 PYTHONUTF8=1
RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ src/
COPY skills/ skills/
COPY migrations/ migrations/
COPY --from=web /src/webapp/static/ src/webapp/static/
# 媒体文件等运行数据落 /app/data（compose 里挂宿主机目录）
VOLUME /app/data
EXPOSE 8787
CMD ["python", "-m", "src.main"]
