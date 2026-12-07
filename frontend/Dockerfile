# Build Stage
FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

# Runner Stage: Lightweight Nginx Alpine
FROM nginx:1.27-alpine AS runner

ENV BACKEND_URL=http://backend:8000
ENV SUPABASE_HOST=YOUR-PROJECT.supabase.co

COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf.template /etc/nginx/templates/default.conf.template

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
