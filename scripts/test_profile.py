import unittest
from datetime import date, timedelta

from profile_stats import aggregate, months_for, render
from xml.etree import ElementTree


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.end = date(2024, 3, 5)
        self.days = [
            {"date": d.isoformat(), "contributionCount": {date(2023, 4, 1): 3, date(2024, 2, 29): 1, self.end: 5}.get(d, 0)}
            for i in range(340) if (d := date(2023, 4, 1) + timedelta(days=i)) <= self.end
        ]
        self.repos = [
            {"isFork": False, "primaryLanguage": {"name": "C&X"}},
            {"isFork": False, "primaryLanguage": None},
            {"isFork": True, "primaryLanguage": {"name": "Python"}},
        ]

    def test_rolling_months(self):
        self.assertEqual(months_for(self.end)[0], "2023-04")
        self.assertEqual(months_for(date(2027, 1, 2))[-2:], ["2026-12", "2027-01"])
        s = aggregate(self.end, self.days, self.repos)
        self.assertEqual(s["counts"], [3] + [0] * 9 + [1, 5])
        self.assertEqual((s["active"], s["total"], s["original"]), (3, 3, 2))
        self.assertEqual(s["languages"], [("C&X", 1)])
        for mobile in (False, True):
            svg = render(s, mobile)
            ElementTree.fromstring(svg)
            self.assertIn("C&amp;X", svg)
            self.assertNotIn(">Python 1<", svg)

    def test_missing_or_duplicate_days(self):
        for days in (self.days[1:], self.days + self.days[:1]):
            with self.assertRaises(ValueError):
                aggregate(self.end, days, self.repos)

    def test_zero_activity(self):
        for day in self.days:
            day["contributionCount"] = 0
        s = aggregate(self.end, self.days, [])
        self.assertEqual(s["active"], 0)
        ElementTree.fromstring(render(s, False))
