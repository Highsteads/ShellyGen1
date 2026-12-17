#! /usr/bin/env python3
# -*- coding: utf-8 -*-
# Filename:    test_v190_basics.py
# Description: v1.9.0: a password for protected Shellys, discovery of Gen 1
#              Shellys on the network, button presses from a relay's input as a
#              trigger, overpower and overtemperature flags, and Shelly EM and
#              3EM meter channels as devices.
# Author:      CliveS & Claude Sonnet 5.5
# Date:        10-12-2026
# Version:     1.0

import base64
import copy
import json
import os
import types
import xml.etree.ElementTree as ET

import pytest

from test_sql_logger_churn import MOD, SERVER
from test_v153_fixes import _Log
from test_v160_features import RelayDev, _Devs, _p
from test_v180_relays_and_meters import MeterDev, PLUG_S_STATUS, SHELLY25_STATUS

# ── fixtures, and where each came from ───────────────────────────────────────

# Shelly's Gen 1 API docs (shelly-api-docs.shelly.cloud/gen1, "/shelly"): the
# example reply, with the MAC replaced by an example one.
SHELLY_REPLY_GEN1 = {"type": "SHSW-21", "mac": "AABBCC1632E8", "auth": True,
                     "fw": "20161223-111304/master@2bc16496", "longid": 1, "discoverable": True}

# Shelly's Gen 2 docs (Shelly.GetDeviceInfo, which a Gen 2 device also serves
# at /shelly): shape only, MAC and id replaced.
SHELLY_REPLY_GEN2 = {"name": None, "id": "shellyplus1pm-aabbcc000001", "mac": "AABBCC000001",
                     "model": "SNSW-001P16EU", "gen": 2, "fw_id": "20230913-114008/1.0.3-g",
                     "ver": "1.0.3", "app": "Plus1PM", "auth_en": False, "auth_domain": None}

# Shelly's Gen 1 API docs, "Shelly EM: /status" example, with power and energy
# filled in by hand so the arithmetic can be checked (the docs show zeros).
# Energy totals are in Wh for the EM and 3EM (docs: /emeter/{index}), not the
# watt-minutes the relay meters use.
EM_STATUS = {
    "mac": "AABBCC00E001",
    "relays": [{"ison": False, "has_timer": False, "timer_started": 0, "timer_duration": 0,
                "timer_remaining": 0, "overpower": False, "is_valid": True, "source": "http"}],
    "emeters": [
        {"power": 1234.5, "reactive": 210.0, "voltage": 231.4, "is_valid": True,
         "total": 2500.0, "total_returned": 400.0},
        {"power": 0.0, "reactive": 0.0, "voltage": 230.9, "is_valid": True,
         "total": 10.0, "total_returned": 0.0},
    ],
}

# Shelly's Gen 1 API docs, "Shelly 3EM: /status" example, with hand-filled values.
EM3_STATUS = {
    "mac": "AABBCC00E003",
    "relays": [{"ison": False, "source": "http", "overpower": False, "is_valid": True}],
    "emeters": [
        {"power": 100.0, "pf": 0.95, "current": 0.46, "voltage": 232.0, "is_valid": True,
         "total": 5000.0, "total_returned": 0.0},
        {"power": 200.0, "pf": 0.90, "current": 0.97, "voltage": 231.0, "is_valid": True,
         "total": 6000.0, "total_returned": 0.0},
        {"power": 0.0, "pf": 0.0, "current": 0.0, "voltage": 0.0, "is_valid": False,
         "total": 0.0, "total_returned": 0.0},
    ],
    "total_power": 300.0,
}


class MeterOnly(MeterDev):
    """A shellyEnergyMeter device."""

    def __init__(self, *a, **k):
        k.setdefault("props", {})
        super().__init__(*a, **k)
        self.deviceTypeId = "shellyEnergyMeter"


@pytest.fixture
def logged(monkeypatch):
    lg = _Log()
    monkeypatch.setattr(MOD, "log", lg)
    return lg


@pytest.fixture(autouse=True)
def clean_credentials():
    MOD.set_credentials("", "")
    MOD.AUTH_REFUSED.clear()
    MOD.AUTH_HOSTS.clear()
    MOD.LOGIN_REJECTED.clear()
    yield
    MOD.set_credentials("", "")
    MOD.AUTH_REFUSED.clear()
    MOD.AUTH_HOSTS.clear()
    MOD.LOGIN_REJECTED.clear()


def _xml(name):
    return ET.parse(os.path.join(SERVER, name)).getroot()


# ── a password ───────────────────────────────────────────────────────────────

def test_the_sign_in_header_is_basic_auth_as_shellys_docs_say():
    want = "Basic " + base64.b64encode(b"admin:s3cret").decode()
    assert MOD.basic_auth_header("admin", "s3cret") == want


def test_no_password_means_no_header_and_no_user_means_admin():
    assert MOD.basic_auth_header("admin", "") is None
    assert MOD.basic_auth_header("", "") is None
    assert MOD.basic_auth_header("", "pw") == "Basic " + base64.b64encode(b"admin:pw").decode()
    assert MOD.basic_auth_header("clive", "páss").startswith("Basic ")


def test_secrets_win_and_the_dialog_is_the_fallback():
    prefs = {"shelly_username": "dlg", "shelly_password": "dlgpw"}
    assert MOD.pick_credentials("sec", "secpw", prefs) == ("sec", "secpw")
    assert MOD.pick_credentials("", "", prefs) == ("dlg", "dlgpw")
    assert MOD.pick_credentials("", "secpw", prefs) == ("", "secpw"), "a pair is never mixed"
    assert MOD.pick_credentials("sec", "", prefs) == ("dlg", "dlgpw"), "a user with no password is not a login"
    assert MOD.pick_credentials("", "", {}) == ("", "")


