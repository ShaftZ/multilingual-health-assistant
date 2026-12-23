#!/bin/sh
set -eu
mode=http
[ -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ] && mode=https
envsubst '$DOMAIN' < "/etc/nginx/setup/$mode.conf.template" > /etc/nginx/conf.d/default.conf
( while :; do sleep 6h; nginx -s reload; done ) &
exec nginx -g 'daemon off;'
