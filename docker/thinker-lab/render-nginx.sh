#!/bin/sh
set -eu

MODE="${RME_MODE:-embedded}"
STATION="${RME_STATION_URL:-http://127.0.0.1:8090}"
WS="${RME_WS_URL:-ws://127.0.0.1:8090/ws}"
GUI="${RME_GUI_URL:-http://127.0.0.1:3000/}"

STATION="${STATION%/}"
WS_PROXY=$(printf '%s' "$WS" | sed -e 's|^wss://|https://|' -e 's|^ws://|http://|')
GUI="${GUI%/}/"

if [ "$MODE" = "embedded" ]; then
    printf 'alias /rme/dist/;\n' > /etc/nginx/rme-location.conf
else
    printf 'proxy_pass %s;\nproxy_http_version 1.1;\nproxy_set_header Host $host;\nproxy_set_header Upgrade $http_upgrade;\nproxy_set_header Connection $connection_upgrade;\nproxy_read_timeout 3600s;\n' "$GUI" > /etc/nginx/rme-location.conf
fi

sed -e "s|__RME_STATION_URL__|${STATION}|g" \
    -e "s|__RME_WS_URL__|${WS_PROXY}|g" \
    /etc/nginx/nginx.conf.template > /etc/nginx/nginx.conf

nginx -t
exec nginx -g "daemon off;"
