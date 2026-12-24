FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY app.py database.py migrate_sqlite.py upgrade_classification.py schema.sql catalog.json expert_hierarchy.json /app/
COPY static /app/static
RUN useradd --system --uid 10001 --create-home wiki && mkdir -p /app/data && chown -R wiki:wiki /app
USER wiki
EXPOSE 8000
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","8000","--proxy-headers","--forwarded-allow-ips=*"]
