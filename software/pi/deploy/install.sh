#!/usr/bin/env bash
# Install garagecam on the Pi (Raspberry Pi OS Lite 64-bit). Run from the software/pi folder:
#   sudo ./deploy/install.sh
# Safe to run again (updates the code, keeps the config and the door examples).
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "run with sudo"; exit 1; }
HERE="$(cd "$(dirname "$0")/.." && pwd)"
SPOOL_MB=800     # the Pi has 2 GB of RAM
MODEL_URL="https://huggingface.co/nxp/movenet-imx/resolve/main/original_model/movenet_quant.tflite"
MODEL_SHA="cd7cc22fa946e5d146a7b98d496853e1923e22828d3972d579973f27f91bb105"   # MoveNet Lightning int8 (Apache-2.0)

echo "== packages"
apt-get update -q
apt-get install -y -q ffmpeg python3-venv curl

echo "== user"
id garagecam &>/dev/null || useradd --system --home /var/lib/garagecam --shell /usr/sbin/nologin garagecam
usermod -aG video garagecam

echo "== code + venv"
install -d /opt/garagecam/app /opt/garagecam/models /etc/garagecam
rm -rf /opt/garagecam/app/garagecam
cp -r "$HERE/garagecam" /opt/garagecam/app/
# the admin user owns the code (not the config) so updates need no sudo; the service only reads it
chown -R "${SUDO_USER:-root}:" /opt/garagecam/app
[[ -d /opt/garagecam/venv ]] || python3 -m venv /opt/garagecam/venv
/opt/garagecam/venv/bin/pip install -q --upgrade pip
/opt/garagecam/venv/bin/pip install -q -r "$HERE/requirements.txt"

echo "== pose model"
M=/opt/garagecam/models/movenet_lightning_int8.tflite
if ! echo "$MODEL_SHA  $M" | sha256sum -c --status 2>/dev/null; then
  curl -fsSL -o "$M.tmp" "$MODEL_URL"
  echo "$MODEL_SHA  $M.tmp" | sha256sum -c --status || { echo "model checksum mismatch"; rm -f "$M.tmp"; exit 1; }
  mv "$M.tmp" "$M"
fi

echo "== RAM disk for the video queue (nothing is written to the SD card)"
install -d /var/spool/garagecam
if ! grep -q " /var/spool/garagecam " /etc/fstab; then
  echo "tmpfs /var/spool/garagecam tmpfs size=${SPOOL_MB}M,mode=0750,uid=$(id -u garagecam),gid=$(id -g garagecam),noatime 0 0" >> /etc/fstab
fi
systemctl daemon-reload
mountpoint -q /var/spool/garagecam || mount /var/spool/garagecam

echo "== no swap on the SD card (RAM-disk pages must never be swapped out to it)"
if systemctl list-unit-files dphys-swapfile.service &>/dev/null && systemctl is-enabled dphys-swapfile &>/dev/null; then
  dphys-swapfile swapoff || true
  systemctl disable --now dphys-swapfile
fi

echo "== journal in RAM (logs are lost on reboot, but nothing wears the SD card)"
install -d /etc/systemd/journald.conf.d
printf '[Journal]\nStorage=volatile\nRuntimeMaxUse=64M\n' > /etc/systemd/journald.conf.d/garagecam.conf
systemctl restart systemd-journald

echo "== config"
if [[ ! -f /etc/garagecam/config.toml ]]; then
  cp "$HERE/config.example.toml" /etc/garagecam/config.toml
  TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
  sed -i "s|^token = \"\"|token = \"$TOKEN\"|" /etc/garagecam/config.toml
  echo "   new API token (put it in the desktop's garage-cam .env as PI_TOKEN): $TOKEN"
fi
chown root:garagecam /etc/garagecam/config.toml
chmod 640 /etc/garagecam/config.toml

echo "== let ${SUDO_USER:-root} restart the service and read its logs without a password (nothing else)"
if [[ -n "${SUDO_USER:-}" ]]; then
  echo "$SUDO_USER ALL=(root) NOPASSWD: /usr/bin/systemctl restart garagecam" > /etc/sudoers.d/garagecam
  chmod 440 /etc/sudoers.d/garagecam
  visudo -cf /etc/sudoers.d/garagecam
  usermod -aG systemd-journal "$SUDO_USER"
fi

echo "== service"
install -m 644 "$HERE/deploy/garagecam.service" /etc/systemd/system/garagecam.service
systemctl daemon-reload
systemctl enable garagecam
systemctl restart garagecam
sleep 3
systemctl --no-pager --lines=15 status garagecam || true
echo "Done. Edit /etc/garagecam/config.toml (MQTT login, door area, driveway zone), then: sudo systemctl restart garagecam"
