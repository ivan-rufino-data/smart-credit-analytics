# Smart Credit Analytics — Model Selection Framework

> **Archived design v1.4 · 29 October 2026.** The dated sections preserve how the study evolved. Section 21 governs the simulated policy. See the [D1 audit](sprint-01/d1.md) and [policy definition](../config/sca/policy_contract.json) for the reviewed snapshot. Other file names refer to the original experiment packages. A private conversation link was omitted.

| Field | Definition |
|---|---|
| Document ID | SCA-ML-008 |
| Phase | Model Selection Design |
| Version | 1.4 |
| Status | Local comparison reviewed on 2026-10-29; simulated policy assumptions SCA-POL-001 v1.0 defined; calibration and policy evaluation pending |
| Owner | Ivan Rufino |
| Target | `default_90d` |
| Unit of analysis | One `application_id` = one credit application |
| Positive class | `default_90d = 1` |
| Decision type | Binary synthetic credit-default classification |

## 1. Purpose

This document records the versioned model-selection contract and its execution history. Initial design decisions and later updates must be read with their recorded dates. Section 21 defines simulated policy assumptions after the v1.2 results were inspected; it is not an independent preregistration of that validation sample. Future calibration and policy-selection experiments must be registered before their new fits and evaluations. The purpose is to prevent metric shopping, holdout leakage, and the selection of a technically strong model that produces a weak or unsafe credit policy.

The experiment must answer one decision question:

> Which candidate produces the best risk-adjusted credit decision under the same data, validation protocol, operating constraint, and business assumptions?

Model selection is not a leaderboard exercise. A model becomes champion only if it passes data, statistical, calibration, business, stability, and governance gates.

## 2. Problem definition

### 2.1 Prediction objective

For each eligible credit application at decision time (`T0`), estimate:

`PD_90D = P(default_90d = 1 | information available at T0)`

The model output is a probability of default, not the final approval decision. A policy threshold converts the probability into an action.

For the binary MVP:

- approve when `PD_90D < threshold`;
- reject when `PD_90D >= threshold`.

The existing manual-review path is outside the first comparison and may be introduced after the binary champion is selected.

### 2.2 Formal target definition — user decision on 2026-10-14

Retain the original SCA v1 dataset and `default_90d`, with its declared meaning: **synthetic default within 90 days after approval**.

The recovered generator was reproduced byte-for-byte against the project's 8,000-row, 42-column CSV. The verified source SHA-256 is:

`5836c4b8fad4128253a33a00549b46c6aee4e54bc2252769f7868f2b6e9739ac`

The implemented rule is a Bernoulli draw from a synthetic probability, clipped to [0.01, 0.85], followed by setting rejected applications to zero. The probability depends on a manually specified combination of internal score, DTI, previous defaults, delinquency, purpose, employment and fraud signals. The generator uses seed 42.

For the approved development cohort:
- `default_90d = 1`: positive synthetic outcome assigned by the generator;
- `default_90d = 0`: negative synthetic outcome assigned by the generator;
- missing/invalid outcome: exclude and report; never impute the target.

The 90-day horizon is the generator's documented interpretation. It is not implemented through dated payments, due dates or a DPD trajectory. This experiment does not claim observed repayment maturity, real-world probability calibration, or default defined as DPD > 90. Keep the distinction in the README, dashboard and model card.

Evidence: `gerador_original_sca_v1_recuperado.txt`, `verificacao_gerador_sca_v1.json` (retained with the source package).

### 2.3 Development population and permitted scope

The main v1 experiment is a **retrospective synthetic benchmark**. Its cohort contains applications that:

1. have `approved = true`;
2. have a valid binary `default_90d`;
3. have `fraud_confirmed = false`, maintaining the existing default-component scope;
4. pass the agreed structural and domain checks, with one row per application.

The existing verified snapshot yields 2,144 rows in this conditional cohort: 232 positive and 1,912 negative labels. These are recorded audit counts, not evidence of maturity.

Approval is an inclusion flag. The generator does not simulate disbursement, so approval cannot establish an independently observed originated loan. If this cohort is described as originated, explicitly state the simulation convention.

Rejected applications have `default_90d = 0` by construction. These zeros are placeholders, not observed repayment or usable counterfactual outcomes. Exclude them from supervised default training and evaluation.

Fraud exclusion is retrospective and conditions the evaluated population on another outcome. Do not use `fraud_confirmed` in X or claim this exclusion is available at T0. A separate full-policy analysis must acknowledge its different population.

No observed-maturity filter can be validated from this file. Remove any claim that `application_date + 90` proves complete follow-up. Record `observed_maturity_status = NOT_VERIFIABLE_IN_V1`. Availability assumptions used in a temporal scenario must be explicitly named as assumed and documented separately.

The user decision supersedes the proposed v2/DPD > 90 route for the current scope. The v1 is retained without relabelling its rows.

### 2.4 Scoring population

After development, the selected model can score all new eligible applications at `T0`. The difference between the narrower labelled development population and the broader scoring population is a source of selection bias and must be documented as a limitation (reject inference is outside the MVP).

