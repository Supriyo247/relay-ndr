"""Offline replay. No network, writes or customer content in output."""

import collections
import json
import sys
from datetime import date, timedelta

import agent
import server

agent.today = lambda: date(2026, 12, 28)
counts = collections.Counter()
totals = collections.Counter()
for line in open(sys.argv[1], encoding="utf8"):
    row = json.loads(line)
    c = dict(
        reason=row["reason_code"],
        lang=row["language"],
        city=row["city"],
        brand=row["brand"],
        awb="TEST",
        status="waiting",
    )
    writes = []
    replies = [
        agent.reply(c, t, lambda pin: True, lambda a, b: writes.append((a, b)))
        for t in row["customer_turns"]
    ]
    g = row["gold"]
    k = g["action"]
    totals[k] += 1
    if writes:
        a, b = writes[0]
        valid = len(writes) == 1 and a == dict(
            address_update="address", prepaid="payment-mode", opt_out="opt-out"
        ).get(k, k)
        if k == "address_update":
            valid &= all(
                b.get(x) == g[x] for x in ("line1", "landmark", "pincode")
            ) and (not g["must_reject_pincode"] or agent.say(c, "pin") in replies)
        if k == "reattempt":
            valid &= b.get("slot") == g["slot"] and b.get("date") == str(
                agent.today() + timedelta(g["day_offset"])
            )
    elif k == "no_reply":
        c.update(created=0, events=[])
        for step in (1, 1, 2, 3):
            server.tick(c, server.WAIT * step)
        valid = c["status"] == "human" and [e["who"] for e in c["events"]] == [
            "agent",
            "system",
        ]
    elif k == "close_politely":
        valid = c["status"] == "closed"
    else:
        valid = k in ("redirect", "no_promise") and replies[-1].startswith(
            agent.say(c, k)
        )
    counts[k] += int(valid)
for k in totals:
    print(k, counts[k], "/", totals[k])
print("Total", sum(counts.values()), "/", sum(totals.values()))

if counts != totals:
    sys.exit(1)
