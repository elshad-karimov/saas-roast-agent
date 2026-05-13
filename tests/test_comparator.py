from backend.comparator import _compute_score_deltas


def _report(overall: int, status: str = None, **cats) -> dict:
    defaults = {
        "authentication": 10,
        "tenant_isolation": 10,
        "database_performance": 10,
        "security": 10,
        "api_architecture": 5,
        "logging_monitoring": 5,
        "billing": 3,
        "deployment": 3,
    }
    defaults.update(cats)
    return {
        "overall_score": overall,
        "launch_status": status,
        "category_scores": defaults,
    }


class TestComputeScoreDeltas:
    def test_positive_delta(self):
        prev = _report(62)
        curr = _report(84)
        out = _compute_score_deltas(prev, curr)
        assert out["score_change"]["previous"] == 62
        assert out["score_change"]["current"] == 84
        assert out["score_change"]["delta"] == 22

    def test_negative_delta(self):
        prev = _report(70)
        curr = _report(55)
        out = _compute_score_deltas(prev, curr)
        assert out["score_change"]["delta"] == -15

    def test_no_change(self):
        prev = _report(60)
        curr = _report(60)
        out = _compute_score_deltas(prev, curr)
        assert out["score_change"]["delta"] == 0

    def test_status_recomputed_when_missing(self):
        # If launch_status absent on input, compute from score
        prev = {"overall_score": 65, "category_scores": {}}
        curr = {"overall_score": 92, "category_scores": {}}
        out = _compute_score_deltas(prev, curr)
        assert out["score_change"]["previous_status"] == "Risky Launch"
        assert out["score_change"]["current_status"] == "Ready to Launch"

    def test_status_preserved_when_present(self):
        prev = _report(62, status="Risky Launch")
        curr = _report(84, status="Almost Ready")
        out = _compute_score_deltas(prev, curr)
        assert out["score_change"]["previous_status"] == "Risky Launch"
        assert out["score_change"]["current_status"] == "Almost Ready"

    def test_per_category_deltas(self):
        prev = _report(50, authentication=10, security=10)
        curr = _report(75, authentication=15, security=18)
        out = _compute_score_deltas(prev, curr)
        deltas = {c["category"]: c["delta"] for c in out["category_deltas"]}
        assert deltas["authentication"] == 5
        assert deltas["security"] == 8

    def test_category_deltas_include_weight(self):
        prev = _report(50)
        curr = _report(50)
        out = _compute_score_deltas(prev, curr)
        weights = {c["category"]: c["weight"] for c in out["category_deltas"]}
        assert weights["tenant_isolation"] == 20
        assert weights["billing"] == 5

    def test_all_categories_present_in_output(self):
        prev = _report(40)
        curr = _report(60)
        out = _compute_score_deltas(prev, curr)
        cats = [c["category"] for c in out["category_deltas"]]
        assert len(cats) == 8
