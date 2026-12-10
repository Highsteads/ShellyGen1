#! /usr/bin/env python
# -*- coding: utf-8 -*-
# Filename:    plugin.py
# Description: Shelly Gen 1 device integration for Indigo
#              Supports: every relay of a Gen 1 Shelly (on/off + pulse, power and
#              energy where the relay has its own meter), Shelly UNI ADC voltage
# Author:      CliveS & Claude Fable 5.1; Claude Opus 5.5 (1.5.2 - 1.8.0); Claude Sonnet 5.5 (1.9.0)
# Date:        10-12-2026
# Version:     1.9.0
#
# v1.9.0 (10-12-2026): WAVE 2 OF THE COMPETITOR REVIEW. A password for protected
#   Shellys (HTTP Basic, from IndigoSecrets (SHELLY_GEN1_USERNAME and SHELLY_GEN1_PASSWORD) or
#   Configure, sent only to an address whose /shelly says auth true or that has
#   answered 401, and never to /shelly);
#   a Discover Gen 1 Shellys menu that scans the subnet and can make the devices;
#   button presses from a relay's input (short, long, double, triple and the two
#   mixed ones) as the Button Pressed trigger, per device, by the Shelly's own
#   action URLs; overpower and overtemperature flags as states and a trigger;
#   Shelly EM and 3EM meter channels as a new device type (watts, volts, energy
#   in and out). Everything here beyond the password is built from Shelly's
#   documents and not yet proven on this house's hardware.
# v1.8.0 (07-12-2026): EVERY RELAY, AND ITS METER. A Relay setting on the relay
#   device (default relay 1, so every existing device is unchanged) reaches every
#   command, status read and push slot; two devices may share a Shelly on
#   different relays; menu Add Devices for Other Relays. Power and energy from
#   the relay's own meter in Indigo's native states (watt-minutes to kWh, the
#   Shelly's restart-to-zero counter carried over, Energy Reset honoured). A
#   model and relay not proven here logs one line asking for a report.
# v1.7.1 (03-12-2026): Send Status Request on a UNI (and any other device) is
#   handled by actionControlUniversal, which did not exist.
# v1.7.0 (27-09-2026): A DEAD SHELLY KEEPS ITS ERROR STATE. Indigo's state writes
# clear a device's error unless passed clearErrorState=False. A push, or the
# reply to a command, wiped "unreachable" while the failure count stood past the
# point where it is set, so a failed read-back left a dead device looking healthy
# for good - and Device Health Monitor 2.11.0 reports a dead Gen 1 from exactly
# that error. Every state write now leaves the error alone; only _note_recovery
# (a good poll) and Accept Replaced Shellys clear it.
# * A wrong device that stops answering and comes back shows "wrong device"
#   again; it used to stay labelled "unreachable".
#
# v1.6.1 (27-09-2026): INDEPENDENT REVIEW OF 1.6.0 - fourteen fixes.
# * A new address in the device dialog forgets the stored MAC, two devices of
#   one kind cannot share an address, and the MAC search never moves a device
#   onto another device's address (a copied device used to go back to the
#   original's Shelly and control it).
# * Last Switched By is only written when the relay moves; an http change is
#   Indigo's when Indigo sent a command after the previous reading, and
#   Indigo's own commands record Indigo as they switch (_write_own_switch).
# * Accept Replaced Shellys menu item: a swapped unit was locked out for good.
# * Push settings apply at once (listener restarted, devices re-pointed);
#   switching push off removes our URLs and keeps everyone else's.
# * A switched-off action slot holding someone else's URLs is left alone; a
#   full slot says what it dropped.
# * A push that lands while a poll is out beats the poll's older reading.
# * A disabled or wrong device takes no push; stopping a device forgets a
#   pending one; push set-up confirms the MAC at /shelly before writing.
# * The MAC is recorded at INFO; counters and the search throttle are locked;
#   the search re-reads the device before writing and uses daemon threads.
#
# v1.6.0 (27-09-2026): FULL REVIEW, the features.
# * PUSH: each relay's out_on_url / out_off_url action (index 0) is pointed at a
#   plugin listener (port 8179, path /shellyG1), keeping every URL that is not
#   ours (merge_action_urls). A push must come from the device's own address;
#   it sets onOffState at once and reads the relay back for who switched it.
#   Re-checked every six hours. Pref push_enabled / indigo_server_ip (secrets
#   first) / push_port.
# * IDENTITY BY MAC: /status carries the MAC, so every poll checks it. Learned
#   when missing; on a mismatch nothing is written, no command is sent, one
#   warning, and the /24 is searched for the MAC (/shelly, throttled hourly,
#   never for an Often Unpowered device that is merely away).
# * lastChangedBy state + Switched Outside Indigo trigger from relays[0].source;
#   an http change within 10 s of our command, or a timer-off inside our pulse,
#   is Indigo.
# * Pulse Relay takes its length from the action (default 2 s for older steps).
#
# v1.5.3 (27-09-2026): FULL REVIEW, the bug fixes.
# * runConcurrentThread guards every device and every tick; one unexpected error
#   used to end all polling until a restart.
# * deviceStartComm polls in a thread: an absent device held up start-up for
#   over ten seconds.
# * Send Status Request now works on a relay (RequestStatus was ignored).
# * Pulse Relay re-reads the relay when the timer ends, so Indigo shows it off
#   again at once instead of up to 30 seconds later; a deleted device is handled.
# * validateDeviceConfigUi requires a real IPv4 address; the no-address warning
#   is said once, not every 30 seconds.
# * Three polls in a row before a device is called down (and marked with an
#   error state); a single missed poll raised a WARNING before.
# * on/off narration goes to the plugin's own log unless the new setting puts it
#   in the event log; a pulse keeps its event-log line.
# * lastUpdate carries the date.
#
# v1.5.2 (23-09-2026): ONE HISTORY ROW PER READING. _update_adc wrote the voltage
# and lastUpdate as two separate state updates every 30 s, so SQL Logger stored
# two rows per poll -- one of them lastUpdate alone (the Qashqai Battery Monitor
# reached 714,000 rows in five months). The three ADC states now go in one
# updateStatesOnServer call, and deviceStartComm adds lastUpdate to the device's
# `sqlLoggerIgnoreStates` shared prop (merged into the user's own list, never
# narrowing "*"). The voltage history is unchanged.
#
# v1.5.1 (11-09-2026): GITHUBINFO. The bundle now carries the standard GitHub record
# (GithubInfo: GithubUser/GithubRepo), as the Indigo Domotics and community plugins do.
# No behaviour change.
#
# v1.5.0 (15-08-2026): new per-device "Often Unpowered" setting. A car that has
# driven off, or an appliance plug switched off at the wall, is unreachable as
# its NORMAL state — but every failed poll logged a WARNING, so the Qashqai's
# UNI produced amber lines every time the car left the drive.
# Tick the box and those are reported at INFO instead.
# * A per-device SETTING, not a list of device names in the code. A hardcoded
#   exemption rots: the device it names can die for real with nobody hearing,
#   and it silently covers any future device that happens to match.
# * Quietening is NOT hiding. The failure is still counted, the line still
#   appears, and setErrorStateOnServer("unreachable") still runs — so the
#   device still shows red in the device list and DeviceHealthMonitor still
#   sees it. A thing allowed to go silent is a thing whose death nobody
#   notices.
#
# v1.4.3 (08-08-2026): REQUIRED Info.plist KEY. `CFBundleURLTypes` was PRESENT but
# EMPTY, so the plugin shipped without the support URL that becomes its
# "About" menu item — one of the SIX keys the official Developer's Guide lists as
# required. An empty array satisfies "key exists" while giving users nowhere to go,
# which is why an earlier sweep that only looked for a MISSING key passed it. Found
# by an estate check auditing the VALUE rather than the key's presence.
# No plugin logic changed.
#
# v1.4.2 (21-07-2026): shared plugin_utils.py refreshed to v1.3 — the
# estate-wide propagation of the four Appliance Monitor deep-review fixes.
# * install_timestamp_filter() is idempotent — a second call used to stack a
#   second filter, so every log line came out with two timestamps.
# * `import indigo` is soft, so the module imports outside the Indigo host and
#   can be exercised by offline tests.
# * A malformed log call keeps its arguments in the log instead of dropping
#   them, so a %-placeholder mismatch is visible.
# * New shared as_bool() — a pref re-serialised as the string "false" is
#   truthy, which is exactly the wrong answer.
#
# v1.4.1 (21-07-2026): LOG-LEVEL FIX. indigo.server.log(level=...) wants a Python
# logging INT — a STRING is silently ignored and the line logs as plain Info.
# The log() helper passed its level name straight through, so every WARNING and
# ERROR raised through it had been appearing as an ordinary Info line. Added
# _lvl() to map the name to a real level. Estate-wide sweep (38 files).
#
# v1.3 (29-05-2026): Resilience — one quick retry before a device is declared
# unreachable, and reachability failures are logged once on the way down plus
# once on recovery (with an occasional heartbeat) instead of on every poll, so
# a flaky Shelly Gen 1 / ESP8266 can no longer flood the event log. Device
# error state is cleared automatically on recovery.
# v1.1 (23-05-2026): Millisecond timestamp [HH:MM:SS.mmm] prefix on every
# log line via plugin_utils.install_timestamp_filter() — matches Device
# Activity Monitor convention. New "Toggle Timestamps in Log" menu item.

import indigo
import os as _os
import sys as _sys
import base64
import http.server
import json
import re
import socketserver
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime

_sys.path.insert(0, _os.getcwd())
try:
    from plugin_utils import log_startup_banner
except ImportError:
    log_startup_banner = None
try:
    from plugin_utils import install_timestamp_filter
except ImportError:
    install_timestamp_filter = None
try:
    from plugin_utils import as_bool
except ImportError:
    def as_bool(value, default=False):
        if isinstance(value, bool):
            return value
        if value is None or value == "":
            return default
        return str(value).strip().lower() in ("true", "1", "yes", "on", "t")

# Secrets first, the plugin's Configure dialog as the fallback (estate rule).
_sys.path.insert(0, "/Library/Application Support/Perceptive Automation")
try:
    from IndigoSecrets import INDIGO_SERVER_IP as _SECRETS_INDIGO_IP
except ImportError:
    _SECRETS_INDIGO_IP = ""
# v1.9.0: a Gen 1 Shelly's login, per key so one missing key never blanks the
# others. Its own keys, not ShellyDirect's SHELLY_USERNAME and SHELLY_PASSWORD:
# a Gen 2 login must never be sent in plain Basic to a Gen 1 address.
try:
    from IndigoSecrets import SHELLY_GEN1_USERNAME as _SECRETS_SHELLY_USER
except ImportError:
    _SECRETS_SHELLY_USER = ""
try:
    from IndigoSecrets import SHELLY_GEN1_PASSWORD as _SECRETS_SHELLY_PASSWORD
except ImportError:
    _SECRETS_SHELLY_PASSWORD = ""
try:
    from IndigoSecrets import SHELLY_DISCOVERY_SUBNETS as _SECRETS_SUBNETS
except ImportError:
    _SECRETS_SUBNETS = ""

PLUGIN_ID   = "com.clives.indigoplugin.shellyg1"
POLL_SECS   = 30
HTTP_TIMEOUT = 5
RETRY_DELAY  = 0.5        # seconds before the single retry on a failed GET
FAIL_REMIND_EVERY = 60    # re-log a still-down device every Nth consecutive fail
FAIL_WARN_AFTER   = 3     # v1.5.3: consecutive failed polls before a device is called down
PULSE_REPOLL_SECS = 1.0   # v1.5.3: re-read a pulsed relay this long after its timer ends
PULSE_DEFAULT_SECS = 2    # v1.6.0: the pulse length when an action does not say

# ── v1.6.0: push from the device ────────────────────────────────────────────
# A Gen 1 Shelly calls a URL when its relay switches (the "actions" in its own
# settings). The plugin listens for those calls, so a change made at the wall or
# in the Shelly app reaches Indigo at once instead of on the next 30-second poll.
PUSH_PORT_DEFAULT = 8179  # ShellyDirect (Gen 2+) listens on 8178
PUSH_PATH         = "/shellyG1"
PUSH_EVENTS       = ("out_on_url", "out_off_url")
# v1.9.0: a relay's input can also report presses, through the Shelly's own
# action URLs of these names (Shelly's Gen 1 docs: Shelly 1/1PM, 2.5, i3).
# btn_on_url and btn_off_url are the switch itself, which out_on_url and
# out_off_url already cover. The value is the `ev` the pushed address carries.
PRESS_ACTIONS     = {
    "shortpush_url":          "short",
    "longpush_url":           "long",
    "double_shortpush_url":   "double",
    "triple_shortpush_url":   "triple",
    "shortpush_longpush_url": "short_long",
    "longpush_shortpush_url": "long_short",
}
PRESS_KINDS       = {
    "short":      "a short press",
    "long":       "a long press",
    "double":     "a double press",
    "triple":     "a triple press",
    "short_long": "a short press then a long one",
    "long_short": "a long press then a short one",
}
ALL_PUSH_ACTIONS  = PUSH_EVENTS + tuple(PRESS_ACTIONS)
PUSH_MAX_URLS     = 5     # a Gen 1 action holds at most five URLs
PUSH_CHECK_SECS   = 6 * 3600
COMMAND_WINDOW    = 10    # an http-sourced change this soon after our command was ours