## 3. Candidate models

| Role | Candidate | Implementation | Why it is included |
|---|---|---|---|
| Baseline | Logistic Regression | `sklearn.linear_model.LogisticRegression` | Interpretable, fast, stable, and a strong benchmark for tabular credit risk |
| Challenger 1 | Random Forest | `sklearn.ensemble.RandomForestClassifier` | Captures nonlinearities and interactions with limited feature engineering |
| Challenger 2 | XGBoost | `xgboost.XGBClassifier` | Strong gradient-boosting challenger for structured/tabular data |

No candidate may be added after holdout results are seen. A future candidate requires a new experiment version and a fresh untouched holdout.

## 4. Experiment invariants

Every candidate must use:

- the same frozen source-data snapshot;
- the same target definition and positive class;
- the same eligible population;
- the same feature allowlist and leakage blocklist;
- the same train, validation, and holdout rows;
- the same base preprocessing contract;
- the same cross-validation folds;
- the same metric definitions;
- the same business assumptions and operating-point rules;
- the same random seed where randomness exists;
- the same untouched final holdout.

“Same preprocessing” means the same treatment rules and information boundaries. A model-specific transformation is allowed only when technically required, is defined before training, and is applied inside the pipeline. For example, scaling is essential to Logistic Regression and neutral for tree splits; it must not be fitted outside the training fold.

## 5. Feature governance

### 5.1 Information-time rule

A feature is eligible only if it is available, valid, and operationally reproducible at `T0`. Correlation with the target is not proof of eligibility.

### 5.2 Initial feature allowlist

Subject to lineage validation, the initial candidates are:

- customer/application profile: `age`, `education`, `employment_type`, `months_employed`, `monthly_income`, `marital_status`, `dependents`, `housing_status`, `bank_relationship_months`, `credit_history_months`;
- bureau/credit profile: `previous_loans`, `previous_defaults`, `bureau_inquiries_90d`, `open_credit_lines`, `credit_utilization`, `delinquency_12m`, `avg_payment_delay_days`, `monthly_existing_debt`, `debt_to_income`;
- request: `requested_amount`, `loan_purpose`, `term_months`;
- digital/application signals: `channel`, `uf`, `digital_behavior_score`, `device_age_months`, `email_age_months`, `phone_verified`, `document_consistency`, `ip_risk_score`.

`estimated_installment` remains excluded from X by the existing MVP scope. Its lineage is now known: the generator uses requested amount, requested term and a fixed monthly rate of 0.035, before final pricing and approval. It does not use `approved_amount` or `interest_rate_monthly`.

`debt_to_income` may remain a v1 candidate under the documented request-time simulation convention: it uses existing monthly debt, that fixed-rate installment estimate and income; it is clipped at 2.5 and rounded to 3 decimals. Verify the formula and freeze the transformation before training. This resolves the suspected pricing dependency in this generator; it does not establish the timing of later warehouse updates.

Audit all dimensional attributes against the application-time source. Latest-customer snapshots are unsafe for historical repeated applications unless point-in-time joins are available. Current v1 customer IDs are unique.

### 5.3 Leakage and non-feature blocklist

The following columns must not enter `X` in the independent SCA v1 model:

- identifiers/keys: `application_id`, `customer_id`, surrogate keys, and date keys;
- target/outcome: `default_90d`, `fraud_confirmed`;
- credit-decision outputs: `approved`, `approved_amount`, `interest_rate_monthly`;
- incumbent-score derivatives: `credit_score_internal`, `risk_band`;
- split-only field: `application_date`;
- excluded by v1 policy: `estimated_installment`.

`credit_score_internal` may later be evaluated in a separate “incumbent-assisted model” experiment, but it must not be mixed into the independent challenger comparison.

`gender` is excluded from model features in v1 and retained only for bias/performance auditing. Age and geography require segmented monitoring because they may produce materially different outcomes across groups.

### 5.4 Fraud separation

`fraud_confirmed` is a different outcome and belongs to a separate fraud model. It is not a predictor for the default model because it is an observed post-application result. Only fraud signals available at `T0` may be used as predictors.

## 6. Data split and holdout policy

### 6.1 Primary ordering and split design

Retain the intended ordering by `application_date`, without random shuffling:
- training: oldest approximately 70%;
- validation: next approximately 15%;
- final holdout: most recent approximately 15%.

Keep every application date within a single partition. Validate grain first. These ratios are references, not reasons to violate a time boundary.

The generator samples application dates independently of the simulated outcome mechanism. Therefore, ordering by these dates is a reproducible synthetic evaluation design; it is not empirical evidence of production drift, label reporting delays or future-cohort performance.

The executable manifest for the technical benchmark is now frozen in `modeling_v1_1/results/split_manifest.csv`, with its creation timestamp and checksums in `preparation_report.json`. It retains the requested 70/15/15 nominal reference and the pre-fit date boundaries 2025-08-16 / 2025-12-24. It is not a declaration that the sample is adequate for a final credit policy. The manifest and supporting reports record:
- application_id and assigned partition;
- source snapshot hash and creation time;
- actual date boundaries and resulting proportions;
- positive/negative counts, frozen for feasibility checks rather than model selection;
- any discarded rows and explicit reasons;
- the information-availability convention used.

