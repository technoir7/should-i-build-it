"""Agent-to-agent payments over the Fetch.ai payment protocol, on the Dorado testnet. Pure helpers.

Partner agents (our front desk) pay the Scout per verdict; people chatting on ASI:One use it free.
A payment counts only once the transaction is checked on-chain: right wallet, right token, enough of it.
"""

import re
from decimal import Decimal

DENOM = "atestfet"
ATESTFET_PER_FET = 10**18
SCOUT_PRICE_FET = "0.01"
# Agents that pay for the Scout instead of using it free. Kept here so seller and buyer agree.
FRONT_DESK = "agent1q02ddc0v3stlha8pwu6eemx42qkz7077fhylyqmurpldrsacn9crzfh4rj4"
SCOUT = "agent1q0plh9zled8g6rql8a4pk9ha7fk778z2nkhlgj9n4haldu6e4nwss8getw2"
TESTNET_REST = "https://rest-dorado.fetch.ai"
EXPLORER = "https://explore-dorado.fetch.ai/transactions/"


def to_atestfet(fet):
    return int(Decimal(fet) * ATESTFET_PER_FET)


def verify_transfer(tx_json, to_wallet, min_atestfet):
    """Did this transaction succeed and send at least min_atestfet to to_wallet?"""
    if tx_json.get("tx_response", {}).get("code") != 0:
        return False
    paid = 0
    for m in tx_json.get("tx", {}).get("body", {}).get("messages", []):
        if m.get("@type") == "/cosmos.bank.v1beta1.MsgSend" and m.get("to_address") == to_wallet:
            paid += sum(int(a["amount"]) for a in m.get("amount", []) if a.get("denom") == DENOM)
    return paid >= min_atestfet


def tag_ref(ref, text):
    """Front desk -> Scout and back: a reference line so replies find the person who asked."""
    return f"[ref {ref}]\n{text}"


def split_ref(text):
    m = re.match(r"\[ref (\w+)\]\n?(.*)", text, re.S)
    return (m.group(1), m.group(2)) if m else (None, text)
