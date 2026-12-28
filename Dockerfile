# 1. Base image
FROM python:3.10-slim

# 2. Working directory
WORKDIR /app

# 3 & 4. Environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# 5. Copy dependency file first (layer caching)
COPY requirements.txt .

# 6 & 7. Install dependencies before copying application code
RUN pip install --no-cache-dir -r requirements.txt

# 8. Copy remaining project files (respects .dockerignore)
COPY . .

# 9–11. Default execution: module-based, syntax check only
CMD ["python", "-m", "src.pipeline_runner", "--check"]   