#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

domain=${1:-}
email=${2:-}
if [[ ! $domain =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ || ! $email =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$ ]]; then
    echo "usage: sudo bash scripts/deploy.sh <domain> <email>" >&2
    exit 1
fi

set_env() {
    if grep -q "^$1=" .env; then
        sed -i "s|^$1=.*|$1=$2|" .env
    else
        printf '%s=%s\n' "$1" "$2" >> .env
    fi
}

[[ -f .env ]] || cp .env.example .env
chmod 600 .env
set_env DOMAIN "$domain"
set_env LETSENCRYPT_EMAIL "$email"
python3 scripts/init_secrets.py
chmod 700 secrets

compose=(docker compose -f docker-compose.prod.yml)
"${compose[@]}" build

fetch() {
    docker run --rm --user root -v "$PWD/models:/models" -v "$PWD/scripts:/scripts:ro" saglik-backend python "$@"
}
mkdir -p models
[[ -f models/whisper-small/model.bin ]] || fetch /scripts/download_model.py
[[ -f models/piper/de_DE-thorsten-medium.onnx ]] || fetch /scripts/download_voices.py de
if [[ ${WITH_TR_VOICE:-0} == 1 && ! -f models/piper/tr_TR-dfki-medium.onnx ]]; then
    fetch /scripts/download_voices.py tr
fi

"${compose[@]}" up -d
if ! "${compose[@]}" run --rm --entrypoint test certbot -f "/etc/letsencrypt/live/$domain/fullchain.pem"; then
    "${compose[@]}" run --rm --entrypoint certbot certbot certonly --webroot -w /var/www/certbot \
        -d "$domain" --email "$email" --agree-tos --no-eff-email --non-interactive
fi
"${compose[@]}" up -d --force-recreate nginx

curl --fail --silent --show-error --retry 20 --retry-delay 3 --retry-all-errors \
    --resolve "$domain:443:127.0.0.1" "https://$domain/healthz"
echo
echo "Live: https://$domain"
echo "Back up the secrets/ directory somewhere safe: without it the stored health data cannot be decrypted."
