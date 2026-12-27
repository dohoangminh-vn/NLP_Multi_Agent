# Multi-stage Dockerfile for EduPlan AI (Lean Teacher Multi-Agent Workspace)
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
ARG EXTRA_PACKAGES=""
RUN pip install --no-cache-dir --prefer-binary -r requirements.txt \
    && if [ -n "$EXTRA_PACKAGES" ]; then pip install --no-cache-dir --prefer-binary $EXTRA_PACKAGES; fi


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    LANG=C.UTF-8 \
    PATH="/opt/venv/bin:$PATH" \
    WORKSPACE_DB="/app/data/runtime/workspace.sqlite" \
    MPLCONFIGDIR="/tmp/matplotlib"

WORKDIR /app

RUN groupadd --gid 1000 appgroup \
    && useradd --uid 1000 --gid appgroup --no-create-home --shell /usr/sbin/nologin appuser

COPY --from=builder /opt/venv /opt/venv

COPY data ./data
COPY src ./src
COPY frontend ./frontend
COPY tests/mocks/demo_cache ./tests/mocks/demo_cache

RUN mkdir -p /app/data/runtime /app/data/uploads/chunks /app/data/uploads/figures /app/data/processed/figures \
    && chown -R appuser:appgroup /app/data/runtime /app/data/uploads

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1

# Single worker keeps in-memory LangGraph HITL (MemorySaver) sessions consistent.
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
