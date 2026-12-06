# Engineering evidence

## Source to report

```mermaid
flowchart LR
    A["Lending and risk CSVs"] --> C["Validate inputs"]
    B["FX, mapping and limits"] --> C
    C --> D["Reconcile and assess"]
    D --> E["Publish run"]
    E --> F["Review and export"]
    F -->|Corrected source file| C
```

The same Python engine backs the API, CLI and fixtures. It matches records through keyed dictionaries, uses binary search for effective-dated references and sorts the normalized inputs and evidence for repeatability. Exact integers preserve cents through conversion and aggregation. At the measured sizes this fit in one process on an 8 GB laptop, so SQLite and Python cover the workload without a separate analytical database. SQLite stores raw input blobs and compressed results in one transaction. The UI paginates facility results and caps inline row detail while the workbook retains the whole run.

## Golden fixture

All amounts are USD millions except utilization.

| Check | Original | Corrected |
| --- | ---: | ---: |
| Lending, eligible | 105.00 provisional | 105.00 validated |
| Risk, reported | 128.00 | 105.00 |
| Data exceptions | 2 affected facilities, 3 flags | 0 |
| Limit assessment | Potential breach | Confirmed breach |
| Headroom | −5.00 | −5.00 |
| Utilization | 105.00% | 105.00% |
| Movement | +13.00 | +13.00 |
| Drawdown, repayment, FX, residual | +10.00, −2.00, 0.00, +5.00 | +10.00, −2.00, +5.00, 0.00 |

The independent raw-row check found the $20M duplicate and $3M FX overstatement from the supplied source files and reconciled $92M prior exposure to $105M current exposure. During the exception the $5M EUR movement is residual. The corrected data supports the $5M FX attribution.

| Tested scenario | Expected and detected controls |
| --- | --- |
| Golden original | 3 of 3 flags · Duplicate key, stale source FX date, incorrect source FX rate |
| Golden correction | 0 flags expected and 0 observed |
| Single missing facility on either side | 1 of 1 per case · Lending-only or risk-only |
| Two equal and opposite material differences | 2 of 2 affected facilities · signed $0, gross $400 |
| Null key against a valid counterpart | 2 of 2 flags · Null key and lending-only |
| Unsupported currency | 1 of 1 flag · Unsupported currency |
| Missing or expired approved FX | Expected missing or expired FX flag detected in the affected records |
| Scope and group inconsistency | 3 of 3 distinct flags · Scope mismatch, lending-only, conflicting pair attributes |
| Late, empty and missing source feed | Each case received its distinct control flag |
| Exact policy boundary | Five cases verified at, within, above or inconclusive to the cent |
| Repeat, failed rerun and concurrent review | Identical run reuse, original preservation and one accepted concurrent review |

The counts describe engineered fixtures. They do not estimate detection across unknown portfolios.

## Benchmark

`python -m scripts.benchmark --positions 10000 100000 --repeat 3` on Apple M1, 8 GB RAM, macOS 27.2.1 arm64 and Python 3.11.14. Input generation is outside the timer. Durable publication includes validation, serialization, compression and a new SQLite transaction. Each durable run uses a fresh database.

| Positions | Reference rows | Input bytes | Engine samples, seconds | Engine median | Durable publication median |
| ---: | ---: | ---: | --- | ---: | ---: |
| 10,000 | 5,002 | 1,126,892 | 0.237, 0.239, 0.234 | 0.237 s | 0.312 s |
| 100,000 | 50,002 | 11,562,392 | 3.309, 3.292, 3.260 | 3.292 s | 3.962 s |

## Verification

| Command | Observed |
| --- | --- |
| `python -m pytest -q` | 31 passed |
| `python -m scripts.check_golden` | Raw-row arithmetic and expected controls matched |
| `pnpm --dir web build` | TypeScript checked and Next.js exported static routes |
| `python -m scripts.smoke` | 6 frontend scripts, 2 seeded runs, 6 successful export downloads over ASGI |
| `pdftotext -layout docs/samples/golden-control-pack.pdf -` | One page, expected exposure and movement, and source fingerprints visible |
| `LIMITDESK_BROWSER=1 bash scripts/verify.sh` | All 3 Chromium checks passed, including desktop and mobile accessibility checks |

The browser workflow covers the fresh upload through all three downloaded files, malformed inputs and retry, keyboard use, desktop evidence and the read-only mobile flow. GitHub Actions runs the Chromium workflow on each push and attaches screenshots from the desktop and mobile walkthroughs. The local sandbox refused inbound loopback binding and restricted Chromium’s process registration.

## Sponsor status

The build brief supplied a career requisition and a synthetic case. It supplied no competition rubric, required sponsor product, sandbox account or sponsor credentials. The natural integration point, if required by a future brief, is immutable evidence storage for input blobs and result fingerprints at publication, with reads verified against the same SHA-256. This release uses SQLite. No sponsor smoke test or hosted deployment was performed.
