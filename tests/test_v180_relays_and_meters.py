#! /usr/bin/env python3
# -*- coding: utf-8 -*-
# Filename:    test_v180_relays_and_meters.py
# Description: v1.8.0: every relay of a Gen 1 Shelly, not only the first. The
#              relay setting reaches every command, status read and push slot;
#              two devices may share a Shelly on different relays; a menu item
#              makes the missing ones. Power and energy from the relay's own
#              meter, with Gen 1's watt-minutes turned into kWh and the
#              Shelly's restart-to-zero counter carried over.
# Author:      CliveS & Claude Opus 5.5
# Date:        07-12-2026
# Version:     1.0

import copy
import json
import types

import pytest

from test_sql_logger_churn import MOD
from test_v153_fixes import _Log
from test_v160_features import RelayDev, _Devs, _p

# ── fixtures, and where each came from ───────────────────────────────────────

# Measured on this house's Shelly UNI (SHUNI-1, firmware 1.14.0) on 07-12-2026,
# with a read-only GET /status; volatile keys dropped, the MAC replaced.
UNI_STATUS = {
    "mac": "AABBCC0000A1",
    "relays": [
        {"ison": False, "has_timer": False, "timer_started": 0, "timer_duration": 0,
         "timer_remaining": 0, "source": "input"},
        {"ison": False, "has_timer": False, "timer_started": 0, "timer_duration": 0,
         "timer_remaining": 0, "source": "input"},
    ],
    "inputs": [{"input": 0, "event": "", "event_cnt": 0}, {"input": 0, "event": "", "event_cnt": 0}],
    "adcs": [{"voltage": 12.24}],
}

# Measured on this house's Shelly 1 (SHSW-1, firmware 1.14.0) on 07-12-2026. Its
# meters entry has no "total": the power is a figure the user types in.
SHELLY1_STATUS = {
    "mac": "AABBCC000002",
    "relays": [{"ison": False, "has_timer": False, "timer_started": 0, "timer_duration": 0,
                "timer_remaining": 0, "source": "http"}],
    "meters": [{"power": 0.0, "is_valid": True}],
}

# Recorded from a real Shelly Plug S (SHPLG-S, firmware 1.14.0): aioshelly's
# fixture "gen1_Shelly Plug S_SHPLG-S_20230913-113421-v1.14.0-gcb84623.json"
# (home-assistant-libs/aioshelly, Apache-2.0), the relays and meters blocks.
PLUG_S_STATUS = {
    "mac": "AABBCC0000B1",
    "relays": [{"ison": True, "has_timer": False, "timer_started": 0, "timer_duration": 0,
                "timer_remaining": 0, "overpower": False, "source": "input"}],
    "meters": [{"counters": [0.0, 0.0, 0.0], "is_valid": True, "overpower": 0.0,
                "power": 0.0, "timestamp": 1707335841, "total": 2632}],
}

# Shelly's Gen 1 API docs, "Shelly2.5: /status" example (relay mode).
SHELLY25_STATUS = {
    "relays": [
        {"ison": False, "has_timer": False, "timer_started": 0, "timer_duration": 0,
         "timer_remaining": 0, "overpower": False, "overtemperature": False,
         "is_valid": True, "source": "http"},
        {"ison": False, "has_timer": False, "timer_started": 0, "timer_duration": 0,
         "timer_remaining": 0, "overpower": False, "overtemperature": False,
         "is_valid": True, "source": "cloud"},
    ],
    "meters": [
        {"power": 0, "overpower": 23.78, "is_valid": True, "timestamp": 0,
         "counters": [1, 2, 3], "total": 4},
        {"power": 0, "overpower": 23.78, "is_valid": True, "timestamp": 0,
         "counters": [5, 6, 7], "total": 8},
    ],
}

# Shelly's Gen 1 API docs, "Shelly2: /status" example: two relays, ONE meter,
# which "measures the total consumption on both channels".
SHELLY2_STATUS = {
    "relays": [{"ison": False, "source": "http"}, {"ison": False, "source": "cloud"}],
    "meters": [{"power": 0, "overpower": 23.78, "is_valid": True, "timestamp": 0,
                "counters": [1, 2, 3], "total": 4}],
}

# Shelly's Gen 1 API docs: in roller mode a Shelly 2/2.5 shows "rollers", not "relays".
ROLLER_STATUS = {"rollers": [{"state": "stop", "power": 0, "is_valid": True}],
                 "meters": SHELLY25_STATUS["meters"]}


