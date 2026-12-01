"""Exercise the reported heating output without deriving it from the setpoint."""

import sys
import types
import unittest
from unittest.mock import AsyncMock

import test_ha_adapters as adapters


integration = sys.modules[adapters.climate.__package__]
binary_sensor = integration.binary_sensor


class HeatingDemandTests(unittest.TestCase):
    def make_coordinator(self, payload):
        entry = types.SimpleNamespace(entry_id="synthetic", data={"connection": "cloud"}, title="PT32")
        return types.SimpleNamespace(entry=entry, data=adapters.protocol.decode_status(payload), last_update_success=True,
                                     client=types.SimpleNamespace(read=AsyncMock(), set_temperature=AsyncMock(), set_automatic=AsyncMock()))

    def test_relay_state_tracks_reported_bit_independently_of_auto_and_target(self):
        for automatic in (0, 1):
            for target in (20, 60):
                for relay in (False, True):
                    raw = bytearray((21, 0, 0, 3, automatic, target, 0x40 if relay else 0, 0))
                    coordinator = self.make_coordinator(raw)
                    entity = binary_sensor.PT32HeatingDemand(coordinator)
                    with self.subTest(automatic=automatic, target=target, relay=relay):
                        self.assertIs(entity.is_on, relay)
                        self.assertEqual(entity._attr_unique_id, "synthetic_heating_demand")

    def test_coordinator_updates_change_the_sensor_without_extra_communication(self):
        coordinator = self.make_coordinator(bytes.fromhex("1300000300260020"))
        entity = binary_sensor.PT32HeatingDemand(coordinator)
        self.assertFalse(entity.is_on)
        coordinator.data = adapters.protocol.decode_status(bytes.fromhex("1300000300264020"))
        self.assertTrue(entity.is_on)
        coordinator.data = adapters.protocol.decode_status(bytes.fromhex("1300000300260020"))
        self.assertFalse(entity.is_on)
        coordinator.client.read.assert_not_awaited()
        coordinator.client.set_temperature.assert_not_awaited()
        coordinator.client.set_automatic.assert_not_awaited()

    def test_failed_poll_marks_sensor_unavailable_instead_of_reporting_off(self):
        coordinator = self.make_coordinator(bytes.fromhex("1300000300264020"))
        entity = binary_sensor.PT32HeatingDemand(coordinator)
        self.assertTrue(entity.available)
        coordinator.last_update_success = False
        self.assertFalse(entity.available)
        self.assertTrue(entity.is_on)
        coordinator.last_update_success = True
        self.assertTrue(entity.available)
