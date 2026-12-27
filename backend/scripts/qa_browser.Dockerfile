FROM node:24-bookworm-slim
RUN apt-get update -qq && apt-get install -y --no-install-recommends chromium libnss3-tools openssl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /ui
ENV NEXT_TELEMETRY_DISABLED=1
COPY frontend/package.json frontend/package-lock.json frontend/next.config.ts ./
COPY frontend/src ./src
COPY frontend/public ./public
ARG FRONTEND_TREE
LABEL qa170.frontend-tree=$FRONTEND_TREE
USER node
ENV NODE_ENV=production HOME=/tmp/home
