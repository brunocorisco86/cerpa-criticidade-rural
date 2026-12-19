# Build-only stage producing static assets served by the existing VPS Caddy
FROM node:20-alpine AS build

WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund
COPY . .
RUN npm run build

FROM scratch AS export
COPY --from=build /app/dist /
