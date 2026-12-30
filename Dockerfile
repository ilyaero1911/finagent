FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci
COPY web/ .
RUN npm run build
FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl && rm -rf /var/lib/apt/lists/* && useradd --create-home analyst
COPY requirements.txt requirements-runtime.txt .
RUN pip install --no-cache-dir --timeout 120 -r requirements-runtime.txt
COPY --chown=analyst . .
COPY --from=ui /ui/dist web/dist
RUN mkdir -p .cache && chown analyst .cache
USER analyst
EXPOSE 8765
CMD ["python","-m","uvicorn","finagent.api:app","--host","0.0.0.0","--port","8765"]
