#! /usr/bin/env python3
# -*- coding: utf-8 -*-
# Filename:    test_v1100_features.py
# Description: 1.10.0 features read from the /status the plugin already
#              fetches: input states and Input Changed, Wi-Fi signal, running
#              time and Shelly Restarted, the Shelly's own temperature,
#              firmware waiting, add-on and UNI probes; and the two actions,
#              Update Shelly Firmware and Restart Shelly. No test reaches a
#              real Shelly: conftest.py refuses any address but this Mac's own.
# Author:      CliveS & Claude Opus 5.5
# Date:        17-12-2026
# Version:     1.0

import ast
import copy
import json
import os
import types
import urllib.parse
import xml.etree.ElementTree as ET

import pytest

from test_sql_logger_churn import MOD, FakeDev
from test_sql_logger_churn import plugin as _bare_uni_plugin
from test_v153_fixes import _Log
from test_v160_features import RelayDev, _Devs, _p
from test_v180_relays_and_meters import SHELLY1_STATUS, SHELLY25_STATUS, UNI_STATUS

HERE   = os.path.dirname(os.path.abspath(__file__))
ROOT   = os.path.dirname(HERE)
BUNDLE = os.path.join(ROOT, "ShellyGen1.indigoPlugin", "Contents", "Server Plugin")
IP     = "192.168.1.28"
MAC    = "AABBCC000001"

# ── fixtures, and where each came from ───────────────────────────────────────

# Built from Shelly's Gen 1 API documents (shelly-api-docs.shelly.cloud/gen1,
# read 17-12-2026): the "Shelly1/1PM: /status" example (relays, meters, inputs,
# ext_*, temperature, tmp, ext_switch) joined to the common "/status" example
# (wifi_sta, update, uptime). The probe readings follow the "Shelly Uni:
# /status" example's ext_temperature entry. Not captured from a real 1PM.
DOC_1PM_STATUS = {
    "wifi_sta": {"connected": True, "ssid": "Castle", "ip": "192.168.1.65", "rssi": -54},
    "mac": MAC,
    "update": {"status": "pending", "has_update": True,
               "new_version": "20230913-112003/v1.14.0-gcb84623",
               "old_version": "20221027-091427/v1.12.1-ga9117d3"},
    "uptime": 3955,
    "relays": [{"ison": False, "has_timer": False, "timer_started": 0, "timer_duration": 0,
                "timer_remaining": 0, "overpower": False, "overtemperature": False,
                "is_valid": True, "source": "http"}],
    "meters": [{"power": 0, "overpower": 0, "is_valid": True, "timestamp": 0,
                "counters": [1, 2, 3], "total": 4}],
    "inputs": [{"input": 0, "event": "S", "event_cnt": 2}],
    "ext_sensors": {"temperature_unit": "C"},
    "ext_temperature": {"0": {"hwID": "287169120c0000d7", "tC": 24.5, "tF": 76.1}},
    "ext_humidity": {"0": {"hwID": "287169120c0000d8", "hum": 55}},
    "temperature": 29.35,
    "overtemperature": False,
    "tmp": {"tC": 29.35, "tF": 84.83, "is_valid": True},
    "temperature_status": "Normal",
    "ext_switch": {"0": {"input": 1}},
}


@pytest.fixture
def logged(monkeypatch):
    lg = _Log()
    monkeypatch.setattr(MOD, "log", lg)
    return lg


@pytest.fixture
def fired(monkeypatch):
    out = []
    monkeypatch.setattr(MOD.indigo, "trigger", types.SimpleNamespace(
        execute=lambda t: out.append(t.id)), raising=False)
    return out


def _trigger(tid, type_id, **props):
    return types.SimpleNamespace(id=tid, name=f"t{tid}", pluginTypeId=type_id,
                                 pluginProps=dict(props))


def _read(monkeypatch, p, dev, status, others=()):
    """One reading of a relay device from `status`, with the real trigger
    matcher. Asking a Shelly for anything else fails the test."""
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev, *others]))
    p._fetch_status = lambda d, **_k: copy.deepcopy(status)
    monkeypatch.setattr(MOD, "_http_fetch", lambda *a, **k: pytest.fail("no other request"))
    monkeypatch.setattr(MOD, "_http_get", lambda *a, **k: pytest.fail("no other request"))
    return p._update_relay(dev)


