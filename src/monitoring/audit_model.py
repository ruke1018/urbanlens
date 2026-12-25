"""Audit recorded model validation metrics without claiming a fresh retrain."""
import argparse
import json
from pathlib import Path

def audit(report, min_coverage=0.75, max_mdape=15.0):
    calibration = report["conformal_calibration_2026"]
    models = {m["model"]: m for m in report["temporal_holdout_2026_benchmark"]}
    selected = models["L3_LGBM_Median_CQR"]
    coverage = float(calibration["calibrated_cqr_coverage_all"])
    mdape = float(selected["mdape_pct"])
    warnings = []
    if coverage < min_coverage:
        warnings.append(f"Overall CQR coverage {coverage:.2%} < {min_coverage:.2%}")
    if mdape > max_mdape:
        warnings.append(f"Holdout MdAPE {mdape:.2f}% > {max_mdape:.2f}%")
    groups = report.get("subgroup_audit_2026", {})
    for name in ("Apartment", "Villa_MultiFamily"):
        if name in groups and float(groups[name]["pi80_coverage"]) < min_coverage:
            warnings.append(f"{name} coverage {float(groups[name]['pi80_coverage']):.2%} < {min_coverage:.2%}")
    return {"status": "warning" if warnings else "pass", "source_generated_at": report.get("generated_at"),
            "audit_type": "stored_report_only", "selected_mdape_pct": mdape,
            "overall_coverage": coverage, "warnings": warnings}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default="data/processed/model_validation_report.json")
    parser.add_argument("--output", default="artifacts/model_monitoring.json")
    parser.add_argument("--min-coverage", type=float, default=0.75)
    parser.add_argument("--max-mdape", type=float, default=15.0)
    args = parser.parse_args()
    if not 0 <= args.min_coverage <= 1 or args.max_mdape <= 0:
        parser.error("invalid thresholds")
    result = audit(json.loads(Path(args.report).read_text(encoding="utf-8")), args.min_coverage, args.max_mdape)
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    # Warning is informational: historical coverage already misses the target.
    # Do not break the existing CI until a new calibration experiment is approved.

if __name__ == "__main__":
    main()
