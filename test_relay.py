import io
import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import agent
import server
import tms


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for p in [
            patch.object(server, "DB", temp.name + "/test.db"),
            patch.object(agent, "today", lambda: date(2026, 12, 28)),
            patch.dict(os.environ, ENABLE_EVAL="1"),
        ]:
            p.start()
            self.addCleanup(p.stop)
        server.init()
        self.row = dict(
            brand="Test",
            ndr_id="n1",
            awb="awb1",
            address={"city": "Delhi"},
            customer={"preferred_language": "en"},
            reason_code="CUSTOMER_NOT_REACHABLE",
        )
        self.c = server.start(self.row)

    def send(self, text):
        return server.deliver(self.c, text)

    def test_no_write_without_consent(self):
        self.send("Tomorrow morning")
        self.assertEqual(self.c["action"], "")
        self.send("no")
        self.send("yes")
        self.assertEqual(self.c["action"], "")

    def test_range_and_sunday(self):
        self.assertFalse(agent.allowed(date(2027, 1, 1)))
        with patch.object(agent, "today", lambda: date(2026, 12, 26)):
            self.send("tomorrow morning")
            self.assertNotIn("pending", self.c)
            self.send("parso shaam")
            self.assertEqual(self.c["pending"][1]["date"], "2026-12-28")

    def test_changes_before_confirmation(self):
        self.send("tomorrow morning")
        self.send("actually evening")
        self.assertEqual(self.c["pending"][1]["slot"], "evening")
        self.send("yes")
        self.send("yes")
        self.assertEqual(self.c["action"], "reattempt")
        self.assertEqual(sum("Simulated" in e["text"] for e in self.c["events"]), 1)

    def test_optout_preempts_takeover(self):
        self.c["status"] = "human"
        self.assertEqual(self.send("please STOP"), "")
        self.assertEqual(self.send("tomorrow morning"), "")
        self.assertEqual(self.c["action"], "opt-out")
        self.assertFalse(server.tick(self.c, self.c["created"] + 99999))

    def test_late_stop(self):
        self.send("cancel it")
        self.send("yes")
        self.send("STOP")
        self.assertEqual(self.c["status"], "opted out")

    def test_no_reply(self):
        for step in [1, 1, 2, 3]:
            server.tick(self.c, self.c["created"] + server.WAIT * step)
        self.assertEqual(self.c["status"], "human")
        self.assertEqual(len(self.c["events"]), 4)

    def test_blocked_offer(self):
        self.send("I will take it for a discount")
        self.assertNotIn("pending", self.c)
        with patch.dict(agent.BRANDS, Test=dict(actions=["rto"])):
            self.send("online payment")
            self.assertEqual(self.c["status"], "human")

    def test_unserved_pin(self):
        self.c["reason"] = "ADDRESS_ISSUE"
        self.send("Flat 6, Ridge Road, near School, pin 999999")
        self.assertNotIn("pending", self.c)
        self.send("110016")
        self.assertEqual(
            self.c["pending"][1],
            dict(
                city="Delhi",
                line1="Flat 6, Ridge Road",
                landmark="School",
                pincode="110016",
            ),
        )

    def test_lost_ack(self):
        self.c = server.start(self.row, "fake", "eval")
        self.send("kal shaam")
        seen = []

        def remote(req, **kwargs):
            seen.append(req.get_header("Idempotency-key"))
            if len(seen) == 1:
                raise TimeoutError()
            return io.BytesIO(b"{}")

        with (
            patch("urllib.request.urlopen", side_effect=remote),
            patch("tms.time.sleep"),
        ):
            self.send("Haan")
        self.assertTrue(seen[0])
        self.assertEqual(seen, [seen[0], seen[0]])
        self.assertEqual(server.load(self.c["id"])["status"], "resolved")

    def test_retry_journal(self):
        self.c = server.start(self.row, "fake", "eval")
        self.send("tomorrow morning")
        with patch("tms.call", side_effect=[tms.TmsError(503), {}]) as write:
            with self.assertRaises(tms.TmsError):
                self.send("yes")
            self.c = server.load(self.c["id"])
            self.assertEqual(self.c["status"], "review")
            self.send("retry")
            self.assertEqual(write.call_args_list[0], write.call_args_list[1])

    def test_http_concurrent_confirmations(self):
        http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)

        def post(path, **data):
            req = Request(
                "http://127.0.0.1:%s/api/eval/conversations" % http.server_port + path,
                json.dumps(data).encode(),
                {"Content-Type": "application/json"},
            )
            return json.load(urlopen(req, timeout=3))

        with (
            patch("tms.feed", return_value=[self.row]),
            patch("tms.call", return_value={}) as write,
        ):
            result = post("", awb="awb1", tms_api_key="test_key")
            path = "/" + result["conversation_id"] + "/messages"
            post(path, text="tomorrow morning")
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(lambda _: post(path, text="yes"), range(4)))
            self.assertEqual(write.call_count, 1)
            self.assertEqual(sum(bool(r["messages"]) for r in results), 1)

    def test_pagination(self):
        with patch(
            "tms.call",
            side_effect=[dict(data=[1], next_page=2), dict(data=[2], next_page=None)],
        ):
            self.assertEqual(list(tms.feed("test")), [1, 2])

    def test_429_then_500(self):
        errors = [
            HTTPError("x", 429, "limited", {"Retry-After": "7"}, None),
            HTTPError("x", 500, "temporary", {}, None),
            io.BytesIO(b"{}"),
        ]
        with (
            patch("urllib.request.urlopen", side_effect=errors),
            patch("tms.time.sleep") as sleep,
        ):
            tms.call("test", "ndr")
            self.assertGreaterEqual(sleep.call_args_list[0].args[0], 7)
            self.assertEqual(sleep.call_count, 2)

    def test_throttle(self):
        with (
            patch("tms.time.monotonic", side_effect=[0] * 31 + [61]),
            patch("tms.time.sleep") as sleep,
        ):
            for _ in range(31):
                tms.throttle("unique")
            sleep.assert_called_once()

    def test_fuzzy_suggestion_has_no_authority(self):
        self.assertIn(
            "house number", self.send("The courier went to the wrong building")
        )
        self.assertNotIn("pending", self.c)
        self.send("yes")
        self.assertFalse(self.c["action"])

    def test_negated_schedule(self):
        self.send("not tomorrow morning")
        self.assertNotIn("pending", self.c)

    def test_customer_view_has_no_internal_data(self):
        view = server.customer_view(self.c)
        self.assertNotIn("tenant", view)
        self.assertNotIn("id", view)
        self.assertTrue(all(e["who"] != "system" for e in view["events"]))

    def test_readback_excludes_address_and_detail(self):
        c = server.start(self.row, "fake", "ops")
        with patch(
            "tms.call",
            return_value={
                "awb": "awb1",
                "address": {"line1": "private"},
                "timeline": [{"event": "ADDRESS_UPDATED", "detail": "private"}],
            },
        ):
            result = server.readback(c)
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(result["events"][0]["event"], "ADDRESS_UPDATED")

    def test_pin_lookup_outage_is_recoverable(self):
        self.c = server.start(
            dict(self.row, reason_code="ADDRESS_ISSUE"), "fake", "eval"
        )
        with patch("tms.call", side_effect=[tms.TmsError(503), {"serviceable": True}]):
            with self.assertRaises(tms.TmsError):
                self.send("110016")
            self.assertEqual(self.c["status"], "active")
            self.send("Flat 4, Rose Road, near School, pin 110016")
            self.assertEqual(self.c["status"], "confirm")
