.PHONY: install test test-backend test-frontend build up down logs seed

install:
	python -m pip install -e "./backend[dev]"
	npm --prefix frontend ci

test: test-backend test-frontend

test-backend:
	cd backend && python -m pytest

test-frontend:
	npm --prefix frontend test
	npm --prefix frontend run typecheck

build:
	npm --prefix frontend run build

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f backend frontend

seed:
	cd backend && python scripts/seed_data.py

