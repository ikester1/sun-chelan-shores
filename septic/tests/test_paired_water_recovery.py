"""A station can recover while the household still has a High Water restriction."""

from core.homeowner_status import recovery_advice, status_advice
from tests.delivery_fixture import PairedDelivery
from tests.observations import sample, sand


class PairedWaterRecovery(PairedDelivery):
    def check_recovery(self, recovering: int) -> None:
        """Keep one station high while the other completes its normal-level checks."""
        high = (
            sample(high_water=True, lead_request=True, s2_request=True, pump2_running=True),
            sand(high_water=True, stop_supply=True, lead_request=True, lag_output=True),
        )
        idle = (sample(), sand())
        for second in range(1, 363):
            self.clock.t = second
            for index, engine in enumerate(self.engines):
                full = second == 1 if index == recovering else second >= 200
                engine.step(high[index] if full else idle[index])
                engine.messaging_progress()
            if second == 360:
                self.a.station_link.ping(None)
            if second == 362:
                self.delivered.clear()
            self.flush()
        source, other = self.engines[recovering], self.engines[1 - recovering]
        self.assertNotIn("high_water", source.s["alarms"])
        self.assertIn("high_water", other.s["alarms"])
        self.assertEqual(status_advice(source.snapshot()), "stop")
        self.assertEqual(len(self.delivered), 1)
        message = self.delivered[0]
        self.assertIn(source.c["system_name"] + "\nSTOP WATER USE\n", message)
        self.assertIn(other.c["system_name"], message)
        self.assertNotIn("limit water use", message.lower())

    def test_lift_recovers_first(self) -> None:
        """Check Lift Station's own subscriber delivery."""
        self.check_recovery(0)

    def test_sand_recovers_first(self) -> None:
        """Check Sand Filter's recovery delivered through Lift Station."""
        self.check_recovery(1)

    def test_partner_clearance_and_unavailable_readings(self) -> None:
        """Missing confirmation cannot end a known STOP or create one by itself."""
        self.b.step(sand(high_water=True, lag_output=True, stop_supply=True, lead_request=True))
        self.flush()
        for second in range(1, 302):
            self.clock.t = second
            self.a.step(sample())
            self.b.step(sand(stop_supply=True, lead_request=True))
            if second in (300, 301):
                self.a.station_link.ping(None)
            self.flush()
            if second in (300, 301):
                state = self.a.snapshot()
                self.assertEqual(recovery_advice(state), "stop" if second == 300 else "peer_tank")
        self.clock.t += 301
        self.a.step(sample())
        self.assertEqual(recovery_advice(self.a.snapshot()), "stop")
