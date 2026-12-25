#!/usr/bin/env bash
# DDRShine voice survey: install or update the hosted survey on a Linux server with nginx.
#
# Run it from the uploaded site folder, as root:   sudo bash setup.sh
# Safe to run again: after uploading a rebuilt site, to change a passphrase, or to repair the setup.
# It never touches the reviews people have sent (reviews/) and only resets a passphrase that changed.
#
# Settings: edit them here, or pass them in, e.g.
#   sudo SURVEY_PASS='...' ADMIN_PASS='...' bash setup.sh
set -euo pipefail

# ---------------------------------------------------------------------------------------------
SURVEY_PASS="${SURVEY_PASS:-}"            # the passphrase you give friends (8+ characters)
ADMIN_PASS="${ADMIN_PASS:-}"              # the admin passphrase, only for you (must differ)
DOMAIN="${DOMAIN:-links.jessewolcott.com}"  # your site's server_name ('' = don't edit nginx)
URL_PATH="${URL_PATH:-/ddr}"              # where the survey lives on that site (admin: $URL_PATH/admin)
HTTPS="${HTTPS:-yes}"                     # yes = get a Let's Encrypt certificate with certbot if the site has none,
                                          # and send http:// visits to $URL_PATH over to https:// (only that path)
CERTBOT_EMAIL="${CERTBOT_EMAIL:-}"        # optional: Let's Encrypt expiry notices go here
INSTALL_DIR="${INSTALL_DIR:-/srv/voice-survey}"
PORT="${PORT:-5742}"                      # local port nginx passes requests to
SERVICE="${SERVICE:-voice-survey}"        # systemd unit name
SERVICE_USER="${SERVICE_USER:-}"          # '' = www-data (Debian/Ubuntu) or nginx (Fedora/RHEL)
NODE_MAJOR_MIN=18
NODE_MAJOR_INSTALL=22                     # NodeSource release to install if the distro's Node is too old
# ---------------------------------------------------------------------------------------------

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
ok()   { printf '    \033[32m✓\033[0m %s\n' "$*"; }
warn() { printf '    \033[33m!\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31mError:\033[0m %s\n' "$*" >&2; exit 1; }

# ---- preflight
[ "$(id -u)" -eq 0 ] || die "run as root: sudo bash setup.sh"
for f in index.html admin.html server.mjs survey.json; do
  [ -f "$SRC/$f" ] || die "$f is missing: run this from the uploaded site folder"
done
[ -d "$SRC/audio" ] || die "audio/ is missing: upload the whole site folder"
[ -n "$SURVEY_PASS" ] && [ -n "$ADMIN_PASS" ] || die "set SURVEY_PASS and ADMIN_PASS (at the top of setup.sh, or before the command)"
[ "${#SURVEY_PASS}" -ge 8 ] && [ "${#ADMIN_PASS}" -ge 8 ] || die "passphrases need at least 8 characters"
[ "$SURVEY_PASS" != "$ADMIN_PASS" ] || die "SURVEY_PASS and ADMIN_PASS must differ"
[[ "$URL_PATH" =~ ^/[A-Za-z0-9._-]+$ ]] || die "URL_PATH should look like /ddr (one folder below the site root; never the root itself)"
[[ "$HTTPS" =~ ^(yes|no)$ ]] || die "HTTPS should be yes or no"
URL_PATH="${URL_PATH%/}"
command -v systemctl >/dev/null || die "this script needs systemd"

# ---- packages
if command -v apt-get >/dev/null; then PM=apt
elif command -v dnf >/dev/null; then PM=dnf
elif command -v yum >/dev/null; then PM=yum
else PM=""; fi
APT_UPDATED=""
LOG=/var/log/voice-survey-setup.log                # package-manager chatter goes here
pkg_install() {
  {
    case "$PM" in
      apt) [ -n "$APT_UPDATED" ] || { apt-get update -q; APT_UPDATED=1; }
           DEBIAN_FRONTEND=noninteractive apt-get install -y -q "$@" ;;
      dnf|yum) "$PM" install -y "$@" ;;
      *) false ;;
    esac
  } >>"$LOG" 2>&1 || { [ -n "$PM" ] && tail -n 15 "$LOG" >&2; die "couldn't install $* (log: $LOG)"; }
}
node_major() { command -v node >/dev/null && node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0; }

say "Checking dependencies"
if ! command -v curl >/dev/null; then pkg_install curl ca-certificates; ok "installed curl"; fi
if ! command -v nginx >/dev/null; then pkg_install nginx; systemctl enable --now nginx >/dev/null 2>&1 || true; ok "installed nginx"
else ok "nginx $(nginx -v 2>&1 | sed 's/.*\///')"; fi