class MeterDev(RelayDev):
    """A relay device whose native energy states appear once their props are
    set, as Indigo makes them (Zigbee2MQTT Bridge's live finding)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.state_list_refreshed = 0

    def replacePluginPropsOnServer(self, props):
        self.pluginProps = dict(props)
        if props.get("SupportsEnergyMeter"):
            self.states.setdefault("accumEnergyTotal", 0.0)
            self.states.setdefault("curEnergyLevel", 0.0)

    def stateListOrDisplayStateIdChanged(self):
        self.state_list_refreshed += 1


@pytest.fixture(autouse=True)
def locks_are_re_entrant():
    """The meter code takes a device's lock and saves props under it, which
    takes it again. Were the lock not re-entrant, every metered test here
    would hang CI for ever; this fails each one quickly instead."""
    lock = _p()._dev_lock(1)
    assert lock.acquire(timeout=1)
    try:
        again = lock.acquire(timeout=0.2)
        if again:
            lock.release()
    finally:
        lock.release()
    assert again, "the device lock must be re-entrant (threading.RLock)"


@pytest.fixture
def logged(monkeypatch):
    lg = _Log()
    monkeypatch.setattr(MOD, "log", lg)
    return lg


def _poll(monkeypatch, p, dev, status, others=()):
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev, *others]))
    p._fire_trigger = lambda *a: None
    p._fetch_status = lambda d, **_k: copy.deepcopy(status)
    p._update_relay(dev)


# ── the relay setting ────────────────────────────────────────────────────────

@pytest.mark.parametrize("props, want", [
    ({}, 0), ({"channel": "1"}, 1), ({"channel": 3}, 3), ({"channel": "4"}, 0),
    ({"channel": "-1"}, 0), ({"channel": "x"}, 0), ({"channel": ""}, 0), ({"channel": None}, 0),
])
def test_the_relay_setting_is_read_safely(props, want):
    assert MOD.relay_channel(props) == want


def test_commands_go_to_the_devices_own_relay(monkeypatch, logged):
    sent = []
    monkeypatch.setattr(MOD, "_http_fetch", lambda url, timeout=None: (sent.append(url) or '{"ison": true}', None))
    p = _p()
    p._relay_cmd(RelayDev(1, "Old Relay"), "192.168.1.28", "on")
    p._relay_cmd(RelayDev(2, "Second Relay", props={"channel": "1"}), "192.168.1.28", "off")
    assert sent == ["http://192.168.1.28/relay/0?turn=on", "http://192.168.1.28/relay/1?turn=off"]


def test_a_pulse_goes_to_the_devices_own_relay(monkeypatch, logged):
    sent = []
    monkeypatch.setattr(MOD, "_http_fetch", lambda url, timeout=None: (sent.append(url) or '{"ison": true}', None))
    monkeypatch.setattr(MOD.threading, "Timer", lambda *a, **k: types.SimpleNamespace(
        start=lambda: None, daemon=True))
    dev = RelayDev(5, "Gate", props={"channel": "1"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    _p().pulseRelay(types.SimpleNamespace(deviceId=5, props={"seconds": "2"}))
    assert sent == ["http://192.168.1.28/relay/1?turn=on&timer=2"]


def test_each_device_reads_its_own_relay(monkeypatch):
    status = copy.deepcopy(UNI_STATUS)
    status["relays"][1]["ison"] = True
    first = RelayDev(1, "UNI Relay 1", props={"mac_address": "AABBCC0000A1"})
    second = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    _poll(monkeypatch, _p(), first, status, [second])
    _poll(monkeypatch, _p(), second, status, [first])
    assert first.states["onOffState"] is False and second.states["onOffState"] is True


def test_who_switched_it_comes_from_the_devices_own_relay(monkeypatch):
    status = copy.deepcopy(SHELLY25_STATUS)
    status["relays"][1]["ison"] = True
    dev = RelayDev(2, "Landing", props={"channel": "1"})
    dev.states["onOffState"] = False
    _poll(monkeypatch, _p(), dev, status)
    assert dev.states["lastChangedBy"] == "the Shelly app", "relays[1].source is cloud"


def test_a_relay_the_shelly_does_not_have_is_said_once(monkeypatch, logged):
    dev = RelayDev(1, "Garage Second", props={"channel": "1"})
    p = _p()
    _poll(monkeypatch, p, dev, SHELLY1_STATUS)
    _poll(monkeypatch, p, dev, SHELLY1_STATUS)
    assert len(logged.lines) == 1 and logged.lines[0][0] == "WARNING"
    assert "relay 2" in logged.lines[0][1] and "only one relay" in logged.lines[0][1]
    assert "onOffState" not in dev.states


def test_a_shelly_in_roller_mode_is_explained(monkeypatch, logged):
    dev = RelayDev(1, "Blind", props={"channel": "0"})
    _poll(monkeypatch, _p(), dev, ROLLER_STATUS)
    assert len(logged.lines) == 1 and "roller blind" in logged.lines[0][1]
    assert "onOffState" not in dev.states


def test_a_relay_change_restarts_the_device_and_a_mac_change_does_not():
    a = RelayDev(1, "X", props={"mac_address": "AABBCC000002"})
    b = RelayDev(1, "X", props={"mac_address": "AABBCC000002", "channel": "1"})
    c = RelayDev(1, "X", props={"mac_address": "AABBCC000003", "channel": "0"})
    assert MOD.Plugin.didDeviceCommPropertyChange(a, b) is True
    assert MOD.Plugin.didDeviceCommPropertyChange(a, c) is False, "relay 0 written out is relay 0"


# ── two devices on one Shelly ────────────────────────────────────────────────

def test_two_relay_devices_can_share_a_shelly_on_different_relays(monkeypatch):
    first = RelayDev(1, "Landing Light", ip="192.168.1.28")
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([first]))
    monkeypatch.setattr(MOD.indigo, "Dict", dict, raising=False)
    ok, values, _e = _p().validateDeviceConfigUi(
        {"ip_address": "192.168.1.28", "channel": "1"}, "shellyRelay", 2)
    assert ok and values["channel"] == "1"
    ok, _v, errors = _p().validateDeviceConfigUi(
        {"ip_address": "192.168.1.28", "channel": "0"}, "shellyRelay", 2)
    assert not ok and "Relay 1" in errors["ip_address"] and "Landing Light" in errors["ip_address"]


def test_a_new_relay_learns_its_model_and_meter_again(monkeypatch):
    dev = RelayDev(1, "Landing", ip="192.168.1.28",
                   props={"mac_address": "AABBCC000002", "shelly_type": "SHSW-25"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    monkeypatch.setattr(MOD.indigo, "Dict", dict, raising=False)
    ok, values, _e = _p().validateDeviceConfigUi(dict(dev.pluginProps, channel="1"), "shellyRelay", 1)
    assert ok and values["shelly_type"] == "" and values["energy_restart"] is True
    assert values["mac_address"] == "AABBCC000002", "same Shelly, same MAC"
    ok, values, _e = _p().validateDeviceConfigUi(dict(dev.pluginProps), "shellyRelay", 1)
    assert ok and values["shelly_type"] == "SHSW-25" and "energy_restart" not in values


def test_the_voltage_input_dialog_is_as_it_was(monkeypatch):
    uni = RelayDev(3, "Qashqai", type_id="shellyUniADC", ip="192.168.1.25",
                   props={"mac_address": "AABBCC0000A1"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([uni]))
    monkeypatch.setattr(MOD.indigo, "Dict", dict, raising=False)
    ok, values, _e = _p().validateDeviceConfigUi({"ip_address": "192.168.1.26"}, "shellyUniADC", 3)
    assert ok and values == {"ip_address": "192.168.1.26", "mac_address": ""}


def test_a_shellys_second_relay_can_follow_it_to_a_new_address(monkeypatch, logged):
    """Both relays of one UNI moved: the first device already followed; the
    second must too, and not be held back by its own sibling."""
    first = RelayDev(1, "UNI Relay 1", ip="192.168.1.40", props={"mac_address": "AABBCC0000A1"})
    second = RelayDev(2, "UNI Relay 2", ip="192.168.1.25",
                      props={"mac_address": "AABBCC0000A1", "channel": "1"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([first, second]))
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: json.dumps(
        {"mac": "AABBCC0000A1"}) if url == "http://192.168.1.40/shelly" else None)
    _p()._relocate(2)
    assert second.pluginProps["ip_address"] == "192.168.1.40"


def test_a_copy_on_the_same_relay_still_cannot_follow(monkeypatch, logged):
    first = RelayDev(1, "UNI Relay 2", ip="192.168.1.40",
                     props={"mac_address": "AABBCC0000A1", "channel": "1"})
    copy_ = RelayDev(2, "UNI Relay 2 copy", ip="192.168.1.25",
                     props={"mac_address": "AABBCC0000A1", "channel": "1"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([first, copy_]))
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: json.dumps(
        {"mac": "AABBCC0000A1"}) if url == "http://192.168.1.40/shelly" else None)
    _p()._relocate(2)
    assert copy_.pluginProps["ip_address"] == "192.168.1.25"
    assert "UNI Relay 2" in logged.lines[-1][1]


# ── push: one action slot per relay ──────────────────────────────────────────

def test_relay_0_keeps_the_old_push_url_and_others_name_their_relay():
    p = _p()
    assert p._push_url(RelayDev(1, "A"), "on") == "http://192.168.1.9:8179/shellyG1?devId=1&ev=on"
    assert p._push_url(RelayDev(2, "B", props={"channel": "1"}), "off") == \
        "http://192.168.1.9:8179/shellyG1?devId=2&ev=off&ch=1"


def test_push_is_set_up_in_the_relays_own_slot(monkeypatch, logged):
    """Slots as read off this house's UNI (07-12-2026): out_on_url and
    out_off_url at index 0 and index 1. A URL this device left in index 0 when
    its relay setting changed is taken out; someone else's URL there stays,
    and so does relay 0's own device's push URL (a plugin URL, not this one's)."""
    other = "http://192.168.1.50/somebody-else"
    stale = "http://192.168.1.9:8179/shellyG1?devId=2&ev=on"
    first = "http://192.168.1.9:8179/shellyG1?devId=3&ev=on"
    actions = {"actions": {
        "out_on_url": [{"index": 0, "enabled": True, "urls": [other, stale, first]},
                       {"index": 1, "enabled": False, "urls": []}],
        "out_off_url": [{"index": 0, "enabled": False, "urls": []},
                        {"index": 1, "enabled": False, "urls": []}]}}
    sent = []

    def fake_get(url, timeout=None):
        if url.endswith("/shelly"):
            return json.dumps({"mac": "AABBCC0000A1"})
        if url.endswith("/settings/actions"):
            return json.dumps(actions)
        sent.append(url)
        q = MOD.urllib.parse.parse_qs(url.split("?", 1)[1])
        saved = [MOD.urllib.parse.unquote(v) for k, v in
                 (pair.split("=", 1) for pair in url.split("?", 1)[1].split("&")) if k == "urls[]"]
        return json.dumps({"actions": {q["name"][0]: [{"index": int(q["index"][0]), "urls": saved}]}})
    monkeypatch.setattr(MOD, "_http_get", fake_get)
    _p()._ensure_push(RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1",
                                                         "channel": "1"}))
    writes = [MOD.urllib.parse.parse_qs(u.split("?", 1)[1]) for u in sent]
    strip = [w for w in writes if w["index"] == ["0"]]
    assert len(strip) == 1 and strip[0]["urls[]"] == [other, first], \
        "ours out; someone else's and relay 1's own device's push URL kept"
    mine = [w for w in writes if w["index"] == ["1"]]
    assert sorted(w["name"][0] for w in mine) == ["out_off_url", "out_on_url"]
    assert all(w["urls[]"][0].endswith("&ch=1") and w["enabled"] == ["true"] for w in mine)
    assert any("tells Indigo the moment it switches" in m for _l, m in logged.lines)


