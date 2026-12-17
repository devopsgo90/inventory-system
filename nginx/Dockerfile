# syntax=docker/dockerfile:1

# --- Stage 1: build the React app ---
FROM node:22.24.0-alpine AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
# Registry on this host intermittently resets connections (ECONNRESET)
# under npm's default parallel fetch load. npm's own retry budget plus a
# shared download cache mount (progress survives a failed RUN) and fewer
# sockets keep the layer buildable; the host .npm cache is NOT copied in
# because the context crosses the WSL→Windows boundary.
RUN --mount=type=cache,target=/root/.npm \
    npm ci --no-audit --no-fund --fetch-timeout=300000 --fetch-retries=8 \
        --fetch-retry-mintimeout=5000 --fetch-retry-maxtimeout=120000 --maxsockets=4
COPY frontend/ ./
RUN npm run build

# --- Stage 2: nginx serving static files + API proxy ---
FROM nginx:1.27.5-alpine
COPY nginx/nginx.conf /etc/nginx/nginx.conf
COPY nginx/snippets/ /etc/nginx/snippets/
RUN rm -f /etc/nginx/conf.d/default.conf
COPY --from=frontend-build /build/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
