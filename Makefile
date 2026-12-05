.PHONY: help install dev ui-backend ui-frontend test lint format clean

PYTHON ?= python3
UV ?= uv
CORE_DIR := zeus-core
UI_DIR := zeus-ui

help:
	@echo "ZEUS Makefile"
	@echo "  install      - Install Python dependencies (core)"
	@echo "  dev          - Run Python backend in dev mode"
	@echo "  ui-backend   - Run FastAPI backend only"
	@echo "  ui-frontend  - Run Tauri dev UI (requires Node + Rust)"
	@echo "  test         - Run Python test suite"
	@echo "  lint         - Run ruff + black check"
	@echo "  format       - Run black + ruff format"
	@echo "  clean        - Remove caches"

install:
	cd $(CORE_DIR) && $(PYTHON) -m pip install -e ".[dev]"

dev:
	cd $(CORE_DIR) && $(PYTHON) -m zeus.main

ui-backend:
	cd $(CORE_DIR) && $(PYTHON) -m uvicorn zeus.main:app --reload --port 8765

ui-frontend:
	cd $(UI_DIR) && npm run dev

test:
	cd $(CORE_DIR) && $(PYTHON) -m pytest

lint:
	cd $(CORE_DIR) && $(PYTHON) -m ruff check && $(PYTHON) -m black --check .

format:
	cd $(CORE_DIR) && $(PYTHON) -m black . && $(PYTHON) -m ruff format .

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
