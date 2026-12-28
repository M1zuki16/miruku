# 常用命令。Windows 上没有 make 就用 .\scripts\tasks.ps1，目标名字一样。
.PHONY: help install data data-online test cov baseline run api eval eval-replay lint check clean

help:
	@echo "make install      # uv sync"
	@echo "make data         # 从仓库里的种子恢复数据集"
	@echo "make data-online  # 在线抓最新 dxdata"
	@echo "make test         # pytest"
	@echo "make cov          # pytest + 覆盖率"
	@echo "make baseline     # 文档基线 vs 实测（passed / skipped）"
	@echo "make run          # 命令行对话"
	@echo "make api          # 起 Web 界面 + API"
	@echo "make eval         # 真模型跑评测"
	@echo "make eval-replay  # 回放评测，不调模型"
	@echo "make lint         # ruff"
	@echo "make check        # 配置检查 + 导入冒烟"
	@echo "make clean        # 清缓存"

install:
	uv sync

data:
	uv run python scripts/bootstrap_data.py --verify

data-online:
	uv run python scripts/fetch_data.py

test:
	uv run pytest

cov:
	uv run pytest --cov=miruku --cov-report=term-missing

baseline:
	uv run python scripts/check_test_baseline.py --verbose

run:
	uv run miruku chat

api:
	uv run uvicorn miruku.api.main:app --host 127.0.0.1 --port 8000

eval:
	uv run miruku eval --run

eval-replay:
	uv run miruku eval --run --replay

lint:
	uv run ruff check .

check:
	uv run python scripts/check_env_example.py
	uv run python -c "import miruku.app, miruku.agent.tools, miruku.store.db, miruku.api.main"

clean:
	uv run python scripts/clean.py
