.PHONY: setup serve test index evaluate market desktop quotes
setup:
	python -m pip install -r requirements-desktop.txt
	cd web && npm ci && npm run build
desktop:
	python -m finagent.desktop open
quotes:
	python -m finagent.desktop setup
serve:
	@if [ -f .runtime/desktop/grant.json ]; then python -m finagent.desktop start; fi
	python -m uvicorn finagent.api:app --host 127.0.0.1 --port 8765
test:
	python -m pytest -q
index:
	python -m finagent.search
evaluate:
	python -m finagent.benchmark
	python -m finagent.qa_eval
	python scripts/verify_pdf.py
market:
	python -m finagent.risk
