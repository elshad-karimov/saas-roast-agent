from backend.agents import SPECIALISTS
from backend.multi_agent_runner import (
    SpecialistResult,
    _clamp_scores,
    _merge_results,
)
from backend.prompts import CATEGORY_WEIGHTS


def _spec(spec_id: str):
    return next(s for s in SPECIALISTS if s.id == spec_id)


def _issue(title: str, severity: str = "Medium", priority: int = 5, category: str = "authentication"):
    return {
        "title": title,
        "category": category,
        "severity": severity,
        "evidence": "...",
        "impact": "...",
        "fix": "...",
        "priority": priority,
    }


class TestClampScores:
    def test_clamps_over_max(self):
        # database_performance has weight 15
        clamped = _clamp_scores({"database_performance": 25})
        assert clamped["database_performance"] == 15

    def test_clamps_negative_to_zero(self):
        clamped = _clamp_scores({"security": -5})
        assert clamped["security"] == 0

    def test_preserves_valid_scores(self):
        scores = {k: CATEGORY_WEIGHTS[k] // 2 for k in CATEGORY_WEIGHTS}
        clamped = _clamp_scores(scores)
        assert clamped == scores


class TestMergeResults:
    def test_happy_path_merges_scores(self):
        results = [
            SpecialistResult(_spec("auth"), {"category_scores": {"authentication": 13}, "issues": [], "summary": ""}, None),
            SpecialistResult(_spec("tenant"), {"category_scores": {"tenant_isolation": 18}, "issues": [], "summary": ""}, None),
        ]
        scores, _, _ = _merge_results(results)
        assert scores["authentication"] == 13
        assert scores["tenant_isolation"] == 18
        assert scores["security"] == 0  # not provided → 0

    def test_issues_sorted_by_severity_then_priority(self):
        results = [
            SpecialistResult(_spec("auth"), {
                "category_scores": {"authentication": 10},
                "issues": [
                    _issue("medium-issue", "Medium", priority=2),
                    _issue("critical-issue", "Critical", priority=8),
                    _issue("high-issue", "High", priority=3),
                ],
                "summary": "",
            }, None),
        ]
        _, issues, _ = _merge_results(results)
        # Severity rank: Critical < High < Medium
        assert issues[0]["title"] == "critical-issue"
        assert issues[1]["title"] == "high-issue"
        assert issues[2]["title"] == "medium-issue"

    def test_failed_specialist_creates_synthetic_issue(self):
        results = [
            SpecialistResult(_spec("security"), None, "Connection timed out"),
            SpecialistResult(_spec("auth"), {"category_scores": {"authentication": 11}, "issues": [], "summary": ""}, None),
        ]
        scores, issues, _ = _merge_results(results)
        assert scores["security"] == 0
        synthetic = [i for i in issues if "Security Agent failed" in i["title"]]
        assert len(synthetic) == 1
        assert synthetic[0]["category"] == "security"
        assert synthetic[0]["severity"] == "High"
        assert synthetic[0]["priority"] == 1
        assert "Connection timed out" in synthetic[0]["fix"]

    def test_database_indexes_flow_through(self):
        results = [
            SpecialistResult(_spec("database"), {
                "category_scores": {"database_performance": 11},
                "issues": [],
                "summary": "",
                "recommended_indexes": [
                    {"table": "invoices", "index": "CREATE INDEX ...", "reason": "..."},
                ],
            }, None),
        ]
        _, _, indexes = _merge_results(results)
        assert len(indexes) == 1
        assert indexes[0]["table"] == "invoices"

    def test_non_database_specialists_dont_add_indexes(self):
        results = [
            SpecialistResult(_spec("auth"), {
                "category_scores": {"authentication": 12},
                "issues": [],
                "summary": "",
            }, None),
        ]
        _, _, indexes = _merge_results(results)
        assert indexes == []