### 6.2 Label availability and limits of temporal claims

There is no observed `label_available_at`, approval date, disbursement date or performance cutoff in v1. Do not present a calculated date as a measured fact.

Before a deployment-like simulation, evaluate and document a scenario such as:
- approval occurs on the application date (assumption);
- `label_available_at_assumed = application_date + 90 days + reporting_lag_assumed`;
- training labels must be available before validation scoring;
- validation labels used for policy/model selection must be available before holdout scoring.

These are scenario parameters, not recovered data. Quantify how they reduce rows and events before freezing cutoffs. If a 90-day assumed delay makes the 70/15/15 scheme too sparse, revise dates/proportions or limit claims to a retrospective synthetic comparison. Do not silently switch to a random split or claim availability was verified.

Use calendar-based folds for irregular dates. `TimeSeriesSplit.gap` counts rows, not days. The three calendar-based folds and availability scenario were frozen before the baseline and retained unchanged for the fixed challenger comparison.

Pre-fit feasibility study executed on 2026-10-14: approval date assumed equal to application date, 90-day label delay, zero additional reporting lag, and assumed observation cutoff 2026-09-28. All 2,144 cohort rows pass that global assumed cutoff; this does not verify repayment maturity.

| Nominal date-allocation reference | Retained train (positives) | Retained validation (positives) | Retained holdout (positives) | Excluded for assumed availability |
|---|---:|---:|---:|---:|
| 70/15/15 | 1,254 (128) | 88 (9) | 324 (35) | 478 |
| 60/20/20 | 1,046 (113) | 216 (26) | 432 (52) | 450 |

The earlier 60/20/20 recommendation remains a feasibility alternative. The executed technical benchmark retains the user's 70/15/15 reference, with 1,254 training rows, 88 validation rows and 324 reserved holdout rows after availability exclusions. It has only 9 validation events. Do not alter boundaries in response to model scores. A later redesign requires a new protocol and disclosure of previously inspected data. Retained shares differ from the nominal references after exclusions. The executable study and assumptions are recorded in `03_simulacao_maturidade_v1.py` and `09_contrato_target_maturidade_v1.md`.

### 6.3 Repeated customers

Exclude `customer_id` from the feature matrix and quantify customer overlap across partitions. If customers repeat, report performance separately for new and returning customers. Never let a later outcome become a feature for an earlier application.

### 6.4 Holdout rule

The final holdout is evaluated once, after all of the following are locked:

- feature list;
- preprocessing;
- fitted/calibrated model specification;
- probability threshold;
- metric formulas;
- business-cost assumptions;
- champion identity selected using development data only, and the confirmation rule.

No hyperparameter, feature, calibration method, or threshold may be changed in response to holdout results. If confirmation fails, report the failure; do not select a different winner by inspecting holdout scores. A change requires a new experiment and a new untouched confirmation sample.

## 7. Preprocessing contract

All transformations must be contained inside a scikit-learn `Pipeline` and fitted only on the training portion of each fold.

### 7.1 Numeric variables

1. validate type and permitted range;
2. replace invalid sentinels with missing values;
3. impute missing values with the training-fold median;
4. optionally add a missing-value indicator when missingness is operationally meaningful;
5. standardize with training-fold statistics.

### 7.2 Categorical variables

1. normalize agreed labels before the split-independent modelling step;
2. impute missing values with an explicit category or training-fold mode;
3. one-hot encode with unknown-category handling enabled.

### 7.3 Class imbalance

The v1 comparison will not use SMOTE or pre-split resampling. Probability ranking, calibration, threshold selection, and business-cost analysis are evaluated on the natural prevalence. Any later class-weighting or resampling study must be registered as a separate experimental factor and applied only within training folds.

## 8. Training, tuning, calibration, and threshold selection

### 8.1 Hyperparameter tuning

- tune only with training data;
- use the same precomputed temporal cross-validation folds for all candidates;
- use Average Precision as the search objective because the positive class is expected to be less frequent;
- record secondary cross-validation metrics, variability, parameters, seed, runtime, and library versions;
- do not use holdout data for early stopping, tuning, calibration, or threshold selection.

Model search budgets may differ by algorithm, but must be declared before execution. The goal is a fair, bounded search—not unlimited tuning until a preferred candidate wins.

### 8.2 Probability calibration

Credit policy consumes probabilities, so discrimination alone is insufficient.

- evaluate native probabilities for every model;
- evaluate sigmoid calibration using separated model-fit/calibration observations within temporal development folds when calibration is materially poor;
- reserve isotonic calibration for a sufficiently large calibration sample and register it before comparison;
- apply the same decision rule for whether calibration is used;
- keep the validation set independent for threshold selection;
- ensure both classes exist in calibration folds, respect the declared label-availability scenario, and do not refit using labels unavailable at the simulated scoring date.