class _Reply:
    def __init__(self, body="{}"):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body.encode()


def test_requests_carry_the_password_except_the_open_shelly_endpoint(monkeypatch):
    seen = []

    def fake_urlopen(req, timeout=None):
        seen.append((req.full_url, req.get_header("Authorization")))
        return _Reply()
    monkeypatch.setattr(MOD, "_urlopen", fake_urlopen)
    MOD.set_credentials("admin", "s3cret")
    MOD.AUTH_HOSTS["192.168.1.28"] = True
    MOD._http_get("http://192.168.1.28/status")
    MOD._http_get("http://192.168.1.28/shelly")
    assert seen[0][1] == MOD.basic_auth_header("admin", "s3cret")
    assert seen[1][1] is None, "/shelly needs no sign-in and a scan must not hand the password to strangers"


def test_nothing_is_sent_when_no_password_is_set(monkeypatch):
    seen = []
    monkeypatch.setattr(MOD, "_urlopen",
                        lambda req, timeout=None: seen.append(req.get_header("Authorization")) or _Reply())
    MOD._http_get("http://192.168.1.28/status")
    assert seen == [None]


def test_a_refused_sign_in_is_remembered_until_the_next_good_answer(monkeypatch):
    def refuse(req, timeout=None):
        raise MOD.urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)
    monkeypatch.setattr(MOD, "_urlopen", refuse)
    assert MOD._http_get("http://192.168.1.28/status") is None
    assert MOD.auth_refused("192.168.1.28")
    monkeypatch.setattr(MOD, "_urlopen", lambda req, timeout=None: _Reply())
    assert MOD._http_get("http://192.168.1.28/status") == "{}"
    assert not MOD.auth_refused("192.168.1.28")


@pytest.mark.parametrize("user, password, words", [
    ("", "", "asks for a username and password"),
    ("admin", "wrongpw", "did not accept"),
])
def test_a_protected_shelly_says_why_it_will_not_answer(monkeypatch, logged, user, password, words):
    MOD.set_credentials(user, password)
    MOD.AUTH_REFUSED.add("192.168.1.28")
    if password:
        MOD.LOGIN_REJECTED.add("192.168.1.28")      # the login was really sent
    monkeypatch.setattr(MOD, "_http_get_retry", lambda url, timeout=None: None)
    p = _p()
    p._auth_warned = set()
    dev = RelayDev(1, "Garage")
    p._fetch_status(dev)
    p._fetch_status(dev)
    said = [m for lvl, m in logged.lines if words in m]
    assert len(said) == 1, "once, not every poll"
    assert "Garage" in said[0] and "wrongpw" not in said[0]
    assert [lvl for lvl, m in logged.lines if words in m] == ["WARNING"]


def test_the_configure_dialog_and_secrets_template_carry_the_password():
    ids = {f.get("id") for f in _xml("PluginConfig.xml").iter("Field")}
    assert {"shelly_username", "shelly_password"} <= ids
    secure = [f for f in _xml("PluginConfig.xml").iter("Field") if f.get("id") == "shelly_password"]
    assert secure[0].get("secure") == "true"
    # Deep review 17-12-2026: the template sits at the repo root, not in the bundle.
    assert not os.path.exists(os.path.join(SERVER, "IndigoSecrets_example.py"))
    root = os.path.dirname(os.path.dirname(os.path.dirname(SERVER)))
    with open(os.path.join(root, "IndigoSecrets_example.py"), encoding="utf-8") as fh:
        text = fh.read()
    assert "SHELLY_GEN1_USERNAME" in text and "SHELLY_GEN1_PASSWORD" in text


# ── discovery ────────────────────────────────────────────────────────────────

def test_subnets_are_read_from_a_plain_list():
    good, bad = MOD.parse_subnets("192.168.1, 10.0.1.0/24; 172.16.5.9 nonsense 300.1.1")
    assert good == ["192.168.1", "10.0.1", "172.16.5"]
    assert bad == ["nonsense", "300.1.1"]
    assert MOD.parse_subnets("") == ([], [])


def test_only_gen_1_answers_are_taken():
    info = MOD.gen1_info(json.dumps(SHELLY_REPLY_GEN1), "192.168.1.40")
    assert info == {"ip": "192.168.1.40", "type": "SHSW-21", "mac": "AABBCC1632E8",
                    "auth": True, "fw": "20161223-111304/master@2bc16496"}
    assert MOD.gen1_info(json.dumps(SHELLY_REPLY_GEN2), "192.168.1.41") is None, "Gen 2 is ShellyDirect's"
    for junk in ("", "not json", "[]", json.dumps({"type": "SHSW-1"}),
                 json.dumps({"type": "Router", "mac": "AABBCC000001"})):
        assert MOD.gen1_info(junk, "192.168.1.42") is None


def _found(ip, type_code, mac, auth=False):
    return {"ip": ip, "type": type_code, "mac": mac, "auth": auth, "fw": "20230913-1"}


