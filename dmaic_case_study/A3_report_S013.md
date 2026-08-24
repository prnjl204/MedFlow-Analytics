# A3 Report — Supplier Delivery Performance

---

## DEFINE

**Problem Statement:** Coastal Supply Chain Co (S013), a Durable Medical
Equipment supplier serving 5 hospital sites, has seen on-time delivery
performance collapse from 46.8% in July 2023 to **0% since December
2023** — a full 18-month streak with zero on-time deliveries. Average
delivery delay has grown nearly every single month, from 1.6 days to
32.5 days over 24 months.

**Business Impact:** S013 supplies Durable Medical Equipment (infusion
pumps, patient monitors, defibrillators, wheelchairs, hospital beds,
ventilators) — high-criticality, high-unit-cost items. Sustained 30+ day
delays on this category create direct patient-care risk at the affected
facilities, not just an inventory inconvenience. S013 is also flagged in
the supplier risk model as the single worst-scoring supplier (13.8/100)
of all 15, and contributes 67 quality issues — the highest count of any
supplier in the network.

**Goal:** Restore on-time delivery rate for S013 to ≥85% within one
contract review cycle, or execute a supplier transition plan for the
affected product lines.

**Scope:** Orders placed with S013 across all 5 served facilities
(H034, H007, H013, H005, H009), Durable Medical Equipment category.

---

## MEASURE

| Metric | Baseline (Jul 2023) | Current (Jun 2025) |
|---|---|---|
| On-time delivery rate | 46.8% | 0.0% |
| Average delay | 1.6 days | 32.5 days |
| Monthly order volume | ~511 | ~390 |
| Quality issues (24mo total) | — | 67 (highest of any supplier) |
| Damage rate | — | 5.0% (vs. ~1.5% network average) |

The decline is not a one-time event or seasonal blip — it is monotonic:
average delay increased in 23 of the last 24 months with no recovery
period. On-time rate hit exactly 0% in December 2023 and has not
recovered in the 18 months since.

*(See `notebooks/eda_outputs/supplier_delay_trend.png` for the full
visual trend line.)*

---

## ANALYZE

**Root cause investigation — contributing factors identified in the
data:**

1. **Sustained capacity/operational failure, not a demand-side problem.**
   Order volume from MedFlow to S013 stayed roughly flat (~400–510
   orders/month) throughout the period — the delay growth isn't explained
   by MedFlow ordering more than S013 can handle; it's on S013's
   fulfillment side.
2. **Elevated damage rate (5.0% vs. ~1.5% network average)** suggests
   handling or quality-control issues compounding the delay problem —
   this isn't purely a logistics/scheduling issue.
3. **67 quality issues over 24 months**, the highest of any of the 15
   suppliers, corroborates an internal operational breakdown at S013
   rather than an external/regional shipping disruption (a regional
   disruption would typically show as a temporary spike, not a 24-month
   monotonic decline).
4. **No sign of course-correction.** A supplier managing a temporary
   problem typically shows some recovery or plateau. S013's trend shows
   neither — this indicates either no internal awareness of the issue or
   no capacity to fix it.

**5 Whys (illustrative, based on data patterns — would be validated with
an actual supplier conversation in a real engagement):**
1. Why is on-time rate 0%? → Delivery delay has grown every month with no recovery.
2. Why is delay growing continuously? → No evidence of seasonal or one-time cause; pattern is structural.
3. Why would a structural cause persist 18+ months unaddressed? → Elevated damage/quality issue rate suggests an internal process breakdown, not external disruption.
4. Why hasn't MedFlow caught this earlier? → No supplier risk monitoring system existed prior to this analysis — the pattern was visible in the data but not being tracked or scored.
5. Why was there no monitoring system? → Root cause: **absence of a proactive, trend-aware supplier risk scoring process** (which is precisely the gap this project's Phase 3 supplier risk model addresses).

---

## IMPROVE

**Recommended countermeasures:**

1. **Immediate:** escalate to a formal supplier performance review with
   S013 — present the data above directly; request their internal root
   cause.
2. **Short-term (0–30 days):** for the 5 affected facilities, identify
   an alternate supplier for the highest-criticality DME items (infusion
   pumps, patient monitors, ventilators) as a dual-source contingency
   while S013's issues are resolved.
3. **Medium-term (30–90 days):** if no measurable improvement in on-time
   rate within one full review cycle, initiate a formal supplier
   transition plan for the DME category away from S013.
4. **Structural fix:** deploy the supplier risk scoring model (Phase 3)
   as an ongoing monitoring process, not a one-time analysis — the whole
   point is that this deterioration should have triggered action in
   month 6, not been discovered retrospectively in month 24.

---

## CONTROL

**Ongoing monitoring plan:**
- Recompute the supplier risk score monthly (script: `04_supplier_risk_model.py`);
  any supplier whose score drops >15 points month-over-month, or whose
  `delay_trend` turns sharply positive, triggers an automatic review flag.
- Set a control threshold: on-time rate below 70% for any two consecutive
  months = automatic escalation, no waiting for a scheduled quarterly
  review.
- Track this on the Supplier Management dashboard page (Phase 4) as a
  standing item, not a one-off investigation — the dashboard's delay-trend
  chart for the 3 Red-tier suppliers is the direct visual control
  mechanism for this.

---

*This case study demonstrates the analytical loop: EDA surfaces a pattern
→ the supplier risk model quantifies and ranks it → DMAIC provides the
structured business response → the dashboard makes it a standing
monitoring item instead of a one-time finding. This full loop — not just
the individual charts — is what a Process Improvement Consultant or
Operations Analyst role actually expects a candidate to be able to walk
through.*