Calibration reporting must include a reliability curve and Brier score. Log loss may be reported as an additional diagnostic.

### 8.3 Reference operating point — population-specific denominators

Before model results, distinguish:
- `REFERENCE_APPROVAL_RATE_ALL_APPLICATIONS`: historical approvals divided by all applications satisfying entry rules in the same period;
- `REFERENCE_RETENTION_RATE_DEVELOPMENT`: a declared comparison scenario for the fraction of historically approved development rows that the model would approve again.

Do not force retention of the approved-only cohort to equal the historical all-applicant approval rate. The recorded 27.025% overall approval rate is descriptive, not a mandated retention target.

For the historical v1.2 comparison, the operating points remained illustrative. On 2026-10-29, SCA-POL-001 v1.0 defined hypothetical minimum retention of 80% by count and requested amount, an 8% risk cap and the economic gates described in Section 21. These are authorized simulation assumptions, not observed market estimates or corporate approval. They do not retroactively validate a previously inspected result or select a threshold.

Compare models on validation at similar retained counts and report retained requested amount as well. Choose the threshold only on validation. Default rates and loss proxies require valid synthetic labels in the stated cohort. Scoring rejected applicants can describe volume, but it cannot establish their repayment outcomes or validate approval expansion.

## 9. Technical evaluation metrics

### 9.1 Threshold-independent discrimination

| Metric | Required interpretation |
|---|---|
| ROC-AUC | Ability to rank a randomly selected defaulter above a non-defaulter across thresholds; useful but can appear optimistic under class imbalance |
| Average Precision (AP) | Chosen precision-recall summary; distinct from trapezoidal PR-AUC |

For reproducibility, SCA uses `sklearn.metrics.average_precision_score` as its formal PR summary. A trapezoidal area from `auc(recall, precision)` is not interchangeable with Average Precision and must not be substituted silently.

### 9.2 Threshold-dependent classification

| Metric | Positive class meaning |
|---|---|
| Precision | Of applicants flagged as default risk, how many actually defaulted? |
| Recall | Of actual defaulters, how many were flagged? |
| F1 | Harmonic balance between precision and recall; diagnostic, not a direct business objective |
| Confusion matrix | Counts of `TN`, `FP`, `FN`, and `TP` at the locked threshold |

Confusion-matrix convention with `default = 1` and synthetic outcomes:

- `TP`: positive label correctly classified as high risk;
- `TN`: negative label correctly classified as low risk;
- `FP`: negative label classified as high risk;
- `FN`: positive label classified as low risk.

Approval/rejection follows the locked policy and any additional business rules. An FN becomes approved credit exposure only if the final policy approves it; an FP is an opportunity proxy only if the final policy rejects it.

### 9.3 Probability quality

Required outputs:

- Brier score;
- calibration/reliability curve by probability decile;
- predicted versus observed default rate by decile;
- optional log loss;
- calibration intercept and slope when implemented.

### 9.4 Uncertainty

Report 95% bootstrap confidence intervals for the principal holdout metrics. If customers repeat, bootstrap by customer rather than by row. Overlapping or unstable estimates must be treated as uncertainty, not hidden behind rounded point estimates.

## 10. Business evaluation

Label-based business metrics use the same conditional synthetic validation/holdout cohort and each model's locked operating point. Describe all-applicant scoring volumes separately, with their own denominator. All loss metrics in this version are simulation proxies.

Let:

- `approve_i = 1` when `PD_i < threshold`;
- `EAD_PROXY_i = requested_amount_i`;
- the historical v1.2 benchmark retains `LGD_PROXY = 1.00` and an unset margin;
- the separate SCA-POL-001 v1.0 scenario uses hypothetical `LGD_PROXY = 0.60` and a 90-day nondefault contribution margin of `0.06`, with explicit sensitivity and no assertion of validated recoveries or actual profit.

The use of `requested_amount` avoids using post-decision `approved_amount` as a model-time input. It is a proxy, not a claim of accounting expected loss.

| Business metric | Formal definition |
|---|---|
| Retention of the development cohort | `sum(approve) / number_of_development_cohort_rows` |
| Approval Rate on all eligible applicants | `sum(policy_approve) / number_of_all_eligible_applications`; no repayment-performance claim for rejected rows |
| Default Rate among approved | `sum(default_90d * approve) / sum(approve)` |
| False Negative count | `sum((prediction = 0) and (default_90d = 1))` |
| False Negative Cost proxy | `sum(EAD_PROXY * LGD_PROXY)` over false negatives |
| False Positive count | `sum((prediction = 1) and (default_90d = 0))` |
| False Positive Cost proxy | `sum(EAD_PROXY * MARGIN_PROXY)` over false positives; report count/exposure until margin is approved |
| Default Exposure | `sum(EAD_PROXY)` for actual defaults among model-approved applications |
| Expected Loss proxy | `sum(PD_calibrated * EAD_PROXY * LGD_PROXY)` over model-approved applications |
| Synthetic label-based loss proxy | `sum(default_90d * EAD_PROXY * LGD_PROXY)` over model-approved development applications |

