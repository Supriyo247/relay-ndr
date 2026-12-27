"""Single-instance pilot server. Tenant secrets never enter SQLite or logs."""

import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import agent
import tms

DB = os.getenv("DB_PATH", "relay.db")
KEY = os.getenv("TMS_API_KEY", "")
ADMIN = os.getenv("OPS_TOKEN", "")
WAIT = int(os.getenv("REMINDER_SECONDS", "1800"))
vault = {}
SIGNING_KEY = secrets.token_bytes(32)


def chat_token(i):
    return i + "." + hmac.digest(SIGNING_KEY, i.encode(), "sha256").hex()


def customer_view(c):
    return dict(
        brand=c["brand"],
        suffix=c["awb"][-4:],
        lang=c["lang"],
        status=c["status"],
        events=[e for e in c["events"] if e["who"] != "system"],
    )


locks = [threading.RLock() for _ in range(127)]


def lock(i):
    return locks[hash(i) % len(locks)]


def db():
    return sqlite3.connect(DB, timeout=20)


def load(i):
    with db() as con:
        row = con.execute("select doc from cases where id=?", (i,)).fetchone()
    if not row:
        raise LookupError
    return json.loads(row[0])


def save(c):
    with db() as con:
        con.execute(
            "insert into cases values(?,?,?,?) on conflict(id) do update set status=excluded.status, doc=excluded.doc",
            (c["id"], c["scope"], c["status"], json.dumps(c, ensure_ascii=False)),
        )


def event(c, who, text):
    if text:
        c["events"].append(dict(who=who, text=text, at=time.time()))


def start(row, key="", scope="demo"):
    tenant = tms.digest(key)
    i = tms.digest(tenant + ":" + row["ndr_id"] + ":" + scope)[:32]
    with lock(i):
        if key:
            vault[tenant] = key
        try:
            return load(i)
        except LookupError:
            pass
        c = dict(
            id=i,
            scope=scope,
            tenant=tenant,
            ndr=row["ndr_id"],
            awb=row["awb"],
            brand=row["brand"],
            city=row["address"]["city"],
            reason=row["reason_code"],
            lang=row["customer"].get("preferred_language") or "en",
            status="waiting",
            events=[],
            created=time.time(),
            action="",
        )
        if c["lang"] not in agent.policy(c)["languages"]:
            c["lang"] = agent.policy(c)["languages"][0]
        event(c, "system", "NDR received · " + c["reason"].replace("_", " ").title())
        event(c, "agent", agent.opening(c))
        save(c)
        return c


def init():
    with db() as con:
        con.execute("pragma journal_mode=WAL")
        con.execute(
            "create table if not exists cases(id text primary key,scope text,status text,doc text)"
        )
    if KEY:
        vault[tms.digest(KEY)] = KEY
    for n, (brand, city, lang, reason) in enumerate(
        [
            ("Wakefit", "Mumbai", "en", "CUSTOMER_NOT_REACHABLE"),
            ("boAt", "Delhi", "hinglish", "COD_NOT_READY"),
            ("Plum", "Chennai", "ta", "ADDRESS_ISSUE"),
            ("Bewakoof", "Pune", "hi", "CUSTOMER_REFUSED"),
            ("Noise", "Bengaluru", "en", "FUTURE_DELIVERY_REQUESTED"),
            ("Mokobara", "Mumbai", "en", "ADDRESS_ISSUE"),
        ]
    ):
        start(
            dict(
                brand=brand,
                address=dict(city=city),
                customer=dict(preferred_language=lang),
                reason_code=reason,
                awb="DLV84021" + str(n),
                ndr_id="demo" + str(n),
            )
        )


def readback(c):
    """Read from the transport system on demand. Never expose raw detail/PII."""
    key = vault.get(c["tenant"])
    if not key:
        raise tms.TmsError(503)
    r = tms.call(key, "shipments/" + c["awb"])
    if r.get("awb") != c["awb"]:
        raise tms.TmsError(502)
    booking = r.get("next_attempt") or {}
    return {
        "status": r.get("status"),
        "slot": booking.get("slot"),
        "date": booking.get("date"),
        "payment": r.get("payment_mode"),
        "opted_out": bool(r.get("opted_out")),
        "events": [
            {"at": item.get("at"), "event": item.get("event")}
            for item in r.get("timeline", [])
        ],
    }


def commit(c):
    action, data, token = c["outbox"]
    if c["scope"] != "demo":
        key = vault.get(c["tenant"])
        if not key:
            raise tms.TmsError(503)
        if action == "reattempt" and not agent.allowed(
            agent.date.fromisoformat(data["date"])
        ):
            raise tms.TmsError(422)
        tms.call(key, "shipments/" + c["awb"] + "/" + action, data, token)
    c.pop("outbox")
    c["action"] = action
    c["finished"] = time.time()
    event(
        c,
        "system",
        ("Simulated · " if c["scope"] == "demo" else "TMS accepted · ") + action,
    )