if [ "$(node_major)" -lt "$NODE_MAJOR_MIN" ]; then
  say "Installing Node.js (need $NODE_MAJOR_MIN or newer, have $(node -v 2>/dev/null || echo none))"
  ( pkg_install nodejs ) || true                   # the distro's own first
  if [ "$(node_major)" -lt "$NODE_MAJOR_MIN" ]; then
    echo "    the distro's Node is too old: adding the NodeSource $NODE_MAJOR_INSTALL.x repository"
    case "$PM" in
      apt) curl -fsSL "https://deb.nodesource.com/setup_${NODE_MAJOR_INSTALL}.x" | bash - >>"$LOG" 2>&1 ;;
      dnf|yum) curl -fsSL "https://rpm.nodesource.com/setup_${NODE_MAJOR_INSTALL}.x" | bash - >>"$LOG" 2>&1 ;;
    esac
    pkg_install nodejs
  fi
  [ "$(node_major)" -ge "$NODE_MAJOR_MIN" ] || die "couldn't install Node.js $NODE_MAJOR_MIN+: install it and run this again"
fi
NODE="$(command -v node)"
ok "node $(node -v) at $NODE"

if [ -z "$SERVICE_USER" ]; then
  if id www-data >/dev/null 2>&1; then SERVICE_USER=www-data
  elif id nginx >/dev/null 2>&1; then SERVICE_USER=nginx
  else SERVICE_USER=voice-survey; fi
fi
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/sbin/nologin "$SERVICE_USER"; ok "created user $SERVICE_USER"
fi