def test_switching_push_off_clears_only_the_relays_own_slot(monkeypatch, logged):
    ours = "http://192.168.1.9:8179/shellyG1?devId=2&ev=on&ch=1"
    actions = {"actions": {
        "out_on_url": [{"index": 0, "enabled": True, "urls": ["http://x/keep"]},
                       {"index": 1, "enabled": True, "urls": [ours]}],
        "out_off_url": []}}
    sent = []

    def fake_get(url, timeout=None):
        if url.endswith("/shelly"):
            return json.dumps({"mac": "AABBCC000001"})
        if url.endswith("/settings/actions"):
            return json.dumps(actions)
        sent.append(url)
        return json.dumps({"actions": {"out_on_url": [{"index": 1, "urls": []}]}})
    monkeypatch.setattr(MOD, "_http_get", fake_get)
    _p(push_enabled=False)._ensure_push(RelayDev(2, "UNI Relay 2", props={
        "channel": "1", "mac_address": "AABBCC000001"}))
    assert len(sent) == 1 and "index=1&" in sent[0] and "enabled=false" in sent[0]
    assert "no longer sends push updates" in logged.lines[-1][1]


def _listener(monkeypatch, dev):
    p = _p()
    monkeypatch.setattr(MOD.indigo, "devices", {dev.id: dev})
    monkeypatch.setattr(MOD.threading, "Thread", lambda target=None, args=(), daemon=None:
                        types.SimpleNamespace(start=lambda: None))
    return p


def test_a_push_is_taken_only_from_the_devices_own_relay(monkeypatch):
    second = RelayDev(2, "UNI Relay 2", ip="192.168.1.25", props={"channel": "1"})
    p = _listener(monkeypatch, second)
    assert p._handle_push("/shellyG1?devId=2&ev=on", "192.168.1.25") == 409, "relay 0's slot"
    assert "onOffState" not in second.states
    assert p._handle_push("/shellyG1?devId=2&ev=on&ch=1", "192.168.1.25") == 200
    assert second.states["onOffState"] is True
    first = RelayDev(1, "UNI Relay 1", ip="192.168.1.25")
    p = _listener(monkeypatch, first)
    assert p._handle_push("/shellyG1?devId=1&ev=on&ch=1", "192.168.1.25") == 409
    assert p._handle_push("/shellyG1?devId=1&ev=on&ch=x", "192.168.1.25") == 400


# ── making the devices for the other relays ──────────────────────────────────

