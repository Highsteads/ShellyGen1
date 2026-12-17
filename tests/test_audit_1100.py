#! /usr/bin/env python3
# -*- coding: utf-8 -*-
# Filename:    test_audit_1100.py
# Description: Independent audit of 1.10.0: SQL Logger's .ui keys, the new
#              states kept out of the relay's own write, probes blanked only
#              once seen, one restart event per Shelly, nothing remembered
#              before a write has worked, refused commands not credited to
#              Indigo, push notes keyed on the sender and read under a lock,
#              and the real status read with recover=False.
#              No test reaches a real Shelly: conftest.py refuses any address
#              but this Mac's own.
# Author:      CliveS & Claude Opus 5.5
# Date:        17-12-2026
# Version:     1.0

import copy
import json
import os
import types
import urllib.parse

import pytest

from test_sql_logger_churn import MOD, FakeDev
from test_sql_logger_churn import plugin as _bare_uni_plugin
from test_v153_fixes import _Log
from test_v160_features import RelayDev, _Devs, _p
from test_v180_relays_and_meters import SHELLY1_STATUS, UNI_STATUS
from test_v1100_features import DOC_1PM_STATUS, IP, MAC, _read, _relay, _trigger

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NEW_KEYS = {"input", "externalSwitch", "input1", "input2", "wifiRssi", "wifiSignal", "uptime",
            "temperature", "firmwareVersion", "firmwareUpdateAvailable", "firmwareNewVersion",
            "probeHumidity"} | {f"probeTemperature{i}" for i in range(1, 6)}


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


def _fresh_new_states(dev):
    """What a device made before 1.10.0 shows once Indigo has added the new
    states: 0 for a number, False for a yes/no, blank for text."""
    for i in range(1, 6):
        dev.states[f"probeTemperature{i}"] = 0
    dev.states.update(probeHumidity=0, temperature=0, wifiRssi=0, uptime=0, wifiSignal="",
                      firmwareVersion="", firmwareNewVersion="", firmwareUpdateAvailable=False)


# ── HOLD 1: the shown text of a churning state is a key of its own ───────────

def test_the_shown_text_of_running_time_and_wifi_stays_out_of_history():
    assert {"uptime.ui", "wifiRssi.ui"} <= set(MOD.SQL_LOGGER_CHURN_STATES)


# ── HOLD 2: nothing new rides in the relay's own write ───────────────────────

def test_the_relays_own_write_carries_only_what_1_9_wrote(monkeypatch, logged):
    p, dev = _p(), _relay()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    first = {k["key"] for k in dev.batches[0]}
    assert "onOffState" in first and not first & NEW_KEYS
    assert {k["key"] for k in dev.batches[1]} <= NEW_KEYS


def test_the_house_relay_writes_no_probe_blank_on_upgrade(monkeypatch, logged):
    p, dev = _p(), _relay()
    _fresh_new_states(dev)
    status = copy.deepcopy(SHELLY1_STATUS)
    status.update(ext_temperature={}, ext_humidity={}, uptime=500,
                  wifi_sta={"rssi": -60}, update={"has_update": False, "new_version": None,
                                                  "old_version": "v1.14.0"})
    for _ in range(3):
        _read(monkeypatch, p, dev, status)
    written = [k for b in dev.batches for k in b]
    assert not [k for k in written if k["key"].startswith("probe")]
    assert not [k for k in written if k["value"] == "" and k["key"] != "firmwareNewVersion"]


def test_the_house_uni_writes_no_probe_blank_on_upgrade():
    p = _bare_uni_plugin()
    dev = FakeDev()
    _fresh_new_states(dev)
    status = copy.deepcopy(UNI_STATUS)
    status.update(ext_sensors={"temperature_unit": "C"}, ext_temperature={}, ext_humidity={})
    p._fetch_status = lambda d, **_k: copy.deepcopy(status)
    p._update_adc(dev)
    p._update_adc(dev)
    assert [[k["key"] for k in b] for b in dev.batches][0] == ["onOffState", "voltage",
                                                               "lastUpdate"]
    assert not [k for b in dev.batches for k in b if k["key"].startswith("probe")]


def test_a_probe_seen_then_gone_is_blanked_in_a_call_of_its_own(monkeypatch, logged):
    p, dev = _p(), _relay()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    gone = copy.deepcopy(DOC_1PM_STATUS)
    gone["ext_temperature"], gone["ext_humidity"] = {}, {}
    before = len(dev.batches)
    _read(monkeypatch, p, dev, gone)
    blanks = dev.batches[before + 2:]
    assert [[k["key"] for k in b] for b in blanks] == [["probeTemperature1", "probeHumidity"]]
    _read(monkeypatch, p, dev, gone)
    assert not [k for b in dev.batches[before + 3:] for k in b if k["key"].startswith("probe")], \
        "blanked once, not at every reading"


