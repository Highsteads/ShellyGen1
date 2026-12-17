#! /usr/bin/env python3
# -*- coding: utf-8 -*-
# Filename:    test_v1101_hidden_sensors.py
# Description: 1.10.1: a relay or UNI device shows Temperature and the probe
#              states only once its Shelly has given a reading for them, so a
#              Shelly 1 with no sensor shows no Temperature of 0. The readings
#              come from the same Shelly document fixtures as 1.10.0's tests.
# Author:      CliveS & Claude Opus 5.5
# Date:        17-12-2026
# Version:     1.0

import copy

import pytest

from test_sql_logger_churn import MOD
from test_v153_fixes import _Log
from test_v160_features import RelayDev, _Devs, _p
from test_v180_relays_and_meters import SHELLY1_STATUS
from test_v1100_features import DOC_1PM_STATUS, IP, MAC, _read


@pytest.fixture
def logged(monkeypatch):
    lg = _Log()
    monkeypatch.setattr(MOD, "log", lg)
    return lg


class ListedDev(RelayDev):
    """A relay that counts state-list refreshes."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.refreshes = 0
        self.order = []
        self.deviceTypeId = "shellyRelay"

    def replacePluginPropsOnServer(self, props):
        self.saves = getattr(self, "saves", 0) + 1
        super().replacePluginPropsOnServer(props)

    def stateListOrDisplayStateIdChanged(self):
        self.refreshes += 1
        self.order.append(("refresh", self.pluginProps.get("sensors_shown", "")))

    def updateStatesOnServer(self, kv, **k):
        self.order.append(("write", tuple(i["key"] for i in kv)))
        super().updateStatesOnServer(kv, **k)


def _dev(**props):
    return ListedDev(1, "Workshop", ip=IP, props={"mac_address": MAC, "channel": "0", **props})


def _entry(key):
    return {"Key": key, "Disabled": False}


DECLARED = ["onOffState", "temperature", "probeTemperature1", "probeTemperature2",
            "probeTemperature3", "probeHumidity", "wifiRssi", "uptime"]


def _list(monkeypatch, p, dev):
    monkeypatch.setattr(MOD.indigo.PluginBase, "getDeviceStateList",
                        lambda self, d: [_entry(k) for k in DECLARED], raising=False)
    monkeypatch.setattr(MOD.indigo, "List", list, raising=False)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    return [e["Key"] for e in p.getDeviceStateList(dev)]


def test_a_shelly_with_no_sensor_lists_no_temperature_or_probes(monkeypatch):
    keys = _list(monkeypatch, _p(), _dev())
    assert keys == ["onOffState", "wifiRssi", "uptime"]


def test_a_seen_sensor_is_listed_and_the_rest_stay_hidden(monkeypatch):
    keys = _list(monkeypatch, _p(), _dev(sensors_shown="temperature,probeHumidity"))
    assert keys == ["onOffState", "temperature", "probeHumidity", "wifiRssi", "uptime"]


def test_the_list_reads_the_props_the_server_holds_now(monkeypatch):
    stale, fresh = _dev(), _dev(sensors_shown="temperature")
    monkeypatch.setattr(MOD.indigo.PluginBase, "getDeviceStateList",
                        lambda self, d: [_entry(k) for k in DECLARED], raising=False)
    monkeypatch.setattr(MOD.indigo, "List", list, raising=False)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([fresh]))
    assert "temperature" in [e["Key"] for e in _p().getDeviceStateList(stale)]


def test_other_device_types_keep_their_whole_list(monkeypatch):
    dev = _dev()
    dev.deviceTypeId = "shellyEnergyMeter"
    assert "temperature" in _list(monkeypatch, _p(), dev)


def test_the_list_is_a_copy_not_indigos_own(monkeypatch):
    cached = [_entry(k) for k in DECLARED]
    monkeypatch.setattr(MOD.indigo.PluginBase, "getDeviceStateList",
                        lambda self, d: cached, raising=False)
    monkeypatch.setattr(MOD.indigo, "List", list, raising=False)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([_dev()]))
    _p().getDeviceStateList(_dev())
    assert len(cached) == len(DECLARED)


def test_the_house_shelly_1_never_writes_temperature(monkeypatch, logged):
    p, dev = _p(), _dev()
    status = copy.deepcopy(SHELLY1_STATUS)
    status.update(uptime=500, wifi_sta={"rssi": -60})
    for _ in range(3):
        _read(monkeypatch, p, dev, status)
    written = {k["key"] for b in dev.batches for k in b}
    assert not written & set(MOD.SENSOR_STATES)
    assert dev.refreshes == 0 and "sensors_shown" not in dev.pluginProps
    assert not [m for _l, m in logged.lines if "gave a reading" in m]


def test_a_first_reading_shows_the_state_then_writes_it(monkeypatch, logged):
    p, dev = _p(), _dev()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert dev.pluginProps["sensors_shown"] == "temperature,probeTemperature1,probeHumidity"
    # the state list is refreshed with the new props before the reading goes in
    sensor_write = dev.order.index(("write", ("temperature", "probeTemperature1",
                                              "probeHumidity")))
    assert ("refresh", "temperature,probeTemperature1,probeHumidity") in dev.order[:sensor_write]
    assert dev.states["temperature"] == 29.4 and dev.states["probeTemperature1"] == 24.5
    said = [m for _l, m in logged.lines if "gave a reading" in m]
    assert said == ["Workshop: the Shelly gave a reading for its own temperature, probe 1 "
                    "temperature and probe humidity, so the device now shows them."]
    # the sensor write comes after the details write, in a call of its own
    assert {k["key"] for k in dev.batches[-1]} == {"temperature", "probeTemperature1",
                                                    "probeHumidity"}


def test_once_shown_it_is_written_with_the_details_and_said_no_more(monkeypatch, logged):
    p, dev = _p(), _dev()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    batches, refreshes = len(dev.batches), dev.refreshes
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert dev.refreshes == refreshes
    assert len(dev.batches) == batches + 2, "the relay's write and the details, nothing more"
    assert "temperature" in {k["key"] for k in dev.batches[-1]}
    assert len([m for _l, m in logged.lines if "gave a reading" in m]) == 1


def test_a_shown_probe_that_goes_is_still_blanked(monkeypatch, logged):
    p, dev = _p(), _dev()
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    gone = copy.deepcopy(DOC_1PM_STATUS)
    gone["ext_temperature"], gone["ext_humidity"] = {}, {}
    _read(monkeypatch, p, dev, gone)
    assert dev.states["probeTemperature1"] == "" and dev.states["probeHumidity"] == ""
    assert "probeTemperature1" in dev.pluginProps["sensors_shown"], "shown stays shown"


def test_the_uni_shows_a_probe_on_its_first_reading(monkeypatch, logged):
    p = _p()
    dev = _dev()
    dev.deviceTypeId = "shellyUniADC"
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    kv, _c, events, _j = p._shelly_states(dev, {"ext_temperature": {"0": {"tC": 18.0}}},
                                          probes=MOD.PROBES_UNI)
    assert kv == []
    for job in events:
        job()
    assert dev.states["probeTemperature1"] == 18.0
    assert dev.pluginProps["sensors_shown"] == "probeTemperature1"


def test_a_failed_first_write_leaves_the_probe_unseen(monkeypatch, logged):
    class Refuses(ListedDev):
        def updateStatesOnServer(self, kv, **k):
            if any(i["key"].startswith("probe") for i in kv):
                raise ValueError("refused")
            super().updateStatesOnServer(kv, **k)
    p, dev = _p(), Refuses(1, "Workshop", ip=IP, props={"mac_address": MAC, "channel": "0"})
    dev.deviceTypeId = "shellyRelay"
    _read(monkeypatch, p, dev, DOC_1PM_STATUS)
    assert not p._probes_seen.get(1)


def test_one_new_reading_is_shown_as_it(monkeypatch, logged):
    p, dev = _p(), _dev()
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p._show_sensors(1, [{"key": "temperature", "value": 30.0, "uiValue": "30.0 degrees"}])
    assert [m for _l, m in logged.lines] == [
        "Workshop: the Shelly gave a reading for its own temperature, so the device now shows it."]


def test_sensor_words():
    assert MOD.sensor_words({"temperature"}) == "its own temperature"
    assert MOD.sensor_words({"probeHumidity", "probeTemperature2"}) == \
        "probe 2 temperature and probe humidity"


def test_sensors_shown_ignores_rubbish():
    assert MOD.sensors_shown({"sensors_shown": "temperature, onOffState,,x"}) == {"temperature"}
    assert MOD.sensors_shown(None) == set()


def test_a_late_show_for_a_state_already_shown_only_writes(monkeypatch, logged):
    """A reading taken from a device object fetched before the props were
    saved can ask again: the state is already shown, so it is only written."""
    p, dev = _p(), _dev(sensors_shown="temperature")
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p._show_sensors(1, [{"key": "temperature", "value": 30.0, "uiValue": "30.0 degrees"}])
    assert dev.refreshes == 0 and logged.lines == []
    assert getattr(dev, "saves", 0) == 0, "no needless props write"
    assert dev.states["temperature"] == 30.0


def test_a_second_sensor_keeps_the_first(monkeypatch, logged):
    """Audit of 1.10.1 (H14): a sensor seen later joins the ones already shown."""
    p, dev = _p(), _dev(sensors_shown="temperature")
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p._show_sensors(1, [{"key": "probeHumidity", "value": 50.0, "uiValue": "50.0%"}])
    assert dev.pluginProps["sensors_shown"] == "temperature,probeHumidity"


def test_the_first_reading_goes_through_the_device_as_it_is_after_the_refresh(
        monkeypatch, logged):
    """Audit of 1.10.1 (H11): the write uses a device fetched after the state
    list refresh, not the object from before it."""
    before, after = _dev(), _dev()

    class Devs(dict):
        refreshed = False

        def __getitem__(self, key):
            return after if Devs.refreshed else before

    def refresh():
        Devs.refreshed = True
    before.stateListOrDisplayStateIdChanged = refresh
    monkeypatch.setattr(MOD.indigo, "devices", Devs())
    _p()._show_sensors(1, [{"key": "temperature", "value": 30.0, "uiValue": "30.0 degrees"}])
    assert after.states.get("temperature") == 30.0 and "temperature" not in before.states


def test_a_props_save_that_fails_is_said_once_and_writes_nothing(monkeypatch, logged):
    """Audit of 1.10.1: no warning at every check, and no reading written to a
    state the device does not list."""
    class NoSave(ListedDev):
        def replacePluginPropsOnServer(self, props):
            raise RuntimeError("refused")
    p = _p()
    p._notes_said = set()
    dev = NoSave(1, "Workshop", ip=IP, props={"mac_address": MAC, "channel": "0"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    item = [{"key": "temperature", "value": 30.0, "uiValue": "30.0 degrees"}]
    p._show_sensors(1, item)
    p._show_sensors(1, item)
    warned = [m for lvl, m in logged.lines if "could not be saved" in m]
    assert len(warned) == 1 and dev.refreshes == 0 and dev.batches == []


def test_the_props_are_read_and_saved_under_the_devices_lock(monkeypatch, logged):
    """Audit of 1.10.1: two readers finding the same sensor at once save it
    once and say it once, so the props are read under the device's lock; the
    state list refresh runs with the lock free."""
    p, dev = _p(), _dev()
    p._dev_locks = {}
    owned = []

    def lock_owned():
        lock = p._dev_locks.get(1)
        return lock is not None and lock._is_owned()

    class Devs(dict):
        def __getitem__(self, key):
            owned.append(lock_owned())
            return dev
    monkeypatch.setattr(MOD.indigo, "devices", Devs())
    refresh = []
    dev.stateListOrDisplayStateIdChanged = lambda: refresh.append(lock_owned())
    p._show_sensors(1, [{"key": "temperature", "value": 30.0, "uiValue": "30.0 degrees"}])
    assert owned[0] is True, "the props are read with the lock held"
    assert refresh == [False], "the state list refresh runs with the lock free"
