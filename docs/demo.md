# 90-second walkthrough

| Time | Screen | Say |
| --- | --- | --- |
| 0–15s | Overview | “Two independently generated reports came in for the same commercial portfolio. Lending shows $105 million. Risk reporting shows $128 million. The lending amount is already above the $100 million limit, so the workstation flags a potential breach and requires data validation before sign-off.” |
| 15–35s | Reconciliation | “Facility C has two $20 million risk rows. Both copies are quarantined until the source confirms which row to retain. Facility D was reported at $28 million using 1.40 USD per euro. The approved rate was 1.25, which puts it at $25 million.” |
| 35–53s | Local correction or seeded corrected run | “The corrected risk file removes the extra row and regenerates the EUR position using the effective rate. The original file, corrected file and their hashes are both retained. Now lending and risk reporting tie at $105 million.” |
| 53–70s | Movements & limits | “Exposure rose $13 million from $92 million. Drawdowns added $10 million, repayments removed $2 million and FX added $5 million. The validated book is at 105% utilization, a confirmed $5 million breach.” |
| 70–90s | History and exports | “A demo reviewer can record the escalation. The control pack carries the decision, movement and input fingerprints. The XLSX exposes the source rows and calculation formulas, and the exception CSV supports follow-up.” |

## Explain the main tradeoff

“I keep the eligible lending exposure visible during reconciliation so an analyst can investigate a potential breach immediately. A conflicting or missing feed blocks certification until a new source version resolves the issue. For the EUR facility, I can show the approved conversion while the original source amount remains visible. I attribute that facility’s movement to FX only after the supporting feeds reconcile. This adds a review step and preserves the evidence behind a material decision.”

## Resume bullets

- Built LimitDesk, a corporate credit-risk control workstation that reconciles lending and risk snapshots at facility level, traces exceptions to source rows and effective-dated FX, and exports an auditable PDF, XLSX and exception CSV.
- Implemented exact-cent exposure, movement and limit controls, immutable source versions and concurrent review checks. Reproduced a synthetic $5M confirmed breach at 105% utilization and benchmarked 100,000 position rows in 3.29 seconds median on an Apple M1.
