# Product Funnel & A/B Experiment Decision Memo

**Generated:** 2026-11-29 08:28 UTC  
**Final Recommendation:** `DO_NOT_SHIP`

---

## 1. Executive Summary

- **Decision:** **`DO_NOT_SHIP`**
- **Rationale:** SRM check passed, but treatment does not meet launch criteria: p-value (0.1899) >= 0.05 and relative lift (-1.31%) < minimum practical lift (5.0%).
- **Conversion Summary:** Control `12.04%` (17,489/145,274) vs. Treatment `11.88%` (17,264/145,310) — Absolute Lift `-0.16%`, Relative Lift `-1.31%`.
- **Guardrail Notes:**
  - Observed statistical power (25.9%) is below the 80% benchmark for the observed effect size (h=0.0049).
  - Treatment conversion rate (11.88%) is lower than control (12.04%) by -1.31% relative.

## 2. Dataset & Hygiene Audit

- **Stage 1 Clickstream (`/home/sajid/work/project/funnel-ab-experimentation/data/raw/transaction-clickstream`):** 760,958 events across 120,000 sessions and 19,945 unique customers.
- **Stage 2 A/B Experiment (`/home/sajid/work/project/funnel-ab-experimentation/data/raw/ab-data/ab_data.csv`):** 294,478 raw rows -> removed 3,893 misaligned `group`/`landing_page` rows and 1 duplicate user assignments -> **290,584** clean unique users.

---

## 3. Stage 1 — Funnel Conversion & Drop-off Bottlenecks (Session-Level)

### Overall Session Funnel

| step_order | step_name | users | step_conversion_rate | dropoff_rate | overall_conversion_rate |
| --- | --- | --- | --- | --- | --- |
| 1 | page_view | 120,000 | 100.00% | 0.00% | 100.00% |
| 2 | add_to_cart | 81,518 | 67.93% | 32.07% | 67.93% |
| 3 | checkout | 44,909 | 55.09% | 44.91% | 37.42% |
| 4 | purchase | 33,580 | 74.77% | 25.23% | 27.98% |

### Worst Drop-off Bottleneck per Segment

| segment_type | segment_value | transition | from_users | to_users | step_conversion_rate | dropoff_rate |
| --- | --- | --- | --- | --- | --- | --- |
| overall | overall | add_to_cart -> checkout | 81,518 | 44,909 | 55.09% | 44.91% |
| device_type | tablet | add_to_cart -> checkout | 5,728 | 3,145 | 54.91% | 45.09% |
| device_type | desktop | add_to_cart -> checkout | 30,990 | 17,069 | 55.08% | 44.92% |
| device_type | mobile | add_to_cart -> checkout | 44,800 | 24,695 | 55.12% | 44.88% |
| traffic_channel | referral | add_to_cart -> checkout | 6,513 | 3,574 | 54.87% | 45.13% |
| traffic_channel | organic | add_to_cart -> checkout | 27,580 | 15,137 | 54.88% | 45.12% |
| traffic_channel | social | add_to_cart -> checkout | 9,779 | 5,376 | 54.97% | 45.03% |
| traffic_channel | paid | add_to_cart -> checkout | 9,854 | 5,442 | 55.23% | 44.77% |
| traffic_channel | direct | add_to_cart -> checkout | 20,380 | 11,269 | 55.29% | 44.71% |
| traffic_channel | email | add_to_cart -> checkout | 7,412 | 4,111 | 55.46% | 44.54% |

### Funnel Breakdown by Device Type

| device_type | step_name | users | step_conversion_rate | dropoff_rate | overall_conversion_rate | is_worst_bottleneck |
| --- | --- | --- | --- | --- | --- | --- |
| desktop | page_view | 45,547 | 100.00% | 0.00% | 100.00% |  |
| desktop | add_to_cart | 30,990 | 68.04% | 31.96% | 68.04% |  |
| desktop | checkout | 17,069 | 55.08% | 44.92% | 37.48% | YES |
| desktop | purchase | 12,750 | 74.70% | 25.30% | 27.99% |  |
| mobile | page_view | 65,942 | 100.00% | 0.00% | 100.00% |  |
| mobile | add_to_cart | 44,800 | 67.94% | 32.06% | 67.94% |  |
| mobile | checkout | 24,695 | 55.12% | 44.88% | 37.45% | YES |
| mobile | purchase | 18,469 | 74.79% | 25.21% | 28.01% |  |
| tablet | page_view | 8,511 | 100.00% | 0.00% | 100.00% |  |
| tablet | add_to_cart | 5,728 | 67.30% | 32.70% | 67.30% |  |
| tablet | checkout | 3,145 | 54.91% | 45.09% | 36.95% | YES |
| tablet | purchase | 2,361 | 75.07% | 24.93% | 27.74% |  |

