# API Gateway: Nginx reverse proxy (README §3.5)
FROM nginxinc/nginx-unprivileged:1.27.3-alpine3.20

COPY gateway.conf /etc/nginx/conf.d/default.conf
COPY api-headers.conf /etc/nginx/snippets/api-headers.conf

# nginx-unprivileged runs as uid 101 and listens on 8080 (no root needed)
USER 101
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
