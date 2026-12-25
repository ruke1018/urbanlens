# Forecast monitoring agent (phase 1)

This addition **audits an existing stored validation report**. It does not download new data, retrain a model, recalibrate prediction intervals, or refresh deployed predictions.

## Run
```bash
python -m unittest discover -s tests -p 'test_monitoring_agent.py' -v
python -m src.monitoring.audit_model
```

The script writes `artifacts/model_monitoring.json`, recording the original report date and `audit_type: stored_report_only`. Default guardrails are overall and subgroup coverage >=75%, selected model holdout MdAPE <=15%. A warning does not fail CI because the existing 2026 calibration is known to fall short; it is an explicit remediation target.

The GitHub Actions workflow runs weekly, on PRs, and on demand. Scheduled execution uses the workflow on the default branch **only after PR merge**. The artifact reflects the last committed validation report, not live model performance.

## Next gated phases
1. Verify the historical training pipeline on a clean runner; establish dataset version and time boundaries.
2. Implement rolling backtests and recalibration, retaining strict point-in-time constraints.
3. Publish model comparison and calibration plots to the UI, clearly labeling report timestamps.
4. Add a grounded natural-language query interface using the existing 7-tool agent; prohibit fabricated predictions.
5. Only after backtests and review, enable automated data refresh and model promotion with manual approval.

No claim of production deployment or new model accuracy is made by this PR.
