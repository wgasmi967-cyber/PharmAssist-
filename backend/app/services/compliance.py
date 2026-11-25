"""Migrated tools.py handlers; original business logic."""
from datetime import datetime
from copy import deepcopy
from app.services.base import Service

class ComplianceService(Service):
    def handle_run_compliance_check(self) -> dict:
        rapport = self.rules.run_full_compliance_check()
        r = rapport["rapport"]
        return {
            "score_conformite": r["score_conformite"],
            "violations_critiques": len(rapport["violations_critiques"]),
            "violations_mineures": len(rapport["violations_mineures"]),
            "details_critiques": [v["message"] for v in rapport["violations_critiques"]],
            "details_mineures": [v["message"] for v in rapport["violations_mineures"]]
        }