def deliver(c, text):
    if c["status"] == "opted out" and "outbox" not in c:
        return ""
    if not agent.stopped(text) and c["status"] in ("closed", "resolved"):
        return ""
    if text == "retry" and "outbox" in c:
        event(c, "system", "Retry requested")
    else:
        event(c, "customer", text)
        c["replied"] = True

    def check(pin):
        if c["scope"] == "demo":
            return pin not in ("999999", "123456")
        try:
            return (
                tms.call(vault[c["tenant"]], "pincodes/" + pin).get("serviceable")
                is True
            )
        except tms.TmsError as e:
            if e.args[0] in (400, 404, 422):
                return False
            raise

    def write(action, data):
        token = tms.digest(
            c["tenant"] + c["ndr"] + action + json.dumps(data, sort_keys=True)
        )
        c["outbox"] = [action, data, token]
        event(c, "system", "Confirmed request · " + action)
        save(c)
        commit(c)

    try:
        if "outbox" in c and not agent.stopped(text):
            if c["outbox"][0] == "opt-out" or re.fullmatch(
                "yes|confirm|retry", text, re.I
            ):
                commit(c)
                c["status"] = "opted out" if c["action"] == "opt-out" else "resolved"
                msg = "" if c["status"] == "opted out" else agent.say(c, "done")
            else:
                msg = ""
        else:
            msg = agent.reply(c, text, check, write)
    except (tms.TmsError, KeyError) as e:
        c["status"] = "opted out" if c["status"] == "opted out" else "review"
        if "outbox" in c:
            event(c, "system", "TMS unavailable · verify before retry")
        else:
            c["status"] = "active"
            event(c, "system", "PIN check unavailable · ask customer to resend PIN")
        save(c)
        raise tms.TmsError(503) from e
    event(c, "agent", msg)
    save(c)
    return msg


def tick(c, now):
    if c["status"] != "waiting" or c.get("replied"):
        return
    if not c.get("reminded") and now - c["created"] >= WAIT:
        event(c, "agent", agent.say(c, "reminder") + agent.opening(c))
        c["reminded"] = now
    elif c.get("reminded") and now - c["reminded"] >= WAIT:
        event(c, "system", "No reply · assigned to desk")
        c["status"] = "human"
    else:
        return
    return True


def reminders():
    while True:
        with db() as con:
            ids = con.execute("select id from cases where status='waiting'").fetchall()
        for (i,) in ids:
            with lock(i):
                c = load(i)
                if tick(c, time.time()):
                    save(c)
        time.sleep(min(15, WAIT))


