# 咪璐库 · HTTP 服务镜像
#
# 本地开发用的 Python 版本写在 .python-version，镜像固定 3.11（和 pyproject 的
# requires-python 对齐），所以 .dockerignore 把 .python-version 排除了，
# 免得容器里的 uv 跟着本地小版本重建环境。
FROM python:3.11-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# 先只装第三方依赖，利用缓存。项目本体要等代码拷进来才开始装，
# 否则 hatchling 找不到 README.md 会直接失败。
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# .env、data/secrets、日志、*.db 由 .dockerignore 挡在外面
COPY . .
RUN uv sync --frozen --no-dev

# 数据集从仓库里的种子解压，构建过程不联网
RUN uv run python scripts/bootstrap_data.py --verify

ENV MIRUKU_MOCK=0 \
    PYTHONUNBUFFERED=1

EXPOSE 8000

# 容器里得监听 0.0.0.0 才能被端口映射访问；对外暴露时请只映射到本机回环：
#   docker run --rm -p 127.0.0.1:8000:8000 miruku
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"]

CMD ["uv", "run", "--no-dev", "uvicorn", "miruku.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
