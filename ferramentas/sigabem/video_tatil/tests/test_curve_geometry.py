import unittest
from tatil.curve_geometry import turn_measurement


class CurveTests(unittest.TestCase):
    def test_left_turn_and_straight(self):
        quad=[[100,100],[200,100],[200,200],[100,200]]
        self.assertAlmostEqual(turn_measurement(quad+[[100,250],[200,250],[200,250],[200,150]])['signed_turn_deg'],90)
        self.assertAlmostEqual(turn_measurement(quad+[[100,250],[200,250],[200,250],[300,250]])['signed_turn_deg'],0)
    def test_invalid_reference(self):
        with self.assertRaises(ValueError):turn_measurement([[0,0]]*8)

if __name__=='__main__':unittest.main()
