FROM python:3.12-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements-api.txt .
RUN pip install --upgrade pip && pip install -r requirements-api.txt

COPY . .

ENV FLASK_DEBUG=0 \
    DATABASE_URL=sqlite:////app/instance/blog.db \
    JWT_SECRET_KEY=change-me-in-prod \
    SENTIMENT_SERVICE_URL=http://sentiment:5001/analyze \
    SENTIMENT_SERVICE_INFO_URL=http://sentiment:5001/info

EXPOSE 5000

CMD ["python", "app.py"]
