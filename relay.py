"""What the front desk sends the person who asked, given what it has already sent them.

ASI:One's chat page shows only the last message an agent sends in a turn, and the desk sends several
(hiring line, verdict, payment receipt, rival checks). So for ASI:One each message carries the report so far.
"""

ASI_RELAY = "agent1q2ueya6xfa0am2nfqsajfnapfmfjqhk0mw3uhahytkazqefakmqkqudlnze"


def outgoing(parts, body, to):
    """(parts sent so far including `body`, the text to send now)."""
    parts = parts + [body]
    return parts, "\n\n---\n\n".join(parts) if to == ASI_RELAY else body
