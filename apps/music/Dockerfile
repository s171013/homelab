FROM python:3.13-slim

# Tijdzone, zodat de grafiek "per uur" de Belgische tijd toont.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata \
 && rm -rf /var/lib/apt/lists/*
ENV TZ=Europe/Brussels \
    PYTHONUNBUFFERED=1 \
    TOKEN_FILE=/data/spotify-token.json

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
COPY templates templates
COPY static static

# Niet als root draaien.
RUN useradd --system --uid 10001 app && mkdir /data && chown app /data
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"

# Eén proces met 4 threads: de cache en de login-sessie zitten in het geheugen van dat ene proces.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "app:app"]
