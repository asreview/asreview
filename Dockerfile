# Build the frontend with a supported Node.js release, from the lockfile
FROM node:24-slim AS frontend
WORKDIR /app/asreview/webapp

COPY asreview/webapp/package.json asreview/webapp/package-lock.json ./
RUN npm ci --ignore-scripts
COPY asreview/webapp/ ./
RUN npm run build

# Build asreview and its server dependencies
FROM python:3.15-slim AS builder
WORKDIR /app

# git provides the version (setuptools_scm), the rest builds psycopg2
RUN apt-get update \
    && apt-get install -y --no-install-recommends git build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY . /app
COPY --from=frontend /app/asreview/webapp/build /app/asreview/webapp/build
RUN pip3 install --no-cache-dir --upgrade pip setuptools \
    && pip3 install --no-cache-dir --user . gunicorn psycopg2

# Final image, without build tools
FROM python:3.15-slim

VOLUME /project_folder

WORKDIR /app

# psycopg2 is built in the builder stage and needs the libpq runtime library
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /root/.local /root/.local

ENV ASREVIEW_LAB_HOST=0.0.0.0
ENV PATH=/root/.local/bin:$PATH
ENV ASREVIEW_PATH=/project_folder
EXPOSE 5000

ENTRYPOINT ["asreview"]