# ---- files (config.json and reviews/ are never overwritten)
say "Installing the site in $INSTALL_DIR"
CHANGED=""
mkdir -p "$INSTALL_DIR/audio" "$INSTALL_DIR/reviews/dropped"
copy() {   # copy if different; remembers that something changed
  if ! cmp -s "$1" "$2"; then install -m 0644 "$1" "$2"; CHANGED=1; fi
}
if [ "$SRC" != "$INSTALL_DIR" ]; then
  for f in index.html admin.html server.mjs survey.json README.txt; do
    if [ -f "$SRC/$f" ]; then copy "$SRC/$f" "$INSTALL_DIR/$f"; fi
  done
  n=0
  for f in "$SRC"/audio/*.mp3; do
    t="$INSTALL_DIR/audio/$(basename "$f")"
    if [ ! -f "$t" ]; then install -m 0644 "$f" "$t"; n=$((n + 1)); CHANGED=1; fi
  done
  gone=0
  for f in "$INSTALL_DIR"/audio/*.mp3; do        # recordings no longer in the survey
    if [ -e "$f" ] && [ ! -f "$SRC/audio/$(basename "$f")" ]; then rm -f "$f"; gone=$((gone + 1)); CHANGED=1; fi
  done
  ok "$(ls "$INSTALL_DIR"/audio | wc -l) recordings ($n new, $gone removed)"
else
  warn "running inside $INSTALL_DIR itself: files left as they are"
fi
if [ -n "$CHANGED" ]; then ok "site files updated"; else ok "site files already up to date"; fi

# ---- passphrases (hashes in config.json; only rewritten when they differ)
say "Passphrases"
cd "$INSTALL_DIR"
set_pass() {   # set_pass survey|admin PHRASE
  if VS_PASSPHRASE="$2" "$NODE" server.mjs check "$1"; then ok "$1 passphrase unchanged"
  else VS_PASSPHRASE="$2" "$NODE" server.mjs passphrase "$1" >/dev/null; ok "$1 passphrase set"; CHANGED=1; fi
}
# if the new friends' phrase is the old admin one (a swap), clear the admin hash first
if VS_PASSPHRASE="$SURVEY_PASS" "$NODE" server.mjs check admin; then
  "$NODE" -e 'const f=process.argv[1],c=JSON.parse(require("fs").readFileSync(f));delete c.admin;require("fs").writeFileSync(f,JSON.stringify(c,null,1))' config.json
fi
set_pass survey "$SURVEY_PASS"
set_pass admin "$ADMIN_PASS"
chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
chmod 0600 "$INSTALL_DIR/config.json"
chmod 0750 "$INSTALL_DIR/reviews"

# ---- systemd
say "Service $SERVICE"
UNIT="/etc/systemd/system/$SERVICE.service"
NEW_UNIT="$(cat <<EOF
# Written by the DDRShine voice survey setup.sh; run it again rather than editing this.
[Unit]
Description=DDRShine voice survey
After=network.target

[Service]
WorkingDirectory=$INSTALL_DIR
ExecStart=$NODE $INSTALL_DIR/server.mjs
Environment=PORT=$PORT HOST=127.0.0.1
User=$SERVICE_USER
Group=$SERVICE_USER
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=$INSTALL_DIR

[Install]
WantedBy=multi-user.target
EOF
)"
if [ ! -f "$UNIT" ] || [ "$(cat "$UNIT")" != "$NEW_UNIT" ]; then
  printf '%s\n' "$NEW_UNIT" > "$UNIT"; systemctl daemon-reload; CHANGED=1; ok "unit written"
else ok "unit unchanged"; fi
systemctl enable "$SERVICE" >/dev/null 2>&1
if [ -n "$CHANGED" ] || ! systemctl is-active --quiet "$SERVICE"; then systemctl restart "$SERVICE"; ok "restarted"
else ok "already running"; fi
for i in $(seq 1 20); do
  code="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/" || true)"
  [ "$code" = 200 ] && break; sleep 0.5
done
[ "$code" = 200 ] || { journalctl -u "$SERVICE" -n 20 --no-pager; die "the survey server didn't answer on port $PORT"; }
ok "answering on 127.0.0.1:$PORT"

# ---- nginx
say "nginx"
SNIPPET_DIR=/etc/nginx/snippets
SNIPPET="$SNIPPET_DIR/$SERVICE.conf"
mkdir -p "$SNIPPET_DIR"
# Everything here is inside $URL_PATH: the site root and its other locations are never changed.
write_snippet() {                                  # $1 = yes: send http:// visits to $URL_PATH over to https://
  local to_https="" bare="return 301 $URL_PATH/;" new
  if [ "$1" = yes ]; then
    to_https='    if ($scheme = http) { return 301 https://$host$request_uri; }'
    bare="return 301 https://\$host$URL_PATH/;"
  fi
  new="# DDRShine voice survey (written by setup.sh; run it again rather than editing this)
location = $URL_PATH { $bare }
location $URL_PATH/ {"
  [ -n "$to_https" ] && new="$new
$to_https"
  new="$new
    proxy_pass http://127.0.0.1:$PORT/;
    proxy_set_header Host \$host;
    proxy_set_header X-Real-IP \$remote_addr;
    proxy_set_header X-Forwarded-Proto \$scheme;
    proxy_buffering off;
    client_max_body_size 4m;
}"
  if [ ! -f "$SNIPPET" ] || [ "$(cat "$SNIPPET")" != "$new" ]; then
    if [ -f "$SNIPPET" ]; then cp -p "$SNIPPET" "$SNIPPET.prev"; else rm -f "$SNIPPET.prev"; fi
    printf '%s\n' "$new" > "$SNIPPET"; NGINX_CHANGED=1; EDITED+=("$SNIPPET|$SNIPPET.prev")
    ok "wrote $SNIPPET$([ "$1" = yes ] && echo " (http:// on $URL_PATH goes to https://)")"
  else ok "$SNIPPET unchanged"; fi
}
has_https() { [ "${#FILES[@]}" -gt 0 ] && grep -qE "^[[:space:]]*listen[^;]*443" "${FILES[@]}"; }
apply_nginx() {                                    # test, then reload; on failure put every edited file back
  if [ -z "$NGINX_CHANGED" ]; then ok "nothing to reload"; return; fi
  if nginx -t >/dev/null 2>&1; then systemctl reload nginx; ok "config tested and reloaded"
  else
    nginx -t || true
    for e in "${EDITED[@]}"; do
      if [ -f "${e#*|}" ]; then cp -p "${e#*|}" "${e%%|*}"; else rm -f "${e%%|*}"; fi
    done
    die "nginx rejected the config; your site files were put back as they were"
  fi
  NGINX_CHANGED=""; EDITED=()
}

NGINX_CHANGED=""
INCLUDE="include $SNIPPET;"
FILES=(); EDITED=()
BACKUPS=/var/backups/voice-survey                  # outside /etc/nginx, so nginx never loads a backup
find_files() {                                     # every server block naming DOMAIN (sites-enabled symlinks skipped)
  local dom_re="${DOMAIN//./\\.}"
  mapfile -t FILES < <(grep -rlE "^[[:space:]]*server_name[^;]*[[:space:]]$dom_re([[:space:]]|;)" /etc/nginx/ 2>/dev/null \
                       | grep -vE '\.(bak|orig|dpkg-[a-z]+|save|prev)$' | sort -u)
}
if [ -n "$DOMAIN" ]; then
  find_files
  [ "${#FILES[@]}" -gt 0 ] || die "no nginx server block has server_name $DOMAIN: set DOMAIN correctly, or DOMAIN='' and add '$INCLUDE' yourself"
  write_snippet "$( [ "$HTTPS" = yes ] && has_https && echo yes || echo no )"
  for f in "${FILES[@]}"; do
    if grep -qF "$INCLUDE" "$f"; then ok "$f already includes it"; continue; fi
    mkdir -p "$BACKUPS"
    b="$BACKUPS/$(echo "$f" | tr / _).$(date +%Y%m%d-%H%M%S)"
    cp -p "$f" "$b"
    # after each server_name line naming DOMAIN, add the include (once per server block)
    awk -v dom="$DOMAIN" -v inc="$INCLUDE" '
      { print }
      $1 == "server_name" {
        for (i = 2; i <= NF; i++) { n = $i; sub(/;$/, "", n); if (n == dom) {
          match($0, /^[ \t]*/); print substr($0, 1, RLENGTH) inc; break } }
      }' "$b" > "$f"
    EDITED+=("$f|$b"); NGINX_CHANGED=1; ok "added the include to $f (backup: $b)"
  done
  apply_nginx

  # ---- HTTPS: certbot adds a certificate to the server block. --no-redirect: the rest of the site is left alone;
  # only $URL_PATH sends http:// visits to https:// (from the snippet above).
  if [ "$HTTPS" = yes ] && ! has_https; then
    say "HTTPS for $DOMAIN (Let's Encrypt)"
    if ! command -v certbot >/dev/null || ! certbot plugins 2>/dev/null | grep -q 'nginx'; then
      if ( pkg_install certbot python3-certbot-nginx ); then ok "installed certbot"; fi
    fi
    if command -v certbot >/dev/null; then
      mkdir -p "$BACKUPS"; stamp="$(date +%Y%m%d-%H%M%S)"; CB_BACK=()
      for f in "${FILES[@]}"; do b="$BACKUPS/$(echo "$f" | tr / _).$stamp-certbot"; cp -p "$f" "$b"; CB_BACK+=("$f|$b"); done
      if [ -n "$CERTBOT_EMAIL" ]; then EMAIL_ARGS=(-m "$CERTBOT_EMAIL"); else EMAIL_ARGS=(--register-unsafely-without-email); fi
      CB_LOG=/var/log/voice-survey-certbot.log
      if certbot --nginx -d "$DOMAIN" --no-redirect --keep-until-expiring --non-interactive --agree-tos \
           "${EMAIL_ARGS[@]}" >"$CB_LOG" 2>&1 && nginx -t >/dev/null 2>&1; then
        find_files; ok "certificate installed for $DOMAIN (it renews itself; the site root is not redirected)"
      else
        for e in "${CB_BACK[@]}"; do cp -p "${e#*|}" "${e%%|*}"; done
        if nginx -t >/dev/null 2>&1; then systemctl reload nginx; fi
        tail -n 12 "$CB_LOG" | sed 's/^/    | /' >&2 || true
        warn "certbot couldn't get a certificate (log: $CB_LOG); the server block was put back. Check that $DOMAIN"
        warn "points at this server and port 80 is open, then run this again. The survey works on http:// for now."
      fi
    else
      warn "certbot isn't available here: install certbot and python3-certbot-nginx, then run this again"
    fi
    if has_https; then write_snippet yes; apply_nginx; fi
  elif [ "$HTTPS" = no ] && ! has_https; then
    warn "no HTTPS for $DOMAIN: passphrases would cross the internet in the clear (HTTPS=yes sets it up)"
  fi
