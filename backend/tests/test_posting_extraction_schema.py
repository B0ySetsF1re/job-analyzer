"""`PostingExtraction`: defaults for rows saved by older versions, and value normalization."""

from app.schemas import CEFRLevel, LanguageRequirement, PostingExtraction


def test_empty_dict_loads_with_defaults() -> None:
    """Regression guard: a row saved before a field existed must still load (no
    required fields), with `None` / `[]` for whatever it lacks."""
    extraction = PostingExtraction.model_validate({})

    assert extraction.company is None
    assert extraction.salary_min is None
    assert extraction.required_skills == []
    assert extraction.languages == []


def test_unknown_keys_are_ignored() -> None:
    """A row saved with a field that was removed later still loads."""
    extraction = PostingExtraction.model_validate({"title": "Engineer", "removed_field": 1})

    assert extraction.title == "Engineer"
    assert "removed_field" not in extraction.model_dump()


def test_default_lists_are_not_shared() -> None:
    first = PostingExtraction()
    second = PostingExtraction()

    first.required_skills.append("python")

    assert second.required_skills == []


def test_skills_are_trimmed_lowercased_and_deduplicated() -> None:
    extraction = PostingExtraction(
        required_skills=["TypeScript", " PostgreSQL ", "typescript", ""],
        nice_to_have_skills=["Go", "go"],
    )

    assert extraction.required_skills == ["typescript", "postgresql"]
    assert extraction.nice_to_have_skills == ["go"]


def test_skill_groups_are_normalized_and_empty_groups_dropped() -> None:
    extraction = PostingExtraction(required_skills_one_of=[["Java", "Go", "Node.js"], [" "]])

    assert extraction.required_skills_one_of == [["java", "go", "node.js"]]


def test_currency_is_uppercased() -> None:
    assert PostingExtraction(salary_currency=" eur ").salary_currency == "EUR"


def test_language_name_is_lowercased_and_required_by_default() -> None:
    language = LanguageRequirement(language="English", level=CEFRLevel.C1)

    assert language.language == "english"
    assert language.required is True


def test_dump_keeps_null_keys() -> None:
    """Saved rows all have the same keys, also for values the posting didn't state."""
    dumped = PostingExtraction().model_dump(mode="json")

    assert dumped["salary_min"] is None
    assert dumped["seniority"] == []