### Funnel Breakdown by Traffic Channel

| traffic_channel | step_name | users | step_conversion_rate | dropoff_rate | overall_conversion_rate | is_worst_bottleneck |
| --- | --- | --- | --- | --- | --- | --- |
| direct | page_view | 29,861 | 100.00% | 0.00% | 100.00% |  |
| direct | add_to_cart | 20,380 | 68.25% | 31.75% | 68.25% |  |
| direct | checkout | 11,269 | 55.29% | 44.71% | 37.74% | YES |
| direct | purchase | 8,387 | 74.43% | 25.57% | 28.09% |  |
| email | page_view | 10,949 | 100.00% | 0.00% | 100.00% |  |
| email | add_to_cart | 7,412 | 67.70% | 32.30% | 67.70% |  |
| email | checkout | 4,111 | 55.46% | 44.54% | 37.55% | YES |
| email | purchase | 3,056 | 74.34% | 25.66% | 27.91% |  |
| organic | page_view | 40,776 | 100.00% | 0.00% | 100.00% |  |
| organic | add_to_cart | 27,580 | 67.64% | 32.36% | 67.64% |  |
| organic | checkout | 15,137 | 54.88% | 45.12% | 37.12% | YES |
| organic | purchase | 11,268 | 74.44% | 25.56% | 27.63% |  |
| paid | page_view | 14,465 | 100.00% | 0.00% | 100.00% |  |
| paid | add_to_cart | 9,854 | 68.12% | 31.88% | 68.12% |  |
| paid | checkout | 5,442 | 55.23% | 44.77% | 37.62% | YES |
| paid | purchase | 4,121 | 75.73% | 24.27% | 28.49% |  |
| referral | page_view | 9,560 | 100.00% | 0.00% | 100.00% |  |
| referral | add_to_cart | 6,513 | 68.13% | 31.87% | 68.13% |  |
| referral | checkout | 3,574 | 54.87% | 45.13% | 37.38% | YES |
| referral | purchase | 2,724 | 76.22% | 23.78% | 28.49% |  |
| social | page_view | 14,389 | 100.00% | 0.00% | 100.00% |  |
| social | add_to_cart | 9,779 | 67.96% | 32.04% | 67.96% |  |
| social | checkout | 5,376 | 54.97% | 45.03% | 37.36% | YES |
| social | purchase | 4,024 | 74.85% | 25.15% | 27.97% |  |

---

## 4. Stage 2 — A/B Experiment Statistical Validation

### Variant Performance

| Variant | Users | Conversions | Conversion Rate | 95% Wilson CI |
| --- | --- | --- | --- | --- |
| control (`old_page`) | 145,274 | 17,489 | 12.04% | [11.87%, 12.21%] |
| treatment (`new_page`) | 145,310 | 17,264 | 11.88% | [11.72%, 12.05%] |

### Hypothesis Tests, SRM & Power Analysis

| Metric | Value | Threshold / Benchmark | Status |
| --- | --- | --- | --- |
| Sample Ratio Mismatch (Chi-square) | chi2=0.0045, p=0.9468 | p >= 0.01 | PASS |
| Two-Proportion Z-Test | z=-1.3109, p=0.1899 | p < 0.05 | NOT SIGNIFICANT |
| Chi-Square Contingency Test | chi2=1.7185, p=0.1899 | p < 0.05 | NOT SIGNIFICANT |
| Absolute Lift (95% Newcombe CI) | -0.16% [-0.39%, +0.08%] | > 0.00% | NEGATIVE / FLAT |
| Relative Lift | -1.31% | >= 5.0% | BELOW MDE |
| Achieved Statistical Power (`NormalIndPower`) | 25.87% (h=0.0049) | >= 80% | UNDERPOWERED |
| Required Sample / Arm (Observed Effect, 80% Power) | 663,574 | Actual ~145,274/arm | — |
| Required Sample / Arm (5% Rel. MDE, 80% Power) | 46,859 | Actual ~145,274/arm | — |

---

## 5. Next-Step Recommendations

1. **Keep Control (`old_page`) in Production:** Do not ship the tested treatment; it failed to achieve statistically significant practical lift.
2. **Refocus Redesign on Top Funnel Bottleneck:** The clickstream funnel shows the steepest overall drop-off at `add_to_cart -> checkout` (44.91% drop-off). Target UX/latency/pricing friction there before launching a new A/B iteration.
3. **Power Next Experiment for MDE:** Ensure at least `46,859` users per arm when testing for a 5.0% minimum relative lift at 80% power.
