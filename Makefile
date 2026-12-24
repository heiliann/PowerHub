PYTHON ?= python3.12
.PHONY: setup dev demo local direct stop logs test e2e benchmark client
setup:
	$(PYTHON) -m venv .venv
	.venv/bin/python scripts/setup.py
	.venv/bin/pip install -r requirements.lock
	cd frontend && npm ci
dev:
	docker compose up -d --build --wait
demo:
	docker compose exec backend python -m backend.demo
local:
	.venv/bin/python scripts/runtime.py full
direct:
	@test -x .local/node_modules/@embedded-postgres/darwin-arm64/native/bin/postgres || npm install --prefix .local @embedded-postgres/darwin-arm64
	.venv/bin/python scripts/runtime.py direct
stop:
	@if test -f .local/processes.json && test -s .local/processes.json && ! grep -qx '{}' .local/processes.json; then .venv/bin/python scripts/runtime.py stop; else docker compose stop; fi
logs:
	@if test -f .local/api.log && ! grep -qx '{}' .local/processes.json; then tail -f .local/api.log .local/collector.log .local/worker.log; else docker compose logs -f; fi
test:
	.venv/bin/ruff check backend --select F,I
	.venv/bin/python -m pytest -q
	cd frontend && npm run build
e2e:
	cd frontend && ../scripts/local npm test
benchmark:
	@if test -f .local/processes.json && grep -q '"pg"' .local/processes.json; then REDIS_URL=redis://127.0.0.1:56379 scripts/local python -m backend.benchmark; else docker compose exec backend python -m backend.benchmark && docker compose cp backend:/hub/docs/benchmark.json docs/benchmark.json; fi
client:
	cd frontend && npx openapi-typescript http://127.0.0.1:8000/openapi.json -o src/schema.d.ts
