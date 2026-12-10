import unittest
from decimal import Decimal
from intake import parse, rate_rule_hits
from scenarios import outage_hours, npv, price_line


class QuoteChecks(unittest.TestCase):
    def test_address_keywords(self):
        fields = parse("Load 6000\nAddress (City) House 4, Bahria Town, Lahore")
        rules = [("logistics", "city", ["lahore"]), ("metering", "street_address", ["bahria"])]
        self.assertEqual(fields["street_address"], "House 4, Bahria Town")
        self.assertEqual(rate_rule_hits(fields, rules), [
            ("logistics", "city", "lahore"), ("metering", "street_address", "bahria")])

    def test_outages(self):
        def run(rows):
            return outage_hours(rows, capacity_kwh=10, start_soc=.9, reserve_soc=.4,
                                pr=.8, charge_eff=.9, discharge_eff=.8,
                                charge_kw=3, discharge_kw=4, backup_ac_kw=5)
        self.assertEqual(run([(8, 0, 2)]), (2, False))
        self.assertEqual(run([(1, 0, 6)]), (0, False))
        self.assertEqual(run([(1, 5, 4)]), (1, True))
        self.assertAlmostEqual(run([(1, 5, 0), (5, 0, 2)])[0], 3.4)

    def test_finance(self):
        self.assertEqual(price_line(80, .2, .1, .17)[2], Decimal("105.3"))
        self.assertAlmostEqual(npv(100, [110], .1), 0)


if __name__ == "__main__":
    unittest.main()
