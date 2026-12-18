"""Verify the frozen SCA comparison, without training, unpickling or scoring."""
import argparse
import csv
import hashlib
import json
import platform
import struct
import sys
from decimal import Decimal, InvalidOperation
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/sca"
PINS = ROOT / "docs/sprint-01/snapshot.json"
TARGET = "target_default_90d_modeling"
MODELS = ("LogisticRegression", "RandomForest", "XGBoost")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_files(folder, expected):
    for name, checksum in expected.items():
        path = (folder / name.replace("\\", "/")).resolve()
        require(path.is_relative_to(folder.resolve()), "Path outside package")
        require(digest(path) == checksum, f"SHA-256 mismatch: {path.name}")


def check_config(pins):
    rules = read_json(CONFIG / "policy_contract.json")
    protocol = read_json(CONFIG / "comparison_protocol_v1_2.json")
    checksums = pins["config"]
    verify_files(CONFIG, checksums)
    require(checksums["policy_contract.json"] == pins["policy_v1_0"]["policy_contract.json"],
            "Policy digest conflict")
    require(rules["contract_id"] == "SCA-POL-001" and rules["version"] == "1.0",
            "Unexpected contract version")
    require(rules["source_comparison_experiment"] == protocol["experiment_id"]
            == pins["experiment"], "Experiment mismatch")
    require(rules["source_local_results_zip_sha256"]
            == pins["sha256"]["SCA_resultados_comparacao.zip"], "Archive mismatch")
    require(protocol["holdout_evaluation_enabled"] is False, "Holdout enabled")
    return protocol


def partitions(path):
    groups = {}
    seen = set()
    for row in rows(path):  # Only assignment metadata. No holdout features or targets.
        key = row["application_id"]
        require(key and key not in seen, "Missing or duplicate application in manifest")
        seen.add(key)
        groups.setdefault(row["partition"], set()).add(key)
    require(len(seen) == 8000 and len(groups["holdout"]) == 324
            and len(groups["train"]) == 1254 and len(groups["validation"]) == 88,
            "Unexpected partition size")
    return groups


def cohort(path, ids, scores=False):
    records = {}
    for row in rows(path):
        key = row["application_id"]
        require(key in ids and key not in records, "Out-of-scope or duplicate ID")
        require(row[TARGET] in ("0", "1"), "Invalid target")
        cents = Decimal(row["requested_amount"]) * 100
        require(cents.is_finite() and cents > 0 and cents == int(cents), "Invalid amount")
        if scores:
            for model in MODELS:
                score = Decimal(row[model])
                require(score.is_finite() and 0 <= score <= 1, "Invalid probability")
        records[key] = (int(row[TARGET]), int(cents), row["application_date"])
    require(set(records) == ids, "Incomplete coverage")
    return records


def check_cv(path, train_ids):
    by_model = {model: set() for model in MODELS}
    for row in rows(path):
        key = row["application_id"]
        seen = by_model[row["model"]]
        require(key in train_ids and key not in seen, "Invalid CV membership")
        seen.add(key)
    common = by_model[MODELS[0]]
    require(len(common) == 655 and all(v == common for v in by_model.values()),
            "Different CV populations")
    return len(common)


def float32(text):
    """Recover the XGBoost probability before comparing to the archived cutoff."""
    return struct.unpack(">f", struct.pack(">f", float(text)))[0]


def replay_xgb(folder, validation):
    """Use the five registered historical cuts, with one row per retention."""
    raw = {r["application_id"]: r["XGBoost"]
           for r in rows(folder / "predictions_validation.csv")}
    retained = {}
    direct_mismatches = 0
    for scenario in rows(folder / "retention_scenarios.csv"):
        if scenario["model"] != "XGBoost" or Decimal(scenario["lgd"]) != 1:
            continue
        cut = float(scenario["threshold"])
        kept = {key for key, p in raw.items() if float32(p) < cut}
        events = sum(validation[k][0] for k in kept)
        require(len(kept) == int(scenario["retained_count"])
                and events == int(scenario["fn"]), "XGBoost scenario mismatch")
        direct_mismatches += sum(float(p) < cut for p in raw.values()) != len(kept)
        retained[Decimal(scenario["scenario_retention"])] = kept
    require(len(retained) == 5, "Missing XGBoost scenario")
    return retained[Decimal("0.8")], direct_mismatches


