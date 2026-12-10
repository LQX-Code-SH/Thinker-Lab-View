# thinker-lab：默认瘦身镜像（nginx 443 + FastAPI + LabView 前端）
# RME Gateway 作为外部前置依赖；如需要内置 RME，请使用 Dockerfile.embedded。

# ---------- 阶段1：安装 Python 依赖 ----------
FROM python:3.11-slim AS py-deps

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY thinker_view/pyproject.toml thinker_view/README.md ./
COPY thinker_view/thinker_view ./thinker_view
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -e .

# ---------- 阶段2：运行镜像 ----------
FROM python:3.11-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LABVIEW_DATA_DIR=/thinker_il/dataset \
    LABVIEW_OUTPUT_DIR=/thinker_il/output \
    LABVIEW_MODEL_DIR=/thinker_il/model \
    LABVIEW_CONFIG_DIR=/thinker_il/config \
    LABVIEW_FRONTEND_DIR=/app/frontend/dist \
    LABVIEW_RME_MODE=external

RUN find /etc/apt -type f \( -name 'sources.list' -o -name '*.sources' -o -name '*.list' \) \
      -exec sed -i \
        -e 's|https\?://deb.debian.org|http://mirrors.tuna.tsinghua.edu.cn|g' \
        -e 's|https\?://security.debian.org|http://mirrors.tuna.tsinghua.edu.cn|g' {} + \
    && apt-get update && apt-get install -y --no-install-recommends \
    nginx supervisor curl docker.io docker-compose-plugin libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=py-deps /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=py-deps /app/thinker_view ./thinker_view
COPY thinker_view/frontend/dist ./frontend/dist

COPY docker/thinker-lab/nginx.conf.template /etc/nginx/nginx.conf.template
COPY docker/thinker-lab/render-nginx.sh /usr/local/bin/render-nginx.sh
COPY docker/thinker-lab/supervisord.slim.conf /etc/supervisor/conf.d/thinker-lab.conf
RUN chmod +x /usr/local/bin/render-nginx.sh

EXPOSE 443

CMD ["supervisord", "-c", "/etc/supervisor/conf.d/thinker-lab.conf", "-n"]
