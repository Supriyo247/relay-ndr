# Relay · Dellivery NDR rescue

A failed delivery starts a multilingual web chat. The customer confirms a new attempt, fixes an address, requests a prepaid link or confirms a return. The desk sees each step and can take over. Relay uses local language processing and a fixed set of TMS actions.

[Live desk](https://relay-ndr-j2l6.onrender.com/) · [TMS sandbox](https://relay-ndr-j2l6.onrender.com/#sandbox) · [Architecture](ARCHITECTURE.md) · [Discovery note](docs/discovery.md) · [Deploy on Render](https://render.com/deploy?repo=https://github.com/Supriyo247/relay-ndr)

## Try it in 90 seconds

1. Open the app. No login is needed for synthetic data. **Demo workspace** uses simulated writes. **TMS sandbox** uses a disposable external tenant when AUTO_SANDBOX is enabled. Initial population takes time.
2. Pick an unreachable shipment. Choose **New case** if the selected chat has ended or been handed off. Open **Open customer chat** in a second tab. Send “kal shaam” and check the date. If tomorrow is Sunday use “parso shaam”. Change the slot before confirming, then reply “Haan”. Check the activity timeline in the desk. In TMS sandbox, press **Verify in TMS** to read the courier system directly. This view excludes raw address details.
3. Filter for address issues. Try “Flat 12, Park Road, near SBI ATM, pin 56003”, then “560038”. The app should keep the other fields and ask for confirmation.
4. Take over another case. Send a desk template. Try STOP from the customer tab. The desk must stop responding. Use only fictional data in both public workspaces.

## Run locally

Python 3.11+ with the standard library. No package install, API subscription or LLM key is required. Run from the repository root. The app reads environment variables directly. See [.env.example](.env.example).

```powershell
$env:ENABLE_EVAL="1"
$env:AUTO_SANDBOX="1"
python server.py
```

```bash
ENABLE_EVAL=1 AUTO_SANDBOX=1 python3 server.py
```

Open http://localhost:8080. The health endpoint is /health. For offline development omit AUTO_SANDBOX. Run one process only.

| Setting | Use |
| --- | --- |
| ENABLE_EVAL | Set to 1 for the required test routes. Off by default. |
| AUTO_SANDBOX | Set to 1 for a disposable public TMS tenant on startup. Only use with fictional data. |
| TMS_API_KEY and OPS_TOKEN | Optional private sandbox and private desk token. Set both in the hosting environment. Select Private desk and enter the token. No hardcoded credentials. |
| DB_PATH | SQLite file, default relay.db. Use a persistent volume for durable state. |
| REMINDER_SECONDS | Default 1800. Set to 15 locally to see a reminder and desk handoff in about 30–45 seconds. |
| MESSAGE_COST_INR | Default 0.25, an illustrative outbound message price. |
| PORT | Defaults to 8080. Render supplies its own port. |

Render Blueprint uses render.yaml. For manual deployment use Python, build command `python -m compileall -q agent.py server.py tms.py`, start command `python server.py`, and set ENABLE_EVAL and AUTO_SANDBOX to 1. Keep the service online through 31 January. Free instances can sleep and lose local state. The health check confirms process availability only.

## Automated evaluator

Both requests take JSON with Content-Type application/json. Use a disposable key for the [sandbox](https://d2fx6o52qv8n2b.cloudfront.net/). Create a tenant with POST /v1/sandbox/tenants and a name. Read an open AWB from GET /v1/ndr with its bearer key.

| POST route | Request | Response |
| --- | --- | --- |
| /api/eval/conversations | `{"awb":"AWB_HERE","tms_api_key":"KEY_HERE"}` | `{"conversation_id":"…","messages":[{"text":"…"}]}` |
| /api/eval/conversations/{id}/messages | `{"text":"Tomorrow morning"}` | `{"messages":[{"text":"…"}]}` |

Confirm in a separate message. Write-backs finish before success is returned. STOP returns an empty messages array. Upstream failure can produce HTTP 503. Verify before retry. Eval keys are kept in memory. A new process needs a new start request.

## Validation

```bash
python -m unittest -v
python evaluate.py /path/to/sample_conversations.jsonl
```

Get the [pilot pack](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797841775583-dellivery_pack_v1.1.zip) separately. Public source excludes datasets, customer files, keys and databases.

19 regression tests cover concurrent confirmation, lost acknowledgements, retry keys, rate limits, handoff, consent and safety. Offline development replay passed 300/300 supplied examples after iteration. The harness fixes Monday 28 Dec 2026 as the reference day and accepts well-formed PINs offline. It checks actions, slot/date, address fields, invalid PIN prompts and silent-case transitions. It does not estimate hidden-test accuracy. Live sandbox checks separately observed REATTEMPT_SCHEDULED, ADDRESS_UPDATED, PAYMENT_LINK_SENT, RTO_CONFIRMED and CUSTOMER_OPTED_OUT.

## Status and limitations

- M1–M2. Discovery, paginated polling, rolling per-key limit, bounded retries and a persisted write journal.
- M3–M4. English, Hinglish, Hindi and Tamil. Confirmation, one reminder, escalation, event history and TMS updates. Unsupported phrasing can require clarification.
- M5–M6. Searchable desk, filters, takeover, approved templates, silent opt-out and no third-party AI prompts or request-body logging. The local case store contains chat content. Use synthetic data only.
- G1–G2. Offline replay and configurable cost estimate. Edit brands.json to set tone, languages and allowed actions. Restart after editing.
- Bonus. Hindi and Tamil script, live PIN serviceability. No outbound voice calls or production WhatsApp integration.

Contacted counts opened chats. Resolved includes confirmed returns. Rescued is the share of contacted cases with a scheduled attempt, address update or payment-link request. This is an operational proxy. Only a courier delivery scan proves a save. Estimated messaging cost per rescue equals outbound messages × assumed unit price / proxy rescues. No rescue means the cost is undefined.

## AI usage log

OpenAI Codex assisted with brief analysis, system design, code generation across the backend and frontend, testing, debugging and documentation. Validation included replay, a browser walkthrough, mock transport failures and direct sandbox checks. Replay exposed Tamil refusal and address parsing errors, then caught a regression in the Hinglish date pattern. The runtime classifier uses local character-trigram similarity. It may suggest a clarification and cannot authorize a TMS write. No customer message is sent to a hosted model.
