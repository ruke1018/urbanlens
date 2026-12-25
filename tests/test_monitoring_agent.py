import unittest
from src.monitoring.audit_model import audit

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "generated_at": "2026-12-23",
            "conformal_calibration_2026": {"calibrated_cqr_coverage_all": 0.80},
            "temporal_holdout_2026_benchmark": [{"model": "L3_LGBM_Median_CQR", "mdape_pct": 12.0}],
            "subgroup_audit_2026": {"Apartment": {"pi80_coverage": 0.81},
                                    "Villa_MultiFamily": {"pi80_coverage": 0.80}},
        }

    def test_pass(self):
        self.assertEqual(audit(self.report)["status"], "pass")

    def test_coverage_warning(self):
        self.report["subgroup_audit_2026"]["Apartment"]["pi80_coverage"] = 0.60
        self.assertEqual(audit(self.report)["status"], "warning")

    def test_mdape_warning(self):
        self.report["temporal_holdout_2026_benchmark"][0]["mdape_pct"] = 18
        self.assertEqual(audit(self.report)["status"], "warning")

if __name__ == "__main__":
    unittest.main()
