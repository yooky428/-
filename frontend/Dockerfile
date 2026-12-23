# ---- 构建阶段 ----
# 构建上下文为仓库根目录（见 deploy/docker-compose.yml），以便同时读取 deploy/nginx。
FROM node:22-alpine AS build

WORKDIR /app

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./

# 仅用于本地联调演示，生产构建保持 false。
ARG VITE_AUTH_MOCK=false
ENV VITE_AUTH_MOCK=${VITE_AUTH_MOCK}

RUN npm run build

# ---- 运行阶段 ----
FROM nginx:1.27-alpine AS runtime

COPY deploy/nginx/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD wget -qO- http://127.0.0.1/nginx-health >/dev/null || exit 1
