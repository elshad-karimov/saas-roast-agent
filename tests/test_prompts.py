from backend.prompts import (
    CATEGORY_KEYS,
    CATEGORY_WEIGHTS,
    LAUNCH_STATUSES,
    MODES,
    REPORT_SCHEMA,
    build_mode_instruction,
    launch_status_for,
)


def test_category_weights_sum_to_100():
    assert sum(CATEGORY_WEIGHTS.values()) == 100


def test_category_keys_match_weights():
    assert set(CATEGORY_KEYS) == set(CATEGORY_WEIGHTS.keys())


class TestLaunchStatusThresholds:
    def test_at_each_boundary(self):
        assert launch_status_for(100) == "Ready to Launch"
        assert launch_status_for(90) == "Ready to Launch"
        assert launch_status_for(89) == "Almost Ready"
        assert launch_status_for(75) == "Almost Ready"
        assert launch_status_for(74) == "Risky Launch"
        assert launch_status_for(60) == "Risky Launch"
        assert launch_status_for(59) == "Not Ready"
        assert launch_status_for(40) == "Not Ready"
        assert launch_status_for(39) == "Dangerous to Launch"
        assert launch_status_for(0) == "Dangerous to Launch"

    def test_status_in_known_set(self):
        for score in range(0, 101, 5):
            assert launch_status_for(score) in LAUNCH_STATUSES


class TestModes:
    def test_all_three_modes_present(self):
        assert set(MODES) == {"strict", "roast", "fix-plan"}

    def test_build_mode_instruction_known_mode(self):
        assert "strict" in build_mode_instruction("strict").lower() or "Strict" in build_mode_instruction("strict")

    def test_build_mode_instruction_unknown_raises(self):
        import pytest
        with pytest.raises(ValueError):
            build_mode_instruction("nonexistent-mode")


class TestReportSchema:
    def test_required_top_level_keys(self):
        required = REPORT_SCHEMA["required"]
        assert "overall_score" in required
        assert "launch_status" in required
        assert "category_scores" in required
        assert "critical_issues" in required
        assert "recommended_indexes" in required
        assert "seven_day_fix_plan" in required

    def test_category_scores_required_match_keys(self):
        cs = REPORT_SCHEMA["properties"]["category_scores"]
        assert set(cs["required"]) == set(CATEGORY_KEYS)

    def test_no_extra_properties(self):
        # Structured outputs require additionalProperties: false on every object
        def assert_strict(obj):
            if isinstance(obj, dict):
                if obj.get("type") == "object":
                    assert obj.get("additionalProperties") is False, f"missing additionalProperties: {obj}"
                for v in obj.values():
                    assert_strict(v)
            elif isinstance(obj, list):
                for v in obj:
                    assert_strict(v)
        assert_strict(REPORT_SCHEMA)