# ── v1.6.0: identity by MAC ──────────────────────────────────────────────────
RELOCATE_EVERY    = 3600  # at most one address search per device per hour
SCAN_TIMEOUT      = 0.6
SCAN_WORKERS      = 32

_SOURCE_LABELS = {
    "input":    "the switch wired to the device",
    "timer":    "the device's own timer",
    "init":     "the device starting up",
    "cloud":    "the Shelly app",
    "schedule": "a schedule on the device",
    "mqtt":     "another app on the network",
    "coiot":    "another app on the network",
    "ws_in":    "another app on the network",
}


def normalise_mac(value):
    """Bare upper-case hex, or "" if it is not a MAC."""
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", str(value or "")).upper()
    return cleaned if len(cleaned) == 12 else ""


def switch_source_label(source, ours_recently=False):
    """Who last changed a Gen 1 relay, in words. 'http' is Indigo when the
    plugin sent a command moments before, otherwise some other app; an unknown
    source is shown in quotes so a new one surfaces rather than vanishing."""
    src = str(source or "").strip().lower()
    if not src:
        return ""
    if src == "http":
        return "Indigo" if ours_recently else "another app on the network"
    return _SOURCE_LABELS.get(src, f'"{source}"')


def join_urls(urls):
    urls = [str(u) for u in urls]
    return urls[0] if len(urls) == 1 else ", ".join(urls[:-1]) + " and " + urls[-1]


def plugin_push_url(url):
    return PUSH_PATH + "?" in str(url or "")


def merge_action_urls(existing, wanted):
    """The URL list for one action slot: every URL that is not ours kept as it
    is, our stale ones (another device id, an old address or port) dropped,
    and ours added once. None when nothing needs to change."""
    keep = [u for u in (existing or []) if not plugin_push_url(u)]
    ours = [u for u in (existing or []) if plugin_push_url(u)]
    if ours == [wanted]:
        return None
    urls = keep + [wanted]
    if len(urls) > PUSH_MAX_URLS:
        urls = keep[:PUSH_MAX_URLS - 1] + [wanted]
    return urls

# v1.5.2: states rewritten on every poll that carry no history worth keeping.
# SQL Logger reads the comma-separated `sqlLoggerIgnoreStates` shared prop.
SQL_LOGGER_CHURN_STATES = ("lastUpdate",)


import logging