class _RefusesBlanks(RelayDev):
    """A device whose server refuses "" for a number, as real Indigo may."""

    def updateStatesOnServer(self, kv, **k):
        if any(item["value"] == "" and item["key"].startswith("probe") for item in kv):
            raise ValueError("bad value for a Number state")
        super().updateStatesOnServer(kv, **k)


def test_a_refused_blank_holds_up_nothing_else(monkeypatch, logged):
    p = _p()
    dev = _RefusesBlanks(1, "Workshop", ip=IP, props={"mac_address": MAC, "channel": "0"})
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    gone = copy.deepcopy(DOC_1PM_STATUS)
    gone["ext_temperature"], gone["ext_humidity"] = {}, {}
    gone["relays"][0]["ison"], gone["uptime"] = True, 4000
    _read(monkeypatch, p, dev, gone)
    assert dev.states["onOffState"] is True and dev.states["uptime"] == 4000


# ── fold-in 9: nothing remembered before the write has worked ────────────────

class _FailsOnce(RelayDev):
    def __init__(self, *a, fail_when=None, **k):
        super().__init__(*a, **k)
        self.fail_when = fail_when

    def updateStatesOnServer(self, kv, **k):
        if self.fail_when and self.fail_when(kv):
            self.fail_when = None
            raise RuntimeError("the server is busy")
        super().updateStatesOnServer(kv, **k)


def test_a_failed_write_loses_no_restart_event(monkeypatch, logged, fired):
    p = _p()
    dev = _FailsOnce(1, "Workshop", ip=IP, props={"mac_address": MAC, "channel": "0"})
    p.triggers = [_trigger(1, "shellyRestarted")]
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    dev.fail_when = lambda kv: any(k["key"] == "uptime" for k in kv)
    again = copy.deepcopy(DOC_1PM_STATUS)
    again["uptime"] = 10
    _read(monkeypatch, p, dev, again)
    assert fired == [] and dev.states["uptime"] == 3955
    _read(monkeypatch, p, dev, again)
    assert fired == [1], "the next reading still sees the fall"


def test_a_failed_write_loses_no_input_change(monkeypatch, logged, fired):
    p = _p()
    dev = _FailsOnce(1, "Workshop", ip=IP, props={"mac_address": MAC, "channel": "0"})
    p.triggers = [_trigger(1, "inputChanged")]
    dev.fail_when = lambda kv: any(k["key"] == "input" for k in kv)
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)            # first reading, not written
    assert dev.id not in p._inputs_seen
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)            # now the first reading counts
    on = copy.deepcopy(DOC_1PM_STATUS)
    on["inputs"][0]["input"] = 1
    _read(monkeypatch, p, dev, on)
    assert fired == [1]


def test_a_failed_write_loses_no_overpower_trip(monkeypatch, logged, fired):
    p = _p()
    dev = _FailsOnce(1, "Workshop", ip=IP, props={"mac_address": MAC, "channel": "0"})
    p.triggers = [_trigger(1, "protectionTripped")]
    dev.fail_when = lambda kv: any(k["key"] == "overpower" for k in kv)
    with pytest.raises(RuntimeError):
        _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert dev.id not in p._protection_seen
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    trip = copy.deepcopy(DOC_1PM_STATUS)
    trip["relays"][0]["overpower"] = True
    _read(monkeypatch, p, dev, trip)
    assert fired == [1]


# ── fold-in 6 and 7: one restart is one event, and the log stays quiet ───────

class _VoltsDev(RelayDev):
    def updateStateImageOnServer(self, *a):
        pass


def _uni_pair():
    relay = RelayDev(5, "Car Relay", ip=IP, props={"mac_address": MAC, "channel": "0"})
    volts = _VoltsDev(3, "Car Battery", type_id="shellyUniADC", ip=IP,
                      props={"mac_address": MAC})
    return relay, volts


def test_a_uni_with_two_devices_gives_one_restart_and_one_firmware_event(
        monkeypatch, logged, fired):
    relay, volts = _uni_pair()
    p = _p()
    # Named for the relay device (id 5): the voltage device (id 3) has the
    # lower id, so this shows the relay device is the one that speaks.
    p.triggers = [_trigger(1, "shellyRestarted", deviceId="5"),
                  _trigger(2, "firmwareAvailable", deviceId="5"),
                  _trigger(3, "shellyRestarted"), _trigger(4, "firmwareAvailable")]
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([relay, volts]))
    status = copy.deepcopy(UNI_STATUS)
    status.update(mac=MAC, uptime=90000, update={"has_update": True, "new_version": "v2",
                                                 "old_version": "v1"})
    for up in (90000, 12):
        status["uptime"] = up
        _read(monkeypatch, p, relay, status, others=[volts])
        p._fetch_status = lambda d, s=copy.deepcopy(status), **_k: s
        p._update_adc(volts)
    assert fired == [2, 4, 1, 3], "one firmware event and one restart, from the relay device"
    assert len([m for _l, m in logged.lines if "firmware update is waiting" in m]) == 1
    assert not [m for _l, m in logged.lines if "restarted" in m]
    assert volts.states["uptime"] == 12, "both devices still show the running time"