def poll():
    global KEY
    if not KEY and os.getenv("AUTO_SANDBOX") == "1":
        import urllib.request

        while not KEY:
            try:
                req = urllib.request.Request(
                    tms.BASE + "sandbox/tenants",
                    b'{"name":"Relay showcase"}',
                    {"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=12) as res:
                    KEY = json.load(res)["api_key"]
            except (OSError, ValueError, KeyError):
                time.sleep(45)
    while KEY:
        try:
            for row in tms.feed(KEY):
                start(row, KEY, desk())
        except (tms.TmsError, KeyError):
            print("Feed temporarily unavailable", flush=True)
        time.sleep(120)


def desk():
    # Only a disposable synthetic tenant can be opened without credentials.
    return (
        "showcase"
        if not os.getenv("TMS_API_KEY") and os.getenv("AUTO_SANDBOX") == "1"
        else "ops"
    )


def messages(msg):
    return {"messages": [{"text": msg}] if msg else []}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, status=200):
        html = isinstance(data, bytes)
        body = data if html else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header(
            "Content-Type",
            ("text/html" if html else "application/json") + "; charset=utf-8",
        )
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_api(self):
        path = self.path.split("?")[0].rstrip("/")
        post = self.command == "POST"
        if path == "":
            return self.send(Path("index.html").read_bytes())
        if path == "/chat":
            return self.send(Path("chat.html").read_bytes())
        if path == "/health":
            return self.send({"ok": True})
        size = int(self.headers.get("Content-Length", "0"))
        if size > 8192 or size < 0:
            raise ValueError
        if post and self.headers.get_content_type() != "application/json":
            raise ValueError
        b = json.loads(self.rfile.read(size)) if size else {}
        if not isinstance(b, dict):
            raise ValueError
        if path == "/api/chat":
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            i = token.partition(".")[0]
            if not re.fullmatch("[a-f0-9]{32}", i) or not secrets.compare_digest(
                token, chat_token(i)
            ):
                raise LookupError
            with lock(i):
                c = load(i)
                if post:
                    text = b["text"].strip()
                    if not 0 < len(text) <= 1200:
                        raise ValueError
                    deliver(c, text)
                return self.send(customer_view(c))
        ev = path.startswith("/api/eval/")
        if ev and (not post or os.getenv("ENABLE_EVAL") != "1"):
            raise LookupError
        scope = (
            "ops"
            if ADMIN
            and secrets.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + ADMIN
            )
            else "demo"
        )
        if (
            self.headers.get("Authorization") == "Bearer showcase"
            and desk() == "showcase"
        ):
            scope = "showcase"
        if path == "/api/cases" and not post:
            if self.headers.get("Authorization") and scope == "demo":
                return self.send({"error": "Unauthorized"}, 403)
            with db() as con:
                rows = [
                    json.loads(r[0])
                    for r in con.execute(
                        "select doc from cases where scope=? order by rowid asc",
                        (scope,),
                    )
                ]
            keys = "id awb brand city reason lang status created finished action replied".split()
            outbound = sum(
                e["who"] in ("agent", "desk") for r in rows for e in r["events"]
            )
            return self.send(
                dict(
                    outbound=outbound,
                    unit_cost=float(os.getenv("MESSAGE_COST_INR", "0.25")),
                    scope=scope,
                    showcase=desk() == "showcase",
                    cases=[
                        dict({k: r.get(k) for k in keys}, chat=chat_token(r["id"]))
                        for r in rows
                    ],
                )
            )
        if path == "/api/fresh" and post and scope == "showcase" and KEY:
            source = load(b["id"])
            if source["scope"] not in ("demo", "showcase"):
                raise LookupError
            row = tms.call(
                KEY,
                "sandbox/ndr",
                dict(
                    reason_code=source["reason"],
                    language=source["lang"],
                    customer_name="Pilot Customer",
                ),
                uuid.uuid4().hex,
            )
            return self.send({"id": start(row, KEY, scope)["id"]})
        if path == "/api/demo" and post:
            source = load(b["id"])
            if source["scope"] != "demo":
                raise LookupError
            c = start(
                dict(
                    brand=source["brand"],
                    address=dict(city=source["city"]),
                    customer=dict(preferred_language=source["lang"]),
                    reason_code=source["reason"],
                    awb="DLV" + str(uuid.uuid4().int)[:8],
                    ndr_id=uuid.uuid4().hex,
                )
            )
            return self.send({"id": c["id"]})
        if path == "/api/eval/conversations":
            key, awb = b["tms_api_key"], b["awb"]
            if not re.fullmatch("[A-Za-z0-9_-]{1,80}", awb) or not re.fullmatch(
                "[!-~]{1,512}", key
            ):
                raise ValueError
            row = next((r for r in tms.feed(key, awb) if r["awb"] == awb), None)
            if not row:
                raise LookupError
            c = start(row, key, desk() if key == KEY else "eval")
            return self.send(
                dict(
                    conversation_id=c["id"],
                    **messages(
                        c["events"][1]["text"] if c["status"] == "waiting" else ""
                    ),
                )
            )
        m = re.fullmatch(
            r"/api/(eval/conversations|cases)/([a-f0-9]{32})(?:/(messages|takeover|resume|operator|retry|verify))?",
            path,
        )
        if not m:
            raise LookupError
        _, i, op = m.groups()
        with lock(i):
            c = load(i)
            if ev:
                if op != "messages" or c["scope"] not in ("eval", "ops", "showcase"):
                    raise LookupError
            elif c["scope"] != scope:
                raise LookupError
            if op == "verify" and not post and scope in ("showcase", "ops"):
                return self.send(readback(c))
            if not post and not op:
                return self.send(c["events"])
            if not post:
                raise LookupError
            if op in ("messages", "operator"):
                text = b["text"].strip()
                if not 0 < len(text) <= 1200:
                    raise ValueError
                if op == "messages":
                    return self.send(messages(deliver(c, text)))
                if c["status"] != "human" or text not in [
                    "I am checking with the courier.",
                    "Please confirm a convenient delivery time.",
                    "Thank you for your patience.",
                ]:
                    raise ValueError
                event(c, "desk", text)
            elif op == "retry" and "outbox" in c:
                return self.send(messages(deliver(c, "retry")))
            elif (
                op in ("takeover", "resume")
                and c["status"] in ("waiting", "confirm", "active", "human")
                and "outbox" not in c
            ):
                c.pop("pending", None)
                c.pop("slot", None)
                c.pop("day", None)
                c["status"] = "human" if op == "takeover" else "active"
                event(
                    c,
                    "system",
                    "Desk took over" if op == "takeover" else "Automation resumed",
                )
            else:
                raise ValueError
            save(c)
            return self.send({"ok": True})

    def do_GET(self):
        try:
            self.handle_api()
        except tms.TmsError as e:
            self.send({"error": "TMS request failed"}, e.args[0])
        except LookupError:
            self.send({"error": "Not found"}, 404)
        except (TypeError, AttributeError, ValueError):
            self.send({"error": "Invalid request"}, 400)
        except Exception:
            self.send({"error": "Internal error"}, 500)

    do_POST = do_GET


if __name__ == "__main__":
    init()
    for task in (poll, reminders):
        threading.Thread(target=task, daemon=True).start()
    ThreadingHTTPServer(
        ("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler
    ).serve_forever()
