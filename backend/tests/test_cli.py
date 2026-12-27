"""Tests for `app/cli.py`: input validation, which fails before any DB access, and
`extract` on the fake LLM.

The admin logic itself is tested in `test_user_service.py`.
"""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from app.cli import cli
from app.config import LLMProvider, Settings
from app.schemas import PostingExtraction

NEW_PASSWORD = "new admin password"
FIXTURES = Path(__file__).parent / "fixtures" / "postings"


@pytest.fixture
def fake_llm_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """`extract` reads `get_settings()`; pin it to the fake LLM, whatever your `.env` says."""
    settings = Settings(
        database_url="postgresql://test:test@localhost:5432/test",
        jwt_secret="x" * 32,
        llm_provider=LLMProvider.FAKE,
        _env_file=None,
    )

    monkeypatch.setattr("app.cli.get_settings", lambda: settings)


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("not-an-email", NEW_PASSWORD),
        ("admin@example.com", "short"),
    ],
)
def test_create_admin_rejects_invalid_input(email: str, password: str) -> None:
    result = CliRunner().invoke(cli, ["create-admin", email, "--password", password])

    assert result.exit_code == 2  # Typer's exit code for a bad parameter


@pytest.mark.usefixtures("fake_llm_settings")
def test_extract_prints_extraction_json_and_stats() -> None:
    posting = FIXTURES / "initech-backend.txt"

    result = CliRunner().invoke(cli, ["extract", str(posting)])

    assert result.exit_code == 0
    assert isinstance(PostingExtraction.model_validate_json(result.stdout), PostingExtraction)
    assert "model: test" in result.stderr


def test_extract_rejects_missing_file(tmp_path: Path) -> None:
    result = CliRunner().invoke(cli, ["extract", str(tmp_path / "missing.txt")])

    assert result.exit_code == 2