_LOG_LEVELS = {
    "DEBUG":   logging.DEBUG,
    "INFO":    logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR":   logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


def _lvl(level):
    """Map a level NAME to a Python logging int.

    indigo.server.log(level=...) wants an int. A STRING is silently ignored
    and the line logs as plain Info, which hid every WARNING and ERROR raised
    through log() until this was corrected (21-07-2026).
    """
    if isinstance(level, int):
        return level
    return _LOG_LEVELS.get(str(level).upper(), logging.INFO)


def log(message, level="INFO"):
    indigo.server.log(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] {message}", level=_lvl(level))


def merge_sql_logger_ignore(existing, extra=SQL_LOGGER_CHURN_STATES):
    """Return the new sqlLoggerIgnoreStates value, or None when nothing changes.

    Keeps every entry the user already listed, in their order, and appends the
    missing churn states. "*" (ignore the whole device) is left as it is.
    """
    current = [t.strip() for t in str(existing or "").split(",") if t.strip()]
    if len(current) == 1 and current[0] == "*":
        return None
    have = {t.lower() for t in current}
    missing = [t for t in extra if t.lower() not in have]
    if not missing:
        return None
    return ", ".join(current + missing)


# ── v1.9.0: a password for protected Shellys ────────────────────────────────
# A Gen 1 Shelly with a login set wants HTTP Basic authentication on every
# request except /shelly, which is always open (Shelly's Gen 1 docs). One login
# serves every Shelly that needs one, and it goes only to an address that has
# said it needs one: /shelly said auth true, or a request got a 401.
_AUTH        = {"header": None}
AUTH_REFUSED = set()      # addresses that answered 401 to their last request
AUTH_HOSTS   = {}         # address -> True (wants a login) or False (/shelly said none)


def basic_auth_header(user, password):
    """The Authorization header for a login, or None when there is no password.
    A blank user name means "admin", the Shelly's own default."""
    if not password:
        return None
    raw = f"{user or 'admin'}:{password}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def set_credentials(user, password):
    _AUTH["header"] = basic_auth_header(str(user or "").strip(), str(password or ""))


def pick_credentials(secret_user, secret_password, prefs):
    """(user, password): IndigoSecrets first, the Configure dialog when it has no
    password. A pair is never mixed from the two places."""
    if secret_password:
        return str(secret_user or "").strip(), str(secret_password)
    return (str((prefs or {}).get("shelly_username", "") or "").strip(),
            str((prefs or {}).get("shelly_password", "") or ""))


def auth_refused(host):
    return host in AUTH_REFUSED


def _note_auth_flag(host, body):
    """Remember what a /shelly reply says about a login for this address."""
    try:
        flag = json.loads(body).get("auth")
    except (ValueError, AttributeError, TypeError):
        return
    if isinstance(flag, bool):
        AUTH_HOSTS[host] = flag


def _http_get(url, timeout=HTTP_TIMEOUT):
    """GET url, return response body string. Returns None on any failure.

    v1.9.0: carries the Shelly login only to an address that needs one (its
    /shelly reply said auth true, or it answered 401), and never to /shelly
    itself. A 401 from an address that has not been sent the login is retried
    once with it, unless /shelly said that address has no login. A 401 that
    follows the login is remembered so the caller can say why the Shelly is
    not answering."""
    parts = urllib.parse.urlparse(url)
    host = parts.hostname
    is_info = parts.path == "/shelly"
    for attempt in (0, 1):
        request = urllib.request.Request(url)
        header = _AUTH["header"]
        sent = bool(header and not is_info and host and AUTH_HOSTS.get(host) is True)
        if sent:
            request.add_header("Authorization", header)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                body = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            if exc.code == 401 and host and not is_info:
                if sent:
                    AUTH_REFUSED.add(host)
                elif header and attempt == 0 and AUTH_HOSTS.get(host) is not False:
                    AUTH_HOSTS[host] = True
                    continue
                else:
                    AUTH_REFUSED.add(host)
            return None
        except (OSError, UnicodeDecodeError):
            # OSError covers urllib.error.URLError, socket timeouts and connection
            # failures; UnicodeDecodeError covers a bad body. Real programming errors propagate.
            return None
        if host:
            if is_info:
                _note_auth_flag(host, body)
            else:
                AUTH_REFUSED.discard(host)
        return body
    return None


def _http_get_retry(url, timeout=HTTP_TIMEOUT):
    """GET with a single quick retry — absorbs a one-off dropped packet or a
    momentarily busy ESP8266 web server. Returns body string or None."""
    body = _http_get(url, timeout)
    if body is None:
        time.sleep(RETRY_DELAY)
        body = _http_get(url, timeout)
    return body


def scan_hosts(hosts, probe, workers=SCAN_WORKERS):
    """Run probe(host) over hosts on daemon threads; return the truthy results
    in host order. Daemon threads, unlike a ThreadPoolExecutor's, never hold up
    the plugin host's exit while a scan is running (v1.6.1)."""
    hosts = list(hosts)
    results = [None] * len(hosts)
    lock = threading.Lock()
    todo = iter(range(len(hosts)))

    def work():
        while True:
            with lock:
                i = next(todo, None)
            if i is None:
                return
            try:
                results[i] = probe(hosts[i])
            except Exception:
                results[i] = None

    threads = [threading.Thread(target=work, daemon=True) for _ in range(min(workers, len(hosts)))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return [r for r in results if r]


def action_query(name, urls, enabled=True, index=0, explicit_empty=False):
    """The query string for a Gen 1 /settings/actions write. The device only
    reads `urls[]` with literal brackets -- encoded as %5B%5D it answers as
    though it worked and changes nothing (measured on a Shelly 1, 1.14.0) --
    while each URL itself must be fully encoded. `index` is the relay the
    slot belongs to (v1.8.0): a two-relay Shelly keeps out_on_url index 0 and
    index 1 (Shelly's Gen 1 /settings/actions docs; read off this house's UNI).
    With `explicit_empty` and no URLs, it sends one empty `urls[]=`, the form
    that reads back as an empty list on a Shelly 1 (measured 1.14.0)."""
    parts = [f"index={int(index)}&name={urllib.parse.quote(name)}"
             f"&enabled={'true' if enabled else 'false'}"]
    parts += ["urls[]=" + urllib.parse.quote(u, safe="") for u in urls]
    if explicit_empty and not urls:
        parts.append("urls[]=")
    return "&".join(parts)


def saved_action_urls(reply, name, index=0):
    """The URLs the device reports for action `name` at `index` after a write."""
    try:
        data = json.loads(reply or "")
        slots = (data.get("actions") or {}).get(name) or []
        slot = next((a for a in slots if a.get("index", 0) == index), {})
        return list(slot.get("urls") or [])
    except (ValueError, AttributeError, TypeError):
        return []


# ── v1.8.0: every relay of a Shelly, and its meter ───────────────────────────

MAX_CHANNEL = 3                 # the Shelly 4Pro has four relays, numbered 0 to 3
WATT_MINUTES_PER_KWH = 60000    # Gen 1 counts energy in watt-minutes (Shelly's docs)
ENERGY_DROP_KWH = 0.001         # a fall bigger than this is the Shelly's counter restarting

# Shelly's own type codes (/shelly "type") for the Gen 1 models with relays.
MODEL_NAMES = {
    "SHSW-1":   "Shelly 1",
    "SHSW-PM":  "Shelly 1PM",
    "SHSW-L":   "Shelly 1L",
    "SHSW-21":  "Shelly 2",
    "SHSW-25":  "Shelly 2.5",
    "SHSW-44":  "Shelly 4Pro",
    "SHUNI-1":  "Shelly UNI",
    "SHPLG-1":  "Shelly Plug",
    "SHPLG2-1": "Shelly Plug",
    "SHPLG-S":  "Shelly Plug S",
    "SHPLG-U1": "Shelly Plug US",
    "SHEM":     "Shelly EM",
    "SHEM-3":   "Shelly 3EM",
}

# (type, relay) switched from Indigo on this house's own hardware: "Proven
# here". Everything else is "Built from the documents, not yet proven" and
# asks for a report when it is first seen. Relay 2 of the UNI is read here but
# has not been switched from Indigo, so it is not in the set.
# A push slot that keeps an old address at this many separate checks is left
# alone until the plugin restarts (v1.8.0).
STUCK_AFTER_REFUSALS = 2

PROVEN_RELAYS = {("SHSW-1", 0), ("SHUNI-1", 0)}


def relay_channel(props):
    """The relay a device drives, 0 to 3. Devices made before 1.8.0 have no
    setting and are relay 0, as they always were; anything unreadable is 0."""
    try:
        ch = int(str((props or {}).get("channel", 0) or 0).strip())
    except (TypeError, ValueError):
        return 0
    return ch if 0 <= ch <= MAX_CHANNEL else 0


def meter_for_channel(status, ch):
    """(watts, watt-minutes) for relay `ch` from a Gen 1 /status, or None.

    Only a real meter counts: one with a `total`. A Shelly 1 also reports a
    `meters` entry, but its power is a figure the user typed in and it has no
    total (measured on this house's Shelly 1, and Shelly's docs). A Shelly 2
    has one meter for both relays (Shelly's docs), so with fewer meters than
    relays no relay is given a reading that is not its own. A meter that fails
    its own self-check (`is_valid` false) gives nothing.
    """
    try:
        meters = status.get("meters") or []
        relays = status.get("relays") or []
        if not 0 <= ch < len(relays) or len(meters) < len(relays):
            return None
        meter = meters[ch]
        if not isinstance(meter, dict) or "total" not in meter or meter.get("is_valid") is False:
            return None
        return float(meter.get("power") or 0.0), float(meter["total"])
    except (AttributeError, TypeError, ValueError, IndexError):
        return None


def accumulate_energy(raw_kwh, base_kwh, prev_total):
    """Indigo's running total from the Shelly's counter: (total, new base or None).

    The Shelly's counter starts again from 0 when it restarts (Shelly's docs),
    so the total is a stored base plus the counter. When base plus counter
    falls below the last total, the Shelly has restarted: the last total
    becomes the new base and nothing counted so far is lost.
    """
    if prev_total is not None and base_kwh + raw_kwh < prev_total - ENERGY_DROP_KWH:
        return prev_total + raw_kwh, prev_total
    return base_kwh + raw_kwh, None


def push_url_dev_id(url):
    """The device id in one of our push URLs, or None."""
    if not plugin_push_url(url):
        return None
    try:
        query = urllib.parse.parse_qs(urllib.parse.urlparse(str(url)).query)
        return int(query.get("devId", [""])[0])
    except (ValueError, TypeError):
        return None


def is_press_url_of(url, dev_id):
    """True for one of this device's own button-press URLs (its devId and an
    ev that names a press kind), and for nothing else."""
    if push_url_dev_id(url) != dev_id:
        return False
    try:
        query = urllib.parse.parse_qs(urllib.parse.urlparse(str(url)).query)
    except ValueError:
        return False
    return query.get("ev", [""])[0] in PRESS_KINDS


def model_name(type_code):
    """A Gen 1 type code in words; an unknown one shown in quotes."""
    code = str(type_code or "").strip()
    return MODEL_NAMES.get(code, f'"{code}"' if code else "an unknown model")


def relay_channel_of(dev):
    return relay_channel(dev.pluginProps)


def number_in_words(n):
    words = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven",
             8: "eight", 9: "nine", 10: "ten"}
    return words.get(n, str(n))


def join_words(items):
    """`a`, `a and b`, `a, b and c`."""
    items = [str(i) for i in items]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def relays_in_words(count):
    """How many relays a Shelly has, as a person says it."""
    words = {0: "no relays", 1: "only one relay", 2: "two relays", 3: "three relays",
             4: "four relays"}
    return words.get(count, f"{count} relays")


def coerce_float(value, default):
    """A number from a prop or state, or `default` when it is not one."""
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


# ── v1.9.0: Shelly EM and 3EM meter channels ─────────────────────────────────

def emeter_for_channel(status, ch):
    """One EM or 3EM measuring channel from a Gen 1 /status, or None.

    Returns power (W), the energy used and returned in kWh, and whichever of
    voltage, reactive power, power factor and current the model reports (EM:
    reactive; 3EM: pf and current). Shelly's docs give these totals in watt
    hours (/emeter/{index}), unlike the relay meters' watt-minutes. A channel
    whose own self-check fails (`is_valid` false) gives nothing."""
    try:
        meters = status.get("emeters")
        if not isinstance(meters, list) or not 0 <= ch < len(meters):
            return None
        meter = meters[ch]
        if not isinstance(meter, dict) or "total" not in meter or meter.get("is_valid") is False:
            return None
        out = {"power": float(meter.get("power") or 0.0),
               "total_kwh": float(meter["total"]) / 1000.0,
               "returned_kwh": float(meter.get("total_returned") or 0.0) / 1000.0}
        for source, key in (("voltage", "voltage"), ("reactive", "reactive"),
                            ("pf", "pf"), ("current", "current")):
            if meter.get(source) is not None:
                out[key] = float(meter[source])
        return out
    except (AttributeError, TypeError, ValueError):
        return None


# ── v1.9.0: discovery ────────────────────────────────────────────────────────

MAX_SUBNETS = 4
# Relays per model, for a Shelly that will not say (a protected one with no
# password given). From Shelly's Gen 1 docs; a reply from the Shelly itself wins.
MODEL_RELAYS = {"SHSW-1": 1, "SHSW-PM": 1, "SHSW-L": 1, "SHSW-21": 2, "SHSW-25": 2,
                "SHSW-44": 4, "SHUNI-1": 2, "SHPLG-1": 1, "SHPLG2-1": 1, "SHPLG-S": 1,
                "SHPLG-U1": 1, "SHEM": 1, "SHEM-3": 1}
MODEL_EMETERS = {"SHEM": 2, "SHEM-3": 3}


def parse_subnets(text):
    """(good, bad) from a typed list such as "192.168.1, 10.0.1.0/24": each good
    one is the first three numbers. Commas, semicolons and spaces all separate."""
    good, bad = [], []
    for token in re.split(r"[,;\s]+", str(text or "").strip()):
        if not token:
            continue
        m = re.fullmatch(r"(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?:\.\d{1,3}(?:/\d{1,2})?)?", token)
        if m and all(int(g) <= 255 for g in m.groups()):
            prefix = ".".join(str(int(g)) for g in m.groups())
            if prefix not in good:
                good.append(prefix)
        else:
            bad.append(token)
    return good, bad


def gen1_info(body, ip):
    """What /shelly says about a Gen 1 Shelly, or None for anything else (a Gen 2
    device answers /shelly too, with a model and a generation and no type code)."""
    try:
        data = json.loads(body or "")
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    type_code = data.get("type")
    mac = normalise_mac(data.get("mac"))
    if not isinstance(type_code, str) or not type_code.startswith("SH") or not mac:
        return None
    return {"ip": ip, "type": type_code, "mac": mac,
            "auth": as_bool(data.get("auth")), "fw": str(data.get("fw") or "")}


def device_name_for(model, mac, kind, number, how_many):
    """A name for a device discovery makes: the model, the last six of the MAC
    (what the Shelly's own hostname ends in) and, where there is more than one
    of a kind, which."""
    base = f"{model} {mac[-6:]}"
    if kind == "relay":
        return base if how_many == 1 else f"{base} relay {number}"
    return f"{base} meter {number}"


class Plugin(indigo.PluginBase):

    def __init__(self, pluginId, pluginDisplayName, pluginVersion, pluginPrefs):
        super().__init__(pluginId, pluginDisplayName, pluginVersion, pluginPrefs)
        self.debug = pluginPrefs.get("showDebugInfo", False)
        self.timestamp_enabled = bool(pluginPrefs.get("timestampEnabled", True))
        # v1.5.3: routine on/off narration goes to this plugin's own log unless
        # the user asks for it in the shared event log (the estate rule).
        self.log_activity = bool(pluginPrefs.get("logActivityToEventLog", False))
        self._fail_state = {}   # {dev.id: consecutive poll-failure count} — log throttling
        self._no_ip_warned = set()   # device ids already told they have no address

        # v1.6.0
        self._load_push_prefs(pluginPrefs)
        self.push_server   = None
        # The start-up set-up is done per device in deviceStartComm; the first
        # periodic check waits its full interval, or the two run together.
        self._push_checked = time.time()
        self._push_lock    = threading.Lock()
        self._last_command = {}      # {dev.id: ts} of our last relay command
        self._pulse_until  = {}      # {dev.id: ts} a pulse's own timer-off is ours
        self._moved        = {}      # {dev.id: True} a push saw the relay change
        self._wrong_device = {}      # {dev.id: MAC found instead} commands and writes refused
        self._wrong_warned = set()
        self._relocate_at  = {}      # {dev.id: ts} last address search
        self.triggers      = []
        # v1.6.1
        self._state_lock   = threading.Lock()   # counters and throttles shared by threads
        self._last_read    = {}      # {dev.id: ts} a /status request last STARTED
        self._push_at      = {}      # {dev.id: ts} the last push arrived
        self._slot_warned  = set()   # (dev.id, slot) already told about
        # v1.8.0
        self._channel_warned = set() # dev.ids told their relay is not on the Shelly
        self._dev_locks    = {}      # {dev.id: RLock} one writer of a device's props and energy
        self._slot_refusals = {}     # {(dev.id, ip, relay, action, index): checks it refused}
        # v1.9.0
        self._auth_warned  = set()   # dev.ids told their Shelly wants a login
        self._protection_seen = set()  # dev.ids whose overpower flags have been read once
        self._emeter_warned = set()  # dev.ids told their meter channel is not on the Shelly
        self._load_credentials(pluginPrefs)

        if install_timestamp_filter:
            self._ts_filter = install_timestamp_filter(self, enabled=self.timestamp_enabled)
        else:
            self._ts_filter = None

        # Startup banner moved to showPluginInfo on demand (revised 25-May-2026 per Jay).

    # ── Lifecycle ─────────────────────────────────────────────────────

    def startup(self):
        self.logger.debug("startup()")
        if self.push_enabled:
            self._start_push_server()

    def shutdown(self):
        self.logger.debug("shutdown()")
        if self.push_server:
            try:
                self.push_server.shutdown()
                self.push_server.server_close()
            except Exception as exc:
                self.logger.debug(f"push listener shutdown: {exc}")

    # ── Triggers (v1.6.0) ─────────────────────────────────────────────

    def triggerStartProcessing(self, trigger):
        self.triggers.append(trigger)

    def triggerStopProcessing(self, trigger):
        self.triggers = [t for t in self.triggers if t.id != trigger.id]

    def _fire_trigger(self, type_id, dev_id, press=None):
        for trigger in list(self.triggers):
            if trigger.pluginTypeId != type_id:
                continue
            want = trigger.pluginProps.get("deviceId", "any")
            if want and want != "any" and want != str(dev_id):
                continue
            # v1.9.0: a Button Pressed trigger may name one kind of press.
            if press is not None:
                want_press = trigger.pluginProps.get("press", "any")
                if want_press and want_press != "any" and want_press != press:
                    continue
            try:
                indigo.trigger.execute(trigger)
            except Exception as exc:
                log(f"trigger {trigger.name} failed: {exc}", level="WARNING")

    def getRelayDevices(self, filter="", valuesDict=None, typeId="", targetId=0):
        result = [("any", "Any Relay")]
        for dev in sorted(indigo.devices.iter("self"), key=lambda d: d.name):
            if dev.deviceTypeId == "shellyRelay":
                result.append((str(dev.id), dev.name))
        return result

    def deviceStartComm(self, dev):
        self.logger.debug(f"deviceStartComm: {dev.name}")
        # v1.6.0: a device made before a state was added to Devices.xml does not
        # have it until its state list is refreshed; writes to it are dropped.
        dev.stateListOrDisplayStateIdChanged()
        self._keep_churn_out_of_sql_logger(dev)
        # v1.5.3: the first poll runs off the lifecycle thread. Done inline, a
        # device that does not answer (the Qashqai when the car is out) held up
        # plugin start-up for the full timeout and retry, over ten seconds.
        threading.Thread(target=self._safe_update, args=(dev.id, True), daemon=True).start()

    def _safe_update(self, dev_id, set_up_push=False):
        """Poll one device by id, never letting an error escape a thread."""
        try:
            dev = indigo.devices[dev_id]
            if dev.enabled:
                self._update_device(dev)
                if set_up_push:
                    self._note_model(indigo.devices[dev_id])
                    self._ensure_push(indigo.devices[dev_id])
        except Exception as exc:
            self.logger.debug(f"poll of device {dev_id} failed: {exc}")

    def _keep_churn_out_of_sql_logger(self, dev):
        """v1.5.2: see SQL_LOGGER_CHURN_STATES. Writes only when something is
        missing, so a restart re-checks every device without rewriting it."""
        try:
            shared = dev.sharedProps
            merged = merge_sql_logger_ignore(shared.get("sqlLoggerIgnoreStates", ""))
            if merged is None:
                return
            shared["sqlLoggerIgnoreStates"] = merged
            dev.replaceSharedPropsOnServer(shared)
            self.logger.debug(f"{dev.name}: SQL Logger now skips {merged}")
        except Exception as exc:
            log(f"{dev.name}: could not set the SQL Logger ignore list ({exc}); "
                f"history keeps a row for every poll", level="WARNING")

    def deviceStopComm(self, dev):
        self.logger.debug(f"deviceStopComm: {dev.name}")
        self._fail_state.pop(dev.id, None)
        # v1.6.1: a push seen while stopping must not fire a trigger when the
        # device is enabled again, possibly days later.
        self._moved.pop(dev.id, None)

    @staticmethod
    def didDeviceCommPropertyChange(oldDevice, newDevice):
        """Restart comm only when the Shelly's IP address or the relay changes.

        The HTTP poller targets `ip_address` and, from 1.8.0, `channel`;
        nothing else in pluginProps affects the connection (the MAC, model and
        energy settings the plugin writes itself must not restart the device).
        """
        return (oldDevice.pluginProps.get("ip_address") != newDevice.pluginProps.get("ip_address")
                or relay_channel(oldDevice.pluginProps) != relay_channel(newDevice.pluginProps))

    def runConcurrentThread(self):
        # v1.5.3: every device and every tick is guarded. Unguarded, one
        # unexpected error (an Indigo API hiccup, a device deleted mid-loop)
        # ended the loop, and with it all polling, until the plugin restarted.
        try:
            while True:
                try:
                    for dev in indigo.devices.iter("self"):
                        try:
                            if dev.enabled:
                                self._update_device(dev)
                        except self.StopThread:
                            raise
                        except Exception as exc:
                            log(f"{getattr(dev, 'name', '?')}: poll error: {exc}", level="WARNING")
                except self.StopThread:
                    raise
                except Exception as exc:
                    log(f"poll loop error: {exc}", level="WARNING")
                if self.push_enabled and (time.time() - self._push_checked) >= PUSH_CHECK_SECS:
                    self._push_checked = time.time()
                    threading.Thread(target=self._ensure_push_all, daemon=True).start()
                self.sleep(POLL_SECS)
        except self.StopThread:
            pass

    # ── Polling ───────────────────────────────────────────────────────

    def _update_device(self, dev):
        if dev.deviceTypeId == "shellyRelay":
            self._update_relay(dev)
        elif dev.deviceTypeId == "shellyUniADC":
            self._update_adc(dev)
        elif dev.deviceTypeId == "shellyEnergyMeter":
            self._update_emeter(dev)

    def _fetch_status(self, dev):
        """Fetch /status from the device (one retry). Returns parsed dict or None.

        Reachability failures are logged once on the way down and once on
        recovery — not on every poll — so a flaky device can't flood the log.
        The device's UI error state still tracks the live condition.
        """
        ip = dev.pluginProps.get("ip_address", "").strip()
        if not ip:
            # v1.5.3: once, not every 30 seconds for ever.
            if dev.id not in self._no_ip_warned:
                self._no_ip_warned.add(dev.id)
                log(f"{dev.name}: no IP address configured - open the device and enter one",
                    level="WARNING")
            return None
        self._no_ip_warned.discard(dev.id)
        body = _http_get_retry(f"http://{ip}/status")
        if body is None:
            if auth_refused(ip):
                self._warn_auth(dev, ip)
            self._note_failure(dev, ip)
            return None
        self._auth_warned.discard(dev.id)
        try:
            status = json.loads(body)
        except json.JSONDecodeError:
            log(f"{dev.name}: invalid JSON from {ip}", level="WARNING")
            return None
        if not isinstance(status, dict) or not self._identity_ok(dev, ip, status.get("mac")):
            return None
        self._note_recovery(dev)
        return status

    # ── Password (v1.9.0) ─────────────────────────────────────────────

    def _load_credentials(self, prefs):
        user, password = pick_credentials(_SECRETS_SHELLY_USER, _SECRETS_SHELLY_PASSWORD, prefs)
        set_credentials(user, password)

    def _warn_auth(self, dev, ip):
        """Once per device until it answers: the Shelly wants a login. Said
        apart from "not answering", because the fix is a setting, not a cable.
        The password itself is never written to the log."""
        if dev.id in self._auth_warned:
            return
        self._auth_warned.add(dev.id)
        if _AUTH["header"]:
            log(f"{dev.name}: the Shelly at {ip} did not accept the username and password "
                f"this plugin sent. Check them in Plugins -> Shelly Gen 1 -> Configure (or "
                f"SHELLY_GEN1_USERNAME and SHELLY_GEN1_PASSWORD in IndigoSecrets.py) against the login "
                f"set on the Shelly. One login is used for every Shelly.", level="WARNING")
        else:
            log(f"{dev.name}: the Shelly at {ip} asks for a username and password. Enter "
                f"them in Plugins -> Shelly Gen 1 -> Configure, or set SHELLY_GEN1_USERNAME and "
                f"SHELLY_GEN1_PASSWORD in IndigoSecrets.py.", level="WARNING")

    # ── Identity by MAC (v1.6.0) ──────────────────────────────────────

    def _identity_ok(self, dev, ip, reported_mac):
        """The box at this address must be the device we think it is.

        A Gen 1 Shelly puts its MAC in every /status, so the check costs
        nothing. A device with no MAC stored learns it here. On a mismatch
        nothing is written and no command is sent, one warning names both
        MACs, and the plugin looks for the device on the subnet. The same
        fault in ShellyDirect once cross-wrote two plugs' energy readings.
        """
        found  = normalise_mac(reported_mac)
        stored = normalise_mac(dev.pluginProps.get("mac_address", ""))
        if not found:
            return True                       # nothing to compare - trust the address
        if not stored:
            self._update_props(dev, {"mac_address": found})
            # v1.6.1: said at INFO - this is the moment identity is decided.
            log(f"{dev.name}: recorded {found} as this device's MAC address "
                f"(the Shelly at {ip})")
            return True
        if found == stored:
            if self._wrong_device.pop(dev.id, None):
                self._wrong_warned.discard(dev.id)
                log(f"{dev.name}: the right device is answering at {ip} again")
            return True
        self._wrong_device[dev.id] = found
        # v1.7.0: re-asserted whenever it is not already showing. A wrong box
        # that went quiet became "unreachable", and when it answered again the
        # label stayed "unreachable" because this was only set with the warning.
        if getattr(dev, "errorState", "") != "wrong device":
            dev.setErrorStateOnServer("wrong device")
        if dev.id not in self._wrong_warned:
            self._wrong_warned.add(dev.id)
            log(f"{dev.name}: {ip} is answering as {found}, not {stored}. Nothing is recorded "
                f"and no command is sent until the device is found again; looking for it "
                f"on the network. If you replaced this Shelly, use Plugins -> Shelly Gen 1 "
                f"-> Accept Replaced Shellys.", level="WARNING")
        threading.Thread(target=self._relocate, args=(dev.id,), daemon=True).start()
        return False

    def _relocate(self, dev_id):
        """Look for a device by MAC on its own /24. Throttled to once an hour
        per device; a device marked Often Unpowered is only searched for when
        another box has taken its address, never just for being away."""
        try:
            dev = indigo.devices[dev_id]
        except KeyError:
            return
        now = time.time()
        with self._state_lock:                  # v1.6.1: one search at a time
            if now - self._relocate_at.get(dev_id, 0) < RELOCATE_EVERY:
                return
            self._relocate_at[dev_id] = now
        mac = normalise_mac(dev.pluginProps.get("mac_address", ""))
        ip  = dev.pluginProps.get("ip_address", "").strip()
        parts = ip.split(".")
        if not mac or len(parts) != 4:
            return
        subnet = ".".join(parts[:3])

        def probe(host):
            body = _http_get(f"http://{host}/shelly", timeout=SCAN_TIMEOUT)
            if not body:
                return None
            try:
                return host if normalise_mac(json.loads(body).get("mac")) == mac else None
            except (ValueError, AttributeError):
                return None

        hits = scan_hosts([f"{subnet}.{i}" for i in range(1, 255)], probe)
        if not hits or hits[0] == ip:
            return
        # v1.6.1: never onto an address another device of this plugin owns. A
        # duplicated device carries its original's MAC, and moving it there put
        # two Indigo devices on one relay. v1.8.0: another relay (or the
        # voltage input) of the SAME Shelly is not an owner - when a two-relay
        # Shelly changes address, its second device must be able to follow.
        owner = self._address_conflict(hits[0], dev, mac)
        if owner:
            log(f"{dev.name}: its MAC {mac} answers at {hits[0]}, which is \"{owner}\"'s "
                f"address, so it was not moved. If this device is a copy of that one, open "
                f"it and give it its own address.", level="WARNING")
            return
        try:
            dev = indigo.devices[dev_id]            # v1.6.1: fresh, after a ~5 s scan
        except KeyError:
            return
        self._update_props(dev, {"ip_address": hits[0]})   # the address change restarts the device
        log(f"{dev.name}: found at {hits[0]} by its MAC {mac} (was {ip}) - address updated")

    def _address_owner(self, ip, not_id, type_id=None, channel=None):
        """Name of another device of this plugin at this address, or "".
        With `channel` (v1.8.0), only a relay device on that same relay counts:
        two devices may share a Shelly as long as they drive different relays."""
        for other in indigo.devices.iter("self"):
            if other.id == not_id:
                continue
            if type_id and other.deviceTypeId != type_id:
                continue
            if channel is not None and relay_channel(other.pluginProps) != channel:
                continue
            if other.pluginProps.get("ip_address", "").strip() == ip:
                return other.name
        return ""

    @staticmethod
    def _slot(dev):
        """What a device is on its Shelly: the kind of device and, for a relay,
        which relay. Two devices with the same slot on one Shelly are copies."""
        ch = (relay_channel(dev.pluginProps)
              if dev.deviceTypeId in ("shellyRelay", "shellyEnergyMeter") else 0)
        return dev.deviceTypeId, ch

    def _address_conflict(self, ip, dev, mac):
        """Name of a device that stops `dev` moving to `ip`, or "" (v1.8.0).
        A device of another Shelly there is a conflict, and so is a copy of
        this one (same MAC, same slot). Another relay of the same Shelly is not."""
        for other in indigo.devices.iter("self"):
            if other.id == dev.id or other.pluginProps.get("ip_address", "").strip() != ip:
                continue
            if (normalise_mac(other.pluginProps.get("mac_address", "")) == mac
                    and self._slot(other) != self._slot(dev)):
                continue
            return other.name
        return ""

    @staticmethod
    def _expected_absent(dev):
        """True when the user has said this device is often away or unpowered.

        A per-device setting, deliberately, rather than a list of names in the
        code. A hardcoded exemption rots: the device it names can die for real
        and nobody hears, and it silently covers any future device that happens
        to match. This way the user states the fact about their own kit, and
        the plugin reports what it sees at a level that matches.
        """
        return bool(dev.pluginProps.get("expected_absent", False))

    def _note_failure(self, dev, ip):
        """Count a consecutive poll failure; log only the first and then every
        FAIL_REMIND_EVERY-th, to keep the log readable during an outage.

        For a device marked as often unpowered — a car that has driven off, an
        appliance plug switched off at the wall — not answering is the NORMAL
        state, so it is reported at INFO instead. What it is NOT is silent:
        the failure is still counted, the device still carries its unreachable
        error state, and the line still appears. Quietening the log must never
        become hiding the device, because a thing that is allowed to go quiet
        is a thing whose death nobody notices.
        """
        with self._state_lock:                  # v1.6.1: polls run on several threads
            fails = self._fail_state.get(dev.id, 0) + 1
            self._fail_state[dev.id] = fails
        level = "INFO" if self._expected_absent(dev) else "WARNING"
        # v1.5.3: FAIL_WARN_AFTER polls in a row (about 1.5 minutes) before the
        # device is called down. A single missed poll had raised a WARNING: the
        # garage light produced five in 25 minutes on 19-09-2026, each answering
        # again 30 seconds later. The error state waits for the same threshold.
        if fails < FAIL_WARN_AFTER:
            self.logger.debug(f"{dev.name}: no response from {ip} (poll {fails}, retrying)")
        elif fails == FAIL_WARN_AFTER:
            dev.setErrorStateOnServer("unreachable")
            # v1.6.0: a device that is NOT often away may simply have a new
            # address. Look for it by MAC (throttled, and never for a car).
            if not self._expected_absent(dev) and dev.pluginProps.get("mac_address"):
                threading.Thread(target=self._relocate, args=(dev.id,), daemon=True).start()
            log(f"{dev.name}: no response from {ip} for {fails} polls in a row — "
                f"suppressing repeats until it recovers", level=level)
        elif fails % FAIL_REMIND_EVERY == 0:
            log(f"{dev.name}: still no response from {ip} ({fails} consecutive failed polls)",
                level=level)

    def _note_recovery(self, dev):
        """Log recovery and clear the error state if the device had been failing.
        A recovery is only announced when the loss was (v1.5.3).

        v1.7.0: the ONLY place a routine fault ("unreachable", "wrong device")
        is cleared - every state write passes clearErrorState=False. Indigo's
        writes clear a device's error by default, so a push or a command reply
        used to wipe it, and Device Health Monitor, which reads the error
        state, could miss a dead Shelly."""
        fails = self._fail_state.get(dev.id, 0)
        if fails >= FAIL_WARN_AFTER:
            log(f"{dev.name}: responding again after {fails} failed poll(s)", level="INFO")
        elif fails:
            self.logger.debug(f"{dev.name}: answered again after {fails} missed poll(s)")
        self._fail_state[dev.id] = 0
        if dev.errorState:
            dev.setErrorStateOnServer("")

    def _update_relay(self, dev):
        started = time.time()
        prev_read = self._last_read.get(dev.id, 0)
        self._last_read[dev.id] = started
        status = self._fetch_status(dev)
        if status is None:
            return
        ch = relay_channel(dev.pluginProps)
        relays = status.get("relays")
        if isinstance(relays, list) and not 0 <= ch < len(relays):
            self._warn_no_such_relay(dev, ch, len(relays))
            return
        if relays is None and "rollers" in status:
            self._warn_no_such_relay(dev, ch, 0, roller=True)
            return
        try:
            relay = relays[ch]
            is_on = bool(relay["ison"])
        except (KeyError, IndexError, TypeError):
            log(f"{dev.name}: unexpected relay status format", level="WARNING")
            return
        self._channel_warned.discard(dev.id)
        # v1.6.1: a push that arrived while this request was out is newer than
        # this reading. Writing the reading would flip the state back, and the
        # push's own read-back follows anyway.
        if self._push_at.get(dev.id, 0) > started:
            return
        after = []
        try:
            with self._dev_lock(dev.id):
                self._write_relay_reading(dev.id, relay, is_on, prev_read, status, ch, after)
        finally:
            # Outside the lock: a trigger waits for Indigo's engine (under Woad,
            # with no limit), and a state-list refresh may wait for the main
            # thread. In `finally`, so a failed state write does not lose the
            # refresh for props already saved; each job alone, so one that
            # fails does not stop the rest.
            for job in after:
                try:
                    job()
                except Exception as exc:
                    log(f"{dev.name}: a follow-up to its reading failed: {exc}",
                        level="WARNING")

    def _write_relay_reading(self, dev_id, relay, is_on, prev_read, status, ch, after):
        """The second half of _update_relay, under the device's lock: an Energy
        Reset cannot land between reading the total and writing it. Anything
        that waits on Indigo goes into `after`, run once the lock is free."""
        dev = indigo.devices[dev_id]                 # current states, not the loop's copy
        prev   = dev.states.get("onOffState")
        moved  = self._moved.pop(dev.id, False) or (prev is not None and bool(prev) != is_on)
        now    = time.time()
        source = str(relay.get("source", "") or "").lower()
        # v1.6.1: a change is Indigo's when Indigo sent a command after the
        # previous reading (not merely within ten seconds - a command whose
        # reply was lost would otherwise count as someone else's), or it is
        # the timer ending Indigo's own pulse.
        ours = ((source == "http" and self._last_command.get(dev.id, 0) >= prev_read)
                or (source == "timer" and now < self._pulse_until.get(dev.id, 0)))
        who = "Indigo" if ours else switch_source_label(source)
        kv = [{"key": "onOffState", "value": is_on}]
        # v1.6.1: only when the relay MOVED (or nothing is recorded yet). A poll
        # of an unmoved relay re-derived the answer from a source that no longer
        # described anything recent, so "Indigo" turned into "another app"
        # thirty seconds after every Indigo command.
        if who and (moved or not dev.states.get("lastChangedBy")) \
                and who != dev.states.get("lastChangedBy"):
            kv.append({"key": "lastChangedBy", "value": who})
        # v1.8.0: power and energy, in the same call so SQL Logger keeps one row.
        kv += self._meter_states(dev, status, ch, after)
        # v1.9.0: the Shelly's overpower and overtemperature flags.
        kv += self._protection_states(dev, relay, status, after)
        # v1.7.0: never clears the error state; only _note_recovery does.
        dev.updateStatesOnServer(kv, clearErrorState=False)
        if moved and who and who != "Indigo":
            name = dev.name
            after.append(lambda: self._log_activity(
                f'"{name}" turned {"on" if is_on else "off"} by {who}'))
            after.append(lambda: self._fire_trigger("switchedOutsideIndigo", dev_id))
        if self.debug:
            log(f"{dev.name}: {'ON' if is_on else 'OFF'}")

    def _protection_states(self, dev, relay, status, after):
        """The overpower and overtemperature flags as state writes, and a trigger
        and a WARNING when one goes from clear to set.

        Read from the relay and, for overtemperature, the device (Shelly's docs:
        the 2.5 carries it on each relay, the 1PM at the top of /status). Only a
        flag the Shelly reports is written. The first reading after the plugin
        starts only records: a flag still set from before is not a new trip."""
        flags = {}
        if "overpower" in relay:
            flags["overpower"] = bool(relay["overpower"])
        if "overtemperature" in relay:
            flags["overtemperature"] = bool(relay["overtemperature"])
        elif "overtemperature" in status:
            flags["overtemperature"] = bool(status["overtemperature"])
        if not flags:
            return []
        seen = dev.id in self._protection_seen
        self._protection_seen.add(dev.id)
        tripped = [name for name in ("overpower", "overtemperature")
                   if flags.get(name) and seen and not as_bool(dev.states.get(name))]
        if tripped:
            words = {"overpower": "an overpower condition, which means whatever it switches "
                                  "drew more power than the Shelly allows",
                     "overtemperature": "overtemperature, which means the Shelly itself has "
                                        "overheated"}
            name, dev_id = dev.name, dev.id
            text = join_words([words[t] for t in tripped])
            after.append(lambda: log(f'"{name}" has reported {text}.', level="WARNING"))
            after.append(lambda: self._fire_trigger("protectionTripped", dev_id))
        return [{"key": k, "value": v} for k, v in flags.items()]

    def _log_activity(self, message):
        """Routine narration: this plugin's own log, or the event log on request.
        Faults never come through here."""
        if self.log_activity:
            self.logger.info(message)
        else:
            self.logger.debug(message)

    # ── Relays and meters (v1.8.0) ────────────────────────────────────

    def _warn_no_such_relay(self, dev, ch, count, roller=False):
        """Once per device until it reads right: the relay it is set to is not
        there. Said once, because it is a setting to correct, not news."""
        if dev.id in self._channel_warned:
            return
        self._channel_warned.add(dev.id)
        ip = dev.pluginProps.get("ip_address", "").strip()
        if roller:
            log(f"{dev.name}: the Shelly at {ip} is set up to drive a roller blind, not "
                f"separate relays, so relay {ch + 1} cannot be switched. Change it to relay "
                f"mode in the Shelly's own settings, or remove this device.", level="WARNING")
        else:
            log(f"{dev.name}: it is set to relay {ch + 1}, but the Shelly at {ip} has "
                f"{relays_in_words(count)}. Open the device and choose another relay.",
                level="WARNING")

    def _dev_lock(self, dev_id):
        """The one lock for a device's props and energy figures (v1.8.0). The
        poll, the start-up model check, an Energy Reset and a MAC or address
        update each read the props and write them back; two at once lost the
        other's change, and a reset between a poll's read and its write had its
        nought overwritten by the old total. Re-entrant: the meter code takes
        it and then saves props through _update_props."""
        with self._state_lock:
            lock = self._dev_locks.get(dev_id)
            if lock is None:
                lock = self._dev_locks[dev_id] = threading.RLock()
            return lock

    def _update_props(self, dev, changes):
        """Apply `changes` to the device's props as they are NOW, under its lock."""
        with self._dev_lock(dev.id):
            try:
                fresh = indigo.devices[dev.id]
            except KeyError:
                fresh = dev
            props = dict(fresh.pluginProps)
            props.update(changes)
            fresh.replacePluginPropsOnServer(props)
            return props

    def _meter_states(self, dev, status, ch, after):
        """The power and energy states for this relay's own meter, or [].
        The caller holds the device's lock and passes the device as it is now;
        what must wait for the lock to be free goes into `after`."""
        reading = meter_for_channel(status, ch)
        if reading is None:
            return []
        watts, watt_minutes = reading
        return self._native_energy_states(dev, watts, watt_minutes / WATT_MINUTES_PER_KWH, after)

    def _native_energy_states(self, dev, watts, counter_kwh, after):
        """Indigo's native power and energy states from a reading: watts, and
        the Shelly's own energy counter in kWh (which starts again from nought
        when the Shelly restarts, so the total is carried here). Used for relay
        meters and for EM and 3EM channels alike."""
        props = dev.pluginProps
        if not as_bool(props.get("SupportsEnergyMeter")):
            # Indigo adds the two native states as these props change; the
            # next reading fills them in. Writing now would be refused.
            self._enable_metering(dev)
            after.append(lambda: self._refresh_state_list(dev))
            return []
        kv = []
        if "curEnergyLevel" in dev.states:
            kv.append({"key": "curEnergyLevel", "value": round(watts, 1),
                       "uiValue": f"{watts:.1f} W"})
        if "accumEnergyTotal" in dev.states:
            fresh = as_bool(props.get("energy_restart"))
            base  = 0.0 if fresh else coerce_float(props.get("energy_base_kwh"), 0.0)
            prev  = None if fresh else coerce_float(dev.states.get("accumEnergyTotal"), None)
            total, new_base = accumulate_energy(counter_kwh, base, prev)
            if new_base is not None:
                self._log_activity(f'"{dev.name}": the Shelly restarted and its energy count '
                                   f'began again from nought; the total carries on from '
                                   f'{prev:.3f} kWh')
            if fresh or new_base is not None:
                self._save_energy_base(dev, base if new_base is None else new_base)
            kv.append({"key": "accumEnergyTotal", "value": round(total, 3),
                       "uiValue": f"{total:.3f} kWh"})
        return kv

    # ── Shelly EM and 3EM meter channels (v1.9.0) ─────────────────────

    def _update_emeter(self, dev):
        status = self._fetch_status(dev)
        if status is None:
            return
        ch = relay_channel(dev.pluginProps)
        reading = emeter_for_channel(status, ch)
        if reading is None:
            self._warn_no_such_emeter(dev, ch, status)
            return
        self._emeter_warned.discard(dev.id)
        after = []
        try:
            with self._dev_lock(dev.id):
                self._write_emeter_reading(dev.id, reading, after)
        finally:
            for job in after:
                try:
                    job()
                except Exception as exc:
                    log(f"{dev.name}: a follow-up to its reading failed: {exc}", level="WARNING")

    def _warn_no_such_emeter(self, dev, ch, status):
        """Said once: the channel is not on the Shelly. A channel that is there
        but reads as not valid (an unwired 3EM phase) is not a fault to report."""
        meters = status.get("emeters")
        count = len(meters) if isinstance(meters, list) else 0
        if ch < count:
            self.logger.debug(f"{dev.name}: meter channel {ch + 1} reports no valid reading")
            return
        if dev.id in self._emeter_warned:
            return
        self._emeter_warned.add(dev.id)
        ip = dev.pluginProps.get("ip_address", "").strip()
        has = (f"{number_in_words(count)} meter channel" + ("" if count == 1 else "s")
               if count else "no meter channels")
        log(f"{dev.name}: it is set to meter channel {ch + 1}, but the Shelly at {ip} has "
            f"{has}. Open the device and choose another channel, or remove it.",
            level="WARNING")

    def _write_emeter_reading(self, dev_id, reading, after):
        dev = indigo.devices[dev_id]
        watts = reading["power"]
        volts = reading.get("voltage")
        kv = []
        if volts is not None:
            kv.append({"key": "voltage", "value": volts, "uiValue": f"{volts:.1f} V"})
        if "reactive" in reading:
            kv.append({"key": "reactivePower", "value": reading["reactive"],
                       "uiValue": f"{reading['reactive']:.1f} var"})
        if "current" in reading:
            kv.append({"key": "current", "value": reading["current"],
                       "uiValue": f"{reading['current']:.2f} A"})
        if "pf" in reading:
            kv.append({"key": "powerFactor", "value": reading["pf"],
                       "uiValue": f"{reading['pf']:.2f}"})
        kv.append({"key": "energyReturnedKwh", "value": round(reading["returned_kwh"], 3),
                   "uiValue": f"{reading['returned_kwh']:.3f} kWh"})
        kv.append({"key": "summary", "value": (f"{watts:.0f} W at {volts:.0f} V"
                                               if volts is not None else f"{watts:.0f} W")})
        kv += self._native_energy_states(dev, watts, reading["total_kwh"], after)
        dev.updateStatesOnServer(kv, clearErrorState=False)
        if self.debug:
            log(f"{dev.name}: {watts:.1f} W")

    def _enable_metering(self, dev):
        """Switch on Indigo's own power and energy display for a metered relay."""
        # SupportsEnergyMeterCurPower is the name proven live on this house
        # (Zigbee2MQTT Bridge's plugs); SupportsPowerMeter is the one Indigo's
        # documents and SDK example give. Both are set.
        changes = {key: True for key in ("SupportsEnergyMeter", "SupportsEnergyMeterCurPower",
                                         "SupportsPowerMeter")}
        changes["energy_restart"] = True
        self._update_props(dev, changes)

    def _refresh_state_list(self, dev):
        """Have Indigo add the two native states. Never under the device's
        lock: Indigo may answer the plugin's getDeviceStateList on its main
        thread, which could be waiting for that lock."""
        try:
            indigo.devices[dev.id].stateListOrDisplayStateIdChanged()
        except Exception as exc:
            self.logger.debug(f"{dev.name}: state list refresh: {exc}")
        log(f"{dev.name}: this Shelly measures power, so the device now shows the watts it "
            f"is drawing and the energy it has used")

    def _save_energy_base(self, dev, base):
        """Store the energy base. Rare: a new meter, a Shelly restart, a reset."""
        self._update_props(dev, {"energy_base_kwh": f"{base:.6f}", "energy_restart": False})

    def _reset_energy(self, dev):
        """Energy Reset: the total starts again from nought. The Shelly's own
        counter cannot be reset over its HTTP interface, so the base absorbs it.
        Under the device's lock, so a poll cannot read the old total before the
        reset and write it back after (which stored it again as a new base)."""
        with self._dev_lock(dev.id):
            try:
                dev = indigo.devices[dev.id]
            except KeyError:
                return
            if "accumEnergyTotal" not in dev.states:
                self.logger.debug(f"{dev.name}: no energy total to reset")
                return
            current = coerce_float(dev.states.get("accumEnergyTotal"), 0.0)
            base = coerce_float(dev.pluginProps.get("energy_base_kwh"), 0.0)
            self._save_energy_base(dev, base - current)
            dev.updateStatesOnServer([{"key": "accumEnergyTotal", "value": 0.0,
                                       "uiValue": "0.000 kWh"}], clearErrorState=False)
        self._log_activity(f'"{dev.name}": energy total reset to nought')

    def _note_model(self, dev):
        """Learn which Shelly a relay device is on, once, from /shelly. A model
        and relay not proven on this house's hardware gets one INFO line asking
        for a report (the estate rule for parts built from the documents)."""
        if (dev.deviceTypeId not in ("shellyRelay", "shellyEnergyMeter")
                or dev.pluginProps.get("shelly_type")):
            return
        ip = dev.pluginProps.get("ip_address", "").strip()
        if not ip or dev.id in self._wrong_device:
            return
        try:
            info = json.loads(_http_get(f"http://{ip}/shelly") or "{}")
            type_code = str(info.get("type") or "").strip()
            found = normalise_mac(info.get("mac"))
        except (ValueError, AttributeError):
            return
        stored = normalise_mac(dev.pluginProps.get("mac_address", ""))
        if not type_code or (stored and found and found != stored):
            return
        props = self._update_props(dev, {"shelly_type": type_code})
        ch = relay_channel(props)
        which = "relay" if dev.deviceTypeId == "shellyRelay" else "meter channel"
        if dev.deviceTypeId == "shellyEnergyMeter" or (type_code, ch) not in PROVEN_RELAYS:
            log(f"{dev.name} is {which} {ch + 1} of a {model_name(type_code)}. This plugin was "
                f"built for it from Shelly's own documents and has not yet been proven on one. "
                f"If it works for you, or does not, please say so on the Indigo forum or at "
                f"github.com/Highsteads/ShellyGen1, so it can be marked as proven.")

    def _update_adc(self, dev):
        status = self._fetch_status(dev)
        if status is None:
            return
        try:
            voltage = float(status["adcs"][0]["voltage"])
        except (KeyError, IndexError, TypeError, ValueError):
            log(f"{dev.name}: unexpected ADC status format", level="WARNING")
            return
        # One call, so SQL Logger stores one history row per reading (v1.5.2).
        dev.updateStatesOnServer([
            {"key": "onOffState", "value": True},
            {"key": "voltage",    "value": voltage, "uiValue": f"{voltage:.2f} V"},
            # v1.5.3: with the date. A time alone made a two-day-old reading
            # (the car away) look current.
            {"key": "lastUpdate", "value": datetime.now().strftime("%d-%m-%Y %H:%M:%S")},
        ], clearErrorState=False)                     # v1.7.0: see _note_recovery
        dev.updateStateImageOnServer(indigo.kStateImageSel.SensorOn)
        if self.debug:
            log(f"{dev.name}: {voltage:.2f} V")

    # ── Device actions (on/off/toggle) ────────────────────────────────

    def actionControlSensor(self, action, dev, callerWaitingForResult=None):
        # shellyUniADC is type="sensor"; without this, a Send Status Request logged
        # "plugin does not define method actionControlSensor" (seen live 2026-06-05 07:35).
        if action.sensorAction == indigo.kSensorAction.RequestStatus:
            self._update_device(dev)
        else:
            log(f"{dev.name}: unsupported sensor action {action.sensorAction}", level="WARNING")

    def actionControlUniversal(self, action, dev, callerWaitingForResult=None):
        # Send Status Request and Energy Update reach every device type through here.
        # Without this method Indigo logged "plugin does not define method
        # actionControlUniversal" (seen 02-12-2026, when the Qashqai UNI came back).
        if action.deviceAction in (indigo.kUniversalAction.RequestStatus,
                                   indigo.kUniversalAction.EnergyUpdate):
            self._update_device(dev)
        elif action.deviceAction == indigo.kUniversalAction.EnergyReset:
            self._reset_energy(dev)                   # v1.8.0
        else:
            log(f"{dev.name}: that action is not supported on a Shelly Gen 1 device "
                f"({action.deviceAction})", level="WARNING")

    def actionControlDevice(self, action, dev, callerWaitingForResult):
        ip = dev.pluginProps.get("ip_address", "").strip()
        if not ip:
            log(f"{dev.name}: no IP configured", level="ERROR")
            return

        if action.deviceAction == indigo.kDeviceAction.TurnOn:
            self._relay_cmd(dev, ip, "on")
        elif action.deviceAction == indigo.kDeviceAction.TurnOff:
            self._relay_cmd(dev, ip, "off")
        elif action.deviceAction == indigo.kDeviceAction.Toggle:
            self._relay_cmd(dev, ip, "toggle")
        elif action.deviceAction == indigo.kDeviceAction.RequestStatus:
            # v1.5.3: Send Status Request used to do nothing at all on a relay.
            self._update_device(dev)

    def _refuse_wrong_device(self, dev):
        found = self._wrong_device.get(dev.id)
        if found:
            log(f"{dev.name}: command not sent - the Shelly at its address is {found}, "
                f"not this device", level="ERROR")
            return True
        return False

    def _relay_cmd(self, dev, ip, turn):
        if self._refuse_wrong_device(dev):
            return
        self._last_command[dev.id] = time.time()
        ch = relay_channel(dev.pluginProps)              # v1.8.0: was always relay 0
        body = _http_get_retry(f"http://{ip}/relay/{ch}?turn={turn}")
        if body is None:
            log(f"{dev.name}: relay command '{turn}' failed — no response from {ip}", level="ERROR")
            return
        try:
            is_on = bool(json.loads(body).get("ison", turn == "on"))
        except (json.JSONDecodeError, AttributeError):
            is_on = (turn == "on")
        self._write_own_switch(dev, is_on)
        self._log_activity(f'sent "{dev.name}" {"on" if is_on else "off"}')

    def _write_own_switch(self, dev, is_on):
        """Record a switch Indigo itself made, with Indigo as who did it.

        v1.6.1: this write already brings onOffState up to date, so the
        device's own report of the change (push or poll) sees nothing move and,
        rightly, leaves Last Switched By alone. So it has to be set here, or an
        Indigo command would never show as Indigo's (found live).
        """
        kv = [{"key": "onOffState", "value": is_on}]
        if bool(dev.states.get("onOffState")) != is_on and dev.states.get("lastChangedBy") != "Indigo":
            kv.append({"key": "lastChangedBy", "value": "Indigo"})
        # v1.7.0: a command that got through does not end an outage by itself;
        # the next good poll decides that (_note_recovery).
        dev.updateStatesOnServer(kv, clearErrorState=False)

    # ── Custom action: pulse relay ────────────────────────────────────

    def pulseRelay(self, action):
        """Turn relay on for 2 seconds then off (on-device Shelly timer)."""
        try:
            dev = indigo.devices[action.deviceId]
        except KeyError:
            log(f"Pulse Relay: device {action.deviceId} no longer exists", level="ERROR")
            return
        ip  = dev.pluginProps.get("ip_address", "").strip()
        if not ip:
            log(f"{dev.name}: no IP configured", level="ERROR")
            return
        if self._refuse_wrong_device(dev):
            return
        # v1.6.0: the length comes from the action; older actions carry none.
        try:
            seconds = float(str(action.props.get("seconds", PULSE_DEFAULT_SECS)).strip())
        except (TypeError, ValueError, AttributeError):
            seconds = PULSE_DEFAULT_SECS
        seconds = max(0.5, min(seconds, 3600))
        seconds = int(seconds) if seconds == int(seconds) else seconds
        self._last_command[dev.id] = time.time()
        self._pulse_until[dev.id] = time.time() + seconds + COMMAND_WINDOW
        ch = relay_channel(dev.pluginProps)              # v1.8.0: was always relay 0
        body = _http_get_retry(f"http://{ip}/relay/{ch}?turn=on&timer={seconds}")
        if body is None:
            log(f"{dev.name}: pulse failed — no response from {ip}", level="ERROR")
            return
        # A pulse moves something in the house (a garage door), so it keeps its
        # event-log line.
        log(f"{dev.name}: pulsed ON for {seconds} seconds")
        self._write_own_switch(dev, True)
        # v1.5.3: read it back once the timer has run. Indigo used to show ON
        # until the next 30-second poll after the relay had already opened.
        timer = threading.Timer(seconds + PULSE_REPOLL_SECS, self._safe_update, args=(dev.id,))
        timer.daemon = True
        timer.start()

    # ── Menu ──────────────────────────────────────────────────────────

    def showPluginInfo(self, valuesDict=None, typeId=None):
        extras = [
            ("Supported Devices:", "Gen 1 relays (any relay, with power where metered, "
                                   "button presses, overpower flags), Shelly EM / 3EM meter "
                                   "channels, Shelly UNI ADC"),
            ("Shelly Login:", "set" if _AUTH["header"] else "none"),
            ("Timestamps in Log:", "ON" if self.timestamp_enabled else "OFF"),
        ]
        if log_startup_banner:
            log_startup_banner(self.pluginId, self.pluginDisplayName, self.pluginVersion, extras=extras)
        else:
            indigo.server.log(f"{self.pluginDisplayName} v{self.pluginVersion}")
            for label, value in extras:
                indigo.server.log(f"  {label} {value}")

    def menuToggleTimestamps(self):
        self.timestamp_enabled = not self.timestamp_enabled
        self.pluginPrefs["timestampEnabled"] = self.timestamp_enabled
        if self._ts_filter:
            self._ts_filter.enabled = self.timestamp_enabled
        state = "ON" if self.timestamp_enabled else "OFF"
        indigo.server.log(f"[{self.pluginDisplayName}] Timestamps in Log -> {state}")

    # ── Prefs ─────────────────────────────────────────────────────────

    def closedPrefsConfigUi(self, valuesDict, userCancelled):
        if not userCancelled:
            self.debug = valuesDict.get("showDebugInfo", False)
            self.log_activity = bool(valuesDict.get("logActivityToEventLog", False))
            self._load_credentials(valuesDict)           # v1.9.0
            self._auth_warned.clear()
            old = (self.push_enabled, self.push_port, self.server_ip)
            self._load_push_prefs(valuesDict)
            new = (self.push_enabled, self.push_port, self.server_ip)
            if new != old:
                # v1.6.1: applied now. The listener used to keep its old port
                # until a reload while the devices were already being pointed
                # at the new one, and pushes stopped with no message.
                threading.Thread(target=self._apply_push_change, args=(old,), daemon=True).start()

    def _apply_push_change(self, old):
        old_enabled, old_port, _old_ip = old
        if self.push_server and (not self.push_enabled or self.push_port != old_port):
            try:
                self.push_server.shutdown()
                self.push_server.server_close()
            except Exception as exc:
                self.logger.debug(f"push listener stop: {exc}")
            self.push_server = None
        if self.push_enabled and not self.push_server:
            self._start_push_server()
        self._ensure_push_all()
        log("Push settings applied: " + (f"listening on port {self.push_port}"
                                          if self.push_enabled else "push updates switched off"))

    def menuAcceptReplaced(self, valuesDict=None, typeId=""):
        """v1.6.1: adopt the MAC now answering for each device flagged as the
        wrong device - for a Shelly that has been swapped for a new one at the
        same address. There was no way back from that state before."""
        accepted = []
        for dev_id, found in list(self._wrong_device.items()):
            try:
                dev = indigo.devices[dev_id]
            except KeyError:
                self._wrong_device.pop(dev_id, None)
                continue
            self._update_props(dev, {"mac_address": found})
            self._wrong_device.pop(dev_id, None)
            self._wrong_warned.discard(dev_id)
            dev.setErrorStateOnServer("")
            accepted.append(f"{dev.name} is now {found}")
        log("Accepted replaced Shellys: " + "; ".join(accepted) + "."
            if accepted else "No device is waiting for a replaced Shelly to be accepted.")
        return True

    def menuAddRelayDevices(self, valuesDict=None, typeId=""):
        """v1.8.0: make a device for every relay that has none yet, on each
        Shelly that already has a relay device. Off the menu thread: it asks
        each Shelly in turn and an absent one takes its full timeout."""
        threading.Thread(target=self._add_relay_devices, daemon=True).start()
        return True

    def _add_relay_devices(self):
        try:
            if not self._relay_devices_by_ip():
                log("There are no Shelly relay devices to copy from. Make one for the "
                    "Shelly first (type Shelly Relay (Gen 1), with its address), then choose "
                    "this again for its other relays.")
                return
            made, notes = self._add_relay_devices_inner()
        except Exception as exc:
            log(f"Add Devices for Other Relays stopped: {exc}", level="WARNING")
            return
        if made:
            log("Made " + ("a new device" if len(made) == 1 else
                           f"{number_in_words(len(made))} new devices")
                + ": " + join_words(made) + ".")
        for note in notes:
            log(note, level="WARNING")
        if not made and not notes:
            log("Every relay on your Gen 1 Shellys already has a device.")

    @staticmethod
    def _relay_devices_by_ip():
        by_ip = {}
        for dev in indigo.devices.iter("self"):
            if dev.deviceTypeId != "shellyRelay":
                continue
            ip = dev.pluginProps.get("ip_address", "").strip()
            if ip:
                by_ip.setdefault(ip, []).append(dev)
        return by_ip

    def _add_relay_devices_inner(self):
        """Returns (names made, notes for the user). One /status per Shelly."""
        by_ip = self._relay_devices_by_ip()
        made, notes = [], []
        for ip, devs in sorted(by_ip.items()):
            first = min(devs, key=relay_channel_of)
            if any(d.id in self._wrong_device for d in devs):
                notes.append(f"The Shelly at {ip} is not the one \"{first.name}\" expects, "
                             f"so no devices were made for it.")
                continue
            try:
                status = json.loads(_http_get_retry(f"http://{ip}/status") or "")
                relays = status.get("relays")
            except (ValueError, AttributeError):
                notes.append(f"The Shelly at {ip} (\"{first.name}\") did not answer, so no "
                             f"devices were made for it. Try again when it is on.")
                continue
            if not isinstance(relays, list):
                notes.append(f"The Shelly at {ip} (\"{first.name}\") "
                             + ("is set up to drive a roller blind, not separate relays"
                                if "rollers" in status else "reported no relays")
                             + ", so no devices were made for it.")
                continue
            stored = normalise_mac(first.pluginProps.get("mac_address", ""))
            found  = normalise_mac(status.get("mac"))
            if stored and found and stored != found:
                notes.append(f"The Shelly at {ip} is not the one \"{first.name}\" expects, "
                             f"so no devices were made for it.")
                continue
            have = {relay_channel_of(d) for d in devs}
            for ch in range(min(len(relays), MAX_CHANNEL + 1)):
                if ch in have:
                    continue
                name = self._free_name(f"{first.name} - Relay {ch + 1}")
                props = {"ip_address": ip, "channel": str(ch),
                         "mac_address": found or stored,
                         "expected_absent": bool(first.pluginProps.get("expected_absent", False))}
                indigo.device.create(protocol=indigo.kProtocol.Plugin, name=name,
                                     description=f"Relay {ch + 1} of the Shelly at {ip}",
                                     pluginId=self.pluginId, deviceTypeId="shellyRelay",
                                     props=props, folder=first.folderId)
                made.append(name)
        return made, notes

    @staticmethod
    def _free_name(wanted):
        """`wanted`, or `wanted (2)` and so on: Indigo device names are unique."""
        names = {d.name for d in indigo.devices.iter()}
        if wanted not in names:
            return wanted
        n = 2
        while f"{wanted} ({n})" in names:
            n += 1
        return f"{wanted} ({n})"

    # ── Discovery (v1.9.0) ────────────────────────────────────────────

    def _default_subnets(self):
        """Where to look when the user has not said: SHELLY_DISCOVERY_SUBNETS,
        else the Indigo server's own subnet, else the subnets of the devices
        already made."""
        good, _bad = parse_subnets(_SECRETS_SUBNETS)
        if not good:
            good, _bad = parse_subnets(self.server_ip)
        if not good:
            seen = []
            try:
                for dev in indigo.devices.iter("self"):
                    got, _b = parse_subnets(dev.pluginProps.get("ip_address", ""))
                    seen += [g for g in got if g not in seen]
            except Exception as exc:
                self.logger.debug(f"default subnets: {exc}")
            good = seen
        return good[:MAX_SUBNETS]

    def getMenuActionConfigUiValues(self, menuId):
        values = indigo.Dict()
        if menuId == "menuDiscover":
            values["subnets"] = ", ".join(self._default_subnets())
            values["addDevices"] = False
        return values, indigo.Dict()

    def menuDiscover(self, valuesDict=None, typeId=""):
        """Scan the subnets typed in the dialog for Gen 1 Shellys. Off the menu
        thread: 254 addresses a subnet take several seconds."""
        valuesDict = valuesDict or {}
        good, bad = parse_subnets(valuesDict.get("subnets", ""))
        errors = indigo.Dict()
        if bad:
            errors["subnets"] = (f"Not understood: {', '.join(bad)}. Type the first three "
                                 f"numbers of each subnet, for example 192.168.1.")
        elif not good:
            errors["subnets"] = "Type at least one subnet, for example 192.168.1."
        elif len(good) > MAX_SUBNETS:
            errors["subnets"] = f"Up to {number_in_words(MAX_SUBNETS)} subnets at a time."
        if len(errors):
            return False, valuesDict, errors
        add = as_bool(valuesDict.get("addDevices"))
        threading.Thread(target=self._discover, args=(good, add), daemon=True).start()
        return True

    def _discover(self, prefixes, add):
        """Find Gen 1 Shellys on the subnets and say what each is. With `add`,
        make the devices for those this plugin supports and has no device for.
        Never stops the plugin: a failure is one WARNING."""
        try:
            self._discover_inner(prefixes, add)
        except Exception as exc:
            log(f"Discover Gen 1 Shellys stopped: {exc}", level="WARNING")

    def _discover_inner(self, prefixes, add):
        where = join_words([f"{p}.x" for p in prefixes])
        log(f"Looking for Gen 1 Shellys on {where}. This takes a few seconds.")
        hosts = [f"{p}.{i}" for p in prefixes for i in range(1, 255)]

        def probe(host):
            return gen1_info(_http_get(f"http://{host}/shelly", timeout=SCAN_TIMEOUT), host)

        found = scan_hosts(hosts, probe)
        if not found:
            log(f"No Gen 1 Shellys answered on {where}. Gen 2 and newer Shellys belong to "
                f"the Shelly Direct plugin.")
            return
        found.sort(key=lambda i: tuple(int(n) for n in i["ip"].split(".")))
        by_mac = {}
        for dev in indigo.devices.iter("self"):
            mac = normalise_mac(dev.pluginProps.get("mac_address", ""))
            if mac:
                by_mac.setdefault(mac, []).append(dev.name)
        count = len(found)
        log(f"Found {number_in_words(count)} Gen 1 Shelly" + ("" if count == 1 else "s")
            + f" on {where}.")
        to_make = []
        for info in found:
            model = model_name(info["type"])
            known = by_mac.get(info["mac"])
            if known:
                log(f"{info['ip']} is a {model} and already has a device ({join_words(known)}).")
            elif info["type"] in MODEL_RELAYS:
                extra = " It is password protected." if info["auth"] else ""
                log(f"{info['ip']} is a {model} and has no device yet.{extra}")
                to_make.append(info)
            else:
                log(f"{info['ip']} is {model}, which is not supported by this plugin yet, "
                    f"so no device can be made for it.")
        if not to_make:
            return
        if not add:
            log("To make devices for the ones with none, choose Discover Gen 1 Shellys "
                "again and tick the box to make them.")
            return
        folder = self._default_folder()
        made = []
        for info in to_make:
            try:
                made += self._make_discovered_devices(info, folder)
            except Exception as exc:
                log(f"{info['ip']}: could not make its devices: {exc}", level="WARNING")
        if made:
            log("Made " + ("a new device" if len(made) == 1 else
                           f"{number_in_words(len(made))} new devices")
                + ": " + join_words(made) + ".")
            log("Each new device checks its Shelly when it starts and logs a line if its "
                "model has not been proven yet. A device that reports button presses "
                "needs that ticked in its own settings.")

    @staticmethod
    def _default_folder():
        """New devices go where this plugin's first device already is."""
        for dev in indigo.devices.iter("self"):
            return getattr(dev, "folderId", 0) or 0
        return 0

    def _make_discovered_devices(self, info, folder):
        """The relay devices (and, for an EM or 3EM, meter devices) for one new
        Shelly. The number of each comes from the Shelly when it will say, and
        from the model when it is protected and no password has been given. A
        Shelly set to drive a roller blind has no relays and gets nothing."""
        ip, type_code, mac = info["ip"], info["type"], info["mac"]
        model = model_name(type_code)
        status = None
        AUTH_HOSTS[ip] = bool(info["auth"])    # /shelly said so: no login to an open Shelly
        if not info["auth"] or _AUTH["header"]:
            try:
                status = json.loads(_http_get_retry(f"http://{ip}/status") or "")
            except ValueError:
                status = None
        if not isinstance(status, dict):
            status = None
            if info["auth"]:
                log(f"{ip}: this {model} asks for a password, so the number of relays comes "
                    f"from the model. Enter its password in Plugins -> Shelly Gen 1 -> "
                    f"Configure so the plugin can read it.", level="WARNING")
        relays = MODEL_RELAYS.get(type_code, 0)
        meters = MODEL_EMETERS.get(type_code, 0)
        if status is not None:
            if isinstance(status.get("relays"), list):
                relays = len(status["relays"])
            elif "rollers" in status:
                log(f"{ip} ({model}) is set up to drive a roller blind, not relays, so no "
                    f"devices were made for it.", level="WARNING")
                return []
            if isinstance(status.get("emeters"), list):
                meters = len(status["emeters"])
        relays = min(relays, MAX_CHANNEL + 1)
        names = []
        for ch in range(relays):
            names.append(self._create_discovered(
                device_name_for(model, mac, "relay", ch + 1, relays + meters if meters else relays),
                "shellyRelay", ip, mac, ch, folder))
        for ch in range(meters):
            names.append(self._create_discovered(
                device_name_for(model, mac, "meter", ch + 1, meters),
                "shellyEnergyMeter", ip, mac, ch, folder))
        return names

    def _create_discovered(self, wanted, type_id, ip, mac, ch, folder):
        name = self._free_name(wanted)
        props = {"ip_address": ip, "channel": str(ch), "mac_address": mac,
                 "expected_absent": False}
        if type_id == "shellyEnergyMeter":
            props.update({"SupportsEnergyMeter": True, "SupportsEnergyMeterCurPower": True,
                          "SupportsPowerMeter": True, "energy_restart": True})
        indigo.device.create(protocol=indigo.kProtocol.Plugin, name=name,
                             description=f"Found by Discover Gen 1 Shellys at {ip}",
                             pluginId=self.pluginId, deviceTypeId=type_id,
                             props=props, folder=folder)
        return name

    def validatePrefsConfigUi(self, valuesDict):
        errors = indigo.Dict()
        try:
            port = int(str(valuesDict.get("push_port", PUSH_PORT_DEFAULT)).strip())
            if not 1024 <= port <= 65535:
                raise ValueError
        except ValueError:
            errors["push_port"] = "Enter a port from 1024 to 65535 (8179 unless it is taken)."
        ip = str(valuesDict.get("indigo_server_ip", "")).strip()
        if ip:
            parts = ip.split(".")
            if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                errors["indigo_server_ip"] = "That is not an IPv4 address (e.g. 192.168.1.5)."
        return (len(errors) == 0), valuesDict, errors

    def validateActionConfigUi(self, valuesDict, typeId, devId):
        errors = indigo.Dict()
        if typeId == "pulseRelay":
            try:
                secs = float(str(valuesDict.get("seconds", "")).strip())
                if not 0.5 <= secs <= 3600:
                    raise ValueError
            except ValueError:
                errors["seconds"] = "Enter a number of seconds from 0.5 to 3600."
        return (len(errors) == 0), valuesDict, errors

    def validateDeviceConfigUi(self, valuesDict, typeId, devId):
        """v1.5.3: an address is required and must look like one. A device saved
        without one used to log a warning every 30 seconds for ever."""
        errors = indigo.Dict()
        ip = str(valuesDict.get("ip_address", "")).strip()
        parts = ip.split(".")
        if not ip:
            errors["ip_address"] = "Enter the Shelly's IP address (e.g. 192.168.1.10)."
        elif len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
            errors["ip_address"] = "That is not an IPv4 address (e.g. 192.168.1.10)."
        else:
            valuesDict["ip_address"] = ip
            # v1.6.1: two devices of the same kind cannot share a Shelly.
            # v1.8.0: two relay devices can, as long as they drive different relays.
            channel = (relay_channel(valuesDict)
                       if typeId in ("shellyRelay", "shellyEnergyMeter") else None)
            if channel is not None:
                valuesDict["channel"] = str(channel)
            owner = self._address_owner(ip, devId, typeId, channel)
            if owner:
                errors["ip_address"] = (f"{ip} is already \"{owner}\". Give this device "
                                        f"its own Shelly's address."
                                        if channel is None else
                                        f"{'Meter channel' if typeId == 'shellyEnergyMeter' else 'Relay'} "
                                        f"{channel + 1} of the Shelly at {ip} is already "
                                        f"\"{owner}\". Choose another "
                                        f"{'channel' if typeId == 'shellyEnergyMeter' else 'relay'} "
                                        f"or another Shelly.")
            else:
                # v1.6.1: a new address means a different Shelly, so the stored
                # MAC no longer applies. Kept, it made the plugin move the device
                # straight back to the old one.
                try:
                    old_props = indigo.devices[devId].pluginProps
                    old_ip = old_props.get("ip_address", "").strip()
                    old_ch = relay_channel(old_props)
                except (KeyError, TypeError, ValueError, AttributeError):
                    old_ip, old_ch = None, None
                if old_ip != ip:
                    valuesDict["mac_address"] = ""
                # v1.8.0: another Shelly or another relay is another meter and
                # possibly another model: learn both again.
                if channel is not None and (old_ip != ip or old_ch != channel):
                    valuesDict["shelly_type"] = ""
                    valuesDict["energy_restart"] = True
        return (len(errors) == 0), valuesDict, errors

    # ── Push from the device (v1.6.0) ─────────────────────────────────

    def _load_push_prefs(self, prefs):
        self.push_enabled = as_bool(prefs.get("push_enabled"), True)
        self.server_ip = (_SECRETS_INDIGO_IP or str(prefs.get("indigo_server_ip", "") or "")).strip()
        try:
            self.push_port = int(str(prefs.get("push_port", PUSH_PORT_DEFAULT)).strip())
        except (TypeError, ValueError):
            self.push_port = PUSH_PORT_DEFAULT

    def _push_url(self, dev, turn):
        # v1.8.0: a relay other than the first says which, so a URL left in
        # another relay's slot is refused. Relay 0 keeps the 1.6 form, so the
        # URLs already on every Shelly stay as they are.
        ch = relay_channel(dev.pluginProps)
        return (f"http://{self.server_ip}:{self.push_port}{PUSH_PATH}"
                f"?devId={dev.id}&ev={turn}" + (f"&ch={ch}" if ch else ""))

    def _ensure_push_all(self):
        for dev in indigo.devices.iter("self"):
            if dev.enabled:
                try:
                    self._ensure_push(dev)
                except Exception as exc:
                    self.logger.debug(f"{dev.name}: push check failed: {exc}")

    def _ensure_push(self, dev):
        """Point the relay's on and off actions at the plugin, keeping any URL
        that is not ours. Quiet when nothing needs changing. One at a time:
        two overlapping runs read the same list and both wrote it. With push
        switched off it takes our URLs away instead (v1.6.1)."""
        if dev.deviceTypeId != "shellyRelay":
            return
        with self._push_lock:
            if self.push_enabled:
                self._ensure_push_locked(dev)
            else:
                self._remove_push_locked(dev)

    def _identity_confirmed(self, dev, ip):
        """/shelly at this address reports this device's MAC (v1.6.1). A push
        URL written to the wrong box is the cross-write the MAC check exists
        to prevent."""
        stored = normalise_mac(dev.pluginProps.get("mac_address", ""))
        if not stored:
            return False
        try:
            return normalise_mac(json.loads(_http_get(f"http://{ip}/shelly") or "{}").get("mac")) == stored
        except (ValueError, AttributeError):
            return False

    def _remove_push_locked(self, dev):
        ip = dev.pluginProps.get("ip_address", "").strip()
        ch = relay_channel(dev.pluginProps)
        body = _http_get(f"http://{ip}/settings/actions") if ip else None
        try:
            actions = json.loads(body or "{}").get("actions", {})
        except (ValueError, AttributeError):
            return
        removed = False
        for name in ALL_PUSH_ACTIONS:
            slot = next((a for a in actions.get(name, []) if a.get("index", 0) == ch), None)
            if not slot or not any(plugin_push_url(u) for u in slot.get("urls", [])):
                continue
            keep = [u for u in slot.get("urls", []) if not plugin_push_url(u)]
            if self._clear_slot(dev, ip, name, ch, keep, bool(keep) and slot.get("enabled"),
                                plugin_push_url):
                removed = True
        if removed:
            log(f"{dev.name}: no longer sends push updates to Indigo")

    def _strip_from_other_relays(self, dev, ip, actions, ch):
        """v1.8.0: take this device's push URLs out of the slots of the
        Shelly's other relays - left there when the device's relay setting was
        changed. The listener refuses them anyway; this keeps the slots tidy
        and frees their room. Other devices' URLs and everyone else's stay."""
        for name in ALL_PUSH_ACTIONS:
            for slot in actions.get(name, []) or []:
                index = slot.get("index", 0)
                urls = slot.get("urls", []) or []
                if index == ch or not any(push_url_dev_id(u) == dev.id for u in urls):
                    continue
                keep = [u for u in urls if push_url_dev_id(u) != dev.id]
                self._clear_slot(dev, ip, name, index, keep, bool(keep) and slot.get("enabled"),
                                 lambda u: push_url_dev_id(u) == dev.id)

    def _write_without(self, ip, name, index, keep, enabled, unwanted):
        """Write a slot as `keep` and prove from the Shelly that no URL
        `unwanted` picks is left. A write of no URLs sends no urls[] at all;
        should a Shelly keep its list after that, the explicit empty form
        follows, once. Never a second write when the first already holds, and
        never the empty form while other URLs are meant to stay. True when the
        slot is clear of them, False when the Shelly answered and kept one,
        None when it could not be read (not answering: try again next time).
        Returned with the unwanted URLs the Shelly still holds."""
        resp = _http_get(f"http://{ip}/settings/actions?"
                         + action_query(name, keep, enabled=enabled, index=index))
        saved = self._read_slot(ip, name, index, resp)
        left = [u for u in saved or [] if unwanted(u)]
        if saved is not None and not left:
            return True, []
        if keep:
            return (None if saved is None else False), left
        resp = _http_get(f"http://{ip}/settings/actions?"
                         + action_query(name, [], enabled=False, index=index,
                                        explicit_empty=True))
        saved = self._read_slot(ip, name, index, resp)
        if saved is None:
            return None, left
        left = [u for u in saved if unwanted(u)]
        return not left, left

    def _clear_slot(self, dev, ip, name, index, keep, enabled, unwanted):
        """_write_without, until a slot has refused at two separate checks. A
        Shelly that keeps the old address through every write would otherwise
        be written twice per slot at every check, for ever; one refusal alone
        may be a write that crossed another. A slot that clears, or a Shelly
        that does not answer, does not count against it. Tried again after a
        plugin restart, or when the device's relay or address changes (both
        are part of the key)."""
        key = (dev.id, ip, relay_channel(dev.pluginProps), name, index)
        if self._slot_refusals.get(key, 0) >= STUCK_AFTER_REFUSALS:
            return False
        result, left = self._write_without(ip, name, index, keep, enabled, unwanted)
        if result is True:
            self._slot_refusals.pop(key, None)
        elif result is False:
            self._slot_refusals[key] = self._slot_refusals.get(key, 0) + 1
            if self._slot_refusals[key] >= STUCK_AFTER_REFUSALS:
                self._warn_stuck_slot(dev, ip, name, index, left)
        return bool(result)

    @staticmethod
    def _warn_stuck_slot(dev, ip, name, index, left):
        """One WARNING for a slot the plugin has stopped clearing. It names the
        device id found in the address the Shelly kept, which need not be this
        device's: switching push off clears every Indigo address in the slot."""
        ids = sorted({i for i in (push_url_dev_id(u) for u in left) if i is not None})
        if ids:
            which = ("the address with " if len(ids) == 1 else "the addresses with ") \
                + join_words([f"devId={i}" for i in ids])
        else:
            which = "the old Indigo address"
        action = "switch-on" if name == "out_on_url" else "switch-off"
        log(f"{dev.name}: the Shelly at {ip} would not let go of an old Indigo address "
            f"in relay {index + 1}'s {action} action, so the plugin has stopped trying "
            f"until it restarts. It does no harm, because Indigo ignores it. To clear it, "
            f"open the Shelly's own web page and delete {which} under Actions.",
            level="WARNING")

    @staticmethod
    def _read_slot(ip, name, index, reply):
        """A slot's URLs from a write's reply, or read afresh when the reply
        does not carry it. None when neither can be read."""
        for body in (reply, "fetch"):
            if body == "fetch":
                body = _http_get(f"http://{ip}/settings/actions")
            try:
                slots = (json.loads(body or "").get("actions") or {}).get(name)
                if not isinstance(slots, list):
                    continue
                slot = next((a for a in slots
                             if isinstance(a, dict) and a.get("index", 0) == index), None)
                if slot is not None:
                    return list(slot.get("urls") or [])
            except (ValueError, AttributeError, TypeError):
                continue
        return None

    def _ensure_push_locked(self, dev):
        if not self.server_ip:
            if "push_no_ip" not in self._wrong_warned:
                self._wrong_warned.add("push_no_ip")
                log("Push updates need the Indigo server's address: set it in Plugins -> "
                    "Shelly Gen 1 -> Configure, or INDIGO_SERVER_IP in IndigoSecrets.py",
                    level="WARNING")
            return
        if dev.id in self._wrong_device:
            return
        ip = dev.pluginProps.get("ip_address", "").strip()
        ch = relay_channel(dev.pluginProps)              # v1.8.0: the slot is the relay's
        if not ip or not self._identity_confirmed(dev, ip):
            return
        body = _http_get(f"http://{ip}/settings/actions")
        if not body:
            return
        try:
            actions = json.loads(body).get("actions", {})
        except (ValueError, AttributeError):
            return
        changed = []
        self._strip_from_other_relays(dev, ip, actions, ch)
        for name in PUSH_EVENTS:
            slot = next((a for a in actions.get(name, []) if a.get("index", 0) == ch), None)
            if slot is None:
                continue
            want = self._push_url(dev, "on" if name == "out_on_url" else "off")
            if self._push_slot(dev, ip, ch, name, slot, want):
                changed.append(name)
        if changed:
            log(f"{dev.name}: now tells Indigo the moment it switches")
        self._ensure_press_slots(dev, ip, ch, actions)

    def _push_slot(self, dev, ip, ch, name, slot, want):
        """Make `want` one of the URLs of one action slot, keeping the others.
        True when the slot was written, False when nothing was needed or it
        could not be done (said in the log)."""
        current = slot.get("urls", []) or []
        foreign = [u for u in current if not plugin_push_url(u)]
        # v1.6.1: a slot someone switched OFF while it holds their own URLs
        # is theirs. Enabling it for ours would switch theirs back on.
        if not slot.get("enabled") and foreign:
            if (dev.id, name) not in self._slot_warned:
                self._slot_warned.add((dev.id, name))
                log(f"{dev.name}: its {name} action is switched off and holds other "
                    f"addresses, so push was not added there. Clear or enable it in the "
                    f"Shelly's own settings to use push.", level="WARNING")
            return False
        urls = merge_action_urls(current, want)
        if urls is None and slot.get("enabled"):
            return False
        urls = urls if urls is not None else current
        dropped = [u for u in foreign if u not in urls]
        if dropped:
            log(f"{dev.name}: its {name} action was full, so {join_urls(dropped)} "
                f"was removed to make room for Indigo's", level="WARNING")
        resp = _http_get(f"http://{ip}/settings/actions?"
                         + action_query(name, urls, index=ch))
        # The reply carries the list as saved. Believe that, not the fact
        # that it answered: a query the device misread was accepted and
        # changed nothing (found live while building this).
        if want not in saved_action_urls(resp, name, ch):
            log(f"{dev.name}: could not set its {name} push address", level="WARNING")
            return False
        return True

    def _ensure_press_slots(self, dev, ip, ch, actions):
        """v1.9.0: point the relay's press actions at the plugin when the device
        asks for press reports, and take our addresses out of them when it does
        not. Only the slots this Shelly has are touched (a Plug has none)."""
        report = as_bool(dev.pluginProps.get("report_presses"))
        changed = False
        for name, kind in PRESS_ACTIONS.items():
            slot = next((a for a in actions.get(name, []) or []
                         if isinstance(a, dict) and a.get("index", 0) == ch), None)
            if slot is None:
                continue
            if report:
                if self._push_slot(dev, ip, ch, name, slot, self._push_url(dev, kind)):
                    changed = True
                continue
            urls = slot.get("urls", []) or []
            # Only this device's own button URLs: its devId and a press kind.
            if any(is_press_url_of(u, dev.id) for u in urls):
                keep = [u for u in urls if not is_press_url_of(u, dev.id)]
                self._clear_slot(dev, ip, name, ch, keep, bool(keep) and slot.get("enabled"),
                                 lambda u: is_press_url_of(u, dev.id))
        if changed:
            log(f"{dev.name}: now reports button presses to Indigo")

    def _start_push_server(self):
        plugin = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                try:
                    code = plugin._handle_push(self.path, self.client_address[0])
                except Exception as exc:
                    plugin.logger.debug(f"push handler: {exc}")
                    code = 500
                self.send_response(code)
                self.end_headers()

            def log_message(self, fmt, *args):
                pass

        class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        try:
            self.push_server = Server(("", self.push_port), Handler)
            threading.Thread(target=self.push_server.serve_forever, daemon=True).start()
            self.logger.debug(f"push listener on port {self.push_port}")
        except OSError as exc:
            self.push_server = None
            log(f"Could not listen for push updates on port {self.push_port} ({exc}). "
                f"Devices are polled every 30 seconds meanwhile; choose another port in "
                f"Plugins -> Shelly Gen 1 -> Configure.", level="WARNING")

    def _handle_push(self, path, sender):
        """One push from a device. The sender must be the device it names."""
        parts = urllib.parse.urlparse(path)
        if parts.path != PUSH_PATH:
            return 404
        query = urllib.parse.parse_qs(parts.query)
        try:
            dev_id = int(query.get("devId", ["0"])[0])
            dev = indigo.devices[dev_id]
        except (ValueError, KeyError):
            return 404
        if dev.pluginId != PLUGIN_ID or dev.deviceTypeId != "shellyRelay":
            return 404
        if not dev.enabled or dev.id in self._wrong_device:
            return 409                                # v1.6.1
        if dev.pluginProps.get("ip_address", "").strip() != sender:
            self.logger.debug(f"push for {dev.name} from {sender} ignored (not its address)")
            return 409
        turn = query.get("ev", [""])[0]
        if turn not in ("on", "off") and turn not in PRESS_KINDS:
            return 400
        # v1.8.0: a push names its relay (none means relay 0, the 1.6 form). One
        # from a slot this device no longer drives is not about this device.
        try:
            ch = int(query.get("ch", ["0"])[0])
        except ValueError:
            return 400
        if ch != relay_channel(dev.pluginProps):
            return 409
        if turn in PRESS_KINDS:
            return self._handle_press(dev, turn)
        is_on = turn == "on"
        self._push_at[dev.id] = time.time()
        if bool(dev.states.get("onOffState")) != is_on:
            self._moved[dev.id] = True
        # v1.7.0: a push must not clear "unreachable". It cleared the error while
        # the failure count stood, so if the read-back then failed the error was
        # never set again and the dead device showed as healthy for good.
        dev.updateStateOnServer("onOffState", is_on, clearErrorState=False)
        # Read the relay straight back: it says who switched it.
        threading.Thread(target=self._safe_update, args=(dev.id,), daemon=True).start()
        return 200

    def _handle_press(self, dev, kind):
        """v1.9.0: a press reported by the Shelly's input. Only a device that asked
        for press reports takes one. The states are written first, so a trigger's
        actions can read them; the trigger itself runs off the listener's thread."""
        if not as_bool(dev.pluginProps.get("report_presses")):
            return 409
        words = PRESS_KINDS[kind]
        dev.updateStatesOnServer([
            {"key": "lastPress", "value": words},
            {"key": "lastPressAt", "value": datetime.now().strftime("%d-%m-%Y %H:%M:%S")},
        ], clearErrorState=False)
        self._log_activity(f'"{dev.name}" had {words}')
        dev_id = dev.id
        threading.Thread(target=lambda: self._fire_trigger("buttonPressed", dev_id, press=kind),
                         daemon=True).start()
        return 200
