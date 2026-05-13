import pytest

from backend.card_renderer import (
    SCORE_BANDS,
    _band_for_score,
    render_card_from_report,
    render_score_card,
)


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class TestBandForScore:
    @pytest.mark.parametrize("score,expected_status", [
        (100, "Ready to Launch"),
        (90, "Ready to Launch"),
        (89, "Almost Ready"),
        (75, "Almost Ready"),
        (74, "Risky Launch"),
        (60, "Risky Launch"),
        (59, "Not Ready"),
        (40, "Not Ready"),
        (39, "Dangerous to Launch"),
        (0, "Dangerous to Launch"),
    ])
    def test_thresholds(self, score, expected_status):
        _, status = _band_for_score(score)
        assert status == expected_status

    def test_returns_color_tuple(self):
        color, _ = _band_for_score(80)
        assert isinstance(color, tuple)
        assert len(color) == 3
        assert all(0 <= c <= 255 for c in color)


class TestRenderScoreCard:
    def test_returns_png_bytes(self):
        png = render_score_card("MyProject", 72, "Risky Launch")
        assert png.startswith(PNG_MAGIC)

    def test_handles_score_zero(self):
        png = render_score_card("Bad", 0, "Dangerous to Launch")
        assert png.startswith(PNG_MAGIC)

    def test_handles_score_100(self):
        png = render_score_card("Great", 100, "Ready to Launch")
        assert png.startswith(PNG_MAGIC)

    def test_handles_long_project_name(self):
        long_name = "This Is A Very Long Project Name That Should Truncate Gracefully Without Crashing The Renderer"
        png = render_score_card(long_name, 65, "Risky Launch")
        assert png.startswith(PNG_MAGIC)

    def test_handles_multi_agent_flag(self):
        png = render_score_card("X", 75, "Almost Ready", mode="roast", multi_agent=True)
        assert png.startswith(PNG_MAGIC)

    def test_size_is_reasonable(self):
        # 1200x630 PNG should be at least a few KB
        png = render_score_card("X", 62, "Risky Launch")
        assert len(png) > 2000
        assert len(png) < 500_000  # but not huge


class TestRenderCardFromReport:
    def test_extracts_score_and_status(self):
        report = {
            "overall_score": 62,
            "launch_status": "Risky Launch",
            "critical_issues": [
                {"severity": "Critical"},
                {"severity": "Critical"},
                {"severity": "High"},
            ],
        }
        png = render_card_from_report(report, "P", "strict")
        assert png.startswith(PNG_MAGIC)

    def test_handles_missing_fields(self):
        # Defensive: report with no overall_score should still render
        png = render_card_from_report({}, "P", "strict")
        assert png.startswith(PNG_MAGIC)


def test_score_bands_cover_full_range():
    """Every integer 0..100 should map to exactly one band."""
    for score in range(0, 101):
        color, status = _band_for_score(score)
        assert isinstance(color, tuple)
        assert status in {b[2] for b in SCORE_BANDS}
