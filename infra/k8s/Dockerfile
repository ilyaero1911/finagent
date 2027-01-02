FROM python:3.13-slim
WORKDIR /app
COPY finagent/distress.py finagent/distress.json infra/k8s/server.py ./
USER 10001
CMD ["python","-B","server.py"]
