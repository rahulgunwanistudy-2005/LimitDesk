# LimitDesk

LimitDesk reconciles independent credit exposure snapshots, traces exceptions to source rows, and produces a daily control pack. It is an independent portfolio project by Rahul Gunwani using fictional counterparties and synthetic positions.

In the walkthrough, risk reporting initially shows **$128M**. The control identifies a **$20M** duplicate and a **$3M** FX overstatement. A versioned replacement file reconciles both sources at **$105M**, confirming a **$5M** breach against a **$100M** limit. The original source bytes and validation decision remain inspectable.

## Quick start

Requires Python 3.12, Node 24 and pnpm 10.30.3. The application has one process and one SQLite database. No account or API key is required for the seeded walkthrough.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
corepack enable
pnpm --dir web install --frozen-lockfile
pnpm --dir web build
python -m uvicorn limitdesk.api:build --factory --host 127.0.0.1 --port 8080 --no-proxy-headers
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). The seeded demo opens on the provisional run. Inspect **Facility C** and **Facility D** in Reconciliation, then open the corrected run. **Movements & limits** shows the $13M movement and breach. **Run history** compares the two digests and links each input. **Exports** downloads the selected run’s PDF, workbook or exception CSV.

### Upload and review locally

Start a separate empty database with the local controls enabled.

```bash
LIMITDESK_MODE=local LIMITDESK_SEED=0 LIMITDESK_DB=.local/operator.sqlite \
  python -m uvicorn limitdesk.api:build --factory --host 127.0.0.1 --port 8080 --no-proxy-headers
```

1. Select **New run**. Enter prior date **2026-12-03** and as-of date **2026-12-04**. Select the seven CSVs in [fixtures/golden](fixtures/golden/).
2. In **Reconciliation**, inspect the row evidence. Choose **Attach correction** and submit [correction/current_risk.csv](fixtures/golden/correction/current_risk.csv) under its original filename with a reason.
3. In **Run history**, record a demo review. Continue to **Exports** and download the corrected results.

Local changes require a loopback connection, a matching localhost origin and the workstation action header. Start any network-accessible deployment in read-only mode with a dedicated synthetic database. Analyst and reviewer are demo roles.

### Run the engine from the CLI

```bash
python -m limitdesk calculate fixtures/golden --prior 2026-12-03 --as-of 2026-12-04
python -m limitdesk --db .local/cli.sqlite seed
python -m limitdesk --db .local/cli.sqlite inspect 7bd1358b9ea9b2920ebd24aa
python -m limitdesk --db .local/cli.sqlite export 6ddb166601a40fb8777fe8eb pdf .local/control-pack.pdf
```

The CLI also provides `publish`, `correct` and `review`. Run `python -m limitdesk --help` for arguments.

## Verify and review

```bash
bash scripts/verify.sh
python -m scripts.check_golden
python -m scripts.benchmark --positions 10000 100000 --repeat 3
pnpm --dir web exec playwright install chromium
LIMITDESK_BROWSER=1 bash scripts/verify.sh
```

| Evidence | Location |
| --- | --- |
| Contract, controls and arithmetic | [File contract](docs/contract.md) |
| Independent acceptance values | [Expected results](fixtures/golden/expected.json) |
| Verified commands, benchmark, design and sponsor status | [Engineering evidence](docs/evidence.md) |
| Walkthrough, tradeoff and resume bullets | [Demo script](docs/demo.md) |
| Deployment recipe and spreadsheet import | [Operations](docs/operations.md) |
| Corrected one-page brief | [Golden control pack PDF](docs/samples/golden-control-pack.pdf) |
| Corrected workbook with formulas | [Golden control workbook](docs/samples/golden-control-workbook.xlsx) |
| Original exception register | [Initial exceptions CSV](docs/samples/initial-exceptions.csv) |

The workflow takes inspiration from JPMorgan Chase’s public Risk Management & Compliance program and Corporate Risk requisition 210813138. [Program page](https://www.jpmorganchase.com/careers/explore-opportunities/programs/risk-compliance-program) · [Listed requisition](https://jpmc.fa.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/210813138/).
