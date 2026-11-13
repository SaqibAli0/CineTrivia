# CineTrivia AI service — container image for Cloud Run / Render.
#
# Build from THIS directory (the build context must be ai-service/):
#   docker build -t cinetrivia-ai .
#   docker run -p 8080:8080 --env-file .env cinetrivia-ai
#
# No C toolchain is needed: requirements.txt deliberately avoids uvicorn's
# `[standard]` extras, which pull source-only packages (PyYAML/watchfiles).

FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Requirements first so the dependency layer survives code-only rebuilds.
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY app ./app

# Cloud Run and Render both inject $PORT.
ENV PORT=8080
EXPOSE 8080

# One worker: every request is I/O-bound on Gemini/TMDB/TVmaze, and both
# platforms scale by adding instances rather than threads.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
