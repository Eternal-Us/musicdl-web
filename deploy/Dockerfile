FROM python:3.12-slim

ARG UID=1000
ARG GID=1000
ARG PIP_INDEX_URL=https://pypi.org/simple
# 国内构建可传 --build-arg APT_MIRROR=mirrors.tuna.tsinghua.edu.cn 换 apt 源
ARG APT_MIRROR=

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MUSICDL_WEB_ROOT=/app \
    MUSICDL_LIBRARY_DIR=/music \
    MUSICDL_PORT=8778 \
    MUSICDL_HOST=0.0.0.0

RUN if [ -n "${APT_MIRROR}" ]; then \
      sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources 2>/dev/null || \
      sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list; \
    fi \
 && apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# 让容器里的 uid 和宿主机挂进来的目录对得上（NFS 一般是 1000:1001，可用 --build-arg 改）
RUN groupadd -g "${GID}" app \
 && useradd -u "${UID}" -g "${GID}" -m -s /usr/sbin/nologin app

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --index-url "${PIP_INDEX_URL}" -r /app/requirements.txt

COPY backend /app/backend
COPY deploy /app/deploy
COPY frontend /app/frontend
COPY config.example.json /app/config.example.json

RUN mkdir -p /app/data /app/logs /music && chown -R app:app /app /music

USER app
EXPOSE 8778

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:${MUSICDL_PORT}/api/health || exit 1

CMD ["python", "deploy/serve.py"]
