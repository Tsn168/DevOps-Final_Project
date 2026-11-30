# syntax=docker/dockerfile:1

# ---- build stage: compile the React app to static files ----
FROM node:22.12.0-alpine3.20 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# ---- runtime stage: serve static files with unprivileged nginx ----
FROM nginxinc/nginx-unprivileged:1.27.3-alpine3.20
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --from=build /app/dist /usr/share/nginx/html

# nginx-unprivileged runs as uid 101 and listens on 8080 (no root needed)
USER 101
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