def _menu(monkeypatch, devs, status_by_ip):
    created = []
    for dev in devs:
        dev.folderId = getattr(dev, "folderId", 0)
    table = _Devs(devs)

    def create(**k):
        created.append(k)
        new = RelayDev(100 + len(created), k["name"], ip=k["props"]["ip_address"],
                       props=k["props"])
        table[new.id] = new
        return new
    monkeypatch.setattr(MOD.indigo, "devices", table)
    monkeypatch.setattr(MOD.indigo, "device", types.SimpleNamespace(create=create), raising=False)
    monkeypatch.setattr(MOD.indigo, "kProtocol", types.SimpleNamespace(Plugin="plugin"),
                        raising=False)
    monkeypatch.setattr(MOD, "_http_get_retry", lambda url, timeout=None: (
        json.dumps(status_by_ip[url.split("/")[2]]) if url.split("/")[2] in status_by_ip else None))
    p = _p()
    p.pluginId = MOD.PLUGIN_ID
    return p, created


def test_the_menu_makes_a_device_for_the_unis_second_relay(monkeypatch, logged):
    first = RelayDev(1, "Qashqai Relay", ip="192.168.1.25",
                     props={"mac_address": "AABBCC0000A1", "expected_absent": True})
    first.folderId = 77
    devs = [first]
    p, created = _menu(monkeypatch, devs, {"192.168.1.25": UNI_STATUS})
    p._add_relay_devices()
    assert len(created) == 1
    made = created[0]
    assert made["name"] == "Qashqai Relay - Relay 2" and made["folder"] == 77
    assert made["deviceTypeId"] == "shellyRelay" and made["pluginId"] == MOD.PLUGIN_ID
    assert made["props"] == {"ip_address": "192.168.1.25", "channel": "1",
                             "mac_address": "AABBCC0000A1", "expected_absent": True}
    assert logged.lines == [("INFO", "Made a new device: Qashqai Relay - Relay 2.")]
    logged.lines.clear()
    p._add_relay_devices()
    assert len(created) == 1, "a second run makes nothing"
    assert logged.lines == [("INFO", "Every relay on your Gen 1 Shellys already has a device.")]


def test_the_menu_counts_relays_and_skips_what_it_cannot_reach(monkeypatch, logged):
    garage = RelayDev(1, "Garage", ip="192.168.1.28", props={"mac_address": "AABBCC000002"})
    landing = RelayDev(2, "Landing", ip="192.168.1.30")
    away = RelayDev(3, "Shed", ip="192.168.1.31")
    four = copy.deepcopy(SHELLY25_STATUS)
    four["relays"] = four["relays"] * 2
    p, created = _menu(monkeypatch, [garage, landing, away],
                       {"192.168.1.28": SHELLY1_STATUS, "192.168.1.30": four})
    p._add_relay_devices()
    assert [c["props"]["channel"] for c in created] == ["1", "2", "3"]
    assert logged.lines[0] == ("INFO", "Made three new devices: Landing - Relay 2, "
                                       "Landing - Relay 3 and Landing - Relay 4.")
    assert logged.lines[1][0] == "WARNING" and "Shed" in logged.lines[1][1]


def test_the_menu_makes_nothing_for_a_shelly_that_is_not_the_one_expected(monkeypatch, logged):
    first = RelayDev(1, "Landing", ip="192.168.1.30", props={"mac_address": "AABBCC0000FF"})
    p, created = _menu(monkeypatch, [first], {"192.168.1.30": dict(UNI_STATUS)})
    p._add_relay_devices()
    assert created == [] and "not the one" in logged.lines[0][1]


def test_a_taken_name_gets_a_number(monkeypatch):
    devs = [RelayDev(1, "Landing - Relay 2"), RelayDev(2, "Landing - Relay 2 (2)")]
    monkeypatch.setattr(MOD.indigo, "devices", _Devs(devs))
    assert MOD.Plugin._free_name("Landing - Relay 2") == "Landing - Relay 2 (3)"
    assert MOD.Plugin._free_name("Hall") == "Hall"


# ── a model not proven here asks for a report ────────────────────────────────

@pytest.mark.parametrize("type_code, channel, asks", [
    # Relay 2 of the UNI is read here but not yet switched from Indigo, so it asks.
    ("SHSW-1", "0", False), ("SHUNI-1", "0", False), ("SHUNI-1", "1", True),
    ("SHSW-25", "1", True), ("SHSW-44", "3", True), ("SHPLG-S", "0", True),
])
def test_an_unproven_model_asks_for_a_report_once(monkeypatch, logged, type_code, channel, asks):
    dev = RelayDev(1, "Landing", props={"mac_address": "AABBCC000002", "channel": channel})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: json.dumps(
        {"type": type_code, "mac": "AABBCC000002"}))
    p = _p()
    p._note_model(dev)
    p._note_model(dev)
    assert dev.pluginProps["shelly_type"] == type_code
    lines = [m for _l, m in logged.lines]
    if asks:
        assert len(lines) == 1 and "not yet been proven" in lines[0]
        assert f"relay {int(channel) + 1} of a {MOD.MODEL_NAMES[type_code]}" in lines[0]
    else:
        assert lines == []