The fixed v1.2 comparison and its 100% LGD base remain unchanged. The user-authorized simulated-policy design in Section 21 permits a separate 60% LGD base as an explicitly hypothetical scenario, not as a validated recovery estimate. Run LGD/margin sensitivity and preserve the 100% severe case. Economic results under those assumptions are simulated contribution proxies; they are not observed or accounting profit.

## 11. Champion decision policy

No single metric selects the champion. Selection follows ordered gates.

### Gate 1 — Validity

The candidate must have:

- no prohibited leakage;
- successful data reconciliation;
- reproducible pipeline and split manifest;
- no holdout use during development;
- probabilities and predictions generated for every eligible row.

A failure disqualifies the experiment, regardless of performance.

### Gate 2 — Statistical quality

Compared with Logistic Regression, a challenger must not show a material deterioration in:

- Average Precision;
- ROC-AUC;
- Brier score/calibration;
- performance stability across folds and time.

An apparent gain that is smaller than its uncertainty interval is treated as a tie.

### Gate 3 — Business quality at comparable volume

Compare retained volume, exposure, synthetic default rate and loss proxies on validation, using the correct denominator and uncertainty estimates.

The older 5% loss-reduction and 3-percentage-point approval-increase thresholds are unvalidated proposals, not approved v1 acceptance targets. Reassess and justify practical-effect thresholds before model comparison. Do not transfer an all-applicant approval constraint to the approved-only cohort.

A candidate must not gain apparent business quality merely by rejecting far more applications, retaining smaller tickets without disclosure, worsening calibration, or hiding unstable segment results. Show the volume-risk frontier and report an infeasible business constraint if no candidate meets it.

Numeric simulated assumptions and practical-effect criteria are now recorded in SCA-POL-001 v1.0. No candidate has yet been evaluated under that contract, calibrated, selected or approved for real credit decisions.

### Gate 4 — Operational and governance fit

Compare:

- interpretability and reason-code feasibility;
- scoring latency and resource cost;
- dependency/maintenance complexity;
- monitoring requirements;
- robustness to missing and unseen categories;
- segment-level performance and bias indicators.

### Final tie-break rule

Select using development evidence only, among candidates that pass the applicable gates:
1. pass all count, amount, risk and economic gates in SCA-POL-001 v1.0;
2. maximize label-based incremental contribution versus retaining all eligible historical approvals, using the same original exposure denominator;
3. assess expected contribution, calibration, Average Precision, stability and uncertainty;
4. prefer feasible Logistic Regression for a practical gain difference within 0.25 percentage point of original exposure or inconclusive pairwise evidence, subject to the other gates.

Freeze the selected candidate and policy before the one-time holdout confirmation. A statistically promising candidate is not automatically a validated credit policy. Report no validated champion if no candidate satisfies the declared requirements.

## 12. Required reporting by segment

At minimum, report the main technical and business metrics by:

- application month;
- channel;
- UF or geographic macro-region when sample sizes are adequate;
- employment type;
- income band;
- requested-amount band;
- new versus returning customer, if applicable;
- audit groups such as gender and age band, without using gender as a v1 predictor.

Suppress conclusions for very small segments and show the sample size with every segmented rate.

## 13. Reproducibility contract

Persist the following for every experiment:

- data snapshot identifier and extraction query version;
- row counts and target prevalence before/after every eligibility filter;
- feature allowlist and blocklist;
- split manifest;
- fitted preprocessing and model pipeline;
- hyperparameter search space and results;
- calibration method;
- selected threshold and validation rationale;
- package versions and Python version;
- random seeds;
- validation and holdout predictions at application level;
- metric tables, plots, and confidence intervals;
- champion decision record and limitations.

Recommended naming:

```text
models/
├── experiments/
│   └── exp_YYYYMMDD_<model_name>/
│       ├── config.yaml
│       ├── split_manifest.csv
│       ├── metrics_validation.json
│       ├── metrics_holdout.json
│       ├── predictions_holdout.parquet
│       └── model.joblib
└── champion/
    ├── model.joblib
    ├── threshold.json
    └── model_card.md
```

## 14. Implementation stack

| Need | Library/module |
|---|---|
| Data preparation | `pandas`, `numpy` |
| Split, pipeline, preprocessing, models, metrics | `scikit-learn` |
| XGBoost challenger | `xgboost` using `XGBClassifier` |
| Charts | `matplotlib`, `seaborn` |
| Model persistence | `joblib` |
| Optional explainability after selection | `shap` |

The central orchestration library is scikit-learn. XGBoost plugs into the same estimator/pipeline style through its scikit-learn interface.

## 15. Pre-fit checklist and current status

The v1.1 preparation, fixed v1.2 comparison and review of the local reproduction are complete. Numerical hypothetical business assumptions are defined in SCA-POL-001 v1.0. Calibration design/fit, policy feasibility/selection, any separately justified bounded search and final confirmation remain pending. Defining assumptions is not evidence that a candidate satisfies them.

