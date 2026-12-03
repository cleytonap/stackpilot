.PHONY: help build up down restart logs shell-backend shell-frontend db-migrate db-shell test clean

help: ## Show this help message
	@echo 'Usage: make [target]'
	@echo ''
	@echo 'Available targets:'
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

build: ## Build all Docker images
	docker-compose build

up: ## Start all services
	docker-compose up -d
	@echo ""
	@echo "✅ StackPilot is running!"
	@echo "   Frontend: http://localhost:3000"
	@echo "   Backend:  http://localhost:8000"
	@echo "   API Docs: http://localhost:8000/docs"
	@echo ""

down: ## Stop all services
	docker-compose down

restart: ## Restart all services
	docker-compose restart

logs: ## Show logs (use 'make logs service=backend' for specific service)
	@if [ -z "$(service)" ]; then \
		docker-compose logs -f; \
	else \
		docker-compose logs -f $(service); \
	fi

shell-backend: ## Open shell in backend container
	docker-compose exec backend /bin/bash

shell-frontend: ## Open shell in frontend container
	docker-compose exec frontend /bin/sh

db-shell: ## Open PostgreSQL shell
	docker-compose exec postgres psql -U stackpilot -d stackpilot

db-migrate: ## Run database migrations
	docker-compose exec backend alembic upgrade head

db-create-migration: ## Create new migration (use: make db-create-migration msg="description")
	@if [ -z "$(msg)" ]; then \
		echo "Error: Please provide a message. Usage: make db-create-migration msg='your message'"; \
	else \
		docker-compose exec backend alembic revision --autogenerate -m "$(msg)"; \
	fi

test-backend: ## Run backend tests
	docker-compose exec backend pytest

test-frontend: ## Run frontend tests
	docker-compose exec frontend npm test

clean: ## Remove all containers, volumes, and images
	docker-compose down -v --rmi all

status: ## Show status of all services
	docker-compose ps

reset: down clean build up ## Full reset (careful: deletes all data!)
	@echo "⚠️  Database and volumes deleted. Starting fresh..."

dev: ## Start in development mode with logs
	docker-compose up

# Testing helpers
reset-onboarding: ## Reset onboarding for a phone number (use: make reset-onboarding phone=+5511...)
	@if [ -z "$(phone)" ]; then \
		echo "Uso: make reset-onboarding phone=+5511999990000"; \
		echo "     make reset-onboarding phone=+5511999990000 hard=1  # apaga o User também"; \
	elif [ "$(hard)" = "1" ]; then \
		docker-compose exec backend python scripts/reset_onboarding.py $(phone) --hard; \
	else \
		docker-compose exec backend python scripts/reset_onboarding.py $(phone); \
	fi

# Quick commands
stop: down ## Alias for 'down'
start: up ## Alias for 'up'