def test_a_model_is_not_learned_from_the_wrong_shelly(monkeypatch, logged):
    dev = RelayDev(1, "Landing", props={"mac_address": "AABBCC000002"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: json.dumps(
        {"type": "SHSW-25", "mac": "AABBCC000099"}))
    _p()._note_model(dev)
    assert "shelly_type" not in dev.pluginProps and logged.lines == []


# ── the meter ────────────────────────────────────────────────────────────────

def test_only_a_real_meter_on_the_relays_own_channel_counts():
    assert MOD.meter_for_channel(SHELLY1_STATUS, 0) is None, "a typed-in figure, no total"
    assert MOD.meter_for_channel(UNI_STATUS, 0) is None
    assert MOD.meter_for_channel(PLUG_S_STATUS, 0) == (0.0, 2632.0)
    assert MOD.meter_for_channel(SHELLY25_STATUS, 0) == (0.0, 4.0)
    assert MOD.meter_for_channel(SHELLY25_STATUS, 1) == (0.0, 8.0)
    assert MOD.meter_for_channel(SHELLY25_STATUS, 2) is None
    assert MOD.meter_for_channel(SHELLY2_STATUS, 0) is None, "one meter for both relays"
    assert MOD.meter_for_channel(SHELLY2_STATUS, 1) is None
    bad = copy.deepcopy(PLUG_S_STATUS)
    bad["meters"][0]["is_valid"] = False
    assert MOD.meter_for_channel(bad, 0) is None
    junk = copy.deepcopy(PLUG_S_STATUS)
    junk["meters"][0]["total"] = "lots"
    assert MOD.meter_for_channel(junk, 0) is None


def test_watt_minutes_become_kwh():
    assert MOD.WATT_MINUTES_PER_KWH == 60 * 1000
    total, base = MOD.accumulate_energy(2632 / MOD.WATT_MINUTES_PER_KWH, 0.0, None)
    assert round(total, 3) == 0.044 and base is None


def test_a_restarted_shellys_count_carries_on():
    total, base = MOD.accumulate_energy(0.01, 0.0, 5.0)
    assert (round(total, 6), base) == (5.01, 5.0)
    total, base = MOD.accumulate_energy(2.0, 1.0, 2.9)
    assert (total, base) == (3.0, None), "a rising count is not a restart"
    total, base = MOD.accumulate_energy(2.0, 1.0, 3.0004)
    assert base is None, "rounding is not a restart"


def test_a_metered_relay_switches_on_indigos_energy_display_then_fills_it(monkeypatch, logged):
    status = copy.deepcopy(PLUG_S_STATUS)
    status["meters"][0]["power"] = 41.26
    dev = MeterDev(1, "Kettle Plug", props={"mac_address": "AABBCC0000B1"})
    dev.states["onOffState"] = True
    _poll(monkeypatch, _p(), dev, status)
    for key in ("SupportsEnergyMeter", "SupportsEnergyMeterCurPower", "SupportsPowerMeter"):
        assert dev.pluginProps[key] is True
    assert dev.state_list_refreshed == 1
    assert all(k["key"] not in ("curEnergyLevel", "accumEnergyTotal") for b in dev.batches for k in b)
    assert "measures power" in logged.lines[-1][1]
    _poll(monkeypatch, _p(), dev, status)
    last = {k["key"]: k for k in dev.batches[-1]}
    # 1.9.0 adds the Plug S's own overpower flag to the same call.
    assert set(last) == {"onOffState", "curEnergyLevel", "accumEnergyTotal",
                         "overpower"}, "one call, one row"
    assert last["curEnergyLevel"]["value"] == 41.3 and last["curEnergyLevel"]["uiValue"] == "41.3 W"
    assert last["accumEnergyTotal"]["value"] == 0.044
    assert last["accumEnergyTotal"]["uiValue"] == "0.044 kWh"
    assert dev.pluginProps["energy_restart"] is False


def test_an_unmetered_relay_gets_no_energy_display(monkeypatch, logged):
    dev = MeterDev(1, "Garage Strip Lights", props={"mac_address": "AABBCC000002"})
    _poll(monkeypatch, _p(), dev, SHELLY1_STATUS)
    assert "SupportsEnergyMeter" not in dev.pluginProps and logged.lines == []


def test_the_second_relay_reads_the_second_meter(monkeypatch, logged):
    status = copy.deepcopy(SHELLY25_STATUS)
    status["meters"][1].update(power=12.0, total=120000)
    dev = MeterDev(2, "Landing", props={"channel": "1", "SupportsEnergyMeter": True})
    dev.states.update(curEnergyLevel=0.0, accumEnergyTotal=0.0)
    _poll(monkeypatch, _p(), dev, status)
    assert dev.states["curEnergyLevel"] == 12.0 and dev.states["accumEnergyTotal"] == 2.0


def test_a_shelly_restart_is_carried_over_and_saved(monkeypatch, logged):
    status = copy.deepcopy(PLUG_S_STATUS)
    status["meters"][0]["total"] = 600            # 0.01 kWh since the restart
    dev = MeterDev(1, "Kettle Plug", props={"SupportsEnergyMeter": True,
                                            "energy_base_kwh": "0.000000"})
    dev.states.update(curEnergyLevel=0.0, accumEnergyTotal=5.0)
    _poll(monkeypatch, _p(), dev, status)
    assert dev.states["accumEnergyTotal"] == 5.01
    assert float(dev.pluginProps["energy_base_kwh"]) == 5.0
    _poll(monkeypatch, _p(), dev, status)
    assert dev.states["accumEnergyTotal"] == 5.01, "steady after the restart"


def test_energy_reset_starts_the_total_again_from_nought(monkeypatch, logged):
    status = copy.deepcopy(PLUG_S_STATUS)
    status["meters"][0]["total"] = 180000          # 3 kWh on the Shelly's own count
    dev = MeterDev(1, "Kettle Plug", props={"SupportsEnergyMeter": True,
                                            "energy_base_kwh": "1.000000"})
    dev.states.update(curEnergyLevel=0.0, accumEnergyTotal=4.0)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    monkeypatch.setattr(MOD.indigo, "kUniversalAction", types.SimpleNamespace(
        RequestStatus="rs", EnergyUpdate="eu", EnergyReset="er"), raising=False)
    _p().actionControlUniversal(types.SimpleNamespace(deviceAction="er"), dev)
    assert dev.states["accumEnergyTotal"] == 0.0
    _poll(monkeypatch, _p(), dev, status)
    assert dev.states["accumEnergyTotal"] == 0.0, "the next reading does not undo the reset"
    status["meters"][0]["total"] = 186000
    _poll(monkeypatch, _p(), dev, status)
    assert dev.states["accumEnergyTotal"] == 0.1


def test_a_new_relay_setting_starts_its_total_from_the_new_meter(monkeypatch, logged):
    status = copy.deepcopy(SHELLY25_STATUS)
    status["meters"][1]["total"] = 60000           # 1 kWh on relay 2's meter
    dev = MeterDev(1, "Landing", props={"channel": "1", "SupportsEnergyMeter": True,
                                        "energy_base_kwh": "7.000000", "energy_restart": True})
    dev.states.update(curEnergyLevel=0.0, accumEnergyTotal=9.0)
    _poll(monkeypatch, _p(), dev, status)
    assert dev.states["accumEnergyTotal"] == 1.0
    assert float(dev.pluginProps["energy_base_kwh"]) == 0.0 and dev.pluginProps["energy_restart"] is False


# ── the UNI's voltage input is untouched ─────────────────────────────────────

def test_the_voltage_input_reads_as_before(monkeypatch):
    from test_sql_logger_churn import FakeDev, plugin
    p = plugin()
    p._fetch_status = lambda d, **_k: copy.deepcopy(UNI_STATUS)
    dev = FakeDev()
    p._update_adc(dev)
    # The voltage's own write is exactly as before. Audit of 1.10.0: the UNI's
    # two inputs (in this house's own reading) go in a write of their own.
    assert [[k["key"] for k in b] for b in dev.batches] == [
        ["onOffState", "voltage", "lastUpdate"], ["input1", "input2"]]
    assert dev.batches[0][1]["value"] == 12.24
    assert dev.batches[1][0]["value"] is False and dev.batches[1][1]["value"] is False


# ── review of 1.8.0: clearing a slot is proved, and written once ─────────────

def _stubborn_shelly(monkeypatch, actions, honours_no_urls):
    """A Shelly's /settings/actions. A write that carries no urls[] at all
    leaves the list as it was unless `honours_no_urls`; one empty urls[]=
    empties it (the form measured on a Shelly 1, 1.14.0). Replies carry the
    slot as saved, as Gen 1 does."""
    sent = []

    def fake_get(url, timeout=None):
        if url.endswith("/shelly"):
            return json.dumps({"mac": "AABBCC0000A1"})
        if url.endswith("/settings/actions"):
            return json.dumps(actions)
        sent.append(url)
        query = url.split("?", 1)[1]
        q = MOD.urllib.parse.parse_qs(query, keep_blank_values=True)
        name, index = q["name"][0], int(q["index"][0])
        slot = next(a for a in actions["actions"][name] if a["index"] == index)
        if "urls[]" in q:
            slot["urls"] = [MOD.urllib.parse.unquote(v) for v in q["urls[]"] if v]
        elif honours_no_urls:
            slot["urls"] = []
        slot["enabled"] = q["enabled"] == ["true"]
        return json.dumps({"actions": {name: [slot]}})
    monkeypatch.setattr(MOD, "_http_get", fake_get)
    return sent


def _left_behind(dev_id=2):
    return {"actions": {
        "out_on_url": [{"index": 0, "enabled": True,
                        "urls": [f"http://192.168.1.9:8179/shellyG1?devId={dev_id}&ev=on"]},
                       {"index": 1, "enabled": False, "urls": []}],
        "out_off_url": [{"index": 0, "enabled": False, "urls": []},
                        {"index": 1, "enabled": False, "urls": []}]}}


def test_a_slot_that_keeps_its_urls_is_cleared_with_the_empty_form(monkeypatch, logged):
    actions = _left_behind()
    sent = _stubborn_shelly(monkeypatch, actions, honours_no_urls=False)
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    _p()._strip_from_other_relays(dev, "192.168.1.25", copy.deepcopy(actions)["actions"], 1)
    assert len(sent) == 2
    assert "urls[]" not in sent[0] and sent[1].endswith("&urls[]="), "plain first, then empty form"
    assert actions["actions"]["out_on_url"][0]["urls"] == []


def test_a_slot_cleared_by_the_first_write_is_not_written_again(monkeypatch, logged):
    actions = _left_behind()
    sent = _stubborn_shelly(monkeypatch, actions, honours_no_urls=True)
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    _p()._strip_from_other_relays(dev, "192.168.1.25", copy.deepcopy(actions)["actions"], 1)
    assert len(sent) == 1 and actions["actions"]["out_on_url"][0]["urls"] == []


def test_a_clean_shelly_gets_no_writes_on_the_next_check(monkeypatch, logged):
    """The start-up and six-hourly checks: once the slot is clear and ours are
    in place, nothing is written."""
    actions = _left_behind()
    sent = _stubborn_shelly(monkeypatch, actions, honours_no_urls=False)
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    _p()._ensure_push(dev)
    assert sent, "the first check strips relay 1's slot and sets up relay 2's"
    sent.clear()
    _p()._ensure_push(dev)
    assert sent == []


def test_the_empty_form_never_takes_other_urls_with_it(monkeypatch, logged):
    actions = _left_behind()
    keep = "http://192.168.1.50/somebody-else"
    actions["actions"]["out_on_url"][0]["urls"].append(keep)
    sent = _stubborn_shelly(monkeypatch, actions, honours_no_urls=False)
    # A Shelly that ignores the whole write: the URL stays, and so does theirs.
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: (
        sent.append(url), json.dumps(actions))[1])
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    _p()._strip_from_other_relays(dev, "192.168.1.25", copy.deepcopy(actions)["actions"], 1)
    assert len(sent) == 1 and not sent[0].endswith("&urls[]=")


