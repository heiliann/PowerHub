FROM python:3.12-slim
WORKDIR /hub
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY backend backend
COPY migrations migrations
COPY alembic.ini .
RUN mkdir docs && useradd -m hub && chown hub docs
USER hub
CMD ["uvicorn","backend.api:app","--host","0.0.0.0","--port","8000"]
