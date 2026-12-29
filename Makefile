.PHONY: setup serve test index evaluate market
setup:
	python -m pip install -r requirements.txt
	cd web && npm ci && npm run build
serve:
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