def _discovery(monkeypatch, devs, found, statuses=None):
    created = []
    table = _Devs(devs)

    def create(**k):
        created.append(k)
        new = RelayDev(100 + len(created), k["name"], type_id=k["deviceTypeId"],
                       ip=k["props"]["ip_address"], props=k["props"])
        new.folderId = k.get("folder", 0)
        table[new.id] = new
        return new
    monkeypatch.setattr(MOD.indigo, "devices", table)
    monkeypatch.setattr(MOD.indigo, "device", types.SimpleNamespace(create=create), raising=False)
    monkeypatch.setattr(MOD.indigo, "kProtocol", types.SimpleNamespace(Plugin="plugin"), raising=False)
    monkeypatch.setattr(MOD, "scan_hosts", lambda hosts, probe, workers=None: list(found))
    statuses = statuses or {}
    monkeypatch.setattr(MOD, "_http_get_retry", lambda url, timeout=None: (
        json.dumps(statuses[url.split("/")[2]]) if url.split("/")[2] in statuses else None))
    p = _p()
    p.pluginId = MOD.PLUGIN_ID
    return p, created


def test_discovery_reports_in_plain_english_and_changes_nothing(monkeypatch, logged):
    known = RelayDev(1, "Garage", ip="192.168.1.28", props={"mac_address": "AABBCC000002"})
    found = [_found("192.168.1.28", "SHSW-1", "AABBCC000002"),
             _found("192.168.1.30", "SHPLG-S", "AABBCC0000B1"),
             _found("192.168.1.31", "SHHT-1", "AABBCC0000C1")]
    p, created = _discovery(monkeypatch, [known], found)
    p._discover(["192.168.1"], add=False)
    text = "\n".join(m for _l, m in logged.lines)
    assert created == []
    assert "Found three Gen 1 Shellys" in text
    assert "192.168.1.28 is a Shelly 1 and already has a device (Garage)" in text
    assert "192.168.1.30 is a Shelly Plug S" in text and "has no device yet" in text
    assert "192.168.1.31 is \"SHHT-1\"" in text and "not supported" in text
    assert "|" not in text and "=" not in text


def test_discovery_with_add_makes_a_device_for_each_relay(monkeypatch, logged):
    found = [_found("192.168.1.30", "SHSW-25", "AABBCC0000B2")]
    p, created = _discovery(monkeypatch, [], found, {"192.168.1.30": SHELLY25_STATUS})
    p._discover(["192.168.1"], add=True)
    assert [c["deviceTypeId"] for c in created] == ["shellyRelay", "shellyRelay"]
    assert [c["props"]["channel"] for c in created] == ["0", "1"]
    assert created[0]["props"]["ip_address"] == "192.168.1.30"
    assert created[0]["props"]["mac_address"] == "AABBCC0000B2"
    assert "shelly_type" not in created[0]["props"], "learned at start, so the unproven-model line is logged"
    assert created[0]["name"] == "Shelly 2.5 0000B2 relay 1" and created[1]["name"] == "Shelly 2.5 0000B2 relay 2"
    assert any("Made two new devices" in m for _l, m in logged.lines)
    logged.lines.clear()
    p._discover(["192.168.1"], add=True)
    assert len(created) == 2, "a second run makes nothing"


def test_discovery_makes_meter_devices_for_an_em(monkeypatch, logged):
    found = [_found("192.168.1.33", "SHEM", "AABBCC00E001")]
    p, created = _discovery(monkeypatch, [], found, {"192.168.1.33": EM_STATUS})
    p._discover(["192.168.1"], add=True)
    kinds = [(c["deviceTypeId"], c["props"]["channel"]) for c in created]
    assert kinds == [("shellyRelay", "0"), ("shellyEnergyMeter", "0"), ("shellyEnergyMeter", "1")]
    meter = created[1]["props"]
    assert meter["SupportsEnergyMeter"] is True and meter["SupportsEnergyMeterCurPower"] is True
    assert meter["SupportsPowerMeter"] is True


def test_discovery_leaves_a_roller_mode_shelly_alone(monkeypatch, logged):
    found = [_found("192.168.1.34", "SHSW-25", "AABBCC0000B3")]
    roller = {"rollers": [{"state": "stop"}], "meters": []}
    p, created = _discovery(monkeypatch, [], found, {"192.168.1.34": roller})
    p._discover(["192.168.1"], add=True)
    assert created == []
    assert any("roller" in m for _l, m in logged.lines)


def test_discovery_without_the_password_still_lists_a_protected_shelly(monkeypatch, logged):
    found = [_found("192.168.1.35", "SHSW-PM", "AABBCC0000B4", auth=True)]
    p, created = _discovery(monkeypatch, [], found)       # /status gives nothing: not signed in
    p._discover(["192.168.1"], add=True)
    assert len(created) == 1 and created[0]["props"]["channel"] == "0", "relay count from the model"
    assert any("password" in m for _l, m in logged.lines)


def test_discovery_finding_nothing_says_so(monkeypatch, logged):
    p, created = _discovery(monkeypatch, [], [])
    p._discover(["192.168.1"], add=False)
    assert created == [] and "No Gen 1 Shellys answered" in logged.lines[-1][1]


def test_the_menu_checks_the_subnets_before_it_scans(monkeypatch):
    monkeypatch.setattr(MOD.indigo, "Dict", dict, raising=False)
    started = []
    monkeypatch.setattr(MOD.threading, "Thread", lambda target=None, args=(), daemon=None:
                        types.SimpleNamespace(start=lambda: started.append(args)))
    p = _p()
    ok, _v, errs = p.menuDiscover({"subnets": "192.168.1, banana"}, "menuDiscover")
    assert ok is False and "banana" in errs["subnets"]
    ok, _v, errs = p.menuDiscover({"subnets": ""}, "menuDiscover")
    assert ok is False and "at least one" in errs["subnets"]
    ok, _v, errs = p.menuDiscover({"subnets": "10.0.1, 10.0.2, 10.0.3, 10.0.4, 10.0.5"},
                                  "menuDiscover")
    assert ok is False and "four" in errs["subnets"]
    assert started == []
    assert p.menuDiscover({"subnets": "192.168.1, 10.0.1", "addDevices": True}, "menuDiscover") is True
    assert started == [(["192.168.1", "10.0.1"], True)]
    assert p.menuDiscover({"subnets": "192.168.1", "addDevices": False}, "menuDiscover") is True
    assert started[-1] == (["192.168.1"], False)