def _relay(ch=0, **props):
    return RelayDev(1, "Workshop", ip=IP, props={"mac_address": MAC, "channel": str(ch), **props})


def _shown(ch=0):
    """A relay whose Shelly has already given every sensor reading (1.10.1),
    so its sensor states are written in the details call like the rest."""
    return _relay(ch, sensors_shown=",".join(MOD.SENSOR_STATES))


def _keys(dev):
    return [k["key"] for k in dev.batches[-1]]


# ── 1. input state and Input Changed ─────────────────────────────────────────

def test_a_relays_input_and_the_addon_switch_become_states(monkeypatch, logged, fired):
    p, dev = _p(), _shown()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert dev.states["input"] is False and dev.states["externalSwitch"] is True
    assert len(dev.batches) == 2, "the relay's own write, then the Shelly's details"
    assert "input" not in [k["key"] for k in dev.batches[0]]


def test_relay_two_reads_its_own_input_and_not_the_addon(monkeypatch, logged):
    status = copy.deepcopy(SHELLY25_STATUS)
    status["inputs"] = [{"input": 0}, {"input": 1}]
    status["ext_switch"] = {"0": {"input": 1}}
    p, dev = _p(), _relay(ch=1)
    _read(monkeypatch, p, dev, status)
    assert dev.states["input"] is True
    assert "externalSwitch" not in dev.states


def test_input_changed_fires_only_on_a_change_after_the_first_reading(monkeypatch, logged, fired):
    p, dev = _p(), _relay()
    p.triggers = [_trigger(1, "inputChanged"),
                  _trigger(2, "inputChanged", input="input", change="on"),
                  _trigger(3, "inputChanged", input="input", change="off"),
                  _trigger(4, "inputChanged", input="externalSwitch"),
                  _trigger(5, "inputChanged", deviceId="99")]
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert fired == [], "the first reading since start only records"
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert fired == [], "nothing moved"
    on = copy.deepcopy(DOC_1PM_STATUS)
    on["inputs"][0]["input"] = 1
    _read(monkeypatch, p, dev, on)
    assert fired == [1, 2], "the input went on: any input, and 'turns on' for this input"


def test_the_first_reading_after_start_does_not_compare_with_the_saved_state(
        monkeypatch, logged, fired):
    # The state Indigo kept from before the plugin started may be days old.
    p, dev = _p(), _relay()
    dev.states["input"] = True
    p.triggers = [_trigger(1, "inputChanged")]
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert fired == [] and dev.states["input"] is False


def test_a_restarted_device_starts_its_inputs_afresh(monkeypatch, logged, fired):
    p, dev = _p(), _relay()
    p.triggers = [_trigger(1, "inputChanged")]
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    p.deviceStopComm(dev)
    on = copy.deepcopy(DOC_1PM_STATUS)
    on["inputs"][0]["input"] = 1
    _read(monkeypatch, p, dev, on)
    assert fired == [], "a device given a new address may be reading another Shelly"


def test_the_uni_reads_both_its_inputs(monkeypatch, logged, fired):
    p = _bare_uni_plugin()
    p.triggers = [_trigger(1, "inputChanged", input="input2", change="on")]
    p._fetch_status = lambda d, **_k: copy.deepcopy(UNI_STATUS)
    dev = FakeDev()
    p._update_adc(dev)
    dev.states.update({k["key"]: k["value"] for k in dev.batches[-1]})
    second = copy.deepcopy(UNI_STATUS)
    second["inputs"][1]["input"] = 1
    p._fetch_status = lambda d, **_k: second
    p._update_adc(dev)
    assert {k["key"]: k["value"] for k in dev.batches[-1]}["input2"] is True
    assert fired == [1]


# ── 2. Wi-Fi signal ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("rssi, words", [(-54, "good"), (-67, "good"), (-68, "fair"),
                                         (-75, "fair"), (-76, "weak"), (-90, "weak")])
def test_the_wifi_signal_in_words(rssi, words):
    assert MOD.wifi_strength_words(rssi) == words


