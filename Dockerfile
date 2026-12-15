FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NEXUS_DB=/data/nexus.sqlite3
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 nexus && mkdir /data && chown nexus:nexus /data
COPY nexus ./nexus
COPY web ./web
USER nexus
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:'+__import__('os').environ.get('PORT','8000')+'/health', timeout=2)"
CMD ["sh", "-c", "exec uvicorn nexus.api:create_app --factory --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
