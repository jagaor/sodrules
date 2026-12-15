![banner](docs/banner.png)

## Architecture

![architecture](docs/architecture.png)

## Demo

![demo](docs/demo.png)

> 🇪🇸 Lee esto en [español](README.md).

# SodRules

SodRules is a lightweight Segregation of Duties (SoD) conflict detection engine that operates on access exports. It reads CSV or Excel files containing `(user, entitlement)` tuples, evaluates declarative YAML rules, and reports violations through a CLI table, a JSON file, or a rendered HTML report. It also exposes a small FastAPI endpoint suitable for CI/CD pipelines and GRC tooling.

Author: Javier Garrido Ortiz

## The problem

Access reviews and internal audits typically rely on exporting entitlements from an IAM platform (SailPoint, Saviynt, Okta, etc.) and manually cross-checking whether a user holds two permissions that should never coexist (for example, creating a vendor and approving its invoice). This is slow, error-prone, and hard to reproduce. SodRules automates that check with rules expressed as plain YAML, so auditors and security engineers can version, review, and diff them like any other artifact.

## Architecture

SodRules is organised in four layers:

- **Ingestion (`AccessLoader`)**: reads CSV or Excel exports (including a mock compatible with the SailPoint IdentityNow export format) and normalises them into a pandas DataFrame where each row is a `(user, entitlement)` tuple.
- **Modelling (`EntitlementMatrix`)**: pivots the DataFrame into a boolean `user × entitlement` matrix, allowing O(1) evaluation of simultaneous permission presence per user.
- **Rules (`RuleEngine`)**: loads a YAML file where each SoD rule declares a name, description, risk level (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`), and a list of entitlement sets that must not coexist. The engine iterates over all users and evaluates each rule using vectorised operations over the matrix.
- **Reporting (`ViolationCollector` + `ReportBuilder`)**: collects detected conflicts with context (timestamp, rule, involved entitlements, user) and renders them as a rich console table, a structured JSON file, or a Jinja2 HTML report.

The REST API (`FastAPI` + `uvicorn`) exposes a `POST /analyze` endpoint that accepts a multipart request with the access CSV and the path to the rules file, returning JSON with the violations.

## Installation

Requirements: Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## CLI usage

Analyse a CSV export against a YAML rule set and print a table to the console:

```bash
python -m src.main analyze \
  --access data/sample_access.csv \
  --rules rules/sod_rules.yaml \
  --format table
```

Emit a JSON report:

```bash
python -m src.main analyze \
  --access data/sample_access.csv \
  --rules rules/sod_rules.yaml \
  --format json \
  --output violations.json
```

Emit an HTML report rendered with Jinja2:

```bash
python -m src.main analyze \
  --access data/sample_access.csv \
  --rules rules/sod_rules.yaml \
  --format html \
  --output report.html
```

Exit codes: `0` when no violations are found, `1` when violations exist (useful for CI gating), `2` on input or configuration errors.

## YAML rule format

Each rule declares a name, a description, a risk level, and one or more entitlement sets that must not coexist for the same user. A user violates the rule if they hold **every** entitlement of **any** declared set.

```yaml
rules:
  - name: Vendor creation and invoice approval
    description: A user must not both create a vendor and approve its invoice.
    risk: CRITICAL
    sets:
      - [FIN_VENDOR_CREATE, FIN_INVOICE_APPROVE]
      - [FIN_VENDOR_CREATE, FIN_PAYMENT_RELEASE]

  - name: Purchase request and purchase order approval
    description: Requester and approver must be different people.
    risk: HIGH
    sets:
      - [PROC_PR_CREATE, PROC_PO_APPROVE]

  - name: Employee onboarding and payroll setup
    description: HR onboarding and payroll configuration must be separated.
    risk: MEDIUM
    sets:
      - [HR_ONBOARD_CREATE, PAYROLL_SETUP]
```

Risk levels are case-insensitive and must be one of `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`.

## CSV input format

The loader expects a CSV with a header row and at least two columns: the user identifier and the entitlement identifier. Column names are configurable via `--user-column` and `--entitlement-column`; the defaults are `user` and `entitlement`.

```csv
user,entitlement
jdoe,FIN_VENDOR_CREATE
jdoe,FIN_INVOICE_APPROVE
asmith,PROC_PR_CREATE
asmith,PROC_PO_APPROVE
```

Excel files (`.xlsx`) are supported through `openpyxl` and follow the same column contract. The bundled `data/sample_access.csv` is a synthetic dataset inspired by common Finance, Procurement, and HR profiles; it contains no real customer data.

## REST API usage

Start the server:

```bash
uvicorn src.api:app --host 0.0.0.0 --port 8000
```

Call the analysis endpoint with a multipart request:

```bash
curl -X POST http://localhost:8000/analyze \
  -F "access=@data/sample_access.csv" \
  -F "rules=rules/sod_rules.yaml"
```

The response is a JSON document with the detected violations, each including the rule name, risk level, user, and the entitlements that triggered the conflict.

## Mock data

The repository ships with a synthetic dataset (`data/sample_access.csv`) and a set of example rules (`rules/sod_rules.yaml`) covering standard SoD scenarios in Finance, Procurement, and HR. The dataset is designed to be safe to commit and to demonstrate both clean and conflicting user profiles.

## MITRE ATT&CK references

SoD violations map loosely to several MITRE ATT&CK tactics and techniques, which can help prioritise remediation:

- **Privilege Escalation (TA0004)** — combining entitlements that grant approval and execution rights.
- **Persistence (TA0003)** — vendor or payroll configuration entitlements that allow an attacker to retain access.
- **Defense Evasion (TA0005)** — holding both the requester and approver roles to bypass dual-control checks.
- **Impact (TA0040)** — payment release and invoice approval combinations that enable direct financial fraud.

These mappings are indicative; teams should adapt them to their own threat model.

## Testing

```bash
pytest -q
```

## License

MIT. See [LICENSE](LICENSE) for details.
