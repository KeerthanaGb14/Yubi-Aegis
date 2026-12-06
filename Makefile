.PHONY: run api test baseline stress frontend
run:
	docker compose up --build
api:
	cd backend && PYTHONPATH=src uvicorn yubi_aegis.main:app --reload
test:
	cd backend && PYTHONPATH=src pytest -q
baseline:
	cd backend && PYTHONPATH=src python -m yubi_aegis.cli --clients 50 --days 504 --output ../artifacts/baseline.json
stress:
	cd backend && PYTHONPATH=src python -m yubi_aegis.cli --clients 50 --days 504 --stress --output ../artifacts/stress.json
frontend:
	cd frontend && npm install && npm run dev
