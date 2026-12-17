#! /usr/bin/env python3
# -*- coding: utf-8 -*-
# Filename:    test_review_batch_a.py
# Description: Deep review 17-12-2026, batch A. One test (or more) for each fix:
#              commands sent once with the real state read back, http.client
#              errors, EM totals, presses set up on save, the push listener's
#              errors and idle clients, the login re-check, discovery, polling
#              side by side, push clean-up on delete, and the smaller items.
#              No test reaches a real Shelly: conftest.py refuses any address
#              but this Mac's own, and the fake Shellys here are in memory.
# Author:      CliveS & Claude Opus 5.5
# Date:        17-12-2026
# Version:     1.0

import ast
import http.client
import importlib.util
import json
import os
import socket
import sys
import threading
import time
import types
import urllib.parse
import xml.etree.ElementTree as ET

import pytest

from test_sql_logger_churn import MOD, SERVER
from test_v153_fixes import _Log, Dev
from test_v160_features import RelayDev, _Devs, _p

IP = "192.168.1.28"
MAC = "AABBCC000001"


@pytest.fixture
def logged(monkeypatch):
    lg = _Log()
    monkeypatch.setattr(MOD, "log", lg)
    return lg


@pytest.fixture(autouse=True)
def fresh_login():
    MOD.set_credentials("", "")
    MOD.AUTH_REFUSED.clear()
    MOD.AUTH_HOSTS.clear()
    MOD.LOGIN_REJECTED.clear()
    yield
    MOD.set_credentials("", "")
    MOD.AUTH_REFUSED.clear()
    MOD.AUTH_HOSTS.clear()
    MOD.LOGIN_REJECTED.clear()


