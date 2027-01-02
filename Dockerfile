FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    LANG=C.UTF-8

WORKDIR /app

# 0. Cài LibreOffice Writer (headless) + bộ font tương thích 1:1 Times New Roman / Consolas để xuất PDF giống hệt bản Word (.docx)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libreoffice-writer-nogui \
        fonts-liberation \
        fonts-dejavu-core \
        fontconfig \
    && rm -rf /var/lib/apt/lists/* \
    && printf '%s\n' \
        '<?xml version="1.0"?>' \
        '<!DOCTYPE fontconfig SYSTEM "fonts.dtd">' \
        '<fontconfig>' \
        '  <alias><family>Times New Roman</family><prefer><family>Liberation Serif</family></prefer></alias>' \
        '  <alias><family>Consolas</family><prefer><family>DejaVu Sans Mono</family></prefer></alias>' \
        '</fontconfig>' > /etc/fonts/local.conf \
    && fc-cache -f

# 1. Cài đặt thư viện lõi + các gói kết nối LLM (đặt LLM_EXTRAS="" nếu chỉ cần build offline nhẹ)
ARG LLM_EXTRAS="langchain-google-genai langchain-groq langchain-ollama"
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && if [ -n "$LLM_EXTRAS" ]; then pip install --no-cache-dir $LLM_EXTRAS; fi

# 2. Tách lớp dữ liệu & RAG để tận dụng Docker cache
# (Kho chunks_grouped.jsonl, figure_chunks.jsonl, figures/*.png và lesson_enrichment.json
#  đã được xử lý sẵn trong data/; retriever tự nạp trực tiếp khi khởi động, không cần chạy ingest lại.)
COPY data ./data
COPY src/__init__.py ./src/__init__.py
COPY src/tools/__init__.py src/tools/ast_guard.py ./src/tools/
COPY src/rag ./src/rag

# 3. Sao chép phần mã nguồn ứng dụng & giao diện còn lại
COPY . .

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