def test_the_dialog_opens_with_the_subnet_of_the_house(monkeypatch):
    monkeypatch.setattr(MOD.indigo, "Dict", dict, raising=False)
    monkeypatch.setattr(MOD, "_SECRETS_SUBNETS", "")
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([RelayDev(1, "Garage", ip="192.168.7.28")]))
    p = _p()
    values, _e = p.getMenuActionConfigUiValues("menuDiscover")
    # Deep review 17-12-2026: the devices' own subnets are offered as well, not
    # only when the server's is unknown.
    assert values["subnets"] == "192.168.1, 192.168.7", "the Indigo server's own subnet comes first"
    p.server_ip = ""
    assert p.getMenuActionConfigUiValues("menuDiscover")[0]["subnets"] == "192.168.7"
    monkeypatch.setattr(MOD, "_SECRETS_SUBNETS", "10.1.2, 10.1.3")
    assert p.getMenuActionConfigUiValues("menuDiscover")[0]["subnets"] == "10.1.2, 10.1.3, 192.168.7"


def test_the_menu_asks_for_the_subnet_and_the_add_choice():
    item = [m for m in _xml("MenuItems.xml").iter("MenuItem") if m.get("id") == "menuDiscover"][0]
    ids = {f.get("id") for f in item.iter("Field")}
    assert {"subnets", "addDevices"} <= ids


# ── button presses ───────────────────────────────────────────────────────────

class _Trig:
    def __init__(self, tid, event, **props):
        self.id, self.pluginTypeId, self.pluginProps, self.name = tid, event, props, f"T{tid}"


def _press_plugin(monkeypatch, dev, triggers=()):
    p = _p()
    p.triggers = list(triggers)
    fired = []
    monkeypatch.setattr(MOD.indigo, "devices", {dev.id: dev})
    monkeypatch.setattr(MOD.indigo, "trigger", types.SimpleNamespace(
        execute=lambda t: fired.append(t.id)), raising=False)
    monkeypatch.setattr(MOD.threading, "Thread", lambda target=None, args=(), daemon=None:
                        types.SimpleNamespace(start=lambda: target(*args)))
    return p, fired


def test_a_press_sets_the_states_and_fires_the_matching_trigger(monkeypatch):
    dev = RelayDev(1, "Landing", ip="192.168.1.30", props={"report_presses": True})
    triggers = [_Trig(10, "buttonPressed", deviceId="any", press="any"),
                _Trig(11, "buttonPressed", deviceId="1", press="long"),
                _Trig(12, "buttonPressed", deviceId="2", press="any"),
                _Trig(13, "buttonPressed", deviceId="any", press="short")]
    p, fired = _press_plugin(monkeypatch, dev, triggers)
    assert p._handle_push("/shellyG1?devId=1&ev=short", "192.168.1.30") == 200
    assert dev.states["lastPress"] == "a short press"
    assert dev.states["lastPressAt"]
    assert fired == [10, 13], "any device or this one, any press or a short one"
    assert p._handle_push("/shellyG1?devId=1&ev=long", "192.168.1.30") == 200
    assert fired[2:] == [10, 11]
    assert dev.states["lastPress"] == "a long press"


def test_every_press_kind_has_words():
    assert set(MOD.PRESS_KINDS) == {"short", "long", "double", "triple", "short_long", "long_short"}
    assert MOD.PRESS_KINDS["short_long"] == "a short press then a long one"
    assert MOD.PRESS_ACTIONS["double_shortpush_url"] == "double"


def test_presses_are_ignored_unless_the_device_asks_for_them(monkeypatch):
    dev = RelayDev(1, "Landing", ip="192.168.1.30")
    p, fired = _press_plugin(monkeypatch, dev, [_Trig(10, "buttonPressed", deviceId="any", press="any")])
    assert p._handle_push("/shellyG1?devId=1&ev=short", "192.168.1.30") == 409
    assert "lastPress" not in dev.states and fired == []


def test_a_press_from_another_address_or_relay_changes_nothing(monkeypatch):
    dev = RelayDev(2, "Landing 2", ip="192.168.1.30", props={"report_presses": True, "channel": "1"})
    p, fired = _press_plugin(monkeypatch, dev, [_Trig(10, "buttonPressed", deviceId="any", press="any")])
    assert p._handle_push("/shellyG1?devId=2&ev=short&ch=1", "192.168.1.99") == 409
    assert p._handle_push("/shellyG1?devId=2&ev=short", "192.168.1.30") == 409, "relay 0's slot"
    assert p._handle_push("/shellyG1?devId=2&ev=sideways&ch=1", "192.168.1.30") == 400
    assert fired == [] and "lastPress" not in dev.states
    assert p._handle_push("/shellyG1?devId=2&ev=short&ch=1", "192.168.1.30") == 200


def _push_shelly(monkeypatch, actions):
    sent = []

    def fake_get(url, timeout=None):
        if url.endswith("/shelly"):
            return json.dumps({"mac": "AABBCC0000B2"})
        if url.endswith("/settings/actions"):
            return json.dumps(actions)
        sent.append(url)
        q = MOD.urllib.parse.parse_qs(url.split("?", 1)[1])
        saved = [MOD.urllib.parse.unquote(v) for k, v in
                 (pair.split("=", 1) for pair in url.split("?", 1)[1].split("&")) if k == "urls[]"]
        name, index = q["name"][0], int(q["index"][0])
        for slot in actions["actions"].get(name, []):
            if slot["index"] == index:
                slot["urls"], slot["enabled"] = saved, q["enabled"] == ["true"]
        return json.dumps({"actions": {name: [{"index": index, "urls": saved}]}})
    monkeypatch.setattr(MOD, "_http_get", fake_get)
    return sent