def check_run(folder, name, pins, groups, validation):
    expected = pins[name]
    files = {k.replace("\\", "/"): v for k, v in
             read_json(folder / "output_hashes.json").items()}
    require(len(files) == 23 and files == expected, "Result manifest mismatch")
    verify_files(folder, expected)
    state = read_json(folder / "execution_state.json")
    report = read_json(folder / "comparison_report.json")
    require(state["status"] == "COMPLETE" and state["holdout_scored"] is False
            and report["holdout_scored"] is False and report["holdout_reserved_rows"] == 324,
            "Holdout or completion control failed")
    require(report["experiment_id"] == pins["experiment"]
            and report["protocol_sha256"] == pins["config"]["comparison_protocol_v1_2.json"]
            and report["script_sha256"] == digest(folder.parent / "run_comparison.py"),
            "Runner or protocol mismatch")
    verify_files(folder.parent / "inputs", report["inputs_sha256_lf"])
    scores = folder / "predictions_validation.csv"
    require(cohort(scores, groups["validation"], True) == validation,
            "Validation inputs differ from predictions")
    cv_count = check_cv(folder / "predictions_cv.csv", groups["train"])
    kept, direct_mismatches = replay_xgb(folder, validation)
    events = sum(validation[k][0] for k in kept)
    require(len(kept) == 70, "Unexpected nominal 80% sample")
    return {"verified_files": len(files), "cv_ids_per_model": cv_count,
            "holdout_scored": False, "xgb_events_in_70": events,
            "xgb_reconciled_scenarios": 5, "xgb_direct_float_mismatches": direct_mismatches,
            "environment": report["environment"]}, kept


def audit(source):
    pins = read_json(PINS)
    protocol = check_config(pins)
    output = {"experiment": pins["experiment"], "config": "PASS"}
    if source is None:
        return {**output, "local_artifacts": "NOT_CHECKED"}

    verify_files(source, pins["sha256"])
    comp = source / "comparison_v1_2"
    package = read_json(comp / "PACKAGE_SHA256.json")
    verify_files(comp, package)
    policy = source / "policy_v1_0"
    files = read_json(policy / "manifest.json")["files_sha256"]
    require(len(files) == 5 and files == pins["policy_v1_0"], "Contract manifest mismatch")
    verify_files(policy, files)
    for name, checksum in pins["config"].items():
        package_dir = policy if name == "policy_contract.json" else comp
        require(digest(package_dir / name) == checksum, "Local config differs")

    inputs = comp / "inputs"
    groups = partitions(inputs / "split_manifest.csv")
    val = cohort(inputs / "validation.csv", groups["validation"])
    events = sum(item[0] for item in val.values())
    amount = sum(item[1] for item in val.values())
    require((len(val), events, amount) == (88, 9, 52015008), "Cohort mismatch")
    sets = {}
    for name in ("results", "reference_results"):
        output[name], sets[name] = check_run(comp / name, name, pins, groups, val)

    current = {"python": platform.python_version(),
               **{p: metadata.version(p) for p in protocol["versions"]}}
    output.update({
        "local_artifacts": "PASS", "package_files": len(package), "contract_files": len(files),
        "validation_unique_ids": len(val), "events": events, "requested_amount_cents": amount,
        "reserved_ids": len(groups["holdout"]), "xgb_80_decisions_changed": len(
            sets["results"] ^ sets["reference_results"]),
        "runtime": current, "os": platform.platform(), "architecture": platform.machine(),
        "matches_local_versions": current == output["results"]["environment"],
    })
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Original directory with both packages and ZIP")
    args = parser.parse_args()
    try:
        result = audit(args.source)
    except (ValueError, KeyError, InvalidOperation, OSError, metadata.PackageNotFoundError,
            StopIteration, csv.Error) as exc:
        reason = str(exc) if type(exc) is ValueError else type(exc).__name__
        sys.exit(f"D1 FAIL - {reason}")
    print(json.dumps(result, indent=2, sort_keys=True))
    if result.get("matches_local_versions") is False:
        sys.exit("D1 FAIL - audit runtime differs from the local benchmark")
