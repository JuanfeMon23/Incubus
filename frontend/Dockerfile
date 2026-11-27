# syntax=docker/dockerfile:1
FROM node:24-alpine@sha256:116b800c3754b440ee0aa3ed2f20f5bf3d99a554bfd9adeea09ea8017f6e85f5 AS base
RUN corepack enable
WORKDIR /app

FROM base AS deps
# git solo aqui: andromeda y leo-client son dependencias por git.
RUN apk add --no-cache git
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm,target=/root/.local/share/pnpm/store \
    pnpm install --frozen-lockfile --ignore-scripts

FROM base AS build
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NUXT_TELEMETRY_DISABLED=1
RUN pnpm run build

FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf
RUN apk add --no-cache nodejs \
 && addgroup -S node && adduser -S -G node -h /app node
WORKDIR /app
# runtimeConfig por NUXT_* en ejecucion (env_file de compose), no en build.
ENV NODE_ENV=production NITRO_PORT=3200 NITRO_HOST=0.0.0.0
COPY --from=build --chown=node:node /app/.output ./
USER node
EXPOSE 3200
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=5 \
  CMD ["wget", "-qO-", "http://127.0.0.1:3200/"]
CMD ["node", "server/index.mjs"]