def _slots(*names):
    return {"actions": {n: [{"index": 0, "enabled": False, "urls": []}] for n in names}}


def test_press_actions_are_set_only_where_the_shelly_has_them(monkeypatch, logged):
    # Shelly's docs list shortpush_url and longpush_url for the Shelly 1 and the
    # i3's extra multi-press names; a Plug has none of them.
    actions = _slots("out_on_url", "out_off_url", "shortpush_url", "longpush_url", "btn_on_url")
    sent = _push_shelly(monkeypatch, actions)
    dev = RelayDev(1, "Landing", props={"mac_address": "AABBCC0000B2", "report_presses": True})
    _p()._ensure_push(dev)
    names = sorted(MOD.urllib.parse.parse_qs(u.split("?", 1)[1])["name"][0] for u in sent)
    assert names == ["longpush_url", "out_off_url", "out_on_url", "shortpush_url"], \
        "btn_on_url is the switch itself and out_on_url already covers it"
    short = actions["actions"]["shortpush_url"][0]["urls"]
    assert short == ["http://192.168.1.9:8179/shellyG1?devId=1&ev=short"]
    assert any("button presses" in m for _l, m in logged.lines)


def test_a_plug_with_no_press_actions_is_left_alone(monkeypatch, logged):
    actions = _slots("out_on_url", "out_off_url")
    sent = _push_shelly(monkeypatch, actions)
    _p()._ensure_push(RelayDev(1, "Kettle", props={"mac_address": "AABBCC0000B2", "report_presses": True}))
    assert len(sent) == 2
    # Deep review 17-12-2026: why no presses will come is said, once, at INFO.
    said = [(lvl, m) for lvl, m in logged.lines if "no button-press actions" in m]
    assert len(said) == 1 and said[0][0] == "INFO"


def test_turning_press_reports_off_takes_our_url_out(monkeypatch, logged):
    ours = "http://192.168.1.9:8179/shellyG1?devId=1&ev=short"
    keep = "http://192.168.1.50/other"
    actions = _slots("out_on_url", "out_off_url", "shortpush_url")
    actions["actions"]["shortpush_url"][0].update(enabled=True, urls=[keep, ours])
    dev = RelayDev(1, "Landing", props={"mac_address": "AABBCC0000B2", "report_presses": False})
    p = _p()
    actions["actions"]["out_on_url"][0].update(enabled=True, urls=[p._push_url(dev, "on")])
    actions["actions"]["out_off_url"][0].update(enabled=True, urls=[p._push_url(dev, "off")])
    sent = _push_shelly(monkeypatch, actions)
    p._ensure_push(dev)
    assert actions["actions"]["shortpush_url"][0]["urls"] == [keep]
    assert len(sent) == 1


def test_switching_push_off_clears_press_urls_too(monkeypatch, logged):
    ours = "http://192.168.1.9:8179/shellyG1?devId=1&ev=long"
    actions = _slots("out_on_url", "out_off_url", "longpush_url")
    actions["actions"]["longpush_url"][0].update(enabled=True, urls=[ours])
    sent = _push_shelly(monkeypatch, actions)
    _p(push_enabled=False)._ensure_push(RelayDev(1, "Landing", props={
        "report_presses": True, "mac_address": "AABBCC0000B2"}))
    assert actions["actions"]["longpush_url"][0]["urls"] == [] and sent


def test_the_relay_dialog_offers_press_reports_and_the_states_exist():
    device = [d for d in _xml("Devices.xml").iter("Device") if d.get("id") == "shellyRelay"][0]
    assert "report_presses" in {f.get("id") for f in device.iter("Field")}
    states = {s.get("id") for s in device.iter("State")}
    assert {"lastPress", "lastPressAt", "overpower", "overtemperature"} <= states
    events = {e.get("id"): e for e in _xml("Events.xml").iter("Event")}
    assert {"buttonPressed", "protectionTripped"} <= set(events)
    fields = {f.get("id") for f in events["buttonPressed"].iter("Field")}
    assert {"deviceId", "press"} <= fields


# ── overpower and overtemperature ────────────────────────────────────────────

def _poll(monkeypatch, p, dev, status):
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p._fetch_status = lambda d, **_k: copy.deepcopy(status)
    p._update_relay(dev)


def _relays_of(fixture):
    """A recorded or documented /status cut down to its relays, so no meter is
    read and the only lines logged are the ones under test."""
    return {"relays": copy.deepcopy(fixture["relays"])}


def _fired_into(p):
    fired = []
    p._fire_trigger = lambda type_id, dev_id, **k: fired.append((type_id, dev_id))
    return fired


def test_an_overpower_flag_becomes_a_state_and_fires_once(monkeypatch, logged):
    p = _p()
    fired = _fired_into(p)
    dev = RelayDev(1, "Kettle")
    status = _relays_of(PLUG_S_STATUS)
    _poll(monkeypatch, p, dev, status)
    assert dev.states["overpower"] is False and fired == []
    status["relays"][0]["overpower"] = True
    _poll(monkeypatch, p, dev, status)
    assert dev.states["overpower"] is True
    assert fired == [("protectionTripped", 1)]
    assert [lvl for lvl, _m in logged.lines] == ["WARNING"]
    assert "Kettle" in logged.lines[0][1] and "overpower" in logged.lines[0][1]
    _poll(monkeypatch, p, dev, status)
    assert len(fired) == 1, "still tripped is not a new trip"
    status["relays"][0]["overpower"] = False
    _poll(monkeypatch, p, dev, status)
    status["relays"][0]["overpower"] = True
    _poll(monkeypatch, p, dev, status)
    assert len(fired) == 2