def test_a_voltage_device_alone_speaks_for_its_uni(monkeypatch, logged):
    _relay_dev, volts = _uni_pair()
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([volts]))
    assert _p()._speaks_for_shelly(volts) is True


def test_a_switched_off_relay_device_leaves_the_voltage_device_to_speak(monkeypatch, logged):
    relay, volts = _uni_pair()
    relay.enabled = False
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([relay, volts]))
    assert _p()._speaks_for_shelly(volts) is True


# ── fold-in 10: a refused command is not Indigo's ────────────────────────────

class _Refuser:
    def __init__(self, code):
        self.code, self.sent = code, []

    def __call__(self, request, timeout=None):
        self.sent.append(request.full_url)
        raise MOD.urllib.error.HTTPError(request.full_url, self.code, "No", {}, None)


@pytest.mark.parametrize("code", [500, 401])
def test_a_refused_pulse_records_no_command(monkeypatch, logged, code):
    dev = _relay()
    monkeypatch.setattr(MOD, "_urlopen", _Refuser(code))
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    monkeypatch.setattr(MOD.threading, "Timer", lambda *a, **k: pytest.fail("no read-back"))
    p = _p()
    p._last_command[dev.id] = 123.0
    p.pulseRelay(types.SimpleNamespace(deviceId=1, props={"seconds": "2"}))
    assert p._last_command == {dev.id: 123.0} and p._pulse_until == {}


@pytest.mark.parametrize("code", [500, 401])
def test_a_refused_switch_records_no_command(monkeypatch, logged, code):
    dev = _relay()
    monkeypatch.setattr(MOD, "_urlopen", _Refuser(code))
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._relay_cmd(dev, IP, "on")
    assert p._last_command == {}


# ── fold-ins 1 and 2: push notes ─────────────────────────────────────────────

class _LockedSet(set):
    """A set that fails a test if it is read while its lock is free."""

    def __init__(self, lock):
        super().__init__()
        self.lock = lock

    def __iter__(self):
        assert self.lock.locked(), "the notes were read without the lock"
        return super().__iter__()


def test_the_push_notes_are_read_under_the_lock(monkeypatch, logged):
    p = _p()
    p._notes_said = _LockedSet(p._notes_lock)
    p._say_once(("push refused", "off", 1), "note")
    p._push_taken(1)
    assert ("push refused", "off", 1) not in p._notes_said


# ── fold-in 8: the real reading, the delete guard ────────────────────────────

class _StatusShelly:
    def __init__(self, status):
        self.status, self.paths = status, []

    def __call__(self, request, timeout=None):
        path = urllib.parse.urlparse(request.full_url).path
        self.paths.append(path)
        if path != "/status":
            raise AssertionError(f"unexpected request {request.full_url}")

        class _R:
            def __init__(s, body):
                s.body = body

            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False

            def read(s):
                return s.body.encode()
        return _R(json.dumps(self.status))


def test_a_real_reading_recovers_a_down_relay_once_it_reads(monkeypatch, logged):
    dev = _relay()
    dev.errorState = "unreachable"
    shelly = _StatusShelly(copy.deepcopy(DOC_1PM_STATUS))
    monkeypatch.setattr(MOD, "_urlopen", shelly)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._fail_state[dev.id] = MOD.FAIL_WARN_AFTER
    assert p._update_relay(dev) is True
    assert shelly.paths == ["/status"], "one request, as the poll always made"
    assert dev.errorState == "" and p._fail_state.get(dev.id, 0) == 0
    assert dev.states["uptime"] == 3955 and dev.states["onOffState"] is False


def test_a_real_reading_with_no_relay_stays_down(monkeypatch, logged):
    dev = _relay()
    status = copy.deepcopy(DOC_1PM_STATUS)
    del status["relays"]
    monkeypatch.setattr(MOD, "_urlopen", _StatusShelly(status))
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._fail_state[dev.id] = MOD.FAIL_WARN_AFTER
    assert p._update_relay(dev) is None
    assert p._fail_state[dev.id] > MOD.FAIL_WARN_AFTER, "not called recovered by the fetch"
    assert "uptime" not in dev.states


def test_deleting_another_plugins_device_does_nothing(monkeypatch):
    p = _p()
    p.pluginId = MOD.PLUGIN_ID
    p.deviceStopComm = lambda d: pytest.fail("not this plugin's device")
    monkeypatch.setattr(MOD.threading, "Thread", lambda *a, **k: pytest.fail("no thread"))
    p.deviceDeleted(types.SimpleNamespace(pluginId="com.example.other", id=9,
                                          deviceTypeId="shellyRelay", name="Not ours"))


# ── fold-in 3 ────────────────────────────────────────────────────────────────

def test_the_example_file_uses_only_generic_addresses():
    text = open(os.path.join(ROOT, "IndigoSecrets_example.py"), encoding="utf-8").read()
    assert "192.168.4." not in text and "192.168.100." not in text
