.PHONY: up down logs test dev-gateway dev-ui install

up:
	docker compose up --build -d
	@echo "Gateway: http://localhost:8000"
	@echo "Admin UI: http://localhost:3001"
	@echo "Docs:     http://localhost:8000/docs"

down:
	docker compose down

logs:
	docker compose logs -f

restart:
	docker compose restart gateway

test:
	SENTINEL_CONFIG=config/default.yaml pytest tests/ -v

dev-gateway:
	SENTINEL_CONFIG=config/default.yaml uvicorn gateway.main:app --reload --port 8000

dev-ui:
	cd admin-ui && npm run dev

install:
	pip install -r requirements.txt
	cd admin-ui && npm install