def test_a_flag_already_set_when_the_plugin_starts_is_not_a_new_trip(monkeypatch, logged):
    p = _p()
    fired = _fired_into(p)
    dev = RelayDev(1, "Kettle")
    status = _relays_of(PLUG_S_STATUS)
    status["relays"][0]["overpower"] = True
    _poll(monkeypatch, p, dev, status)
    assert dev.states["overpower"] is True and fired == [] and logged.lines == []


def test_overtemperature_is_read_from_the_relay_or_the_device(monkeypatch, logged):
    # Shelly's docs: the 2.5's relays carry overtemperature; the 1PM has it at
    # the top level of /status.
    p = _p()
    fired = _fired_into(p)
    two = RelayDev(1, "Landing", props={"channel": "1"})
    _poll(monkeypatch, p, two, _relays_of(SHELLY25_STATUS))
    assert two.states["overtemperature"] is False
    hot = _relays_of(SHELLY25_STATUS)
    hot["relays"][1]["overtemperature"] = True
    _poll(monkeypatch, p, two, hot)
    assert fired == [("protectionTripped", 1)] and "overtemperature" in logged.lines[-1][1]
    pm = RelayDev(2, "Garage Pump")
    status = {"mac": "", "relays": [{"ison": False, "overpower": False, "source": "http"}],
              "overtemperature": False}
    p2 = _p()
    fired2 = _fired_into(p2)
    _poll(monkeypatch, p2, pm, status)
    status["overtemperature"] = True
    _poll(monkeypatch, p2, pm, status)
    assert pm.states["overtemperature"] is True and fired2 == [("protectionTripped", 2)]


def test_a_shelly_with_no_such_flag_gets_no_state_written(monkeypatch):
    p = _p()
    dev = RelayDev(1, "Garage")
    _poll(monkeypatch, p, dev, {"relays": [{"ison": True, "source": "http"}]})
    assert "overpower" not in dev.states and "overtemperature" not in dev.states


def test_the_protection_trigger_can_name_a_relay(monkeypatch):
    p = _p()
    p.triggers = [_Trig(5, "protectionTripped", deviceId="1"), _Trig(6, "protectionTripped", deviceId="2")]
    fired = []
    monkeypatch.setattr(MOD.indigo, "trigger", types.SimpleNamespace(
        execute=lambda t: fired.append(t.id)), raising=False)
    MOD.Plugin._fire_trigger(p, "protectionTripped", 1)
    assert fired == [5]


# ── Shelly EM and 3EM ────────────────────────────────────────────────────────

def test_an_em_channel_is_read_in_watt_hours():
    got = MOD.emeter_for_channel(EM_STATUS, 0)
    assert got["power"] == 1234.5 and got["voltage"] == 231.4 and got["reactive"] == 210.0
    assert got["total_kwh"] == pytest.approx(2.5) and got["returned_kwh"] == pytest.approx(0.4)
    assert "pf" not in got and "current" not in got


def test_a_3em_channel_has_current_and_power_factor():
    got = MOD.emeter_for_channel(EM3_STATUS, 1)
    assert got["current"] == 0.97 and got["pf"] == 0.90 and got["total_kwh"] == pytest.approx(6.0)


@pytest.mark.parametrize("status, ch", [
    (EM3_STATUS, 2),             # is_valid false
    (EM_STATUS, 2),              # no third channel
    (EM_STATUS, -1),
    ({"emeters": "x"}, 0), ({}, 0), ({"emeters": [None]}, 0),
    ({"emeters": [{"power": 1}]}, 0),                     # no total
])
def test_no_reading_when_the_channel_is_missing_or_not_valid(status, ch):
    assert MOD.emeter_for_channel(status, ch) is None


def _em_poll(monkeypatch, p, dev, status):
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p._fetch_status = lambda d, **_k: copy.deepcopy(status)
    p._update_emeter(dev)


def test_an_em_device_shows_power_and_energy(monkeypatch):
    dev = MeterOnly(1, "House Feed", props={"channel": "0", "SupportsEnergyMeter": True})
    dev.states.update(curEnergyLevel=0.0, accumEnergyTotal=0.0)
    p = _p()
    _em_poll(monkeypatch, p, dev, EM_STATUS)
    assert dev.states["curEnergyLevel"] == 1234.5
    assert dev.states["accumEnergyTotal"] == pytest.approx(2.5)
    assert dev.states["voltage"] == 231.4 and dev.states["reactivePower"] == 210.0
    assert dev.states["energyReturnedKwh"] == pytest.approx(0.4)
    assert dev.states["summary"] == "1234 W at 231 V" or dev.states["summary"] == "1235 W at 231 V"
    assert len(dev.batches) == 1, "one history row per reading"


def test_a_3em_device_carries_current_and_power_factor(monkeypatch):
    dev = MeterOnly(1, "Phase B", props={"channel": "1", "SupportsEnergyMeter": True})
    dev.states.update(curEnergyLevel=0.0, accumEnergyTotal=0.0)
    _em_poll(monkeypatch, _p(), dev, EM3_STATUS)
    assert dev.states["current"] == 0.97 and dev.states["powerFactor"] == 0.90
    assert "reactivePower" not in dev.states