def test_the_wifi_signal_is_written(monkeypatch, logged):
    p, dev = _p(), _shown()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert dev.states["wifiRssi"] == -54 and dev.states["wifiSignal"] == "good"
    assert [k for k in dev.batches[-1] if k["key"] == "wifiRssi"][0]["uiValue"] == "-54 dBm"


# ── 3. running time and Shelly Restarted ─────────────────────────────────────

def test_a_fall_in_running_time_is_a_restart(monkeypatch, logged, fired):
    p, dev = _p(), _relay()
    p.triggers = [_trigger(1, "shellyRestarted")]
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    later = copy.deepcopy(DOC_1PM_STATUS)
    later["uptime"] = 4000
    _read(monkeypatch, p, dev, later)
    assert fired == [], "the first reading and a rising count are not restarts"
    again = copy.deepcopy(DOC_1PM_STATUS)
    again["uptime"] = 20
    _read(monkeypatch, p, dev, again)
    assert fired == [1]
    # Audit of 1.10.0: at debug only, so the Event Log stays quiet.
    p.logger.debug.assert_any_call("Workshop: the Shelly has restarted. It has been running "
                                   "again for 20 seconds.")
    assert not [m for _l, m in logged.lines if "restarted" in m]
    assert dev.states["uptime"] == 20


def test_an_often_unpowered_uni_restart_is_only_info(monkeypatch, logged, fired):
    p = _bare_uni_plugin()
    p.triggers = [_trigger(1, "shellyRestarted")]
    dev = FakeDev()
    dev.pluginProps = {"expected_absent": True}
    for up in (90000, 12):
        status = copy.deepcopy(UNI_STATUS)
        status["uptime"] = up
        p._fetch_status = lambda d, s=status, **_k: s
        p._update_adc(dev)
    assert fired == [1]
    assert logged.lines == [], "a car coming home adds nothing to the Event Log"


def test_the_first_reading_after_a_device_restarts_is_not_a_restart(monkeypatch, logged, fired):
    p, dev = _p(), _relay()
    p.triggers = [_trigger(1, "shellyRestarted")]
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    p.deviceStopComm(dev)
    again = copy.deepcopy(DOC_1PM_STATUS)
    again["uptime"] = 5
    _read(monkeypatch, p, dev, again)
    assert fired == []


def test_running_time_reads_in_days_once_past_two():
    assert MOD.running_time_in_words(3 * 86400 + 100) == "about 3 days"
    assert MOD.running_time_in_words(3955) == "about 66 minutes"


# ── 4. the Shelly's own temperature ──────────────────────────────────────────

def test_the_shellys_temperature_is_read(monkeypatch, logged):
    p, dev = _p(), _relay()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert dev.states["temperature"] == 29.4


def test_the_temperature_reads_the_top_level_figure_first():
    kv, _c, _e, _j = _p()._shelly_states(_shown(), {"temperature": 30.04,
                                                    "tmp": {"tC": 99.0, "is_valid": True}})
    assert kv == [{"key": "temperature", "value": 30.0, "uiValue": "30.0 degrees"}]


def test_the_temperature_falls_back_to_tmp_and_skips_an_invalid_one():
    p, dev = _p(), _shown()
    kv = p._shelly_states(dev, {"tmp": {"tC": 41.26, "is_valid": True}})[0]
    assert kv == [{"key": "temperature", "value": 41.3, "uiValue": "41.3 degrees"}]
    assert p._shelly_states(_shown(), {"tmp": {"tC": 41.0, "is_valid": False}})[0] == []


# ── 5. firmware ──────────────────────────────────────────────────────────────

def test_a_waiting_firmware_fires_once_for_each_new_version(monkeypatch, logged, fired):
    p, dev = _p(), _relay()
    p.triggers = [_trigger(1, "firmwareAvailable")]
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert fired == [1]
    assert dev.states["firmwareVersion"] == "20221027-091427/v1.12.1-ga9117d3"
    assert dev.states["firmwareUpdateAvailable"] is True
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert fired == [1], "the same version again is not news"
    newer = copy.deepcopy(DOC_1PM_STATUS)
    newer["update"]["new_version"] = "20240101-000000/v1.14.1"
    _read(monkeypatch, p, dev, newer)
    assert fired == [1, 1]
    assert any("a firmware update is waiting" in m for _l, m in logged.lines)