- [x] User selected the original synthetic v1 and its documented within-90-days-after-approval target on 2026-10-14.
- [x] Generator recovered and CSV reproduction verified; seed and source hash recorded.
- [x] Rejected zeros identified as placeholders and excluded by the development-population rule.
- [x] Lack of observed maturity, disbursement and label availability documented as v1 limitations.
- [x] Lineage of estimated installment and DTI established for the original generator; installment remains blocked by scope.
- [x] Added `03_modeling_v1_1.ipynb` as the canonical execution notebook, recording assumed maturity and the approved-only cohort. The legacy notebook is retained as historical evidence and its readiness conclusion is superseded.
- [x] Reconciled the versioned v1.1 CSV and source hash. This benchmark does not use a warehouse view.
- [ ] Before integration with Analytics, audit JOIN cardinality and application-time dimensional attributes in the actual database.
- [x] Froze 30 features (23 numeric, 7 categorical), excluded all temporal metadata from X and verified the v1 DTI formula.
- [x] Generated the benchmark date manifest and three calendar-based development folds; recorded availability assumptions and 478 temporal exclusions.
- [x] Compare two availability scenarios for feasibility before training; document counts and the still-proposed 60/20/20 alternative.
- [x] Confirmed both classes in training, all three development folds and validation. Holdout feasibility was recorded before fitting; no holdout metrics or predictions were generated.
- [ ] Define and check separate calibration subsets if a calibrated challenger is introduced.
- [x] Registered illustrative 70%, 80%, 90%, 95% and 100% retention scenarios before challenger fitting, with k=floor(n*r), no label-based tie breaking, reported achieved volume and EAD proxy; these are not approved business constraints.
- [x] Record SCA-POL-001 v1.0 simulated cost assumptions, count/value constraints and practical-effect criteria on 2026-10-29, after v1.2 exploration; explicitly distinguish hypothetical margin/LGD from observed or Finance-validated estimates.
- [x] Froze the baseline specification (C=1, no tuning/resampling, seed 42) and three development folds before fitting.
- [x] Registered one fixed configuration for each model, zero search runs, native probabilities and no fitted calibrator for the first comparison on 2026-10-16. A future tuning/calibration study requires a separate preregistered design.
- [x] Fitted imputation, scaling and encoding only inside the respective training pipelines. The baseline runner loads only prepared training and validation data.
- [x] Documented that the legacy notebook performed full-cohort profiling/VIF: the reserved sample cannot be described as historically pristine.
- [ ] Select champion in development and use holdout once for confirmation.

Observed-payment maturity is not a recoverable gate for this dataset. Its absence limits the experiment to the declared synthetic scope; it must not be relabelled as a successful observed-data check.

## 16. Definition of done for Model Selection Design

The design stage is complete when:

1. this framework is reviewed and versioned;
2. the pre-fit checklist is complete;
3. the feature and split manifests are reproducible;
4. metric functions are unit-tested on a small controlled example;
5. a blank comparison table exists before model results;
6. no candidate has been trained on or selected using holdout data.

### Blank comparison table

| Metric | Logistic Regression | Random Forest | XGBoost |
|---|---:|---:|---:|
| ROC-AUC | — | — | — |
| Average Precision | — | — | — |
| Precision | — | — | — |
| Recall | — | — | — |
| F1 | — | — | — |
| Brier score | — | — | — |
| Retention of development cohort | — | — | — |
| All-eligible-applicant scoring approval rate | — | — | — |
| Default Rate among approved | — | — | — |
| False Negative Cost proxy | — | — | — |
| False Positive count/exposure | — | — | — |
| Default Exposure | — | — | — |
| Expected Loss proxy | — | — | — |
| Synthetic label-based loss proxy | — | — | — |
| Gate result | — | — | — |
| Champion decision | — | — | — |

## 17. Senior review questions

Before coding, the model owner must be able to answer:

1. What information would genuinely exist when a new application is scored?
2. Which labels are generated, which zeros are placeholders, and which temporal claims cannot be checked in v1?
3. Are models being compared at the same cohort retention and exposure, with the correct denominator?
4. Would a lower false-negative rate justify the lost good customers created by false positives?
5. Is a predicted probability interpretable as risk, or is the model only good at ranking?
6. Is the apparent gain large enough to justify added complexity and governance cost?
7. Would the decision remain the same under another reasonable LGD assumption or a later time cohort?

If any answer is unknown, the correct action is to make the assumption explicit before training—not to let the best-looking result decide it afterward.

## 18. Change record

Version 1.1 — 2026-10-14: recorded the user's decision to retain the original v1 and its declared 90-day horizon; distinguished generated labels from observed payments; corrected rejected-zero semantics; documented missing maturity and timing evidence; clarified DTI lineage and the installment exclusion; corrected retention/approval denominators and champion/holdout use; changed unvalidated 5%/3pp thresholds to pending business-policy proposals. This document does not assert that a dataset, split or model was rebuilt in this update.


## 19. Executed technical benchmark — 2026-10-14

Version 1.2 records an executed benchmark, not final model selection. Code, configuration, data snapshot, notebook, manifests and results are packaged in `modeling_v1_1`. No PostgreSQL query, Power BI refresh, API deployment or external publication was executed.

