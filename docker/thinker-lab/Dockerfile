# thinker-lab：LabView 应用层单容器
# 包含 nginx(443) + FastAPI(8000) + RME station(8090) + RME GUI(3000)
# 内部服务仅绑定 127.0.0.1，外部只暴露 443。

# ---------- 阶段1：构建 RME GUI ----------
FROM node:20-alpine AS rme-ui

ENV NPM_CONFIG_REGISTRY=https://registry.npmmirror.com

ARG RME_REPO_URL=https://github.com/LQX-Code-SH/RobotMotion-Editor.git
RUN sed -i 's|https://dl-cdn.alpinelinux.org/alpine|https://mirrors.tuna.tsinghua.edu.cn/alpine|g' /etc/apk/repositories \
    && apk add --no-cache git bash
WORKDIR /rme
COPY thinker_view/RobotMotion-Editor /rme
RUN npm install -g pnpm@9.0.0 \
    && pnpm install --no-frozen-lockfile \
    && pnpm add ws ssh2 \
    && pnpm build

# ---------- 阶段2：安装 Python 依赖 ----------
FROM python:3.11-slim AS py-deps

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY thinker_view/pyproject.toml thinker_view/README.md ./
COPY thinker_view/thinker_view ./thinker_view
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -e .

# ---------- 阶段3：运行镜像 ----------
FROM python:3.11-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LABVIEW_DATA_DIR=/thinker_il/dataset \
    LABVIEW_OUTPUT_DIR=/thinker_il/output \
    LABVIEW_MODEL_DIR=/thinker_il/model \
    LABVIEW_CONFIG_DIR=/thinker_il/config \
    LABVIEW_FRONTEND_DIR=/app/frontend/dist

RUN find /etc/apt -type f \( -name 'sources.list' -o -name '*.sources' -o -name '*.list' \) \
      -exec sed -i \
        -e 's|https\?://deb.debian.org|http://mirrors.tuna.tsinghua.edu.cn|g' \
        -e 's|https\?://security.debian.org|http://mirrors.tuna.tsinghua.edu.cn|g' {} + \
    && apt-get update && apt-get install -y --no-install-recommends \
    nginx supervisor nodejs npm git libgl1 libglib2.0-0 curl docker.io \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=py-deps /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=py-deps /app/thinker_view ./thinker_view
COPY thinker_view/frontend/dist ./frontend/dist

# RME：station.js 运行时 + 前端构建产物（nginx 直接 serve dist）
WORKDIR /rme
COPY --from=rme-ui /rme/bridge ./bridge
COPY --from=rme-ui /rme/dist ./dist
COPY --from=rme-ui /rme/node_modules ./node_modules
COPY --from=rme-ui /rme/package.json ./package.json

# nginx 配置
COPY docker/thinker-lab/nginx.conf /etc/nginx/nginx.conf
COPY docker/thinker-lab/supervisord.conf /etc/supervisor/conf.d/thinker-lab.conf

EXPOSE 443

CMD ["supervisord", "-c", "/etc/supervisor/conf.d/thinker-lab.conf", "-n"]
