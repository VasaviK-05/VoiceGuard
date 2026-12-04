FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: --no-deps -r requirements.txt && python -m pip check
COPY src/ src/
COPY policies/ policies/
COPY data/ data/
COPY reports/ reports/
COPY tests/ tests/
COPY benchmark.py .
EXPOSE 8000
CMD ["python", "-m", "src.main", "audit"]
