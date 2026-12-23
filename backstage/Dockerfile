# ============================================================
#  Backstage IDP Portal — multi-stage build (audit #22)
#  Theo docs Backstage "Multi-stage Build" (release 1.57, Node 24, Yarn 4).
#  Build context = backstage/. Image build ở CI (EC2 t3.small không đủ RAM để build).
#
#    docker build -t backstage:local backstage/
#
#  Output backend thật của `backstage-cli package build` (role backend):
#  packages/backend/dist/{skeleton.tar.gz,bundle.tar.gz} — không có dist/index.js.
#  Entry trong image: `node packages/backend` (main = dist/index.cjs.js trong bundle).
# ============================================================

# ─── Stage 1: skeleton package.json để cache bước yarn install ─────────────
FROM node:24-trixie-slim AS packages

WORKDIR /app
COPY backstage.json package.json yarn.lock ./
COPY .yarn ./.yarn
COPY .yarnrc.yml ./

COPY packages packages
COPY plugins plugins

RUN find packages plugins \! -name "package.json" -mindepth 2 -maxdepth 2 -exec rm -rf {} \+

# ─── Stage 2: install + typecheck + build (frontend được build cùng backend) ──
FROM node:24-trixie-slim AS build

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && \
    apt-get install -y --no-install-recommends libsqlite3-dev python3 g++ make && \
    rm -rf /var/lib/apt/lists/*

USER node
WORKDIR /app

COPY --from=packages --chown=node:node /app .

RUN --mount=type=cache,target=/home/node/.cache/yarn,sharing=locked,uid=1000,gid=1000 \
    yarn install --immutable

COPY --chown=node:node . .

RUN yarn tsc
RUN yarn --cwd packages/backend build

RUN mkdir packages/backend/dist/skeleton packages/backend/dist/bundle \
    && tar xzf packages/backend/dist/skeleton.tar.gz -C packages/backend/dist/skeleton \
    && tar xzf packages/backend/dist/bundle.tar.gz -C packages/backend/dist/bundle

# ─── Stage 3: runtime + production dependencies ────────────────────────────
FROM node:24-trixie-slim

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && \
    apt-get install -y --no-install-recommends libsqlite3-dev python3 g++ make curl && \
    rm -rf /var/lib/apt/lists/*

# User `node` (uid 1000) của image gốc, không chạy root.
USER node
WORKDIR /app

COPY --from=build --chown=node:node /app/.yarn ./.yarn
COPY --from=build --chown=node:node /app/.yarnrc.yml ./
COPY --from=build --chown=node:node /app/backstage.json ./
COPY --from=build --chown=node:node /app/yarn.lock /app/package.json /app/packages/backend/dist/skeleton/ ./

RUN --mount=type=cache,target=/home/node/.cache/yarn,sharing=locked,uid=1000,gid=1000 \
    yarn workspaces focus --all --production && rm -rf "$(yarn cache clean)"

COPY --from=build --chown=node:node /app/packages/backend/dist/bundle/ ./

# Config + dữ liệu catalog/template đọc từ file (đường dẫn trong app-config.production.yaml).
# Hai lớp xác thực: app-config.guest.yaml (CI/local) và app-config.ec2.yaml (EC2 GitHub OAuth).
# Lớp Argo CD (app-config.argocd.yaml) chỉ được nạp khi ARGOCD_URL khác rỗng.
COPY --chown=node:node app-config.yaml app-config.production.yaml app-config.guest.yaml app-config.ec2.yaml app-config.argocd.yaml ./
COPY --chown=node:node catalog ./catalog
COPY --chown=node:node templates ./templates

ENV NODE_ENV=production
# Scaffolder (isolated-vm) trên Node >= 20 cần tắt node snapshot.
ENV NODE_OPTIONS="--no-node-snapshot"
ENV BACKSTAGE_AUTH_CONFIG=app-config.guest.yaml

EXPOSE 7007

HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=5 \
  CMD curl -fsS http://localhost:7007/.backstage/health/v1/readiness || exit 1

CMD ["sh", "-c", "set -- --config app-config.yaml --config app-config.production.yaml --config \"${BACKSTAGE_AUTH_CONFIG:-app-config.guest.yaml}\"; [ -n \"${ARGOCD_URL:-}\" ] && set -- \"$@\" --config app-config.argocd.yaml; exec node packages/backend \"$@\""]