def test_switching_push_off_uses_the_empty_form_when_needed(monkeypatch, logged):
    actions = _left_behind(dev_id=1)
    sent = _stubborn_shelly(monkeypatch, actions, honours_no_urls=False)
    _p(push_enabled=False)._ensure_push(RelayDev(1, "Garage", props={"mac_address": "AABBCC0000A1"}))
    assert len(sent) == 2 and sent[1].endswith("&urls[]=")
    assert actions["actions"]["out_on_url"][0]["urls"] == []
    assert any("no longer sends push updates" in m for _l, m in logged.lines)


# ── review of 1.8.0: one writer of a device's props and energy at a time ────

def test_an_energy_reset_during_a_poll_is_not_undone(monkeypatch, logged):
    """A reset that lands between a poll reading the total and writing it had
    its nought overwritten by the old total; the next reading then took that
    as a Shelly restart and counted it twice."""
    import threading as real_threading
    import time as real_time
    status = copy.deepcopy(PLUG_S_STATUS)
    status["meters"][0]["total"] = 186000          # 3.1 kWh; the last reading was 3.0
    dev = MeterDev(1, "Kettle Plug", props={"SupportsEnergyMeter": True,
                                            "energy_base_kwh": "0.000000"})
    dev.states.update(curEnergyLevel=0.0, accumEnergyTotal=3.0)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    monkeypatch.setattr(MOD.indigo, "kUniversalAction", types.SimpleNamespace(
        RequestStatus="rs", EnergyUpdate="eu", EnergyReset="er"), raising=False)
    p = _p()
    p._fire_trigger = lambda *a: None
    p._fetch_status = lambda d, **_k: copy.deepcopy(status)
    read = real_threading.Event()
    original = p._meter_states

    def slow_meter_states(*a, **k):
        kv = original(*a, **k)
        read.set()
        real_time.sleep(0.2)                        # the reset tries to land here
        return kv
    p._meter_states = slow_meter_states
    poll = real_threading.Thread(target=p._update_relay, args=(dev,), daemon=True)
    poll.start()
    assert read.wait(2)
    reset = real_threading.Thread(target=p.actionControlUniversal,
                                  args=(types.SimpleNamespace(deviceAction="er"), dev),
                                  daemon=True)
    reset.start()
    poll.join(2)
    reset.join(2)
    # The poll re-enters its own lock to save the energy base. A plain Lock
    # there would hang for ever; fail instead.
    assert not poll.is_alive() and not reset.is_alive(), "a lock was not re-entrant"
    assert dev.states["accumEnergyTotal"] == 0.0
    p._meter_states = original
    p._update_relay(dev)
    assert dev.states["accumEnergyTotal"] == 0.0, \
        "the reset zeroes the total the poll wrote (not 0.1), and is not undone (not 6.2)"