| Validation result | Logistic Regression | Training-prevalence reference |
|---|---:|---:|
| Rows / synthetic defaults | 88 / 9 | 88 / 9 |
| ROC-AUC | 0.6132 | 0.5000 |
| Average Precision | 0.1519 | 0.1023 |
| Brier score | 0.1072 | 0.0918 |
| Recall at diagnostic threshold 0.5 | 0.0000 | 0.0000 |

The baseline used 1,254 training applications and 128 positive labels. Temporal development-fold ROC-AUC values were 0.6241, 0.7121 and 0.8390. The threshold was fixed at 0.5 before execution only for a technical diagnostic; it is not the commercial decision rule. Its validation confusion counts were TN=76, FP=3, FN=9, TP=0: retention of 96.6% did not translate into default detection at that cutoff. Brier/log-loss deterioration relative to a constant reference and the very small validation sample require caution. Native probabilities were diagnosed; no calibrator was fitted.

Eight control tests passed, covering error/cost definitions, threshold boundaries, single-class metrics, feature exclusions and temporal partition/fold checks. The seven executable notebook cells were also run sequentially in Python; a separate Jupyter-kernel execution was not performed.

The holdout was not scored or used by the current pipeline for preprocessing, tuning, calibration or threshold selection. Earlier full-cohort EDA/VIF is disclosed as prior exposure; this update cannot restore a never-inspected confirmation sample. Strictly independent future validation requires new data. Observed maturity and origination remain unverified in v1.

Next: reproduce the benchmark locally, review the probability/variance diagnostics, register challenger budgets and calibration design, and define numerical business constraints. Keep the business champion unset until the relevant gates are met.


## 20. Fixed challenger comparison — 2026-10-16

Version 1.3 records execution of `sca_v1_2_fixed_comparison_20261016`, packaged in `comparison_v1_2`. The user reported successful reproduction of the previous eight baseline tests. This new reference execution was performed separately and reproduced the LR validation metrics.

The protocol was written before any challenger fit in this round. It declares one configuration per algorithm, no hyperparameter search, no resampling, no early stopping, no fitted calibrator and no feature selection. All models use the same 30 features, 1,254 training applications, 88 validation applications and three pre-existing temporal folds. Twelve estimators were fitted (three per fold and three final fits). PriorOnly is a constant training-prevalence reference, not another fitted classifier.

### 20.1 Specifications and evidence

- LR: unchanged C=1, lbfgs, max_iter=2000, no class weights.
- RF: 300 trees, max_depth=6, min_samples_leaf=10, max_features=sqrt, no class weights.
- XGBoost: 200 trees, learning_rate=0.03, max_depth=2, min_child_weight=5, subsample=0.8, colsample_bytree=0.8, reg_lambda=5, reg_alpha=0, scale_pos_weight=1, hist/CPU.
- Seed 42; one CPU worker for RF/XGBoost. XGBoost CPU package 3.2.0; other dependencies retain baseline versions.

| Validation metric | LR | RF | XGBoost | PriorOnly |
|---|---:|---:|---:|---:|
| ROC-AUC | 0.6132 | 0.6765 | 0.6653 | 0.5000 |
| Average Precision | 0.1519 | 0.1805 | 0.1918 | 0.1023 |
| Brier | 0.1072 | 0.0922 | 0.0943 | 0.0918 |
| Log loss | 0.3769 | 0.3222 | 0.3281 | 0.3300 |
| Recall at fixed diagnostic 0.5 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

Mean temporal-fold AP was 0.3180 for LR, 0.3734 for RF and 0.3066 for XGBoost. The validation result is not a ranking of optimized algorithms. A single fixed specification per algorithm and nine validation events limit conclusions.

Paired bootstrap intervals use 2,000 row resamples of the same 88 validation observations, with fixed fitted predictions, seed 42 and single-class draws omitted. ROC-AUC and AP difference intervals against LR include zero for both challengers. The RF-minus-LR Brier difference is about -0.0150, with a 95% interval [-0.0306, -0.0018]. That is favorable evidence for overall probabilistic loss under this calculation, not proof of production calibration. RF Brier is still close to and slightly above the constant reference. Intervals are not time-blocked, training-uncertainty estimates or multiplicity-adjusted confirmatory tests.

### 20.2 Volume-risk evidence

Illustrative retention rates were registered before fitting and are not approved constraints. At a nominal 80% target, each model retains 70/88 applications (79.55%): LR retains seven defaults and 34,085.34 of their requested exposure; RF retains four and 19,261.44; XGBoost retains five and 52,604.51. Total retained requested amounts differ: 357,952.89 / 363,196.93 / 391,821.52 respectively.

At nominal 90%, all retain 79/88 applications (89.77%): LR and XGBoost each retain seven defaults, but their default exposures are 34,085.34 and 58,046.33 respectively; RF retains all nine, with 71,142.61 exposure. This shows why ranking metrics, counts and financial exposures must be read together. Comparable counts do not mean equal monetary exposure.

