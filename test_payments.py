import unittest

from payments import split_ref, tag_ref, to_atestfet, verify_transfer

WALLET = "fetch1scout"


def tx(to=WALLET, amount="10000000000000000", denom="atestfet", code=0):
    return {"tx": {"body": {"messages": [{"@type": "/cosmos.bank.v1beta1.MsgSend", "from_address": "fetch1desk",
                                          "to_address": to, "amount": [{"denom": denom, "amount": amount}]}]}},
            "tx_response": {"code": code}}


class Verify(unittest.TestCase):
    def test_enough_to_our_wallet(self):
        self.assertTrue(verify_transfer(tx(), WALLET, to_atestfet("0.01")))

    def test_too_little(self):
        self.assertFalse(verify_transfer(tx(amount="1000"), WALLET, to_atestfet("0.01")))

    def test_someone_elses_wallet(self):
        self.assertFalse(verify_transfer(tx(to="fetch1other"), WALLET, to_atestfet("0.01")))

    def test_failed_transaction(self):
        self.assertFalse(verify_transfer(tx(code=5), WALLET, to_atestfet("0.01")))

    def test_wrong_token(self):
        self.assertFalse(verify_transfer(tx(denom="uatom"), WALLET, to_atestfet("0.01")))


class Amounts(unittest.TestCase):
    def test_fet_to_smallest_unit(self):
        self.assertEqual(to_atestfet("0.01"), 10**16)
        self.assertEqual(to_atestfet("1"), 10**18)


class Refs(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(split_ref(tag_ref("ab12", "Should I build X?")), ("ab12", "Should I build X?"))

    def test_untagged_text(self):
        self.assertEqual(split_ref("hello"), (None, "hello"))


if __name__ == "__main__":
    unittest.main()
