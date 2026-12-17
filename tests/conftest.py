#! /usr/bin/env python3
# -*- coding: utf-8 -*-
# Filename:    conftest.py
# Description: A guard for the whole suite: no test may reach a real Shelly. Any
#              request the plugin makes goes through plugin._urlopen; unless a test
#              puts its own stand-in there, a request to anything but this Mac's
#              own loopback address fails the test at once.
# Author:      CliveS & Claude Opus 5.5
# Date:        17-12-2026
# Version:     1.0

import urllib.parse

import pytest

from test_sql_logger_churn import MOD

_REAL_URLOPEN = MOD._urlopen


@pytest.fixture(autouse=True)
def no_real_shelly(monkeypatch):
    def guarded(request, timeout):
        host = urllib.parse.urlparse(request.full_url).hostname
        if host not in ("127.0.0.1", "localhost"):
            raise AssertionError(f"a test tried to reach {request.full_url}")
        return _REAL_URLOPEN(request, timeout)
    monkeypatch.setattr(MOD, "_urlopen", guarded)
    yield