def test_the_em_counter_restarting_does_not_lose_the_total(monkeypatch):
    dev = MeterOnly(1, "House Feed", props={"channel": "0", "SupportsEnergyMeter": True,
                                            "energy_base_kwh": "0.000000"})
    dev.states.update(curEnergyLevel=0.0, accumEnergyTotal=9.0)
    _em_poll(monkeypatch, _p(), dev, EM_STATUS)       # the device says 2.5 kWh, below 9.0
    # Deep review 17-12-2026: an EM's counter is its whole life, so a fall is
    # not added again (that doubled the total); the total carries on from 9.0.
    assert dev.states["accumEnergyTotal"] == pytest.approx(9.0)
    assert float(dev.pluginProps["energy_base_kwh"]) == pytest.approx(6.5)


def test_an_em_device_without_its_props_gets_them_and_is_filled_next_poll(monkeypatch, logged):
    dev = MeterOnly(1, "House Feed", props={"channel": "0"})
    p = _p()
    _em_poll(monkeypatch, p, dev, EM_STATUS)
    assert dev.pluginProps["SupportsEnergyMeter"] is True
    assert dev.state_list_refreshed == 1
    assert dev.states["voltage"] == 231.4, "the custom states do not wait"


def test_a_channel_the_shelly_does_not_have_is_said_once(monkeypatch, logged):
    dev = MeterOnly(1, "Phase C", props={"channel": "2", "SupportsEnergyMeter": True})
    p = _p()
    _em_poll(monkeypatch, p, dev, EM_STATUS)
    _em_poll(monkeypatch, p, dev, EM_STATUS)
    assert len(logged.lines) == 1 and logged.lines[0][0] == "WARNING"
    assert "channel 3" in logged.lines[0][1] and "two" in logged.lines[0][1]


def test_polling_dispatches_the_meter_type():
    p = _p()
    seen = []
    p._update_emeter = lambda dev: seen.append(dev.id)
    p._update_device(MeterOnly(7, "Feed"))
    assert seen == [7]


def test_an_em_device_asks_for_a_report_when_first_seen(monkeypatch, logged):
    dev = MeterOnly(1, "House Feed", props={"channel": "1"})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: json.dumps(
        {"type": "SHEM", "mac": "AABBCC00E001"}))
    _p()._note_model(dev)
    assert dev.pluginProps["shelly_type"] == "SHEM"
    assert len(logged.lines) == 1 and "channel 2 of a Shelly EM" in logged.lines[0][1]
    assert "not yet been proven" in logged.lines[0][1] or "not yet proven" in logged.lines[0][1]


def test_an_energy_reset_works_on_a_meter_device(monkeypatch):
    dev = MeterOnly(1, "House Feed", props={"channel": "0", "SupportsEnergyMeter": True,
                                            "energy_base_kwh": "0.000000"})
    dev.states.update(curEnergyLevel=0.0, accumEnergyTotal=3.0)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    _p()._reset_energy(dev)
    assert dev.states["accumEnergyTotal"] == 0.0
    assert float(dev.pluginProps["energy_base_kwh"]) == pytest.approx(-3.0)


def test_two_meter_channels_and_the_relay_can_share_an_em(monkeypatch):
    feed0 = MeterOnly(1, "Feed", ip="192.168.1.33", props={"channel": "0"})
    relay = RelayDev(2, "EM Relay", ip="192.168.1.33")
    monkeypatch.setattr(MOD.indigo, "Dict", dict, raising=False)
    monkeypatch.setattr(MOD.indigo, "devices", types.SimpleNamespace(
        iter=lambda *a: [feed0, relay], __getitem__=lambda s, i: {1: feed0, 2: relay}[i]))
    p = _p()
    ok, vals, errs = p.validateDeviceConfigUi({"ip_address": "192.168.1.33", "channel": "1"},
                                              "shellyEnergyMeter", 3)
    assert ok, dict(errs)
    ok, vals, errs = p.validateDeviceConfigUi({"ip_address": "192.168.1.33", "channel": "0"},
                                              "shellyEnergyMeter", 3)
    assert not ok and "channel 1" in errs["ip_address"]


def test_the_meter_device_type_is_declared_with_native_energy_props():
    device = [d for d in _xml("Devices.xml").iter("Device") if d.get("id") == "shellyEnergyMeter"][0]
    assert device.get("type") == "custom" and device.get("displayStateId") == "summary"
    hidden = {f.get("id"): f for f in device.iter("Field") if f.get("hidden") == "true"}
    assert {"SupportsEnergyMeter", "SupportsEnergyMeterCurPower", "SupportsPowerMeter"} <= set(hidden)
    assert all(f.get("defaultValue") == "true" for f in hidden.values())
    states = {s.get("id") for s in device.iter("State")}
    assert {"summary", "voltage", "current", "powerFactor", "reactivePower",
            "energyReturnedKwh"} <= states
    assert "curEnergyLevel" not in states and "accumEnergyTotal" not in states, "native states"


# ── the login goes only to a Shelly that wants one (audit of 1.9.0) ──────────

def _record(monkeypatch, replies):
    """urlopen stub: replies maps a path to a body or an HTTP status int."""
    seen = []

    def fake(req, timeout=None):
        seen.append((req.full_url, req.get_header("Authorization")))
        path = "/" + req.full_url.split("/", 3)[3]
        reply = replies(path, req.get_header("Authorization")) if callable(replies) else replies[path]
        if isinstance(reply, int):
            raise MOD.urllib.error.HTTPError(req.full_url, reply, "x", {}, None)
        return _Reply(reply)
    monkeypatch.setattr(MOD, "_urlopen", fake)
    return seen