def test_no_update_waiting_clears_the_flag(monkeypatch, logged, fired):
    p, dev = _p(), _relay()
    p.triggers = [_trigger(1, "firmwareAvailable")]
    status = copy.deepcopy(DOC_1PM_STATUS)
    status["update"] = {"status": "unknown", "has_update": False, "new_version": None,
                        "old_version": "20230913-112003/v1.14.0-gcb84623"}
    _read(monkeypatch, p, dev, status)
    assert fired == []
    assert dev.states["firmwareUpdateAvailable"] is False and dev.states["firmwareNewVersion"] == ""


# ── 7. add-on and UNI probes ─────────────────────────────────────────────────

def test_probes_on_a_relay(monkeypatch, logged):
    p, dev = _p(), _relay()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert dev.states["probeTemperature1"] == 24.5 and dev.states["probeHumidity"] == 55
    many = copy.deepcopy(DOC_1PM_STATUS)
    many["ext_temperature"] = {str(i): {"tC": 20 + i} for i in range(5)}
    _read(monkeypatch, p, dev, many)
    assert dev.states["probeTemperature3"] == 22
    assert "probeTemperature4" not in dev.states, "a relay shows three probes"


def test_an_unreadable_or_removed_probe_shows_blank(monkeypatch, logged):
    p, dev = _p(), _relay()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    gone = copy.deepcopy(DOC_1PM_STATUS)
    gone["ext_temperature"] = {"0": {"tC": 999, "tF": 999}}
    gone["ext_humidity"] = {}
    _read(monkeypatch, p, dev, gone)
    assert dev.states["probeTemperature1"] == "" and dev.states["probeHumidity"] == ""


def test_the_uni_shows_five_probes():
    temps, hum = MOD.probe_readings(
        {"ext_temperature": {str(i): {"tC": 20 + i} for i in range(6)}}, MOD.PROBES_UNI)
    assert temps == [20, 21, 22, 23, 24] and hum is None


# ── one Shelly, one set of whole-device states ───────────────────────────────

def test_relay_two_carries_no_whole_device_states(monkeypatch, logged, fired):
    status = copy.deepcopy(DOC_1PM_STATUS)
    status["relays"].append(dict(status["relays"][0]))
    status["inputs"].append({"input": 0})
    p = _p()
    p.triggers = [_trigger(1, "shellyRestarted"), _trigger(2, "firmwareAvailable")]
    one, two = _relay(0), RelayDev(2, "Workshop 2", ip=IP, props={"mac_address": MAC,
                                                                    "channel": "1"})
    for up in (3955, 10):
        status["uptime"] = up
        _read(monkeypatch, p, one, status, others=[two])
        _read(monkeypatch, p, two, status, others=[one])
    assert fired == [2, 1], "one firmware note and one restart for the Shelly"
    assert "uptime" not in two.states and "wifiRssi" not in two.states


# ── the house's two devices read as before ───────────────────────────────────

def test_the_garage_shelly_1_reading_adds_nothing_it_does_not_report(monkeypatch, logged):
    p, dev = _p(), _relay()
    _read(monkeypatch, p, dev, SHELLY1_STATUS)
    assert set(_keys(dev)) <= {"onOffState", "lastChangedBy", "curEnergyLevel",
                               "accumEnergyTotal"}


def test_the_new_states_need_no_request_of_their_own(monkeypatch, logged):
    # _read fails the test on any request other than the /status reading.
    p, dev = _p(), _relay()
    assert _read(monkeypatch, p, dev, DOC_1PM_STATUS) is True


def test_running_time_and_wifi_stay_out_of_history():
    assert {"uptime", "wifiRssi"} <= set(MOD.SQL_LOGGER_CHURN_STATES)


# ── 6. Update Shelly Firmware and Restart Shelly ─────────────────────────────

class _Reply:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body.encode()


