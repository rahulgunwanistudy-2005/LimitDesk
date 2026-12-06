# Operations

## Read-only container

```bash
docker build -t limitdesk .
docker run --rm -p 127.0.0.1:8080:8080 limitdesk
```

The frontend is exported from Next.js. FastAPI serves it and the control API under the same origin. The image uses a dedicated SQLite path at `/data/runs.sqlite` and seeds two synthetic runs. For a shared environment, expose port 8080 behind the platform’s HTTPS proxy, keep `LIMITDESK_MODE=readonly`, and check `GET /api/session` for `mutable: false`. Use one replica. SQLite’s write-ahead log and database must share a local disk if the service needs durable writes. A shared seeded demo can rebuild from the bundled fixtures.

This build has no hosted target. The production frontend and API have been exercised together with the ASGI test client. A local TCP listener was blocked by this workspace’s sandbox.

## Excel and CSV import

The workbook provides an exact engine snapshot as text, cached workbook values, and inspectable Excel formulas for eligible exposure, net movement, headroom, utilization and breach amount. It marks when engine totals exceed Excel’s 15-digit precision and withholds formula checks at that size. Source text cells, including fields resembling spreadsheet formulas, are written as literal strings.

1. Export the XLSX and open **Summary**. Inspect the formulas in column C and compare the values with the engine snapshot in column B.
2. Use **Inputs** to match the current and prior CSVs to their SHA-256 fingerprints. Download those exact source files from **Run history**.
3. In Excel use **Data → Get Data → From Text/CSV** for each file. Select UTF-8, comma delimiters and no automatic type detection if offered. Keep record IDs, aliases, dates, FX and money columns as text to preserve the original evidence. Load each file to a separate sheet.
4. For a new control result, correct the source CSV and rerun LimitDesk, then export the new workbook. Excel can recompute the workbook rollups on the authored engine evidence. The Python engine generates the effective-dated FX resolution and control flags.

The workbook was opened with openpyxl in both formula and cached-value modes. The verification independently recomputed the rollups from worksheet cells. Excel Power Query refresh was unavailable in the test environment.

## Review and retention

A successful correction publishes a new immutable run with the original run as its parent. Identical resubmission of the same revision returns its existing run ID. Input files are deduplicated by their raw SHA-256. Each correction and review decision emits an application event. Conflicting reviews require a new read of the current run version. Export metadata identifies the selected input revision and current demo decision.
