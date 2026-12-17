#! /usr/bin/env python3
# -*- coding: utf-8 -*-
# Filename:    test_v1102_discover_uni.py
# Description: 1.10.2: Discover with Make Devices makes no relay devices for a
#              Shelly known only through a device it does not make (a UNI
#              read for its voltage, as the Qashqai's is). A Shelly with a relay
#              or meter device still gets its missing ones.
# Author:      CliveS & Claude Opus 5.5
# Date:        17-12-2026
# Version:     1.0

import pytest

from test_sql_logger_churn import MOD
from test_v153_fixes import _Log
from test_v160_features import RelayDev
from test_v190_basics import EM_STATUS, _discovery, _found

UNI_IP, UNI_MAC = "192.168.1.25", "AABBCC00AA01"
UNI_RELAYS = {UNI_IP: {"relays": [{"ison": False}, {"ison": False}], "adcs": [{"voltage": 14.1}]}}


@pytest.fixture
def logged(monkeypatch):
    lg = _Log()
    monkeypatch.setattr(MOD, "log", lg)
    return lg


def _voltage_device(**props):
    return RelayDev(1, "Car Battery", type_id="shellyUniADC", ip=UNI_IP,
                    props={"mac_address": UNI_MAC, **props})


def test_a_uni_read_for_its_voltage_gets_no_relay_devices(monkeypatch, logged):
    p, created = _discovery(monkeypatch, [_voltage_device()],
                            [_found(UNI_IP, "SHUNI-1", UNI_MAC)], UNI_RELAYS)
    p._discover(["192.168.1"], add=True)
    assert created == []
    text = "\n".join(m for _l, m in logged.lines)
    assert "already has a device (Car Battery)" in text
    assert "its device here is not a relay, so Discover makes no relay devices for it" in text
    assert "Made" not in text


def test_a_voltage_device_with_no_mac_yet_still_counts(monkeypatch, logged):
    dev = RelayDev(1, "Car Battery", type_id="shellyUniADC", ip=UNI_IP, props={})
    p, created = _discovery(monkeypatch, [dev], [_found(UNI_IP, "SHUNI-1", UNI_MAC)], UNI_RELAYS)
    p._discover(["192.168.1"], add=True)
    assert created == []


def test_a_uni_with_a_relay_device_gets_its_other_relay(monkeypatch, logged):
    relay = RelayDev(2, "Gate", ip=UNI_IP, props={"mac_address": UNI_MAC, "channel": "0"})
    p, created = _discovery(monkeypatch, [_voltage_device(), relay],
                            [_found(UNI_IP, "SHUNI-1", UNI_MAC)], UNI_RELAYS)
    p._discover(["192.168.1"], add=True)
    assert [(c["deviceTypeId"], c["props"]["channel"]) for c in created] == [("shellyRelay", "1")]


def test_an_em_known_by_one_meter_device_gets_the_rest(monkeypatch, logged):
    """Audit of 1.10.2: a meter device counts as one Discover makes, so an EM
    known only by one channel still gets its relay and its other channel."""
    meter = RelayDev(1, "Mains", type_id="shellyEnergyMeter", ip="192.168.1.33",
                     props={"mac_address": "AABBCC00E001", "channel": "0"})
    p, created = _discovery(monkeypatch, [meter], [_found("192.168.1.33", "SHEM", "AABBCC00E001")],
                            {"192.168.1.33": EM_STATUS})
    p._discover(["192.168.1"], add=True)
    assert [(c["deviceTypeId"], c["props"]["channel"]) for c in created] == [
        ("shellyRelay", "0"), ("shellyEnergyMeter", "1")]


def test_a_new_uni_with_no_device_still_gets_its_relays(monkeypatch, logged):
    p, created = _discovery(monkeypatch, [], [_found(UNI_IP, "SHUNI-1", UNI_MAC)], UNI_RELAYS)
    p._discover(["192.168.1"], add=True)
    assert [c["props"]["channel"] for c in created] == ["0", "1"]


def test_without_make_devices_nothing_is_suggested_for_it(monkeypatch, logged):
    p, created = _discovery(monkeypatch, [_voltage_device()],
                            [_found(UNI_IP, "SHUNI-1", UNI_MAC)], UNI_RELAYS)
    p._discover(["192.168.1"], add=False)
    assert created == []
    assert not [m for _l, m in logged.lines if "tick the box" in m]


def test_making_checks_again_just_before(monkeypatch, logged):
    """A voltage device made after the list was read still stops it."""
    p, created = _discovery(monkeypatch, [_voltage_device()],
                            [_found(UNI_IP, "SHUNI-1", UNI_MAC)], UNI_RELAYS)
    info = _found(UNI_IP, "SHUNI-1", UNI_MAC)
    assert p._make_discovered_devices(info, 0) == [] and created == []


def test_used_for_its_relays():
    relay = RelayDev(1, "a", ip=UNI_IP, props={})
    meter = RelayDev(2, "b", type_id="shellyEnergyMeter", ip=UNI_IP, props={})
    volts = RelayDev(3, "c", type_id="shellyUniADC", ip=UNI_IP, props={})
    assert MOD.used_for_its_relays([relay]) and MOD.used_for_its_relays([volts, meter])
    assert not MOD.used_for_its_relays([volts]) and not MOD.used_for_its_relays([])