class SlowPropsDev(RelayDev):
    """Indigo's props write takes a moment; two writers at once both read the
    old props, and the second write loses the first's change."""

    def replacePluginPropsOnServer(self, props):
        import time as real_time
        real_time.sleep(0.05)
        self.pluginProps = dict(props)


def test_two_props_writers_at_once_keep_both_changes(monkeypatch, logged):
    import threading as real_threading
    dev = SlowPropsDev(1, "Landing", props={"channel": "1"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    a = real_threading.Thread(target=p._update_props, args=(dev, {"shelly_type": "SHSW-25"}))
    b = real_threading.Thread(target=p._enable_metering, args=(dev,))
    a.start()
    b.start()
    a.join(2)
    b.join(2)
    assert dev.pluginProps["shelly_type"] == "SHSW-25"
    assert dev.pluginProps["SupportsEnergyMeter"] is True and dev.pluginProps["channel"] == "1"


def test_the_model_check_writes_onto_the_props_as_they_are_now(monkeypatch, logged):
    """The start-up model check holds the device as it was when it began; a
    poll may have switched metering on meanwhile."""
    stale = RelayDev(1, "Kettle Plug", props={"mac_address": "AABBCC0000B1"})
    now = RelayDev(1, "Kettle Plug", props={"mac_address": "AABBCC0000B1",
                                            "SupportsEnergyMeter": True,
                                            "energy_base_kwh": "2.000000"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([now]))
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None:
                        json.dumps({"type": "SHPLG-S", "mac": "AABBCC0000B1"}))
    _p()._note_model(stale)
    assert now.pluginProps["shelly_type"] == "SHPLG-S"
    assert now.pluginProps["SupportsEnergyMeter"] is True
    assert now.pluginProps["energy_base_kwh"] == "2.000000"


# ── review of 1.8.0: the menu says why when it makes nothing ────────────────

def test_the_menu_says_when_there_is_nothing_to_copy_from(monkeypatch, logged):
    p, created = _menu(monkeypatch, [], {})
    p._add_relay_devices()
    assert created == []
    assert len(logged.lines) == 1
    assert "no Shelly relay devices to copy from" in logged.lines[0][1]
    assert "already has a device" not in logged.lines[0][1]


def test_the_menu_says_why_a_roller_shelly_gets_no_devices(monkeypatch, logged):
    first = RelayDev(1, "Blind", ip="192.168.1.40")
    p, created = _menu(monkeypatch, [first], {"192.168.1.40": ROLLER_STATUS})
    p._add_relay_devices()
    assert created == []
    assert any("roller blind" in m and "192.168.1.40" in m for _l, m in logged.lines)
    assert not any("already has a device" in m for _l, m in logged.lines)


# ── second review of 1.8.0: nothing that waits on Indigo runs under the lock ─

def _lock_is_free(p, dev_id):
    """True when another thread could take the device's lock right now."""
    import threading as real_threading
    lock = p._dev_locks.get(dev_id)
    if lock is None:
        return True
    got = []

    def probe():
        if lock.acquire(blocking=False):
            lock.release()
            got.append(True)
    t = real_threading.Thread(target=probe, daemon=True)
    t.start()
    t.join(2)
    return got == [True]


def test_a_trigger_and_its_log_line_run_after_the_lock_is_free(monkeypatch, logged):
    dev = RelayDev(1, "Garage Strip Lights")
    dev.states.update(onOffState=False, lastChangedBy="Indigo")
    p = _p()
    p.log_activity = True
    seen = []
    p._log_activity = lambda m: seen.append(("log", _lock_is_free(p, 1)))
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p._fetch_status = lambda d, **_k: {"relays": [{"ison": True, "source": "input"}]}
    p._fire_trigger = lambda type_id, dev_id: seen.append(("trigger", _lock_is_free(p, dev_id)))
    p._update_relay(dev)
    assert seen == [("log", True), ("trigger", True)]
    assert dev.states["onOffState"] is True


def test_the_first_metered_reading_refreshes_the_state_list_outside_the_lock(monkeypatch, logged):
    p = _p()
    free = []

    class WatchedDev(MeterDev):
        def stateListOrDisplayStateIdChanged(self):
            free.append(_lock_is_free(p, self.id))

    dev = WatchedDev(1, "Kettle Plug")
    _poll(monkeypatch, p, dev, PLUG_S_STATUS)
    assert free == [True]
    assert any("measures power" in m for _l, m in logged.lines)


# ── second review of 1.8.0: a slot that will not clear is left alone ────────

def _deaf_shelly(monkeypatch, actions):
    """A Shelly that answers every write with its slots unchanged."""
    sent = []

    def fake_get(url, timeout=None):
        if url.endswith("/shelly"):
            return json.dumps({"mac": "AABBCC0000A1"})
        if "?" in url:
            sent.append(url)
        return json.dumps(actions)
    monkeypatch.setattr(MOD, "_http_get", fake_get)
    return sent


def _strip(p, dev, actions, ch=1, ip="192.168.1.25"):
    p._strip_from_other_relays(dev, ip, actions["actions"], ch)


def _warnings(logged):
    return [m for lvl, m in logged.lines if lvl == "WARNING"]


def test_a_slot_that_will_not_clear_is_left_after_two_checks(monkeypatch, logged):
    actions = _left_behind()
    sent = _deaf_shelly(monkeypatch, actions)
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    p = _p()
    _strip(p, dev, actions)
    assert len(sent) == 2, "the plain write, then the empty form"
    assert _warnings(logged) == [], "one refusal alone is not enough"
    _strip(p, dev, actions)
    assert len(sent) == 4
    assert len(_warnings(logged)) == 1
    assert "would not let go" in _warnings(logged)[0] and "devId=2 under" in _warnings(logged)[0]
    sent.clear()
    _strip(p, dev, actions)
    _strip(p, dev, actions)
    assert sent == [] and len(_warnings(logged)) == 1


def test_one_refusal_then_a_clear_starts_the_count_again(monkeypatch, logged):
    actions = _left_behind()
    _deaf_shelly(monkeypatch, actions)
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    p = _p()
    _strip(p, dev, actions)                         # refused once
    _stubborn_shelly(monkeypatch, actions, honours_no_urls=True)
    _strip(p, dev, actions)                         # cleared
    assert p._slot_refusals == {}
    actions["actions"]["out_on_url"][0]["urls"] = [
        "http://192.168.1.9:8179/shellyG1?devId=2&ev=on"]
    _deaf_shelly(monkeypatch, actions)
    _strip(p, dev, actions)                         # refused once more
    assert _warnings(logged) == []


def _stuck(monkeypatch, dev, actions):
    sent = _deaf_shelly(monkeypatch, actions)
    p = _p()
    _strip(p, dev, actions)
    _strip(p, dev, actions)
    sent.clear()
    _strip(p, dev, actions)
    assert sent == [], "stuck: left alone"
    return p, sent


def test_a_stuck_slot_is_tried_again_after_a_restart(monkeypatch, logged):
    actions = _left_behind()
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    _, sent = _stuck(monkeypatch, dev, actions)
    _strip(_p(), dev, actions)
    assert len(sent) == 2


def test_a_stuck_slot_is_tried_again_at_a_new_address(monkeypatch, logged):
    actions = _left_behind()
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    p, sent = _stuck(monkeypatch, dev, actions)
    moved = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1",
                                              "ip_address": "192.168.1.26"})
    _strip(p, moved, actions, ip="192.168.1.26")
    assert len(sent) == 2


