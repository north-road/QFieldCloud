#!/usr/bin/env bash
# Idempotent QFieldCloud deploy: first install and re-deploys.
# Lives inside the repo it deploys, so everything is wrapped in main() (see the last line).
# Usage: sudo bash /opt/QFieldCloud/deploy/qfc-bootstrap.sh [git-ref]
set -euo pipefail

main() {
  [ "$(id -u)" -eq 0 ] || { echo "Run with sudo: sudo $0" >&2; exit 1; }

  QFC_DIR=/opt/QFieldCloud
  QFC_RUN_USER=azureuser
  UPSTREAM=https://github.com/opengisch/QFieldCloud

  # --- per-VM settings written by cloud-init ---
  [ -f /etc/qfc-deploy.conf ] || { echo "missing /etc/qfc-deploy.conf" >&2; exit 1; }
  . /etc/qfc-deploy.conf
  QFC_REF=${1:-${QFC_REF:-release}}   # optional argument overrides the ref for this run
  : "${QFC_HOST:?QFC_HOST not set in /etc/qfc-deploy.conf}"
  : "${LETSENCRYPT_EMAIL:?LETSENCRYPT_EMAIL not set in /etc/qfc-deploy.conf}"

  # --- code: cloud-init did the clone; here we only update and select the ref ---
  # safe.directory: repo is owned by $QFC_RUN_USER but we run as root
  g() { git -c safe.directory='*' -C "$QFC_DIR" "$@"; }

  [ -d "$QFC_DIR/.git" ] || { echo "$QFC_DIR is not a git checkout; cloud-init clone failed?" >&2; exit 1; }
  g fetch --tags --prune origin
  # upstream release tags, so `git describe` stays meaningful if the fork lacks them
  g fetch --tags "$UPSTREAM" 'refs/tags/*:refs/tags/*' 2>/dev/null || true
  g checkout "$QFC_REF"
  # on a branch: fast-forward to origin; on a tag (detached HEAD): nothing to do
  if g symbolic-ref -q HEAD >/dev/null; then g merge --ff-only "origin/$QFC_REF"; fi
  g submodule update --init --recursive
  cd "$QFC_DIR"
  DEPLOY_DIR="$QFC_DIR/deploy"

  # --- .env helpers (no `source`: values contain quotes and ${} refs) ---
  getenv() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | tr -d '"\r' || true; }
  # replace KEY=... in place (also un-comments "#KEY="), or append if missing
  set_env() {
    if grep -qE "^#?$1=" .env; then sed -i "s|^#\?$1=.*|$1=$2|" .env
    else echo "$1=$2" >> .env; fi
  }

  # --- .env: secrets are generated once, never regenerated on re-runs ---
  NEW_ENV=0
  if [ ! -f .env ]; then cp .env.example .env; NEW_ENV=1; fi
  if [ "$NEW_ENV" = 1 ]; then
    set_env SECRET_KEY "$(openssl rand -hex 48)"
    set_env SALT_KEY "$(openssl rand -hex 48)"
    set_env POSTGRES_PASSWORD "$(openssl rand -hex 24)"
  fi

  # --- .env: settings re-applied on every run ---
  set_env DEBUG 0
  set_env ENVIRONMENT staging
  set_env QFIELDCLOUD_HOST "$QFC_HOST"
  set_env LETSENCRYPT_EMAIL "\"$LETSENCRYPT_EMAIL\""
  set_env LETSENCRYPT_STAGING 0
  set_env QFIELDCLOUD_TLS_CERT '"/etc/letsencrypt/live/${QFIELDCLOUD_HOST}/fullchain.pem"'
  set_env QFIELDCLOUD_TLS_KEY '"/etc/letsencrypt/live/${QFIELDCLOUD_HOST}/privkey.pem"'
  set_env DJANGO_ALLOWED_HOSTS "\"localhost 127.0.0.1 0.0.0.0 app nginx $QFC_HOST\""
  set_env COMPOSE_FILE docker-compose.yml:docker-compose.override.standalone.yml:docker-compose.override.staging.yml

  # --- record the checked-out version ---
  RELEASE=$(g describe --tags --always --dirty)
  set_env SENTRY_RELEASE "$RELEASE"
  echo "SENTRY_RELEASE=$RELEASE"

  sed -i 's/\r$//' .env
  chmod 600 .env
  # first run only: later re-runs must not reset ownership of files containers created
  if [ "$NEW_ENV" = 1 ]; then chown -R "$QFC_RUN_USER:$QFC_RUN_USER" "$QFC_DIR"; fi

  # --- systemd unit (from this repo) ---
  install -m 644 "$DEPLOY_DIR/qfieldcloud.service" /etc/systemd/system/qfieldcloud.service
  systemctl daemon-reload
  systemctl enable qfieldcloud

  # --- build images (cached, quick when nothing changed) ---
  docker compose build

  # --- settings used by the TLS and health-check steps ---
  HOST=$(getenv QFIELDCLOUD_HOST)
  EMAIL=$(getenv LETSENCRYPT_EMAIL)
  STAGING=$(getenv LETSENCRYPT_STAGING)
  COMPOSE_FILES=$(getenv COMPOSE_FILE)
  WEBROOT=/var/www/certbot            # verify against `docker compose config`
  STAGING_FLAG=""; [ "${STAGING:-0}" = "1" ] && STAGING_FLAG="--staging"
  RUN="docker compose run --rm --entrypoint"

  # --- refuse to run with placeholder or incomplete config ---
  case "$EMAIL" in ""|*example.com) echo "LETSENCRYPT_EMAIL not set (got '$EMAIL')" >&2; exit 1;; esac
  case "$HOST" in ""|localhost) echo "QFIELDCLOUD_HOST not set (got '$HOST')" >&2; exit 1;; esac
  case "$COMPOSE_FILES" in *override.staging.yml*) ;; *) echo "COMPOSE_FILE must include docker-compose.override.staging.yml (nginx needs the static/media mounts)" >&2; exit 1;; esac

  # --- TLS: skip if a Let's Encrypt (or staging) cert is already present ---
  if $RUN sh certbot -c "openssl x509 -in /etc/letsencrypt/live/$HOST/fullchain.pem -noout -issuer 2>/dev/null | grep -qiE \"Let's Encrypt|STAGING\""; then
    echo "Cert already present; skipping issuance"
  else
    # 1. dummy cert so nginx can start
    $RUN sh certbot -c "mkdir -p /etc/letsencrypt/live/$HOST && openssl req -x509 -nodes -newkey rsa:2048 -days 1 -keyout /etc/letsencrypt/live/$HOST/privkey.pem -out /etc/letsencrypt/live/$HOST/fullchain.pem -subj '/CN=localhost'"

    # 2. start nginx alone; wait until it answers on :80
    docker compose up -d nginx
    for i in $(seq 1 30); do
      curl -s -o /dev/null -H "Host: $HOST" "http://localhost/.well-known/acme-challenge/x" && break
      sleep 2
    done

    # 3. swap dummy for the real cert
    $RUN sh certbot -c "rm -rf /etc/letsencrypt/live/$HOST /etc/letsencrypt/archive/$HOST /etc/letsencrypt/renewal/$HOST.conf"
    $RUN certbot certbot certonly --webroot -w "$WEBROOT" -d "$HOST" \
      --non-interactive --agree-tos -m "$EMAIL" $STAGING_FLAG
  fi

  # --- full stack ---
  docker compose up -d                          # recreates any container whose image/env changed
  systemctl start qfieldcloud                   # marks the unit active; compose is already up
  docker compose up -d --force-recreate nginx   # pick up the real cert and any mount changes

  # --- wait for the app (up to ~5 min); dump diagnostics if it never comes up ---
  CURL_OPTS=""; [ "${STAGING:-0}" = "1" ] && CURL_OPTS="-k"   # staging certs aren't trusted
  code=000
  for i in $(seq 1 60); do
    code=$(curl -s $CURL_OPTS -o /dev/null -w '%{http_code}' "https://$HOST/" || true)
    case "$code" in 200|301|302|401|403) echo "UP (HTTP $code)"; break;; esac
    sleep 5
  done
  case "$code" in 200|301|302|401|403) ;; *)
    echo "NOT HEALTHY after 5 min (last HTTP $code)" >&2
    docker compose ps -a >&2
    docker compose logs --tail=40 nginx app >&2
    exit 1;;
  esac

  # --- app steps (idempotent) ---
  docker compose exec -T app python manage.py migrate --noinput
  docker compose exec -T app python manage.py collectstatic --noinput
  docker compose restart nginx

  echo "Done. Create an admin user if you haven't:"
  echo "  docker compose exec app python manage.py createsuperuser"
}

main "$@"; exit $?
