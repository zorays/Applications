import unittest
from unittest.mock import patch
import quote_ai as ai


class Workflow(unittest.TestCase):
    product = {"name":"Example X10 650 W","id":"p","sku":"x10","rate":40,
               "rateUnit":"per watt","currency":"PKR","available":True}

    def test_new_variant(self):
        spec = {"requests":[{"kind":"panel","query":"X10 650 W","qty":21}]}
        with patch.object(ai,"model",side_effect=[spec,{"id":"p"}]), patch.object(ai,"catalog",return_value={"p":self.product}):
            row, = ai.resolve("Name: Customer\nPanels: X10 650 W")
        self.assertEqual(row[:7], ["panel","p","x10","Example X10 650 W",650,26000,"per watt"])
        self.assertEqual(row[8],21)

    def test_hallucinated_id(self):
        with patch.object(ai,"model",return_value={"id":"bad"}), patch("builtins.input",return_value=""):
            with self.assertRaises(ValueError):
                ai.choose("panel","X10",{"p":self.product})

    def test_multiple_ratings(self):
        self.assertEqual(ai.measured({"name":"5 kW or 8 kW inverter"}, "inverter"),0)
        self.assertFalse(ai.eligible(dict(self.product,available=False)))
        self.assertFalse(ai.eligible(dict(self.product,currency="USD")))

    def test_no_fabricated_request(self):
        spec={"requests":[{"kind":"battery","query":"made-up brand","qty":1}]}
        with patch.object(ai,"model",return_value=spec), patch.object(ai,"catalog",return_value={}):
            with self.assertRaises(ValueError):
                ai.resolve("Battery 5 kWh")


if __name__=="__main__":
    unittest.main()
