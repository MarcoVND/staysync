# syntax=docker/dockerfile:1

# ---------- Stage 1: build (Node) ----------
FROM node:24-alpine AS build

WORKDIR /app

# Dependencies first: this layer is rebuilt only when package.json or package-lock.json change
RUN --mount=type=cache,target=/root/.npm \
    --mount=type=bind,source=package.json,target=package.json \
    --mount=type=bind,source=package-lock.json,target=package-lock.json \
    npm ci

COPY . .
RUN npm run build

# ---------- Stage 2: static files served by nginx ----------
FROM nginx:alpine AS runtime

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
