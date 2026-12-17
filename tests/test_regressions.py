"""Regression tests for defects fixed during development (Section 7.7)."""
import asyncio
import time

import pytest

from backend import bridge
from backend.rocrail_adapter import RocrailAdapter


# --- Bridge: matching messages to trains ---

def test_other_loco_with_shared_address_is_ignored():
    assert bridge.interpret('<lc id="BR103" addr="1" V="50"/>') is None
    assert bridge.interpret('<lc id="NS2418" addr="3" V="50"/>') is None


def test_loco_is_matched_by_id_not_address():
    action = bridge.interpret('<lc id="60337" addr="99" V="50" dir="true"/>')
    assert action["name"] == "60337"
    assert action["power"] == 31


def test_reverse_gives_negative_power():
    action = bridge.interpret('<lc id="60470" V="50" dir="false"/>')
    assert action["power"] == -31


def test_address_used_only_when_message_has_no_id():
    action = bridge.interpret('<lc addr="2" V="30"/>')
    assert action["name"] == "60470"
    assert action["power"] == 27


def test_system_emergency_break_stops_all_trains():
    assert bridge.interpret('<sys cmd="ebreak"/>')["kind"] == "stop_all"


# --- Bridge: speed-to-power mapping ---

def test_speed_to_power_mapping():
    assert bridge.speed_to_power(0, 100) == 0
    assert bridge.speed_to_power(1, 100) == bridge.MIN_POWER
    assert bridge.speed_to_power(60, 100) == 33
    assert bridge.speed_to_power(100, 100) == bridge.TOP_POWER


# --- Bridge: status reports must not block ---

def test_report_status_returns_immediately():
    bridge.start_status_reporter()
    start = time.perf_counter()
    bridge.report_status("60337", "online")
    elapsed_ms = (time.perf_counter() - start) * 1000
    bridge.stop_status_reporter()
    assert elapsed_ms < 50


# --- Backend: commands fail when Rocrail is down ---

def test_send_command_fails_when_not_connected():
    adapter = RocrailAdapter()
    with pytest.raises(ConnectionError):
        asyncio.run(adapter.send_command('<clock cmd="get"/>', "clock"))