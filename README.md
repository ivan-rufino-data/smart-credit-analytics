# Smart Credit Analytics

This project uses 8,000 synthetic personal-loan applications to study how
a lender could limit default risk while preserving application volume and
requested value. PostgreSQL supports portfolio reporting. A separate Python
experiment compares logistic regression, random forest and XGBoost.

**Sprint 01 · [Credit policy decision](docs/sprint-01/d5.md) · `NO_FEASIBLE_POLICY`**

Of 267 model–cutoff pairs, 42 preserved both application count and requested
value. All 42 breached at least one risk cap and produced negative simulated
contribution under adverse assumptions. The lowest share of retained value in
default was 7.91% among those 42, above the adverse break-even point of 5.06%.
This finding applies to three fixed rankings on 88 synthetic validation
applications with nine default events. No model or cutoff has been approved.

[Selection framework v1.4](docs/08_model_selection_framework_v1_4.md) ·
[Simulated policy](config/sca/policy_contract.json) ·
[D1 audit](docs/sprint-01/d1.md) ·
[D2 retention and risk tests](docs/sprint-01/d2.md) ·
[D3 cutoff results](docs/sprint-01/d3.md) ·
[D4 economics and worked example](docs/sprint-01/d4.md) ·
[D5 technical review](docs/sprint-01/d5_revisao.md) ·
[Retrospective](docs/sprint-01/d5_retrospectiva.md) ·
[Sprint issues](https://github.com/ivan-rufino-data/smart-credit-analytics/issues?q=is%3Aissue%20label%3Asprint-01%20sort%3Acreated-asc)

## Business Problem

A lending fintech must approve as many eligible customers as possible while
keeping expected credit losses and fraud exposure within acceptable limits.
Reliable decision-making depends on consistent application data, traceable
transformations, controlled business rules, and analytical metrics that can be
reproduced and audited.

## Project Objective

Build a governed and reproducible data foundation that:

- ingests synthetic personal-loan application data;
- preserves source-level records in a raw layer;
- standardizes and validates data in a trusted layer;
- organizes analytical data in a star schema;
- supports credit, approval, default, and fraud KPIs;
- documents data quality, lineage, and execution procedures;
- prepares reliable inputs for Power BI and machine-learning phases.

## Scope and limitations

| Component | Current evidence |
| --- | --- |
| Data warehouse | PostgreSQL setup, initial load, staging, trusted star schema, analytics views and validation scripts |
| Power BI | Local report with overview, credit, digital fraud and channel/geography pages. The binary remains local. |
| Modeling | Local exploratory analysis and fixed comparison v1.2. This branch contains reviewed configuration, an audit script and aggregate evidence. |
| Pending | Incremental SQL pipeline, calibration, expected economics using calibrated probabilities, independent confirmation and deployment |

The target represents a simulated default within 90 days of assumed approval.
The source does not track actual disbursement, payment history or days past due.
The experiment excludes rejected applications and confirmed fraud. Its results
describe only the eligible synthetic cohort. The 324 reserved applications remain
unscored in v1.2. Earlier exploratory work included those records.

## Architecture

```mermaid
flowchart LR
    A["Synthetic CSV"] --> B["Raw layer"]
    B --> S["Staging and rejection checks"]
    S --> C["Trusted layer"]
    C --> D["Analytics layer"]
    D --> E["Power BI (local)"]
    A --> T["Temporal dataset v1.1 (local)"]
    T --> F["Fixed comparison v1.2"]
    F --> G["Policy feasibility audit"]
```

The raw layer preserves source records and ingestion metadata. Staging converts
types, applies validation rules and separates rejected records. The trusted
layer stores the fact and dimensions. Analytics exposes reporting views.
Governance tables track batches and quality checks across the pipeline.

Detailed diagrams are available in
[Solution Architecture](docs/assets/solution_architecture.png) and
[Star Schema ERD](docs/assets/erd_star_schema.png).

## Data Model

The analytical model uses a star-schema design with credit applications as the
main business process.

**Central fact**

- `fact_credit_applications`

**Main dimensions**

- `dim_customer`
- `dim_location`
- `dim_channel`
- `dim_credit_profile`
- `dim_digital_risk`
- `dim_date`

This design separates descriptive business context from measurable application
events and supports analysis by customer profile, geography, acquisition
channel, credit behavior, digital risk, and time.

## Reproduce the public checks

With Python 3.11 or newer, run these commands from the repository root.
All checks use the standard library.

```bash
python scripts/audit_sca_d1.py
python -m unittest discover -s tests -v
python -I -B scripts/verificar_viabilidade_d5.py --check
```

Expect `config: PASS` and `local_artifacts: NOT_CHECKED` on a public clone.
The [audit guide](docs/sprint-01/d1.md) explains how to verify the original
local packages. The [dependency pins](config/sca/requirements.txt) describe
the benchmark environment. D5 recalculates the scenario tables from the
published aggregates and checks the [decision record](docs/sprint-01/d5_decisao.json).
These checks do not retrain a model or score the reserved data.

## SQL Organization

| Directory | Responsibility |
| --- | --- |
| `00_setup` | Database, schemas, extensions, and initial configuration |
| `01_ddl` | Tables, constraints, keys, and database objects |
| `02_bootstrap` | Initial governance and reference-data setup |
| `03_incremental` | Reserved for future incremental routines |
| `04_analytics` | Dimensional objects, analytical views, and business metrics |
| `05_validation` | Layer validation, reconciliation, and quality checks |

## PostgreSQL bootstrap

Create a clean PostgreSQL database using the [execution guide](docs/07_pipeline_execution.md).
Review the server-side CSV path and file access before loading the synthetic source.
Run scripts in global numeric order, from 00 to 18. Run validation scripts 11,
15 and 18 before advancing beyond their respective layers. The incremental
sequence in the guide is planned work.

## Data Quality and Governance

The validation strategy covers:

- mandatory-field completeness;
- uniqueness of business identifiers such as `application_id`;
- data-type and accepted-domain checks;
- valid ranges for financial, demographic, and risk attributes;
- referential integrity between facts and dimensions;
- duplicate detection;
- row-count and value reconciliation across layers;
- auditability of ingestion and transformation runs.

See:

- [Data Quality Rules](docs/05_data_quality.md)
- [Data Lineage](docs/06_data_lineage.md)
- [Data Dictionary](docs/03_data_dictionary.md)

## Reproducibility and Data Privacy

`data/raw/fintech_credit_risk_dataset.csv` is a synthetic dataset created for
educational and portfolio purposes. It must not contain real customer
information or production credentials.

The repository intentionally excludes secrets, local environment files,
database dumps, logs, generated datasets, caches, and heavy model artifacts.
If the source dataset is replaced with real, confidential, or regulated data,
it must be removed from version control immediately.

## Roadmap

- [x] Define business requirements
- [x] Design solution architecture and dimensional model
- [x] Build raw, trusted, analytics, and governance structures
- [x] Implement ingestion and transformation SQL
- [x] Validate trusted and analytics layers
- [x] Document quality rules, lineage, and pipeline execution
- [x] Prepare the local exploratory notebook and Power BI report
- [x] Compare three models locally on the same temporal split
- [ ] Evaluate simulated policy constraints and document a decision
- [ ] Implement incremental ingestion and reconciliation
- [ ] Add explainability, fairness, and model-monitoring controls
- [ ] Automate the pipeline and run integration tests
- [ ] Expose a controlled real-time scoring API

## Documentation

| Document | Purpose |
| --- | --- |
| [Business Requirements](docs/01_business_requirements.md) | Business problem, objectives, scope, and decision rules |
| [Solution Architecture](docs/02_solution_architecture.md) | Components, layers, and technical flow |
| [Data Dictionary](docs/03_data_dictionary.md) | Fields, types, definitions, and business meaning |
| [Data Model](docs/04_data_model.md) | Entities, relationships, keys, and dimensional design |
| [Data Quality](docs/05_data_quality.md) | Quality dimensions, rules, thresholds, and controls |
| [Data Lineage](docs/06_data_lineage.md) | Source-to-target transformations and dependencies |
| [Pipeline Execution](docs/07_pipeline_execution.md) | Execution order, validation, recovery, and operations |

## Author

**Ivan Rufino**

- [LinkedIn](https://www.linkedin.com/in/ivan-rufino-data)
- [GitHub](https://github.com/ivan-rufino-data)
