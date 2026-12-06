FROM python:3.12.8-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src DATABASE_URL=sqlite:////data/yubi_aegis.db
WORKDIR /app
COPY requirements.lock ./requirements.lock
RUN pip install --no-cache-dir --upgrade pip==25.3 && pip install --no-cache-dir -r requirements.lock
COPY pyproject.toml ./pyproject.toml
COPY src ./src
RUN mkdir -p /data && useradd --create-home --uid 10001 app && chown -R app:app /app /data
USER app
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=10s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1
CMD ["uvicorn","yubi_aegis.main:app","--host","0.0.0.0","--port","8000","--workers","1"]