def test_a_stuck_slot_is_tried_again_on_a_new_relay(monkeypatch, logged):
    actions = _left_behind()
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    p, sent = _stuck(monkeypatch, dev, actions)
    other_relay = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1",
                                                    "channel": "2"})
    _strip(p, other_relay, actions, ch=2)
    assert len(sent) == 2


def test_switching_push_off_on_a_deaf_shelly_warns_once(monkeypatch, logged):
    actions = _left_behind(dev_id=1)
    sent = _deaf_shelly(monkeypatch, actions)
    p = _p(push_enabled=False)
    dev = RelayDev(1, "Garage", props={"mac_address": "AABBCC0000A1"})
    for _ in range(4):
        p._ensure_push(dev)
    assert len(sent) == 4, "two checks of two writes, then left alone"
    assert [lvl for lvl, _m in logged.lines] == ["WARNING"]
    assert "devId=1 under" in logged.lines[0][1]


def test_the_warning_names_the_device_whose_address_was_kept(monkeypatch, logged):
    """Switching push off clears every Indigo address in the slot, so the
    one the Shelly kept may be another device's."""
    actions = _left_behind(dev_id=7)
    _deaf_shelly(monkeypatch, actions)
    p = _p(push_enabled=False)
    dev = RelayDev(1, "Garage", props={"mac_address": "AABBCC0000A1"})
    p._ensure_push(dev)
    p._ensure_push(dev)
    (warning,) = _warnings(logged)
    assert "devId=7 under" in warning and "devId=1" not in warning


def test_the_warning_without_a_readable_id_names_no_id(monkeypatch, logged):
    actions = _left_behind()
    actions["actions"]["out_on_url"][0]["urls"] = ["http://192.168.1.9:8179/shellyG1?ev=on"]
    _deaf_shelly(monkeypatch, actions)
    p = _p(push_enabled=False)
    dev = RelayDev(1, "Garage", props={"mac_address": "AABBCC0000A1"})
    p._ensure_push(dev)
    p._ensure_push(dev)
    (warning,) = _warnings(logged)
    assert "delete the old Indigo address under Actions" in warning and "devId" not in warning


def _silent(monkeypatch):
    sent = []

    def silent(url, timeout=None):
        if "?" in url:
            sent.append(url)
        return None
    monkeypatch.setattr(MOD, "_http_get", silent)
    return sent


def test_a_shelly_that_does_not_answer_is_not_marked_stuck(monkeypatch, logged):
    actions = _left_behind()
    sent = _silent(monkeypatch)
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    p = _p()
    for _ in range(3):
        _strip(p, dev, actions)
    assert len(sent) == 6 and p._slot_refusals == {}
    assert _warnings(logged) == []


def test_a_shared_slot_on_a_shelly_that_does_not_answer_is_not_marked_stuck(monkeypatch, logged):
    """The slot holds someone else's URL too, so only the plain write is sent;
    no answer is not a refusal."""
    actions = _left_behind()
    actions["actions"]["out_on_url"][0]["urls"].append("http://192.168.1.50/somebody-else")
    sent = _silent(monkeypatch)
    dev = RelayDev(2, "UNI Relay 2", props={"mac_address": "AABBCC0000A1", "channel": "1"})
    p = _p()
    for _ in range(3):
        _strip(p, dev, actions)
    assert len(sent) == 3 and p._slot_refusals == {}
    assert _warnings(logged) == []


# ── third review of 1.8.0: the jobs after a reading always run ───────────────

def test_a_failed_state_write_still_refreshes_the_state_list(monkeypatch, logged):
    refreshed = []

    class FailingDev(MeterDev):
        def updateStatesOnServer(self, kv, triggerEvents=True, clearErrorState=True):
            raise RuntimeError("server busy")

        def stateListOrDisplayStateIdChanged(self):
            refreshed.append(True)

    dev = FailingDev(1, "Kettle Plug")
    with pytest.raises(RuntimeError):
        _poll(monkeypatch, _p(), dev, PLUG_S_STATUS)
    assert dev.pluginProps["SupportsEnergyMeter"] is True
    assert refreshed == [True]


def test_one_failed_follow_up_does_not_stop_the_rest(monkeypatch, logged):
    dev = RelayDev(1, "Garage Strip Lights")
    dev.states.update(onOffState=False, lastChangedBy="Indigo")
    p = _p()
    fired = []

    def broken_log(_m):
        raise RuntimeError("log full")
    p._log_activity = broken_log
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p._fetch_status = lambda d, **_k: {"relays": [{"ison": True, "source": "input"}]}
    p._fire_trigger = lambda type_id, dev_id: fired.append(type_id)
    p._update_relay(dev)
    assert fired == ["switchedOutsideIndigo"]
    assert any("log full" in m for m in _warnings(logged))


def test_reading_a_slot_skips_entries_that_are_not_slots(monkeypatch):
    reply = json.dumps({"actions": {"out_on_url": ["junk", 7, None,
                                                   {"index": 1, "urls": ["http://x/y"]}]}})
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: None)
    assert MOD.Plugin._read_slot("192.168.1.25", "out_on_url", 1, reply) == ["http://x/y"]