class MaintenanceShelly:
    """A Gen 1 Shelly in memory: /shelly gives its MAC; /ota and /reboot are
    carried out, then (if `lose`) the reply is lost on the way back."""

    def __init__(self, mac=MAC, lose=False, refuse=False):
        self.mac, self.lose, self.refuse = mac, lose, refuse
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append((request.full_url, dict(request.header_items())))
        path = urllib.parse.urlparse(request.full_url).path
        if path == "/shelly":
            return _Reply(json.dumps({"mac": self.mac, "type": "SHSW-1", "auth": False}))
        if path in ("/ota", "/reboot"):
            if self.refuse:
                raise MOD.urllib.error.HTTPError(request.full_url, 500, "Error", {}, None)
            if self.lose:
                raise TimeoutError("timed out")
            return _Reply("{}")
        raise AssertionError(f"unexpected request {request.full_url}")

    def sent(self, path):
        return [u for u, _h in self.requests if urllib.parse.urlparse(u).path == path]


@pytest.fixture
def timers(monkeypatch):
    started = []

    class _Timer:
        def __init__(self, delay, fn, args=()):
            started.append(delay)
            self.daemon = False

        def start(self):
            pass
    monkeypatch.setattr(MOD.threading, "Timer", _Timer)
    return started


def _maintaining(monkeypatch, shelly, dev):
    monkeypatch.setattr(MOD, "_urlopen", shelly)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    return _p()


@pytest.mark.parametrize("method, path, wait", [("updateShellyFirmware", "/ota", 180),
                                                ("restartShelly", "/reboot", 30)])
def test_each_action_is_sent_once_after_the_mac_check(monkeypatch, logged, timers,
                                                       method, path, wait):
    shelly, dev = MaintenanceShelly(), _relay()
    p = _maintaining(monkeypatch, shelly, dev)
    getattr(p, method)(types.SimpleNamespace(deviceId=1, props={}))
    assert [urllib.parse.urlparse(u).path for u, _h in shelly.requests] == ["/shelly", path]
    if path == "/ota":
        assert shelly.sent("/ota")[0].endswith("/ota?update=1")
    assert timers == [wait], "read again once it has had time"
    assert any("has not yet been proven" in m for _l, m in logged.lines)


@pytest.mark.parametrize("method, path", [("updateShellyFirmware", "/ota"),
                                          ("restartShelly", "/reboot")])
def test_a_lost_reply_is_never_resent(monkeypatch, logged, timers, method, path):
    shelly, dev = MaintenanceShelly(lose=True), _relay()
    p = _maintaining(monkeypatch, shelly, dev)
    monkeypatch.setattr(MOD.time, "sleep", lambda s: None)
    getattr(p, method)(types.SimpleNamespace(deviceId=1, props={}))
    assert len(shelly.sent(path)) == 1, "a second request could interrupt it"
    warn = [m for lvl, m in logged.lines if lvl == "WARNING"]
    assert len(warn) == 1 and "may have started" in warn[0] and "not asked again" in warn[0]
    assert len(timers) == 1


def test_a_refusal_says_so_and_is_not_read_back(monkeypatch, logged, timers):
    shelly, dev = MaintenanceShelly(refuse=True), _relay()
    p = _maintaining(monkeypatch, shelly, dev)
    p.restartShelly(types.SimpleNamespace(deviceId=1, props={}))
    assert ("ERROR", f"Workshop: the Shelly at {IP} refused to restart, so nothing happened."
            ) in logged.lines
    assert timers == []


def test_a_device_switched_off_in_indigo_is_refused(monkeypatch, logged, timers):
    shelly, dev = MaintenanceShelly(), _relay()
    dev.enabled = False
    p = _maintaining(monkeypatch, shelly, dev)
    p.updateShellyFirmware(types.SimpleNamespace(deviceId=1, props={}))
    assert shelly.requests == []
    assert logged.lines == [("WARNING", "Workshop: it is switched off in Indigo, so the Shelly "
                                        "was not asked to update its firmware.")]


def test_a_wrong_device_is_refused(monkeypatch, logged, timers):
    shelly, dev = MaintenanceShelly(), _relay()
    p = _maintaining(monkeypatch, shelly, dev)
    p._wrong_device[dev.id] = "AABBCC0000FF"
    p.restartShelly(types.SimpleNamespace(deviceId=1, props={}))
    assert shelly.requests == []


