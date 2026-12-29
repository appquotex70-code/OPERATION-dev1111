FROM node:22-bookworm-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv supervisor \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY bot/requirements.txt /tmp/bot-requirements.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /tmp/bot-requirements.txt

COPY whatsapp_bridge/package*.json /app/whatsapp_bridge/
RUN cd /app/whatsapp_bridge && npm ci --omit=dev

COPY bot/app /app/bot/app
COPY whatsapp_bridge/src /app/whatsapp_bridge/src
COPY ["ON AIR SITES DETAILS _250630.xlsx", "/app/ON AIR SITES DETAILS _250630.xlsx"]
COPY ["TT Traker .xlsx", "/app/TT Traker .xlsx"]
COPY deploy/supervisord.conf /etc/supervisor/conf.d/operation.conf

RUN mkdir -p /var/data /var/data/logs

CMD ["/usr/bin/supervisord", "-n", "-c", "/etc/supervisor/supervisord.conf"]
