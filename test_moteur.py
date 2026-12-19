import unittest

from moteur import DUREE_MIN, format_duree, parse_duree, pas_appuis, pas_duree


class TestDurees(unittest.TestCase):
    def test_parse(self):
        for txt, s in [("30", 30), ("30s", 30), ("2m", 120), ("2 min", 120), ("1:30", 90),
                       ("1h30", 5400), ("1:00:00", 3600), ("0.5", 0.5), (" 2 MIN ", 120)]:
            self.assertEqual(parse_duree(txt), s, txt)

    def test_parse_invalide(self):
        for txt in ["", "abc", "-5", "0", "0.05", "1:75"]:
            self.assertIsNone(parse_duree(txt), txt)

    def test_format(self):
        for s, txt in [(0.5, "0.5 s"), (30, "30 s"), (120, "2 min"), (150, "2 min 30"),
                       (3600, "1 h"), (5400, "1 h 30")]:
            self.assertEqual(format_duree(s), txt)

    def test_pas(self):
        self.assertEqual(pas_duree(5, +1), 6)
        self.assertEqual(pas_duree(30, +1), 35)
        self.assertEqual(pas_duree(120, +1), 150)
        self.assertEqual(pas_duree(600, +1), 660)
        self.assertEqual(pas_duree(1, -1), DUREE_MIN)
        self.assertEqual(pas_appuis(5, +1), 6)
        self.assertEqual(pas_appuis(100, +1), 110)
        self.assertEqual(pas_appuis(1, -1), 1)

    def test_pas_descendant(self):
        self.assertEqual(pas_duree(10, -1), 9)
        self.assertEqual(pas_duree(60, -1), 55)
        self.assertEqual(pas_duree(600, -1), 570)
        self.assertEqual(pas_appuis(101, -1), 100)
        self.assertEqual(pas_appuis(100, -1), 99)


if __name__ == "__main__":
    unittest.main()
