#! /usr/bin/env python3
# -*- coding: utf-8 -*-
# Filename:    test_sql_logger_churn.py
# Description: v1.5.2. The UNI ADC poll wrote voltage and lastUpdate as two state
#              updates, so SQL Logger stored two rows every 30 s, one of them
#              lastUpdate alone. The states now go in ONE call, and lastUpdate is
#              added to the device's sqlLoggerIgnoreStates shared prop.
# Author:      CliveS & Claude Opus 5.5
# Date:        23-09-2026
# Version:     1.0

import os
import sys
import types
from unittest.mock import MagicMock

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(os.path.dirname(HERE), "ShellyGen1.indigoPlugin", "Contents", "Server Plugin")

_ind = types.ModuleType("indigo")


class _PB:
    def __init__(self, *a, **k):
        self.logger = MagicMock()


_ind.PluginBase = _PB
_ind.kStateImageSel = MagicMock()
_ind.server = MagicMock()
_ind.devices = MagicMock()
sys.modules["indigo"] = _ind
# The tests never read the real IndigoSecrets.py on this Mac: an empty stand-in
# is loaded in its place, so a run here matches CI, which has no such file.
sys.modules["IndigoSecrets"] = types.ModuleType("IndigoSecrets")
sys.path.insert(0, SERVER)

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("shellyg1_plugin", os.path.join(SERVER, "plugin.py"))
MOD = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(MOD)


class FakeDev:
    def __init__(self, shared=None):
        self.id = 1
        self.name = "Qashqai Battery Monitor"
        self.deviceTypeId = "shellyUniADC"
        self.sharedProps = dict(shared or {})
        self.shared_writes = 0
        self.errorState = ""
        self.states = {}
        self.batches = []
        self.singles = []

    def stateListOrDisplayStateIdChanged(self):
        pass

    def replaceSharedPropsOnServer(self, props):
        self.sharedProps = dict(props)
        self.shared_writes += 1

    def updateStatesOnServer(self, states, **_k):
        self.batches.append(states)

    def updateStateOnServer(self, *a, **k):
        self.singles.append(a)

    def updateStateImageOnServer(self, *a):
        pass


def plugin():
    p = MOD.Plugin.__new__(MOD.Plugin)
    p.logger = MagicMock()
    p.debug = False
    p._fail_state = {}
    p._uptime = {}
    p._inputs_seen = set()
    p._probes_seen = {}
    p._notes_lock = MOD.threading.Lock()
    return p


def test_the_merge_keeps_the_user_and_never_narrows_star():
    # 1.10.0: uptime and the Wi-Fi signal move at every reading too.
    # Audit of 1.10.0: the shown text of each is a key of its own.
    every = "lastUpdate, uptime, uptime.ui, wifiRssi, wifiRssi.ui"
    assert MOD.merge_sql_logger_ignore("") == every
    assert MOD.merge_sql_logger_ignore("onOffState") == "onOffState, " + every
    assert MOD.merge_sql_logger_ignore("LASTUPDATE, Uptime, uptime.UI, wifirssi, WIFIRSSI.ui") is None
    assert MOD.merge_sql_logger_ignore("lastUpdate") == every, \
        "a device from 1.9 gets the new ones added once"
    assert MOD.merge_sql_logger_ignore("voltage, lastUpdate, uptime, wifiRssi") == \
        "voltage, lastUpdate, uptime, wifiRssi, uptime.ui, wifiRssi.ui", \
        "the user's own entries kept, in their order"
    assert MOD.merge_sql_logger_ignore("*") is None


def test_one_reading_is_one_state_update():
    p = plugin()
    p._fetch_status = lambda dev, **_k: {"adcs": [{"voltage": 12.34}]}
    dev = FakeDev()
    p._update_adc(dev)
    assert dev.singles == []
    assert len(dev.batches) == 1
    keys = [s["key"] for s in dev.batches[0]]
    assert keys == ["onOffState", "voltage", "lastUpdate"]
    assert dev.batches[0][1]["uiValue"] == "12.34 V"


def test_start_comm_adds_last_update_once():
    p = plugin()
    p._update_device = lambda dev: None
    dev = FakeDev()
    p.deviceStartComm(dev)
    p.deviceStartComm(dev)
    assert dev.sharedProps["sqlLoggerIgnoreStates"] == \
        "lastUpdate, uptime, uptime.ui, wifiRssi, wifiRssi.ui"
    assert dev.shared_writes == 1


def test_a_failed_write_does_not_stop_the_device(monkeypatch):
    p = plugin()
    polled = []
    p._update_device = lambda dev: polled.append(dev)
    dev = FakeDev()
    dev.enabled = True

    def boom(props):
        raise RuntimeError("server said no")
    dev.replaceSharedPropsOnServer = boom
    # v1.5.3: the first poll runs in a thread and looks the device up by id.
    # Run that thread's work inline so the test sees it.
    started = []

    class _InlineThread:
        def __init__(self, target=None, args=(), daemon=None):
            self._t, self._a = target, args

        def start(self):
            started.append(self._a)
            self._t(*self._a)

    monkeypatch.setattr(MOD.threading, "Thread", _InlineThread)
    monkeypatch.setattr(MOD.indigo, "devices", {dev.id: dev})
    p.deviceStartComm(dev)
    assert started == [(dev.id, True)], "first poll, then push set-up (v1.6.0)"
    assert polled == [dev]
