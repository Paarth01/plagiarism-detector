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

# Render (and most PaaS providers) inject $PORT at runtime -- the app
# reads this in api/main.py's __main__ block, so no hardcoded port here.
EXPOSE 8000

CMD ["python3", "api/main.py"]