def test_the_login_is_not_sent_to_an_address_that_has_not_asked_for_one(monkeypatch):
    seen = _record(monkeypatch, {"/status": "{}"})
    MOD.set_credentials("admin", "s3cret")
    assert MOD._http_get("http://192.168.1.50/status") == "{}"
    assert seen == [("http://192.168.1.50/status", None)]


def test_a_shelly_saying_auth_true_gets_the_login_from_then_on(monkeypatch):
    seen = _record(monkeypatch, {"/shelly": json.dumps(SHELLY_REPLY_GEN1), "/status": "{}"})
    MOD.set_credentials("admin", "s3cret")
    MOD._http_get("http://192.168.1.50/shelly")
    MOD._http_get("http://192.168.1.50/status")
    assert [a for _u, a in seen] == [None, MOD.basic_auth_header("admin", "s3cret")]


def test_a_shelly_saying_auth_false_never_gets_the_login_even_after_a_401(monkeypatch):
    seen = _record(monkeypatch, {"/shelly": json.dumps(dict(SHELLY_REPLY_GEN1, auth=False)), "/status": 401})
    MOD.set_credentials("admin", "s3cret")
    MOD._http_get("http://192.168.1.50/shelly")
    assert MOD._http_get("http://192.168.1.50/status") is None
    assert all(a is None for _u, a in seen), "no retry with the login to an address that said it has none"


def test_a_401_is_retried_once_with_the_login_and_remembered(monkeypatch):
    seen = _record(monkeypatch, lambda path, auth: "{}" if auth else 401)
    MOD.set_credentials("admin", "s3cret")
    assert MOD._http_get("http://192.168.1.50/status") == "{}"
    assert [a is not None for _u, a in seen] == [False, True]
    MOD._http_get("http://192.168.1.50/status")
    assert seen[-1][1] is not None, "remembered per address: sent first time now"
    assert not MOD.auth_refused("192.168.1.50")


def test_a_401_with_no_login_set_is_just_refused(monkeypatch):
    seen = _record(monkeypatch, {"/status": 401})
    assert MOD._http_get("http://192.168.1.50/status") is None
    assert len(seen) == 1 and MOD.auth_refused("192.168.1.50")


def test_a_wrong_login_is_tried_once_not_in_a_loop(monkeypatch):
    seen = _record(monkeypatch, {"/status": 401})
    MOD.set_credentials("admin", "wrong")
    assert MOD._http_get("http://192.168.1.50/status") is None
    assert len(seen) == 2 and MOD.auth_refused("192.168.1.50")


def test_discovery_never_sends_the_login_to_a_shelly_whose_shelly_page_says_auth_false(monkeypatch, logged):
    """Kills the mutation that drops the auth-false check in _make_discovered_devices."""
    seen = _record(monkeypatch, {"/status": json.dumps(SHELLY25_STATUS)})
    monkeypatch.setattr(MOD, "_http_get_retry", MOD._http_get)
    MOD.set_credentials("admin", "s3cret")
    MOD.AUTH_HOSTS["192.168.1.30"] = True       # stale: it used to want a login
    p, created = _discovery(monkeypatch, [], [_found("192.168.1.30", "SHSW-25", "AABBCC0000B2", auth=False)])
    monkeypatch.setattr(MOD, "_http_get_retry", MOD._http_get)
    p._discover(["192.168.1"], add=True)
    assert len(created) == 2
    assert seen and all(a is None for _u, a in seen)


def test_discovery_sends_the_login_to_a_shelly_that_says_auth_true(monkeypatch, logged):
    seen = _record(monkeypatch, {"/status": json.dumps(SHELLY25_STATUS)})
    MOD.set_credentials("admin", "s3cret")
    p, created = _discovery(monkeypatch, [], [_found("192.168.1.30", "SHSW-25", "AABBCC0000B2", auth=True)])
    monkeypatch.setattr(MOD, "_http_get_retry", MOD._http_get)
    p._discover(["192.168.1"], add=True)
    assert seen and all(a == MOD.basic_auth_header("admin", "s3cret") for _u, a in seen)


def test_the_gen1_login_has_its_own_secrets_keys_not_shelly_directs():
    src = open(os.path.join(SERVER, "plugin.py"), encoding="utf-8").read()
    assert '_secret("SHELLY_GEN1_USERNAME")' in src and '_secret("SHELLY_GEN1_PASSWORD")' in src
    assert '"SHELLY_USERNAME"' not in src and '"SHELLY_PASSWORD"' not in src


def test_turning_press_reports_off_leaves_the_devices_other_urls_alone(monkeypatch, logged):
    mine_short = "http://192.168.1.9:8179/shellyG1?devId=1&ev=short"
    mine_on = "http://192.168.1.9:8179/shellyG1?devId=1&ev=on"      # a switch URL: not a button one
    other = "http://192.168.1.9:8179/shellyG1?devId=2&ev=short"     # another device's button
    foreign = "http://192.168.1.50/other"
    actions = _slots("out_on_url", "out_off_url", "shortpush_url")
    actions["actions"]["shortpush_url"][0].update(enabled=True, urls=[foreign, other, mine_on, mine_short])
    dev = RelayDev(1, "Landing", props={"mac_address": "AABBCC0000B2", "report_presses": False})
    p = _p()
    actions["actions"]["out_on_url"][0].update(enabled=True, urls=[p._push_url(dev, "on")])
    actions["actions"]["out_off_url"][0].update(enabled=True, urls=[p._push_url(dev, "off")])
    _push_shelly(monkeypatch, actions)
    p._ensure_push(dev)
    assert actions["actions"]["shortpush_url"][0]["urls"] == [foreign, other, mine_on]
