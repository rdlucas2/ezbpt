.PHONY: run dev docker-build docker-run fmt lint

PY?=python3
PIP?=pip3
PORT?=8000

run:
	uvicorn main:app --host 0.0.0.0 --port $(PORT)

dev:
	uvicorn main:app --reload --host 0.0.0.0 --port $(PORT)

docker-build:
	docker build -t copier-backend:latest -f backend/Dockerfile .

docker-run:
	docker run --rm -it -p $(PORT):8000 \
	  -e TEMPLATE_ROOT=/app/templates \
	  -v $$(pwd)/backend/templates:/app/templates:ro \
	  copier-backend:latest

fmt:
	$(PY) -m pip install ruff black --quiet || true
	ruff check --fix backend || true
	black backend

lint:
	$(PY) -m pip install ruff --quiet || true
	ruff check backend