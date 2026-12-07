"""Home Assistant over MQTT, with discovery. Device "Garage camera"; entity IDs come out as
sensor.garage_camera_door_state, binary_sensor.garage_camera_motion, switch.garage_camera_send_everything,
event.garage_camera_close_signal, camera.garage_camera_snapshot, and so on.

Input from HA: `<base>/reed` ("open" / "closed", retained), published by the automation in
software/homeassistant/garage_camera.yaml.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Callable

from .config import Mqtt

log = logging.getLogger(__name__)


class HomeAssistant:
    def __init__(self, cfg: Mqtt, on_send_everything: Callable[[bool], None],
                 on_label: Callable[[str], None], on_reed: Callable[[str], None]):
        self.cfg = cfg
        self.b = cfg.base
        self.on_send_everything, self.on_label, self.on_reed = on_send_everything, on_label, on_reed
        self.client = None
        self.connected = False
        self.connected_at = 0.0

    # -- discovery ---------------------------------------------------------------
    def _configs(self) -> list[tuple[str, str, dict]]:
        b = self.b
        stats = f"{b}/stats"
        return [
            ("sensor", "door_state", {"name": "Door state", "state_topic": f"{b}/door_state",
                                      "icon": "mdi:garage"}),
            ("binary_sensor", "motion", {"name": "Motion", "state_topic": f"{b}/motion",
                                         "device_class": "motion"}),
            ("binary_sensor", "recorder", {"name": "Recorder", "device_class": "running",
                                           "state_topic": stats, "value_template":
                                           "{{ 'ON' if value_json.camera_ok else 'OFF' }}"}),
            ("sensor", "upload_queue", {"name": "Upload queue", "state_topic": stats, "unit_of_measurement": "%",
                                        "value_template": "{{ value_json.queue_percent }}",
                                        "state_class": "measurement", "icon": "mdi:tray-full"}),
            ("sensor", "upload_queue_size", {"name": "Upload queue size", "state_topic": stats,
                                             "unit_of_measurement": "MB", "state_class": "measurement",
                                             "value_template": "{{ value_json.queue_mb }}"}),
            ("sensor", "last_collected", {"name": "Last collected", "state_topic": stats,
                                          "device_class": "timestamp",
                                          "value_template": "{{ value_json.last_collected_iso }}"}),
            ("sensor", "dropped_segments", {"name": "Dropped segments", "state_topic": stats,
                                            "state_class": "total_increasing",
                                            "value_template": "{{ value_json.dropped }}"}),
            ("switch", "send_everything", {"name": "Send everything", "state_topic": f"{b}/send_everything",
                                           "command_topic": f"{b}/send_everything/set", "icon": "mdi:record-rec"}),
            ("event", "close_signal", {"name": "Close signal", "state_topic": f"{b}/gesture",
                                       "event_types": ["y_signal"]}),
            ("camera", "snapshot", {"name": "Snapshot", "topic": f"{b}/snapshot"}),
        ] + [
            ("button", f"label_{lbl}", {"name": f"Label {lbl.replace('_', ' ')}", "command_topic": f"{b}/label/set",
                                         "payload_press": lbl, "entity_category": "config", "icon": "mdi:tag"})
            for lbl in ("closed", "partly_open", "open")
        ]

    def _announce(self) -> None:
        device = {"identifiers": [self.b], "name": "Garage camera", "manufacturer": "Raspberry Pi",
                  "model": "Pi 4 + Amcrest AWC897"}
        for component, key, conf in self._configs():
            conf = dict(conf, unique_id=f"{self.b}_{key}", device=device,
                        availability_topic=f"{self.b}/status")
            self.client.publish(f"{self.cfg.discovery}/{component}/{self.b}/{key}/config",
                                json.dumps(conf), retain=True)

    # -- connection --------------------------------------------------------------
    def start(self) -> None:
        if not self.cfg.host:
            log.info("MQTT disabled (no host)")
            return
        import paho.mqtt.client as mqtt
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.b)
        if self.cfg.username:
            c.username_pw_set(self.cfg.username, self.cfg.password)
        c.will_set(f"{self.b}/status", "offline", retain=True)
        c.on_connect = self._on_connect
        c.on_disconnect = lambda *a: setattr(self, "connected", False)
        c.on_message = self._on_message
        c.reconnect_delay_set(1, 60)
        self.client = c
        c.connect_async(self.cfg.host, self.cfg.port, keepalive=30)
        c.loop_start()

    def stop(self) -> None:
        if self.client:
            self.client.publish(f"{self.b}/status", "offline", retain=True).wait_for_publish(2)
            self.client.loop_stop()
            self.client.disconnect()

    def _on_connect(self, client, userdata, flags, reason, properties=None):
        if getattr(reason, "is_failure", False):
            log.error("MQTT connect failed: %s", reason)
            return
        self.connected = True
        self.connected_at = time.time()
        log.info("MQTT connected")
        self._announce()
        client.subscribe([(f"{self.b}/send_everything/set", 1), (f"{self.b}/label/set", 1),
                          (f"{self.b}/reed", 1), (f"{self.b}/send_everything", 1)])
        client.publish(f"{self.b}/status", "online", retain=True)

    def _on_message(self, client, userdata, msg):
        payload = msg.payload.decode(errors="replace").strip()
        t = msg.topic
        try:
            if t == f"{self.b}/send_everything/set":
                on = payload.upper() == "ON"
                self.on_send_everything(on)
                client.publish(f"{self.b}/send_everything", "ON" if on else "OFF", retain=True)
            elif t == f"{self.b}/send_everything":   # retained state: restore the switch after a restart
                self.on_send_everything(payload.upper() == "ON")
            elif t == f"{self.b}/label/set":
                self.on_label(payload)
            elif t == f"{self.b}/reed":
                self.on_reed(payload.lower())
        except Exception:
            log.exception("handling %s", t)

    # -- publishing ----------------------------------------------------------------
    def _pub(self, topic: str, payload, retain: bool = False) -> None:
        if self.client and self.connected:
            self.client.publish(f"{self.b}/{topic}", payload, retain=retain)

    def door_state(self, state: str) -> None:
        self._pub("door_state", state, retain=True)

    def send_everything_state(self, on: bool) -> None:
        self._pub("send_everything", "ON" if on else "OFF", retain=True)

    def motion(self, on: bool) -> None:
        self._pub("motion", "ON" if on else "OFF", retain=True)

    def stats(self, stats: dict) -> None:
        self._pub("stats", json.dumps(stats))

    def gesture(self) -> None:
        self._pub("gesture", json.dumps({"event_type": "y_signal"}))

    def snapshot(self, jpeg: bytes) -> None:
        self._pub("snapshot", jpeg)
