# UI — build tĩnh (Vite) rồi phục vụ bằng nginx trên $PORT.
# UI gọi API qua VITE_API_BASE (URL clause_layer công khai) — truyền lúc build.
FROM node:20-alpine AS build
WORKDIR /app
COPY ui/package.json ui/package-lock.json* ./
RUN npm install
COPY ui/ ./
ARG VITE_API_BASE=/api
ENV VITE_USE_MOCK=false
ENV VITE_API_BASE=$VITE_API_BASE
RUN npm run build

FROM nginx:alpine
ENV PORT=80
# nginx image tự chạy envsubst trên templates → thay ${PORT}
COPY ui/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
