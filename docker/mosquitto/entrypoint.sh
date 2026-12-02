#!/bin/sh
# Build the Mosquitto N22 password file at container start so no static password hashes are committed.
set -eu

PASSWD_FILE="/tmp/mosquitto.passwd"
rm -f "$PASSWD_FILE"
touch "$PASSWD_FILE"
chmod 0600 "$PASSWD_FILE"

require_pw() {
  var_name="$1"
  user_name="$2"
  eval "val=\${$var_name:-}"
  if [ -z "$val" ]; then
    echo "ERROR: $var_name must be set for Mosquitto N22 authentication" >&2
    exit 1
  fi
  mosquitto_passwd -b "$PASSWD_FILE" "$user_name" "$val"
}

require_pw ICE_PRIMARY_HOST_PASSWORD primary_host
require_pw ICE_HISTORIAN_PASSWORD historian_consumer
require_pw ICE_HITL_CONSOLE_PASSWORD hitl_console
require_pw ICE_EDGE_SITE_A_PASSWORD edge_site_a
require_pw ICE_EDGE_SITE_B_PASSWORD edge_site_b

if id mosquitto >/dev/null 2>&1; then
  chown mosquitto:mosquitto "$PASSWD_FILE"
fi

exec /usr/sbin/mosquitto -c /mosquitto/config/mosquitto.conf