@pytest.mark.parametrize("stored", ["AABBCC0000FF", ""])
def test_a_shelly_that_is_not_this_devices_own_is_not_asked(monkeypatch, logged, timers, stored):
    shelly, dev = MaintenanceShelly(), _relay()
    dev.pluginProps["mac_address"] = stored
    p = _maintaining(monkeypatch, shelly, dev)
    p.restartShelly(types.SimpleNamespace(deviceId=1, props={}))
    assert shelly.sent("/reboot") == []
    assert any("could not be confirmed" in m for lvl, m in logged.lines if lvl == "ERROR")


def test_the_login_goes_to_no_shelly_that_has_not_asked(monkeypatch, logged, timers):
    MOD.set_credentials("admin", "secret")
    try:
        shelly, dev = MaintenanceShelly(), _relay()
        p = _maintaining(monkeypatch, shelly, dev)
        p.updateShellyFirmware(types.SimpleNamespace(deviceId=1, props={}))
    finally:
        MOD.set_credentials("", "")
    assert len(shelly.requests) == 2
    assert all("Authorization" not in h for _u, h in shelly.requests)


# ── the files that declare it all ────────────────────────────────────────────

def _xml(name):
    return ET.parse(os.path.join(BUNDLE, name)).getroot()


def test_devices_xml_declares_the_new_states_with_types():
    want = {"wifiRssi": "Integer", "wifiSignal": "String", "uptime": "Integer",
            "temperature": "Number", "firmwareVersion": "String",
            "firmwareUpdateAvailable": "Boolean", "firmwareNewVersion": "String",
            "probeHumidity": "Number", "probeTemperature1": "Number"}
    for dev_id, extra in (("shellyRelay", {"input": "Boolean", "externalSwitch": "Boolean",
                                           "probeTemperature3": "Number"}),
                          ("shellyUniADC", {"input1": "Boolean", "input2": "Boolean",
                                            "probeTemperature5": "Number"})):
        node = [d for d in _xml("Devices.xml") if d.get("id") == dev_id][0]
        states = {s.get("id"): s.findtext("ValueType") for s in node.find("States")}
        for key, kind in {**want, **extra}.items():
            assert states.get(key) == kind, (dev_id, key)
    relay = [d for d in _xml("Devices.xml") if d.get("id") == "shellyRelay"][0]
    assert "probeTemperature4" not in {s.get("id") for s in relay.find("States")}


def test_the_events_and_actions_are_declared_and_handled():
    events = {e.get("id"): e for e in _xml("Events.xml")}
    for eid in ("inputChanged", "shellyRestarted", "firmwareAvailable"):
        assert eid in events
        menu = events[eid].find("ConfigUI/Field[@id='deviceId']/List")
        assert menu.get("method") == "getShellyDevices"
    inputs = {o.get("value") for o in events["inputChanged"].findall(
        "ConfigUI/Field[@id='input']/List/Option")}
    assert inputs == {"any", "input", "input1", "input2", "externalSwitch"}
    actions = {a.get("id"): a for a in _xml("Actions.xml")}
    for aid in ("updateShellyFirmware", "restartShelly"):
        assert actions[aid].get("deviceFilter") == "self"
        assert hasattr(MOD.Plugin, actions[aid].findtext("CallbackMethod"))
        assert "not yet proven" in actions[aid].findtext("ConfigUI/Field/Label")


def test_the_shelly_device_menu_lists_relays_and_unis(monkeypatch):
    devs = [types.SimpleNamespace(id=1, name="B", deviceTypeId="shellyRelay"),
            types.SimpleNamespace(id=2, name="A", deviceTypeId="shellyUniADC"),
            types.SimpleNamespace(id=3, name="C", deviceTypeId="shellyEnergyMeter")]
    monkeypatch.setattr(MOD.indigo, "devices", types.SimpleNamespace(iter=lambda *a: devs))
    assert _p().getShellyDevices() == [("any", "Any Shelly Device"), ("2", "A"), ("1", "B")]


def test_the_example_secrets_file_lists_the_optional_keys_blank():
    path = os.path.join(ROOT, "IndigoSecrets_example.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    values = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign)
              for t in n.targets}
    assert values == {"SHELLY_GEN1_USERNAME": "", "SHELLY_GEN1_PASSWORD": "",
                      "INDIGO_SERVER_IP": "", "SHELLY_DISCOVERY_SUBNETS": ""}
