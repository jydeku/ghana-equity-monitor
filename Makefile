.PHONY: help install setup test run dashboard clean

help:
	@echo "Ghana Equity Monitor - Available commands:"
	@echo "  make install     Install Python dependencies"
	@echo "  make setup       Create .env from template"
	@echo "  make db-start    Start PostgreSQL container"
	@echo "  make db-stop     Stop PostgreSQL container"
	@echo "  make ingest      Run data ingestion pipeline"
	@echo "  make transform   Run dbt transformations"
	@echo "  make test        Run all tests"
	@echo "  make dashboard   Launch Streamlit dashboard"
	@echo "  make clean       Remove temporary files"

install:
	python3 -m venv venv
	./venv/bin/pip install --upgrade pip
	./venv/bin/pip install -r requirements.txt

setup:
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo ".env created. Please fill in your credentials."; \
	else \
		echo ".env already exists."; \
	fi

db-start:
	docker run -d \
		--name ghana-postgres \
		--network ghana-equity-net \
		-e POSTGRES_USER=ghana_user \
		-e POSTGRES_PASSWORD=ghana_pass \
		-e POSTGRES_DB=ghana_equity \
		-v /mnt/storage/ghana-equity/postgres:/var/lib/postgresql/data \
		-p 5433:5432 \
		--restart unless-stopped \
		postgres:16

db-stop:
	docker stop ghana-postgres && docker rm ghana-postgres

ingest:
	./venv/bin/python ingestion/findex_downloader.py
	./venv/bin/python ingestion/wdi_api_connector.py

transform:
	cd transformation && ../venv/bin/dbt run

test:
	./venv/bin/pytest tests/ -v --cov=ingestion --cov=transformation

dashboard:
	./venv/bin/streamlit run dashboard/app.py

clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete
	find . -type d -name ".pytest_cache" -delete