else
  write_snippet no; apply_nginx
  warn "DOMAIN not set: add this line inside your site's server { } block, then run this again:"
  warn "    $INCLUDE"
fi

# ---- check through nginx
if [ -n "$DOMAIN" ]; then
  code=""
  SCHEMES="http"; if has_https; then SCHEMES="https http"; fi
  for i in $(seq 1 10); do                         # a reload takes a moment to reach the workers
    for scheme in $SCHEMES; do
      port=443; [ $scheme = http ] && port=80
      code="$(curl -sk -o /dev/null -w '%{http_code}' --resolve "$DOMAIN:$port:127.0.0.1" "$scheme://$DOMAIN$URL_PATH/" || true)"
      if [ "$code" = 200 ]; then ok "$scheme://$DOMAIN$URL_PATH/ answers"; break 2; fi
    done
    sleep 0.5
  done
  [ "$code" = 200 ] || warn "couldn't reach $URL_PATH/ through nginx (HTTP $code): check the server block for $DOMAIN"
fi

echo
say "Done"
SCHEME=http; if [ -n "$DOMAIN" ] && has_https; then SCHEME=https; fi
echo "    Survey:  $SCHEME://${DOMAIN:-your-domain}$URL_PATH/        (passphrase: SURVEY_PASS)"
echo "    Admin:   $SCHEME://${DOMAIN:-your-domain}$URL_PATH/admin   (passphrase: ADMIN_PASS)"
echo "    Reviews: $INSTALL_DIR/reviews/   (back these up)"
echo "    Logs:    journalctl -u $SERVICE -f"
