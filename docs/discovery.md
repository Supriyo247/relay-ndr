# Dellivery pilot | Discovery note

**Decision for Ritu:** Run a controlled four-week pilot with participating COD brands. Let customers choose a recoverable action before the next route is locked. Keep uncertain cases with Fatima’s desk and verify final results against courier scans.

## Users and workflow

| User | Current friction | What changes |
| --- | --- | --- |
| Customer | Misses a call, speaks a different language, or lacks cash | A short chat in English, Hinglish, Hindi or Tamil with an explicit confirmation |
| 40-person Gurugram desk | Chases spreadsheets, reaches roughly 35%, often after return processing starts | One queue with filterable cases, event history and immediate takeover |
| Courier and TMS team | Duplicate bookings can put the same parcel on the route twice | One stable request key per confirmed action, including on retry |
| Brand and finance | Returns cost ₹150–200 each, unsupported concessions create liability | Track verified deliveries, net avoided returns and cost per recovery |

About 18% of COD shipments fail on attempt one. That is different from the 31% pilot RTO baseline. Confirm the baseline cohort and attribution window with operations before measuring lift.

## Pilot boundaries

Poll open NDR pages, deduplicate by tenant and NDR, open a chat, clarify and confirm, then write the agreed action to the TMS. Check address completeness and serviceability. Never assume a failed attempt means consent to return. Require a second explicit confirmation for refusal. For silence, send one reminder after 30 minutes and assign the desk after another 30 minutes. These intervals are configurable pilot assumptions. STOP suppresses further messages immediately and records the opt-out.

The pilot uses a web inbox and synthetic TMS. Actual WhatsApp delivery, voice calls, collecting money, changing prices, refunds, dispatch routing and cross-city address migration are outside scope. The TMS owns the payment link. A link request leaves payment pending.

## Success criteria and rollout

| Metric | Definition and target |
| --- | --- |
| Contact latency | Share of eligible NDRs with first outreach within 30 minutes of the failure. Target all, monitor p95 and late cases. Validate actual delivery receipts separately. |
| RTO | Final returns / mature eligible pilot shipments. Confirm denominator with client, then reduce 31% to below 24%. |
| Reattempt success | Delivered on the scheduled reattempt / executed reattempts. Target above 70%. |
| Resolution | Median NDR-to-confirmed-write below 2 hours. The console measures from intake. Track ingestion lag separately. |
| Economics | Full cost of messaging, staff and hosting / incremental deliveries. Investigate above ₹10. Console estimates outbound messaging only. |

**Week one.** Randomly assign eligible shipments within each brand and reason to assisted or current desk workflow. Start at 5% assisted with a staffed exception queue. Review wrong bookings, duplicate writes, post-STOP outreach and rejected PINs daily. Compare matched cohorts after the same observation window. Pause affected actions on any duplicate, unconsented booking or post-STOP contact. Expand only after reviewing delivery scans and language-level performance.

**Open questions.** Confirm route cutoffs, how PINs map to cities, whether STOP applies to all brands, and retention rules. Until resolved, use synthetic data, keep the original city, route uncertain changes to people and avoid promising a specific arrival time.
