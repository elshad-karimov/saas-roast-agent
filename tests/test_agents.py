from backend.agents import SPECIALISTS, AUTH_AGENT, TENANT_AGENT
from backend.prompts import CATEGORY_KEYS


def test_all_categories_covered():
    covered = set()
    for s in SPECIALISTS:
        covered |= set(s.categories)
    assert covered == set(CATEGORY_KEYS), f"Uncovered: {set(CATEGORY_KEYS) - covered}"


def test_total_weight_is_100():
    assert sum(s.max_score for s in SPECIALISTS) == 100


def test_no_specialist_overlap():
    seen = set()
    for s in SPECIALISTS:
        for cat in s.categories:
            assert cat not in seen, f"Category {cat} claimed by two specialists"
            seen.add(cat)


def test_specialists_have_nonempty_prompts():
    for s in SPECIALISTS:
        assert len(s.system_prompt) > 100
        assert s.name
        assert s.id


def test_each_specialist_schema_has_only_its_categories():
    for s in SPECIALISTS:
        schema = s.output_schema()
        score_keys = set(schema["properties"]["category_scores"]["properties"])
        assert score_keys == set(s.categories)


def test_database_specialist_has_index_schema():
    db = next(s for s in SPECIALISTS if s.id == "database")
    schema = db.output_schema()
    assert "recommended_indexes" in schema["properties"]


def test_non_database_specialists_dont_have_index_schema():
    for s in SPECIALISTS:
        if s.id != "database":
            schema = s.output_schema()
            assert "recommended_indexes" not in schema["properties"]
