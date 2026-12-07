#!/usr/bin/env bash
# Unit tests + an end-to-end run on this PC: the Pi service on a fake camera (a moving box for 10 s of every minute),
# an MQTT broker and the receiver, with the receiver stopped for one minute in the middle (desktop outage).
# Expect: one ~30 s event per minute in $W/recv/events, including the one recorded during the outage.
set -euo pipefail
SW="$(cd "$(dirname "$0")/.." && pwd)"
W="${TMPDIR:-/tmp}/garagecam-e2e"
docker build -q -t garage-cam-receiver:latest "$SW/receiver" >/dev/null
docker build -q -t garagecam-test -f "$SW/e2e/Dockerfile.test" "$SW/e2e" >/dev/null
echo "== unit tests"
docker run --rm -v "$SW/pi:/src" garagecam-test python -m pytest -q -p no:cacheprovider tests | tail -1
docker run --rm -v "$SW/receiver:/src" garagecam-test python -m pytest -q -p no:cacheprovider tests | tail -1
[[ "${1:-}" == "--unit" ]] && exit 0

echo "== end to end (~3 minutes)"
rm -rf "$W"; mkdir -p "$W/recv" "$W/door" "$W/model"; chmod 777 "$W/recv" "$W/door"
printf 'listener 1883\nallow_anonymous true\n' > "$W/mosquitto.conf"
cleanup() { docker rm -f e2e-pi e2e-recv e2e-mqtt >/dev/null 2>&1 || true; docker network rm garagecam-e2e >/dev/null 2>&1 || true; }
trap cleanup EXIT; cleanup
docker network create garagecam-e2e >/dev/null
docker run -d --name e2e-mqtt --network garagecam-e2e --network-alias mqtt \
  -v "$W/mosquitto.conf:/mosquitto/config/mosquitto.conf" eclipse-mosquitto:2 >/dev/null
docker run -d --name e2e-pi --network garagecam-e2e --network-alias pi --tmpfs /spool:size=600m \
  -v "$SW/pi:/src:ro" -v "$SW/e2e/config.toml:/etc/garagecam/config.toml:ro" -v "$W/door:/doordata" \
  -v "$W/model:/model:ro" garagecam-test python -m garagecam.main >/dev/null
recv() { docker run -d --name e2e-recv --network garagecam-e2e -e PI_URL=http://pi:8554 -e PI_TOKEN=testtoken \
  -e EVENT_CLOSE_S=20 -v "$W/recv:/data" --user "$(id -u):$(id -g)" garage-cam-receiver:latest >/dev/null; }
recv; sleep 60
docker rm -f e2e-recv >/dev/null; echo "   receiver down (outage)"; sleep 65
recv; echo "   receiver back"; sleep 60
docker logs e2e-pi 2>&1 | grep -E "motion (started|stopped)|ERROR" || true
docker logs e2e-recv 2>&1
n=$(find "$W/recv/events" -name event.mp4 | wc -l)
echo "== $n events in $W/recv/events"
[[ $n -ge 2 ]] && echo PASS || { echo FAIL; exit 1; }
