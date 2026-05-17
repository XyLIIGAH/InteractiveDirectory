import unittest
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.rf_calculations import (
    CoaxialLine,
    Conductor,
    Dielectric,
    LCCalculator,
    MicrostripLine,
    QuarterWaveTransformer,
    StripLine,
)


class TestRFCalculations(unittest.TestCase):
    def setUp(self):
        self.fr4 = Dielectric("FR-4", epsilon_r=4.4, tan_delta=0.02)
        self.cu = Conductor("Cu", conductivity=5.8e7)

    def test_microstrip_impedance_reference_range(self):
        line = MicrostripLine(self.fr4, self.cu, frequency=2.4e9, width=3.0, height=1.6)
        z0 = line.characteristic_impedance()
        self.assertGreater(z0, 45.0)
        self.assertLess(z0, 60.0)

    def test_lc_reference_frequency(self):
        f0 = LCCalculator.resonant_frequency(10e-9, 4.4e-12)
        self.assertAlmostEqual(f0 / 1e9, 0.759, places=3)

    def test_invalid_zero_inputs_raise(self):
        with self.assertRaises(ValueError):
            LCCalculator.resonant_frequency(0, 1e-12)
        with self.assertRaises(ValueError):
            MicrostripLine(self.fr4, self.cu, frequency=0, width=1, height=1)

    def test_invalid_coax_geometry_raises(self):
        with self.assertRaises(ValueError):
            CoaxialLine(self.fr4, self.cu, frequency=1e9, inner_d=2.0, outer_d=1.0)

    def test_microstrip_extreme_frequencies_finite(self):
        """Низкие/высокие частоты: результат должен оставаться конечным и положительным."""
        for f in (100e6, 10e9, 50e9):
            line = MicrostripLine(self.fr4, self.cu, frequency=f, width=3.0, height=1.6)
            z0 = line.characteristic_impedance()
            self.assertTrue(z0 > 0 and z0 < 1e6, msg=f"z0={z0} at f={f}")

    def test_coax_impedance_reference(self):
        diel = Dielectric("Teflon", epsilon_r=2.3, tan_delta=0.0002)
        line = CoaxialLine(diel, self.cu, frequency=1e9, inner_d=1.0, outer_d=4.0)
        z0 = float(line.characteristic_impedance())
        expected = (138.0 / np.sqrt(2.3)) * np.log10(4.0)
        self.assertAlmostEqual(z0, expected, places=2)

    def test_stripline_impedance_reference(self):
        diel = Dielectric("Sub", epsilon_r=4.5, tan_delta=0.02)
        line = StripLine(diel, self.cu, frequency=2e9, width=0.3, spacing=0.8)
        z0 = float(line.characteristic_impedance())
        self.assertGreater(z0, 30.0)
        self.assertLess(z0, 120.0)

    def test_quarterwave_length_and_impedance(self):
        diel = Dielectric("FR", epsilon_r=4.0, tan_delta=0.02)
        q = QuarterWaveTransformer(50.0, 200.0, 1e9, diel)
        self.assertAlmostEqual(float(q.impedance()), 100.0, places=5)
        lam_m = 3e8 / (1e9 * np.sqrt(4.0))
        expect_mm = (lam_m / 4.0) * 1000.0
        self.assertAlmostEqual(float(q.length()), expect_mm, places=3)


if __name__ == "__main__":
    unittest.main()

