# tenderradar daily digest. Runs once and exits; a scheduler (cron, a platform job) starts it each day.
#   docker build -t tenderradar .
#   docker run --rm -v "$PWD/state:/app/state" -v "$PWD/out:/app/out" tenderradar
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install --no-cache-dir .
# The sample profile, scoring weights and invented tenders. Mount your own over these paths.
COPY config/ config/
COPY data/ data/
RUN useradd --create-home --uid 10001 radar && mkdir -p /app/state /app/out && chown radar /app/state /app/out
USER radar
# /app/state keeps the dedup store (mount a volume, or every run reports everything again).
# /app/out receives digest-<date>.html/.md/.txt and email-<date>.eml (written, never sent).
ENTRYPOINT ["tenderradar"]
CMD ["digest"]
