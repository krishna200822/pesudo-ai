FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PESDUO_DATA=/app/workspace
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* && useradd --system --uid 10001 pesduo
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pesduo/ ./pesduo/
COPY --from=frontend /build/dist/ ./frontend/dist/
RUN mkdir /app/workspace && chown pesduo:pesduo /app/workspace
USER pesduo
EXPOSE 8010
CMD ["python", "-m", "uvicorn", "pesduo.api:app", "--host", "0.0.0.0", "--port", "8010"]
