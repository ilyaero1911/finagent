# FinAgent · Moscow Exchange research

[Локальный AI и Kubernetes](docs/intelligence.md) · [Студия MOEX](docs/studio.md) · [Компании и мониторинг](docs/enterprise.md) · [Русская документация](docs/ru.md) · [Experiments](notebooks/research.ipynb) · [API](finagent/api.py) · [Interface credits](web/NOTICE.md) · [CI](https://github.com/ilyaero1911/finagent/actions)

**Why does X5 have two different 2025 revenue figures?** The consolidated [IFRS statement, PDF page 10](https://www.x5.ru/wp-content/uploads/2026/03/auditorskoe-zaklyuchenie-i-finansovaya-otchetnost_pao-kcz-iks-5_2025.pdf#page=10) reports RUB 4,642.034 billion. [Russian statutory accounts, line 2110](https://bo.nalog.gov.ru/organizations-card/12485548) show RUB 85.662 billion for the parent entity. Both figures are correct for their respective reporting scopes.

FinAgent keeps issuer, fiscal year, scope, currency and evidence together. Ask **«Сравни выручку X5 по МСФО и РСБУ за 2025»** in the terminal to see both records and follow the original references.

![FinAgent dashboard with X5 annual revenue and financial research tools](docs/terminal.png)

| MOEX terminal | Coverage |
|---|---|
| Russian Federal Tax Service, GIR BO | 46 annual RAS records across 12 legal entities, 2021–2025 with gaps |
| Consolidated IFRS | X5 and Yandex, FY 2023–2025 |
| Market data | 32-symbol base list, expanded TQBR universe with authenticated BCS data |
| Market risk experiment | 30 TQBR securities, 26,602 daily observations after feature engineering |
| Financial statements | 52 annual records across 12 Russian issuers and four IFRS PDFs |

The terminal, question API, PDF routes and scheduled feed checks are limited to the Russian market. No SEC calls are scheduled. The original six-document corpus and benchmark reports remain available offline for reproducibility.

### Quick start

Use Python 3.13, Node.js 22.17+ and npm. Run from the repository root.

~~~bash
python3 -m venv .venv
source .venv/bin/activate
make setup
make test
make serve
~~~

Open [the terminal](http://127.0.0.1:8765) or [OpenAPI](http://127.0.0.1:8765/docs). The snapshot, ratios, model results, comparisons, Markdown reports and print view work without external keys. [Tabler](https://tabler.io/admin-template) provides the light and dark themes, cards, buttons, forms and tables. [Apache ECharts](https://echarts.apache.org/) renders the interactive charts.

**Optional automatic MOEX quotes.** [Set up a device-local encrypted file](docs/desktop.md) using a BCS read-only refresh token. Windows, macOS and Linux desktops use their native credential stores for the encryption key. Once enrolled, the desktop launcher starts a background feed. The browser only sees market data.

**Explore the dashboard.** Press ⌘K or Ctrl+K to find a company. Select a metric to trace it to the annual report. Use the comparison view to sort issuers by margin, equity ratio, liquidity or revenue growth.

Run `python scripts/market_snapshot.py` to enable daily MOEX candlesticks from the pinned TQBR archive. The script checks the archive against the risk experiment digest and keeps prices under `.cache/live/history`. The chart uses the date of the last archived session, independently of the selected fiscal year. Without candles the dashboard shows annual financials. The market tab reports quote freshness separately.

**Enable PDF retrieval** with `make index`, then restart the API and try **«Найди в PDF расходы на персонал»** with X5 FY2025 selected. The first run downloads documents, multilingual MiniLM and a cross-encoder. Run `make evaluate` to reproduce the page-ranking benchmark, numerical regression suite and OCR audit. The OCR audit checks selected statement pages separately. The passage index uses embedded text.

### Design

~~~mermaid
flowchart LR
    F[GIR BO] --> S[Scope-aware facts]
    P[Reviewed PDF values] --> S
    P --> O[OCR and text audit]
    D[Annual reports] --> H[BM25 + MiniLM]
    H --> C[RRF and cross-encoder]
    S --> A[LangGraph workflow]
    C --> A
    A --> V[Check values and citations]
    V --> T[FastAPI and React]
    M[TQBR archive] --> R[Walk-forward risk study]
    R --> T
~~~

Seven deterministic [workflow stages](finagent/agents.py) route the question, select records, retrieve passages, compute metrics, flag financial context, check the response and render evidence. The checker recomputes figures against the same snapshot. It cannot catch a wrongly entered source figure. Optional local Qwen picks a passage ID. The model never writes the reported numbers. The LoRA routing experiment remains separate.

### Results and failure cases

| Experiment | Observation | Reproduce |
|---|---|---|
| Document search | 23/24 target pages in the first five results with reranking vs 22/24 with BM25 at 56 words | [Ranks](reports/retrieval.json) · [Queries](data/questions.tsv) |
| Numeric QA | 16 correct values and 7 correct refusals on 24 development examples. One ambiguous question was unanswered | [Cases](reports/qa.json) |
| PDF audit | 46 checks from text and 54 from Russian OCR. Three short-term debt checks use multiple inputs | [Audit](reports/pdf_audit.json) |
| Router | Qwen2.5 0.5B, 4-bit MLX, LoRA. Exact code matches rose from 3/36 to 22/36 on a small templated set | [First attempt](reports/router_v1.json) · [Second attempt](reports/router.json) |
| Local API | 400 warm numeric requests at concurrency 8. No retrieval or LLM generation in this measurement | [Latency](reports/load.json) |

Retrieval is evaluated **within a known report**, using one reference page per question. Reranking improved Recall@5 by one question at 56 words. At 96 words BM25 alone reached 23/24. This sample is too small to establish superiority. The numerical evaluation is a regression suite used during development. It does not estimate an open-ended hallucination rate.

### Market risk

At the close of session *t*, estimate whether any of the next five closing prices will fall at least 5% below that close. Cross-sectional features are excluded. Fifteen rolling features are computed separately per security. Training labels must mature before the test window starts. Test labels must mature before it ends.

| Test window | Rows | Event rate | Volatility 20 AP | Logistic AP | LightGBM AP | CatBoost AP |
|---|---:|---:|---:|---:|---:|---:|
| 2025 H1 | 4,278 | 17.4% | .170 | **.217** | .180 | .187 |
| 2025 H2 | 4,845 | 11.5% | **.180** | .152 | .163 | .163 |
| 2026 through Sep 7 | 6,714 | 16.0% | .259 | .253 | .261 | **.288** |

![Model scores and paired block intervals](docs/market.png)
The winner changes across windows. The paired circular block bootstrap resamples whole trading dates in ten-session blocks, 500 times. The final CatBoost minus volatility AP difference is +.029 with a 95% percentile interval of approximately [−.015, +.086]. All three intervals include zero. The dashboard exposes SHAP contributions in log odds and an Isolation Forest flag. Scores are uncalibrated. The data are a fixed historical universe with possible selection bias, corporate actions and overlapping labels. This experiment measures price downside, not default probability or trading profit.

~~~bash
python -m pip install -r requirements-lab.txt
make market
python -m pytest -q
# With the local service already running
python scripts/load.py
~~~

The [market archive](https://github.com/vitalio1895/moex-candles/tree/fd2589ae2229c0ebab93717cae32382e80d4100d) was collected through T-Investments. The [experiment](finagent/risk.py) pins its revision. [Metrics](reports/risk.json) include a content digest, dates, source-level counts, Brier score and ROC AUC. For MLflow set `MLFLOW_TRACKING_URI` to your own tracking server before running.

### Local deployment

The HTTPS gateway routes reads across two API replicas. [Keycloak login](finagent/sso.py) uses authorization code with PKCE and Redis sessions. The quote worker reads [InvestFunds](https://investfunds.ru/stocks/) for private local viewing, preserving Moscow timestamps and flagging old prices. Quote coverage is separate from connectivity to the direct exchange endpoint.

The [optional authenticated market session](docs/ru.md#котировки-от-брокера) uses BCS or Alor TQBR trade subscriptions. Choose **Сейчас** to view the 60-second price trace and minute candles for 15 minutes, one hour or four hours. The chart follows fresh trades automatically on first connection. Quote snapshots and the historical archive stay separate. A valid broker entitlement is required. The default feed remains delayed.

The [failover drill](scripts/failover.py) stops one API replica at a time. The [encrypted backup check](scripts/encrypted.py) uses Restic to restore an actual snapshot into a temporary directory. Both replicas and backups share the same host. See [the operating guide](docs/ru.md#эксплуатация) for boundaries and credentials.


[Docker Compose](compose.yaml) runs a single-host stack. PostgreSQL serves the statement inventory. The calculation graph uses its matching versioned snapshot. MinIO stores six hash-verified PDFs. Document queries combine remote Qdrant scores with BM25 and ONNX reranking. Redis caches external responses. Airflow orchestrates validation, source checks, publication and logging of saved metrics to MLflow. Prometheus and Grafana monitor API usage.

After installing Python dependencies, run the following from the repository root with Docker Compose v2 available. The first build compiles MinIO from a pinned source archive. Allow time for the scheduler to register the DAG before triggering it.

~~~bash
python scripts/configure.py
make index
python scripts/market_snapshot.py
docker compose build objects api
docker compose up -d --no-build
docker compose exec scheduler airflow dags trigger finagent_refresh
# After the run succeeds in Airflow
python scripts/acceptance.py
python scripts/login_check.py
~~~

[Russian setup and access guide](docs/ru.md) · [HTTPS benchmark](reports/load-tls.json) · [End-to-end checks](scripts/acceptance.py). A successful refresh can include unavailable external sources. Check `/api/sources` for timestamps, errors and fallback modes. The [load script](scripts/load.py) exercises numerical questions only.

This is a research prototype. It is intended for local use. The standalone developer server has no authentication. Compose uses HTTPS, three roles, optional OIDC bearer validation and an authenticated operations gateway. See [operations and recovery](docs/ru.md#эксплуатация) before starting. Direct MOEX ISS requests depend on network availability. All documents and weights remain with their original publishers. Confirm applicable data terms before redistribution. No investment advice.