LGD sensitivity is reported at 45%, 60% and 100%. FP cost remains null because net margin is unset. The native-probability loss calculation is explicitly labelled uncalibrated and exploratory. No return/profit estimate is asserted. Thresholds are descriptive development cutoffs, with no guarantee of future cohort retention.

### 20.3 Controls and remaining gates

Twelve unit/control tests passed. Independent checks reconciled prediction IDs, recomputed the classification metrics, checked identical retained counts across algorithms, verified source/code/output hashes and confirmed that cross-validation predictions belong only to training rows. Three scientific charts were inspected.

Feature preprocessing is fitted inside each training fold. No holdout feature/outcome file was loaded for modeling, no holdout prediction was generated, and the 324 reserved rows remain unscored. Prior full-cohort EDA/VIF exposure and the lack of observed maturity/origination remain limitations.

Segment reports include month, channel, UF, employment, age, income, requested amount, gender and new-in-snapshot customer status. Rates are suppressed below the preregistered sample/event minimums; this is a descriptive audit, not a fairness clearance. Runtime measurements are local pipeline timings, not production SLAs.

The framework does not select a business champion from this round. Next: reproduce and interpret the fixed comparison; define justified business constraints/margins; register separate temporal calibration subsets and a paired native-versus-calibrated comparison; justify and register any later search budget; select policy in development only before final confirmation. Do not modify this registered experiment in response to the results.


## 21. Simulated policy contract and local review — 2026-10-29

Version 1.4 records the review of the user's local Windows/Python 3.13.17 execution and the definition of **SCA-POL-001 v1.0**. Full rationale and machine-readable parameters are delivered in `CONTRATO_POLITICA_SIMULADA_SCA_v1_0.md` and `policy_v1_0/policy_contract.json`.

The local result archive's 23 registered output hashes and the recalculated metrics/scenarios reconciled. LR and RF match the published reference metrics. Local XGBoost validation ROC-AUC/AP/Brier are 0.6695 / 0.1890 / 0.09497, with six defaults retained at nominal 80% versus five in the Linux reference. The cause has not been isolated. Preserve both runs; the prior table remains the dated reference. No new model was trained or holdout scored by this policy-contract update.

### 21.1 Numerical simulation assumptions

| Parameter | SCA-POL-001 v1.0 |
|---|---|
| Count retention minimum | 80%; require ceil(0.80*N) |
| Requested-amount retention minimum | 80%; sum exact source cents and round the required retained cents upward |
| Retained default rate and mean calibrated PD caps | 8% each |
| Base LGD | 60%, explicitly hypothetical |
| Nondefault 90-day net contribution margin before credit loss | 6%, explicitly hypothetical |
| Label-based and expected credit loss / retained exposure caps | 4.8% under base LGD |
| Minimum incremental contribution | 1% of total original eligible requested amount, versus retaining all; required for label-based and expected estimates |
| Absolute contribution | Positive in base case |
| Adverse scenario | Margin 4%, LGD 75%; nonnegative label-based contribution and gain |
| Severe diagnostic | Margin 3%, LGD 100%; fixed policy, not a new cutoff search |
| Practical simplicity tie | Prefer feasible LR within 0.25 percentage point of original exposure or inconclusive paired evidence |
| Model/threshold | Unset; no policy has been evaluated under this contract |

The decision payoff is `EAD*((1-y)*margin - y*LGD)` for a retained application, and zero for a rejected application. Expected payoff replaces y with a calibrated p. The unconstrained individual break-even probability is `0.06/(0.06+0.60)=9.09%`; this is not a selected threshold. Eight percent is a portfolio risk limit.

These parameters were chosen after the existing development results were inspected. They are **not independent preregistration of those results**, market estimates, observed recovery, regulatory limits or corporate production approval. The same original cohort exposure is the gain denominator, including rejected rows of the new policy. Do not claim more profit by changing the denominator or adding FN/FP costs twice.

### 21.2 Required next evidence

- Register a separate temporal calibration/selection design inside the existing training/development population; preserve validation for evaluation/selection and holdout for later confirmation.
- Check ranking feasibility before expecting calibration to solve count/value/risk tradeoffs; monotonic calibration of a fixed base estimator preserves its ordering.
- Report paired 95% gain intervals, economic stress sensitivity and all three temporal folds. The contract requires nonnegative gain in at least two folds; uncertainty after development selection remains conditional.
- Freeze the model, calibrator, cutoff and this contract before confirmation. For independent applications, confirmation includes a one-sided 95% Clopper-Pearson default-rate upper bound at most 8% and a positive lower gain bound. Dependence requires a preregistered grouped/block alternative.
- A failed or inconclusive policy is a valid outcome. Do not loosen limits based on holdout results.
- The historically exposed holdout and synthetic maturity/origination limitations remain. Strictly independent confirmation requires new uninspected data; real credit deployment is outside the authorization of this simulation.

Current status: **simulation assumptions defined; calibration and policy evaluation pending**. The v1.2 runner does not automatically consume this new contract or the filled assumptions form.
