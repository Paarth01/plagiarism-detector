# Code Similarity Detector -- deployable container
FROM python:3.12-slim

WORKDIR /app

# Install dependencies first for better layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the actual application code
COPY core/ core/
COPY scoring/ scoring/
COPY reports/ reports/
COPY api/ api/

# Render (and most PaaS providers) inject $PORT at runtime, so no hardcoded
# port here. Started as a module rather than with `python3 api/main.py`:
# each analysis runs in a spawned child process, and a child re-runs the
# parent's main script, which would re-import FastAPI for every request.
EXPOSE 8000

CMD ["sh", "-c", "exec python3 -m uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