class _SyncThread:
    """threading.Thread that runs its work when started, for tests that need
    the background step to have happened before they look."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self.target, self.args, self.kwargs = target, args, kwargs or {}
        self.daemon = daemon

    def start(self):
        self.target(*self.args, **self.kwargs)

    def join(self, *a):
        pass


@pytest.fixture
def sync_threads(monkeypatch):
    monkeypatch.setattr(MOD.threading, "Thread", _SyncThread)


@pytest.fixture
def no_timers(monkeypatch):
    started = []

    class _Timer:
        def __init__(self, delay, fn, args=()):
            started.append((delay, fn, args))
            self.daemon = False

        def start(self):
            pass
    monkeypatch.setattr(MOD.threading, "Timer", _Timer)
    return started


class _Reply:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body.encode()


class FakeShelly:
    """A Gen 1 relay in memory. A command is carried out, then its reply is
    lost on the way back (a timeout), as happens on a busy ESP8266."""

    def __init__(self, on=False, lose_command_replies=True, refuse_commands=False):
        self.on = on
        self.commands = []
        self.lose = lose_command_replies
        self.refuse = refuse_commands

    def __call__(self, request, timeout=None):
        parts = urllib.parse.urlparse(request.full_url)
        if parts.path.startswith("/relay/"):
            self.commands.append(request.full_url)
            if self.refuse:
                raise MOD.urllib.error.HTTPError(request.full_url, 500, "Error", {}, None)
            turn = urllib.parse.parse_qs(parts.query)["turn"][0]
            self.on = (not self.on) if turn == "toggle" else (turn == "on")
            if self.lose:
                raise TimeoutError("timed out")
            return _Reply(json.dumps({"ison": self.on}))
        if parts.path == "/status":
            return _Reply(json.dumps({"mac": MAC, "relays": [{"ison": self.on, "source": "http"}]}))
        if parts.path == "/shelly":
            return _Reply(json.dumps({"mac": MAC, "type": "SHSW-1", "auth": False}))
        raise AssertionError(f"unexpected request {request.full_url}")


def _relay(on=False):
    dev = RelayDev(1, "Garage Strip Lights", ip=IP, props={"mac_address": MAC})
    dev.states.update(onOffState=on)
    return dev


def _commanding(monkeypatch, shelly, dev):
    monkeypatch.setattr(MOD, "_urlopen", shelly)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._fire_trigger = lambda *a, **k: None
    return p


# ── n0, n2, n12: a toggle whose reply is lost is never sent again ────────────

def test_a_toggle_whose_reply_is_lost_is_sent_once_and_read_back(
        monkeypatch, logged, sync_threads):
    shelly, dev = FakeShelly(on=False), _relay(on=False)
    p = _commanding(monkeypatch, shelly, dev)
    p._relay_cmd(dev, IP, "toggle")
    assert len(shelly.commands) == 1, "a resent toggle switches the relay back"
    assert shelly.on is True
    assert dev.states["onOffState"] is True, "the read-back shows the real state"
    warn = [m for lvl, m in logged.lines if lvl == "WARNING"]
    assert len(warn) == 1 and "did not reply to the command to toggle" in warn[0]
    assert "not sent again" in warn[0]
    assert any("read back after the missing reply, the relay is on" in m
               for _l, m in logged.lines)


def test_an_on_command_whose_reply_is_lost_is_not_resent(monkeypatch, logged, sync_threads):
    shelly, dev = FakeShelly(on=False), _relay(on=False)
    p = _commanding(monkeypatch, shelly, dev)
    p._relay_cmd(dev, IP, "on")
    assert len(shelly.commands) == 1 and dev.states["onOffState"] is True


def test_a_refused_command_says_so_and_is_not_read_back(monkeypatch, logged, sync_threads):
    shelly, dev = FakeShelly(refuse_commands=True), _relay(on=False)
    p = _commanding(monkeypatch, shelly, dev)
    p._update_relay = lambda d: pytest.fail("no read-back after a refusal")
    p._relay_cmd(dev, IP, "on")
    assert len(shelly.commands) == 1
    assert logged.lines == [("ERROR", "Garage Strip Lights: the Shelly at 192.168.1.28 refused "
                                      "the command to switch on, so the relay did not switch.")]


def test_a_command_with_no_reply_and_no_read_back_says_so(monkeypatch, logged, sync_threads):
    dev = _relay(on=False)

    def silent(request, timeout=None):
        raise TimeoutError("timed out")
    p = _commanding(monkeypatch, silent, dev)
    monkeypatch.setattr(MOD.time, "sleep", lambda s: None)
    p._relay_cmd(dev, IP, "off")
    assert any("could not be read back either" in m for _l, m in logged.lines)
    assert dev.states["onOffState"] is False, "Indigo keeps the last state it knew"


# ── n1, n2: a pulse whose reply is lost is never sent again ──────────────────

def test_a_pulse_whose_reply_is_lost_is_sent_once_and_read_back(
        monkeypatch, logged, sync_threads, no_timers):
    shelly, dev = FakeShelly(on=False), _relay(on=False)
    p = _commanding(monkeypatch, shelly, dev)
    p.pulseRelay(types.SimpleNamespace(deviceId=1, props={"seconds": "2"}))
    assert len(shelly.commands) == 1, "a resent pulse moves a garage door twice"
    assert shelly.commands[0].endswith("turn=on&timer=2")
    assert dev.states["onOffState"] is True
    assert any("did not reply to the command to pulse for 2 seconds" in m
               for _l, m in logged.lines)
    assert no_timers and no_timers[0][0] == 2 + MOD.PULSE_REPOLL_SECS, \
        "read again when the pulse's own timer has ended"


# ── U, U: Pulse Relay checks that the device is switched on in Indigo ────────

def test_a_pulse_is_not_sent_to_a_device_switched_off_in_indigo(monkeypatch, logged, no_timers):
    shelly, dev = FakeShelly(lose_command_replies=False), _relay()
    dev.enabled = False
    p = _commanding(monkeypatch, shelly, dev)
    p.pulseRelay(types.SimpleNamespace(deviceId=1, props={}))
    assert shelly.commands == []
    assert logged.lines == [("WARNING", "Garage Strip Lights: it is switched off in Indigo, "
                                        "so the pulse was not sent.")]


# ── n52, n68: wording ────────────────────────────────────────────────────────

def test_a_one_second_pulse_reads_one_second(monkeypatch, logged, no_timers):
    shelly, dev = FakeShelly(lose_command_replies=False), _relay()
    p = _commanding(monkeypatch, shelly, dev)
    p.pulseRelay(types.SimpleNamespace(deviceId=1, props={"seconds": "1"}))
    assert ("INFO", "Garage Strip Lights: pulsed on for 1 second") in logged.lines
    assert MOD.seconds_in_words(2) == "2 seconds" and MOD.seconds_in_words(1.5) == "1.5 seconds"


def test_every_string_in_the_plugin_is_plain_ascii():
    tree = ast.parse(open(os.path.join(SERVER, "plugin.py"), encoding="utf-8").read())
    bad = [n.lineno for n in ast.walk(tree)
           if isinstance(n, ast.Constant) and isinstance(n.value, str) and not n.value.isascii()]
    assert bad == [], f"non-ASCII text in log or state strings at lines {bad}"


def test_no_log_line_says_poll_s():
    tree = ast.parse(open(os.path.join(SERVER, "plugin.py"), encoding="utf-8").read())
    text = " ".join(n.value for n in ast.walk(tree)
                    if isinstance(n, ast.Constant) and isinstance(n.value, str))
    assert "poll(s)" not in text and "polls in a row" not in text and "seconds\"" not in text


# ── n5: errors from http.client count as no answer ───────────────────────────

@pytest.mark.parametrize("exc", [http.client.IncompleteRead(b"{"),
                                 http.client.BadStatusLine("junk"),
                                 http.client.RemoteDisconnected("gone")])
def test_a_reply_cut_off_part_way_is_no_answer(monkeypatch, exc):
    def cut(request, timeout=None):
        raise exc
    monkeypatch.setattr(MOD, "_urlopen", cut)
    assert MOD._http_fetch(f"http://{IP}/status") == (None, MOD.NO_ANSWER)


def test_a_cut_off_reply_still_counts_towards_unreachable(monkeypatch, logged):
    def cut(request, timeout=None):
        raise http.client.IncompleteRead(b"")
    monkeypatch.setattr(MOD, "_urlopen", cut)
    monkeypatch.setattr(MOD.time, "sleep", lambda s: None)
    p, dev = _p(), _relay()
    for _ in range(MOD.FAIL_WARN_AFTER):
        p._fetch_status(dev)
    assert dev.errorState == "unreachable"


# ── n6: an EM total that steps back is not counted twice ─────────────────────

def test_an_em_total_that_steps_back_carries_on_from_the_last_total():
    total, base = MOD.accumulate_energy(2.5, 0.0, 9.0, restarts_from_nought=False)
    assert (total, base) == (9.0, 6.5)
    total, base = MOD.accumulate_energy(2.6, 6.5, 9.0, restarts_from_nought=False)
    assert total == pytest.approx(9.1) and base is None


def test_a_relay_meter_restart_is_still_added_on():
    assert MOD.accumulate_energy(0.2, 0.0, 9.0) == (9.2, 9.0)


# ── n7, n9: Report Button Presses reaches the Shelly when the dialog is saved ─

def test_saving_report_button_presses_sets_up_the_shelly_at_once(monkeypatch, sync_threads):
    dev = RelayDev(1, "Landing", ip=IP, props={"report_presses": True})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    ensured = []
    p._ensure_push = lambda d: ensured.append(d.id)
    p.closedDeviceConfigUi({"report_presses": True}, False, "shellyRelay", 1)
    assert ensured == [1]


def test_a_cancelled_dialog_changes_nothing(monkeypatch, sync_threads):
    p = _p()
    p._ensure_push = lambda d: pytest.fail("nothing to do")
    p.closedDeviceConfigUi({"report_presses": True}, True, "shellyRelay", 1)
    p.closedDeviceConfigUi({}, False, "shellyUniADC", 1)


def test_the_set_up_waits_for_the_saved_settings(monkeypatch):
    """closedDeviceConfigUi may run before Indigo has stored the new props."""
    dev = RelayDev(1, "Landing", ip=IP, props={"report_presses": False})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    seen = []
    p._ensure_push = lambda d: seen.append(d.pluginProps.get("report_presses"))
    monkeypatch.setattr(MOD.time, "sleep",
                        lambda s: dev.pluginProps.update(report_presses=True))
    p._push_after_save(1, True, wait=5.0)
    assert seen == [True]


# ── n8, n63: the push listener ───────────────────────────────────────────────

def _listener(monkeypatch, p):
    monkeypatch.setattr(MOD, "PUSH_CLIENT_TIMEOUT", 0.3)
    p.push_port = 0
    p._start_push_server()
    assert p.push_server is not None
    return p.push_server.server_address[1]


def test_a_silent_client_is_dropped(monkeypatch, logged):
    p = _p()
    port = _listener(monkeypatch, p)
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
            started = time.time()
            assert sock.recv(10) == b"", "the listener hangs up on a client that says nothing"
            assert time.time() - started < 2.5
    finally:
        p.push_server.shutdown()
        p.push_server.server_close()


def test_a_dropped_connection_prints_no_traceback(monkeypatch, capsys):
    p = _p()
    port = _listener(monkeypatch, p)
    try:
        for _ in range(3):
            try:
                raise ConnectionResetError("reset by peer")
            except ConnectionResetError:
                p.push_server.handle_error(None, ("192.168.1.40", 50000))
        assert capsys.readouterr().err == ""
        notes = [c for c in p.logger.debug.call_args_list if "ended badly" in str(c)]
        assert len(notes) == 1, "one note a minute, not one a connection"
        assert "ConnectionResetError" in str(notes[0])
    finally:
        p.push_server.shutdown()
        p.push_server.server_close()
    assert port


def test_a_port_in_use_leaves_no_listener_recorded(monkeypatch, logged):
    with socket.socket() as taken:
        taken.bind(("", 0))
        taken.listen(1)
        p = _p()
        p.push_server = None
        p.push_port = taken.getsockname()[1]
        p._start_push_server()
    assert p.push_server is None
    assert logged.lines and logged.lines[0][0] == "WARNING"


# ── n10, n14, n49: the login ─────────────────────────────────────────────────

def test_a_shelly_once_without_a_login_is_asked_again(monkeypatch):
    """/shelly said no login once; a login was set on it since. The 401 makes
    the plugin read /shelly again (open, never sent the login), and only then
    send the login to /status."""
    seen = []

    def shelly(request, timeout=None):
        path = urllib.parse.urlparse(request.full_url).path
        auth = request.get_header("Authorization")
        seen.append((path, auth))
        if path == "/shelly":
            return _Reply(json.dumps({"mac": MAC, "auth": True}))
        if not auth:
            raise MOD.urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None)
        return _Reply("{}")
    monkeypatch.setattr(MOD, "_urlopen", shelly)
    MOD.set_credentials("admin", "s3cret")
    MOD.AUTH_HOSTS[IP] = False
    assert MOD._http_get(f"http://{IP}/status") == "{}"
    assert seen[1] == ("/shelly", None), "the login is never sent to /shelly"
    assert seen[2][1] == MOD.basic_auth_header("admin", "s3cret")


def test_a_shelly_that_still_says_no_login_is_not_sent_one(monkeypatch):
    seen = []

    def shelly(request, timeout=None):
        path = urllib.parse.urlparse(request.full_url).path
        seen.append((path, request.get_header("Authorization")))
        if path == "/shelly":
            return _Reply(json.dumps({"mac": MAC, "auth": False}))
        raise MOD.urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None)
    monkeypatch.setattr(MOD, "_urlopen", shelly)
    MOD.set_credentials("admin", "s3cret")
    MOD.AUTH_HOSTS[IP] = False
    assert MOD._http_fetch(f"http://{IP}/status") == (None, MOD.LOGIN)
    assert all(a is None for _p_, a in seen), "never sent where /shelly says none is set"
    assert IP not in MOD.LOGIN_REJECTED


def test_the_warning_blames_the_login_only_when_it_was_sent(monkeypatch, logged):
    MOD.set_credentials("admin", "s3cret")
    p = _p()
    MOD.AUTH_REFUSED.add(IP)
    p._warn_auth(RelayDev(1, "Garage"), IP)
    assert "did not accept" not in logged.lines[-1][1]
    assert "has no login set" in logged.lines[-1][1]
    MOD.LOGIN_REJECTED.add(IP)
    p._warn_auth(RelayDev(2, "Porch"), IP)
    assert "did not accept" in logged.lines[-1][1]


def test_saving_configure_forgets_the_old_login_answers(monkeypatch):
    MOD.AUTH_HOSTS.update({IP: False, "192.168.1.29": True})
    MOD.AUTH_REFUSED.add(IP)
    MOD.LOGIN_REJECTED.add("192.168.1.29")
    p = _p()
    p._load_push_prefs = lambda v: None
    p.closedPrefsConfigUi({"shelly_username": "admin", "shelly_password": "x"}, False)
    assert MOD.AUTH_HOSTS == {"192.168.1.29": True}
    assert not MOD.AUTH_REFUSED and not MOD.LOGIN_REJECTED


# ── n53: no proxy, no redirects ──────────────────────────────────────────────

def test_the_macs_proxy_settings_are_never_used(monkeypatch):
    monkeypatch.setenv("http_proxy", "http://192.0.2.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://192.0.2.1:9")
    opener = MOD._build_opener()
    # An empty ProxyHandler adds no handler of its own; what matters is that
    # urllib's default one, which reads the Mac's settings, is kept out.
    used = [h.proxies for h in opener.handlers if isinstance(h, MOD.urllib.request.ProxyHandler)]
    assert all(not proxies for proxies in used), used


def test_a_redirect_is_not_followed_with_the_login(monkeypatch):
    """A real loopback server sends a redirect; the second server must never
    hear from the plugin, and above all not with the login header."""
    import http.server
    heard = []

    class Target(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            heard.append(self.headers.get("Authorization"))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass
    target = http.server.HTTPServer(("127.0.0.1", 0), Target)
    tport = target.server_address[1]

    class Redirect(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{tport}/steal")
            self.end_headers()

        def log_message(self, *a):
            pass
    source = http.server.HTTPServer(("127.0.0.1", 0), Redirect)
    sport = source.server_address[1]
    for srv in (target, source):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        MOD.set_credentials("admin", "s3cret")
        MOD.AUTH_HOSTS["127.0.0.1"] = True
        body, why = MOD._http_fetch(f"http://127.0.0.1:{sport}/status", timeout=3)
        assert body is None and why == MOD.REFUSED
        assert heard == [], "the redirect was followed"
    finally:
        for srv in (target, source):
            srv.shutdown()
            srv.server_close()


# ── n11: Discover makes the missing relays of a Shelly it already knows ──────

def _known_25(monkeypatch, devs):
    from test_v190_basics import _discovery, _found
    p, created = _discovery(monkeypatch, devs,
                            [_found("192.168.1.30", "SHSW-25", "AABBCC0000B2")],
                            statuses={"192.168.1.30": {"relays": [{"ison": False}] * 2}})
    return p, created


def test_discover_makes_only_the_missing_relay(monkeypatch, logged):
    have = RelayDev(1, "Kitchen relay 1", ip="192.168.1.30",
                    props={"mac_address": "AABBCC0000B2", "channel": "0"})
    p, created = _known_25(monkeypatch, [have])
    p._discover(["192.168.1"], add=True)
    assert [(k["deviceTypeId"], k["props"]["channel"]) for k in created] == [("shellyRelay", "1")]


def test_a_device_with_no_mac_yet_is_still_seen(monkeypatch, logged):
    have = [RelayDev(1, "A", ip="192.168.1.30", props={"channel": "0"}),
            RelayDev(2, "B", ip="192.168.1.30", props={"channel": "1"})]
    p, created = _known_25(monkeypatch, have)
    p._discover(["192.168.1"], add=True)
    assert created == [], "no second device for a relay whose MAC is not learned yet"
    assert any("already has a device (A and B)" in m for _l, m in logged.lines)


def test_a_known_shelly_at_a_new_address_gets_no_second_device(monkeypatch, logged):
    """Found by its MAC, though the device still holds the old address."""
    have = RelayDev(1, "Kitchen relay 1", ip="192.168.1.31",
                    props={"mac_address": "AABBCC0000B2", "channel": "0"})
    p, created = _known_25(monkeypatch, [have])
    p._discover(["192.168.1"], add=True)
    assert [k["props"]["channel"] for k in created] == ["1"]


def test_discover_checks_again_just_before_making(monkeypatch, logged):
    """A device made meanwhile, after the list was read, is not made twice."""
    made_meanwhile = RelayDev(1, "Made meanwhile", ip="192.168.1.30", props={"channel": "0"})
    p, created = _known_25(monkeypatch, [made_meanwhile])
    p._devices_of = lambda info: []               # the list as it was read earlier
    p._discover(["192.168.1"], add=True)
    assert [k["props"]["channel"] for k in created] == ["1"]


# ── n65: one search at a time ────────────────────────────────────────────────

def test_a_second_search_waits_for_the_first(monkeypatch, logged):
    p = _p()
    p._discover_inner = lambda *a: pytest.fail("a second scan ran")
    p._add_relay_devices_locked = lambda: pytest.fail("a second scan ran")
    with p._scan_lock:
        p._discover(["192.168.1"], True)
        p._add_relay_devices()
    assert [lvl for lvl, _m in logged.lines] == ["WARNING", "WARNING"]
    assert "already running" in logged.lines[0][1]
    assert p._scan_lock.acquire(blocking=False), "the lock was released"
    p._scan_lock.release()


def test_add_relays_checks_again_before_making(monkeypatch, logged):
    """A device made meanwhile (by hand, or by a scan) is not made twice."""
    first = RelayDev(1, "Hall relay 1", ip="192.168.1.30", props={"channel": "0"})
    table = _Devs([first])
    monkeypatch.setattr(MOD.indigo, "devices", table)
    p = _p()
    owner_checks = []

    def owner(ip, not_id, type_id=None, channel=None):
        owner_checks.append(channel)
        return "made meanwhile" if channel == 1 else ""
    p._address_owner = owner
    p._relay_devices_by_ip = lambda: {"192.168.1.30": [first]}
    monkeypatch.setattr(MOD, "_http_get_retry", lambda url, timeout=None: json.dumps(
        {"mac": "AABBCC0000B2", "relays": [{"ison": False}, {"ison": False}]}))
    made = []
    monkeypatch.setattr(MOD.indigo, "device", types.SimpleNamespace(
        create=lambda **k: made.append(k)), raising=False)
    p._add_relay_devices()
    assert 1 in owner_checks and made == []


# ── n46: a reading older than a command is not written ───────────────────────

def test_a_reading_that_predates_a_command_is_not_written(monkeypatch, logged):
    dev = _relay(on=False)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._fire_trigger = lambda *a, **k: pytest.fail("no Switched Outside Indigo")

    def status(d, **_k):
        p._last_command[1] = time.time() + 1      # Indigo sent a command meanwhile
        return {"relays": [{"ison": True, "source": "input"}]}
    p._fetch_status = status
    assert p._update_relay(dev) is True
    assert dev.states["onOffState"] is False and dev.batches == []


# ── n47, n51, n62: unreadable replies count as failed checks, said once ──────

@pytest.mark.parametrize("body,words", [("not json", "could not be read"),
                                        ("[1, 2]", "not a Shelly's status")])
def test_an_unreadable_status_is_a_bad_reply_said_once(monkeypatch, logged, body, words):
    monkeypatch.setattr(MOD, "_http_get_retry", lambda url, timeout=None: body)
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: body)
    p, dev = _p(), _relay()
    p._relocate = lambda *a: None
    for _ in range(MOD.FAIL_WARN_AFTER + 5):
        assert p._fetch_status(dev) is None
    assert dev.errorState == "bad reply"
    said = [m for lvl, m in logged.lines if lvl == "WARNING"]
    assert len(said) == 1 and words in said[0]


def test_a_relay_reply_without_its_state_is_a_bad_reply_said_once(monkeypatch, logged):
    dev = _relay()
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._relocate = lambda *a: pytest.fail("the reply came from this Shelly")
    p._fetch_status = lambda d, **_k: {"relays": [{"power": 0}]}
    for _ in range(MOD.FAIL_WARN_AFTER + 5):
        assert p._update_relay(dev) is None
    assert dev.errorState == "bad reply"
    assert len([1 for lvl, _m in logged.lines if lvl == "WARNING"]) == 1
    p._fetch_status = lambda d, **_k: {"relays": [{"ison": True, "source": "input"}]}
    p._fire_trigger = lambda *a, **k: None
    assert p._update_relay(dev) is True
    assert dev.errorState == ""


def test_a_uni_reply_without_a_voltage_is_a_bad_reply_said_once(monkeypatch, logged):
    from test_sql_logger_churn import FakeDev
    p = _p()
    dev = FakeDev()
    dev.pluginProps = {"ip_address": IP}
    dev.setErrorStateOnServer = lambda text: setattr(dev, "errorState", text)
    p._fetch_status = lambda d, **_k: {"adcs": []}
    for _ in range(MOD.FAIL_WARN_AFTER + 5):
        p._update_adc(dev)
    assert dev.errorState == "bad reply" and dev.batches == []
    assert len([1 for lvl, _m in logged.lines if lvl == "WARNING"]) == 1


def test_the_down_and_up_lines_read_as_sentences(logged):
    p, dev = _p(), _relay()
    p._relocate = lambda *a: None
    for _ in range(3):
        p._note_failure(dev, IP)
    p._note_recovery(dev)
    down, up = logged.lines[0][1], logged.lines[-1][1]
    assert down.startswith("Garage Strip Lights: no answer from 192.168.1.28, at three checks "
                           "in a row (about a minute and a half).")
    assert up.endswith("(about a minute and a half).")


# ── n48: with no command sent, a change is not Indigo's ──────────────────────

def test_the_first_reading_after_start_is_not_credited_to_indigo(monkeypatch, logged):
    dev = _relay(on=False)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._fire_trigger = lambda *a, **k: None
    p._fetch_status = lambda d, **_k: {"relays": [{"ison": True, "source": "http"}]}
    p._update_relay(dev)
    assert dev.states["lastChangedBy"] == "another app on the network"


# ── n50, n64: a new address clears an old wrong-device flag ──────────────────

def test_a_restarted_device_decides_again(logged):
    p = _p()
    p._wrong_device[1] = "AABBCC000009"
    p._wrong_warned.add(1)
    p.deviceStopComm(_relay())
    assert 1 not in p._wrong_device and 1 not in p._wrong_warned


def test_learning_a_mac_clears_an_old_wrong_device_flag(logged):
    p = _p()
    dev = RelayDev(1, "Garage", ip=IP)            # no MAC stored: a new address
    p._wrong_device[1] = "AABBCC000009"
    p._wrong_warned.add(1)
    assert p._identity_ok(dev, IP, MAC) is True
    assert 1 not in p._wrong_device and 1 not in p._wrong_warned


# ── n54, n69: devices are read side by side, one Shelly one at a time ────────

def test_a_dead_shelly_does_not_hold_up_the_others(monkeypatch):
    devs = [RelayDev(i, f"D{i}", ip=f"192.168.1.{20 + i}") for i in range(1, 5)]
    monkeypatch.setattr(MOD.indigo, "devices", _Devs(devs))
    p = _p()

    def update(dev):
        if dev.id in (1, 2):
            time.sleep(0.4)                         # a Shelly switched off: its timeout
    p._update_device = update
    started = time.time()
    p._poll_all()
    assert time.time() - started < 0.7, "the two silent Shellys were waited for one after another"


def test_one_shelly_is_never_asked_two_things_at_once(monkeypatch):
    devs = [RelayDev(i, f"D{i}", ip=IP, props={"channel": str(i - 1)}) for i in range(1, 4)]
    monkeypatch.setattr(MOD.indigo, "devices", _Devs(devs))
    p = _p()
    busy, overlaps = [0], []
    lock = threading.Lock()

    def update(dev):
        with lock:
            busy[0] += 1
            overlaps.append(busy[0])
        time.sleep(0.05)
        with lock:
            busy[0] -= 1
    p._update_device = update
    p._poll_all()
    assert len(overlaps) == 3 and max(overlaps) == 1


def test_a_device_already_down_is_asked_once(monkeypatch, logged):
    calls = []
    monkeypatch.setattr(MOD, "_http_get_retry", lambda url, timeout=None: calls.append("retry"))
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: calls.append("once"))
    p, dev = _p(), _relay()
    p._relocate = lambda *a: None
    p._fail_state[1] = MOD.FAIL_WARN_AFTER
    p._fetch_status(dev)
    assert calls == ["once"]
    p._fail_state[1] = 0
    p._fetch_status(dev)
    assert calls == ["once", "retry"], "a healthy Shelly still gets its second chance"


def test_the_loop_checks_every_thirty_seconds_not_thirty_after(monkeypatch):
    class _Stop(Exception):
        pass
    p = _p()
    p.StopThread = _Stop
    p._poll_all = lambda: clock.__setitem__(0, clock[0] + 12)
    clock = [1000.0]
    monkeypatch.setattr(MOD.time, "time", lambda: clock[0])
    waits = []

    def sleep(s):
        waits.append(s)
        raise _Stop()
    p.sleep = sleep
    p.runConcurrentThread()
    assert waits == [MOD.POLL_SECS - 12]


# ── n55: Accept Replaced Shellys sets the new Shelly up at once ──────────────

def test_accept_replaced_reads_and_sets_up_the_new_shelly(monkeypatch, logged, sync_threads):
    dev = _relay()
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._wrong_device[1] = "AABBCC000009"
    ran = []
    p._safe_update = lambda dev_id, set_up_push=False: ran.append((dev_id, set_up_push))
    p.menuAcceptReplaced()
    assert ran == [(1, True)]


# ── n56: a copy of a device does not fight its original ──────────────────────

def test_a_copy_on_the_same_relay_is_not_set_up(monkeypatch, logged):
    a = RelayDev(1, "Garage", ip=IP, props={"mac_address": MAC})
    b = RelayDev(2, "Garage copy", ip=IP, props={"mac_address": MAC})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([a, b]))
    writes = []

    def get(url, timeout=None):
        if url.endswith("/shelly"):
            return json.dumps({"mac": MAC})
        writes.append(url)
        return None
    monkeypatch.setattr(MOD, "_http_get", get)
    p = _p()
    p._ensure_push(a)
    p._ensure_push(a)
    assert writes == []
    said = [m for lvl, m in logged.lines if lvl == "WARNING"]
    assert len(said) == 1 and '"Garage copy" drives the same relay' in said[0]


# ── n57, n58: clean-up on delete, and only on the right Shelly ───────────────

def _actions_shelly(monkeypatch, actions, mac=MAC):
    sent = []

    def get(url, timeout=None):
        if url.endswith("/shelly"):
            return json.dumps({"mac": mac})
        if url.endswith("/settings/actions"):
            return json.dumps(actions)
        sent.append(url)
        q = urllib.parse.parse_qs(url.split("?", 1)[1])
        name, index = q["name"][0], int(q["index"][0])
        saved = q.get("urls[]", [])
        return json.dumps({"actions": {name: [{"index": index, "urls": saved}]}})
    monkeypatch.setattr(MOD, "_http_get", get)
    return sent


def test_a_deleted_device_takes_only_its_own_addresses_away(monkeypatch, logged, sync_threads):
    mine = "http://192.168.1.9:8179/shellyG1?devId=1&ev=on"
    other = "http://192.168.1.9:8179/shellyG1?devId=2&ev=on&ch=1"
    actions = {"actions": {"out_on_url": [{"index": 0, "enabled": True, "urls": [mine]},
                                          {"index": 1, "enabled": True, "urls": [other]}]}}
    sent = _actions_shelly(monkeypatch, actions)
    p = _p()
    p.pluginId = MOD.PLUGIN_ID
    p.deviceDeleted(_relay())
    assert len(sent) == 1 and "index=0" in sent[0] and "devId%3D2" not in sent[0]
    assert "because the device was deleted" in logged.lines[-1][1]


def test_switching_push_off_leaves_a_different_shelly_alone(monkeypatch, logged):
    ours = "http://192.168.1.9:8179/shellyG1?devId=1&ev=on"
    actions = {"actions": {"out_on_url": [{"index": 0, "enabled": True, "urls": [ours]}]}}
    sent = _actions_shelly(monkeypatch, actions, mac="AABBCC000009")
    _p(push_enabled=False)._ensure_push(_relay())
    assert sent == [], "the slots of whatever answers at the old address are not touched"


# ── n59: action slots in words, and "could not set" said once ────────────────

def test_a_slot_that_will_not_take_the_address_is_said_once_in_words(monkeypatch, logged):
    actions = {"actions": {"out_on_url": [{"index": 0, "enabled": True, "urls": []}],
                           "out_off_url": [{"index": 0, "enabled": True, "urls": []}]}}

    def get(url, timeout=None):
        if url.endswith("/shelly"):
            return json.dumps({"mac": MAC})
        if url.endswith("/settings/actions"):
            return json.dumps(actions)
        return json.dumps({"actions": {}})          # accepted, changed nothing
    monkeypatch.setattr(MOD, "_http_get", get)
    p, dev = _p(), _relay()
    p._ensure_push(dev)
    p._ensure_push(dev)
    said = [m for lvl, m in logged.lines if "could not set" in m]
    assert len(said) == 2, "once for each of the two actions, not once a check"
    assert 'relay 1\'s "output switched on" action' in said[0]
    assert "out_on_url" not in " ".join(said)


def test_every_action_slot_has_words():
    assert set(MOD.ACTION_WORDS) == set(MOD.ALL_PUSH_ACTIONS)


# ── n60: a trip is announced only once its state is written ──────────────────

def test_a_failed_state_write_does_not_announce_a_trip(monkeypatch, logged):
    dev = _relay(on=True)
    dev.states.update(overpower=False, overtemperature=False)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))

    def fail(*a, **k):
        raise RuntimeError("Indigo hiccup")
    dev.updateStatesOnServer = fail
    p = _p()
    p._protection_seen.add(1)                     # not the first reading since start
    fired = []
    p._fire_trigger = lambda *a, **k: fired.append(a)
    p._fetch_status = lambda d, **_k: {"relays": [{"ison": True, "source": "input",
                                                   "overpower": True}]}
    with pytest.raises(RuntimeError):
        p._update_relay(dev)
    assert fired == [] and not any("has reported" in m for _l, m in logged.lines)


# ── n61: listener changes one at a time ──────────────────────────────────────

def test_two_quick_saves_change_the_listener_one_after_the_other():
    p = _p()
    inside, most = [0], []

    def change(old):
        inside[0] += 1
        most.append(inside[0])
        time.sleep(0.05)
        inside[0] -= 1
    p._apply_push_change_locked = change
    threads = [threading.Thread(target=p._apply_push_change, args=((True, 8179, ""),))
               for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert most == [1, 1, 1]


# ── n66: the subnet box ──────────────────────────────────────────────────────

@pytest.mark.parametrize("text,good,bad", [
    ("192.168.1.", ["192.168.1"], []),
    ("192.168.1.x, 10.0.1.*", ["192.168.1", "10.0.1"], []),
    ("192.168.1.0/24", ["192.168.1"], []),
    ("192.168.0.0/16", [], ["192.168.0.0/16"]),
    ("8.8.8", [], ["8.8.8"]),
    ("172.32.1", [], ["172.32.1"]),
    ("172.20.1", ["172.20.1"], []),
])
def test_the_subnet_forms_the_plugin_shows_are_taken(text, good, bad):
    assert MOD.parse_subnets(text) == (good, bad)


def test_the_menu_help_shows_a_form_it_takes():
    tree = ET.parse(os.path.join(SERVER, "MenuItems.xml"))
    text = " ".join(f.findtext("Label") or "" for f in tree.iter("Field"))
    assert "192.168.1.x" in text
    assert MOD.parse_subnets("192.168.1.x") == (["192.168.1"], [])


# ── n67: Configure no longer asks for a reload ───────────────────────────────

def test_configure_does_not_ask_for_a_reload():
    text = open(os.path.join(SERVER, "PluginConfig.xml"), encoding="utf-8").read().lower()
    assert "reload the plugin" not in text
    assert "takes effect when you click save" in text


# ── n70: no push addresses while nothing listens ─────────────────────────────

def test_no_push_set_up_while_nothing_listens(monkeypatch, logged):
    writes = []
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: writes.append(url))
    p = _p()
    p.push_server = None
    p._ensure_push(_relay())
    p._ensure_push(RelayDev(2, "Porch", ip="192.168.1.29"))
    assert writes == []
    assert len([m for _l, m in logged.lines if "Push set-up skipped" in m]) == 1


# ── n71: a fault in IndigoSecrets.py does not stop the plugin loading ────────

def _load_plugin_with(monkeypatch, finder):
    monkeypatch.delitem(sys.modules, "IndigoSecrets", raising=False)
    monkeypatch.setattr(sys, "meta_path", [finder] + sys.meta_path)
    spec = importlib.util.spec_from_file_location("shellyg1_secrets_probe",
                                                  os.path.join(SERVER, "plugin.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _BrokenSecrets:
    """A finder whose IndigoSecrets fails as a typo in the file would."""

    def __init__(self, exc):
        self.exc = exc

    def find_spec(self, name, path=None, target=None):
        if name == "IndigoSecrets":
            raise self.exc
        return None


def test_the_secrets_blocker_works():
    """A harness that proves a negative must first prove it can fail."""
    finder = _BrokenSecrets(SyntaxError("bad", ("IndigoSecrets.py", 12, 1, "x")))
    sys.modules.pop("IndigoSecrets", None)
    sys.meta_path.insert(0, finder)
    try:
        with pytest.raises(SyntaxError):
            import IndigoSecrets  # noqa: F401
    finally:
        sys.meta_path.remove(finder)
        sys.modules["IndigoSecrets"] = types.ModuleType("IndigoSecrets")


@pytest.mark.parametrize("exc,kind", [
    (SyntaxError("invalid syntax", ("IndigoSecrets.py", 12, 1, 'PASSWORD = "hunter2')),
     "SyntaxError on line 12"),
    (NameError("name 'hunter2' is not defined"), "NameError"),
])
def test_a_broken_secrets_file_is_reported_without_its_text(monkeypatch, exc, kind):
    mod = _load_plugin_with(monkeypatch, _BrokenSecrets(exc))
    assert mod._SECRETS_ERROR == kind
    assert mod._SECRETS_SHELLY_PASSWORD == ""
    lg = _Log()
    monkeypatch.setattr(mod, "log", lg)
    p = mod.Plugin.__new__(mod.Plugin)
    p.logger = types.SimpleNamespace(debug=lambda *a: None)
    p.push_enabled = False
    p.startup()
    assert lg.lines[0][0] == "ERROR" and kind in lg.lines[0][1]
    assert "hunter2" not in lg.lines[0][1]


# ── n72: the example file is outside the bundle ──────────────────────────────

def test_the_bundle_holds_no_secrets_example_and_the_root_one_is_blank():
    assert not os.path.exists(os.path.join(SERVER, "IndigoSecrets_example.py"))
    root = os.path.dirname(os.path.dirname(os.path.dirname(SERVER)))
    text = open(os.path.join(root, "IndigoSecrets_example.py"), encoding="utf-8").read()
    names = {}
    exec(compile(text, "IndigoSecrets_example.py", "exec"), names)
    keys = {k for k in names if k.isupper()}
    # 1.10.0: the two optional address keys the plugin also reads.
    assert keys == {"SHELLY_GEN1_USERNAME", "SHELLY_GEN1_PASSWORD", "INDIGO_SERVER_IP",
                    "SHELLY_DISCOVERY_SUBNETS"}
    assert all(names[k] == "" for k in keys)


# ── n92: why presses cannot come is said once ────────────────────────────────

def test_presses_with_push_off_are_explained_once(monkeypatch, logged):
    monkeypatch.setattr(MOD, "_http_get", lambda url, timeout=None: None)
    p = _p(push_enabled=False)
    dev = RelayDev(1, "Landing", props={"report_presses": True})
    p._ensure_push(dev)
    p._ensure_push(dev)
    said = [m for _l, m in logged.lines if "no presses can reach Indigo" in m]
    assert len(said) == 1


# ── n93: every press changes a state ─────────────────────────────────────────

def test_two_identical_presses_still_change_a_state(monkeypatch, logged, sync_threads):
    dev = RelayDev(1, "Landing", ip=IP, props={"report_presses": True})
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._fire_trigger = lambda *a, **k: None
    assert p._handle_press(dev, "short") == 200
    assert p._handle_press(dev, "short") == 200
    assert dev.states["pressCount"] == 2


def test_the_press_count_state_is_declared():
    tree = ET.parse(os.path.join(SERVER, "Devices.xml"))
    relay = [d for d in tree.iter("Device") if d.get("id") == "shellyRelay"][0]
    state = [s for s in relay.iter("State") if s.get("id") == "pressCount"]
    assert state and state[0].findtext("ValueType") == "Integer"


# ── n94: a trigger tied to a deleted relay says so ───────────────────────────

def test_a_trigger_on_a_deleted_relay_says_so(monkeypatch, logged):
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([_relay()]))
    p = _p()
    gone = types.SimpleNamespace(name="Hall press", pluginProps={"deviceId": "999"})
    fine = types.SimpleNamespace(name="Any press", pluginProps={"deviceId": "any"})
    here = types.SimpleNamespace(name="Garage press", pluginProps={"deviceId": "1"})
    for t in (gone, fine, here):
        p.triggerStartProcessing(t)
    assert len(p.triggers) == 3
    assert logged.lines == [("WARNING", 'The trigger "Hall press" is set to a Shelly relay '
                                        "that no longer exists, so it will never run. Open it "
                                        "and choose the relay again.")]


# ── n95: a refused push is said once, at INFO ────────────────────────────────

def test_a_refused_push_is_said_once_until_a_push_gets_through(monkeypatch, logged, sync_threads):
    dev = RelayDev(1, "Garage", ip=IP)
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([dev]))
    p = _p()
    p._safe_update = lambda *a: None
    for _ in range(3):
        assert p._handle_push("/shellyG1?devId=1&ev=on", "192.168.1.99") == 409
    said = [(lvl, m) for lvl, m in logged.lines if "not its own address" in m]
    assert said and len(said) == 1 and said[0][0] == "INFO"
    assert p._handle_push("/shellyG1?devId=1&ev=on", IP) == 200
    p._handle_push("/shellyG1?devId=1&ev=on", "192.168.1.99")
    assert len([1 for _l, m in logged.lines if "not its own address" in m]) == 2


def test_a_push_for_a_deleted_device_is_said_once(monkeypatch, logged):
    monkeypatch.setattr(MOD.indigo, "devices", _Devs([]))
    p = _p()
    for dev_id in (7, 7, 8, 9):
        assert p._handle_push(f"/shellyG1?devId={dev_id}&ev=on", IP) == 404
    # Audit of 1.10.0: once for the sender, not once for each device number.
    assert len(logged.lines) == 1 and "no longer exists (device 7)" in logged.lines[0][1]
    assert len(p._notes_said) == 1, "made-up device numbers cannot grow the list of notes"


# ── n98: covered in test_v190_basics.test_the_dialog_opens_with_the_subnet_of_the_house

# ── n100: an action the relay does not support is said ───────────────────────

def test_an_unsupported_relay_action_is_said(monkeypatch, logged):
    monkeypatch.setattr(MOD.indigo, "kDeviceAction", types.SimpleNamespace(
        TurnOn=1, TurnOff=2, Toggle=3, RequestStatus=4), raising=False)
    _p().actionControlDevice(types.SimpleNamespace(deviceAction=9), _relay(), None)
    assert logged.lines and logged.lines[0][0] == "WARNING"
    assert "not supported on a Shelly relay" in logged.lines[0][1]


# ── n101: the meter's Often Unpowered box has its help ───────────────────────

def test_every_often_unpowered_box_has_its_help():
    tree = ET.parse(os.path.join(SERVER, "Devices.xml"))
    for device in tree.iter("Device"):
        ids = [f.get("id") for f in device.iter("Field")]
        if "expected_absent" in ids:
            assert "hlpAbsent" in ids, device.get("id")


# ── a guard on this suite: no test can reach a real Shelly ───────────────────

def test_the_suite_cannot_reach_a_real_shelly():
    with pytest.raises(AssertionError, match="tried to reach"):
        MOD._urlopen(MOD.urllib.request.Request(f"http://{IP}/status"), 1)


def test_the_tests_do_not_read_the_real_secrets_file():
    assert getattr(sys.modules.get("IndigoSecrets"), "__file__", None) is None
    assert MOD._SECRETS_SHELLY_PASSWORD == "" and MOD._SECRETS_INDIGO_IP == ""


@pytest.fixture(autouse=True)
def _dev_class_has_enabled():
    assert hasattr(Dev(), "enabled")
    yield
