"""`PostingExtraction`: the structured data the extraction agent reads out of a job posting.

The same class is the agent's output type (PydanticAI sends its JSON schema to the LLM, so
the `description`s below double as per-field instructions), the shape stored in
`postings.extraction` (JSONB) and, later, part of the API response.

Every field has a default (`None` or `[]`), so rows saved under an older version of this
class still load after a field is added. A rename or type change needs a re-extraction.
"""

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class WorkMode(StrEnum):
    """Where the work happens: fully remote, hybrid (regular office days) or on site."""

    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"


class Seniority(StrEnum):
    """Career level named in a posting; one posting can name several."""

    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    PRINCIPAL = "principal"


# Values stay uppercase, the standard spelling (an exception in `docs/conventions.md`). Not
# in the docstring: Pydantic puts class docstrings into the JSON schema the LLM reads.
class CEFRLevel(StrEnum):
    """Language levels of the Common European Framework (A1 lowest, C2 native-like)."""

    A1 = "A1"
    A2 = "A2"
    B1 = "B1"
    B2 = "B2"
    C1 = "C1"
    C2 = "C2"


def normalize_skills(skills: list[str]) -> list[str]:
    """Trim and lowercase skill names, dropping empty ones and duplicates (order kept).

    `dict.fromkeys(...)` keeps the first occurrence of each key in insertion order, so it's
    the idiomatic order-preserving dedupe (a `set` would lose the order).
    """
    normalized = (skill.strip().lower() for skill in skills)

    return list(dict.fromkeys(skill for skill in normalized if skill))


def blank_to_none(value: str | None) -> str | None:
    """Trim a text value; an empty one becomes `None`, the "not stated" value.

    The LLM sometimes answers `""` instead of `null` for a missing value.
    """
    if value is None:
        return None

    value = value.strip()

    return value or None


class LanguageRequirement(BaseModel):
    """A human language the posting asks for."""

    language: str = Field(description="Language name in English, lowercase: `english`.")
    level: CEFRLevel | None = Field(
        default=None,
        description=(
            "CEFR level if stated or clearly implied: basic → A2, good / professional → B2, "
            "fluent / excellent → C1, native → C2. `null` if no level is given."
        ),
    )
    required: bool = Field(
        default=True,
        description="`false` when the language is only a plus or nice to have.",
    )

    @field_validator("language")
    @classmethod
    def lowercase_language(cls, value: str) -> str:
        """Store language names the same way in every posting; a blank name is invalid.

        The `ValueError` becomes a validation error, which the agent sends back to the
        model for its one retry.
        """
        language = value.strip().lower()

        if not language:
            raise ValueError("language must not be blank")

        return language


class PostingExtraction(BaseModel):
    """Structured data from one job posting.

    Only what the posting states or clearly implies; anything it doesn't mention stays
    `null` or an empty list.
    """

    # Role
    company: str | None = Field(
        default=None,
        description="Hiring company. `null` if not named (e.g. a recruiter's 'our client').",
    )
    title: str | None = Field(default=None, description="Job title as written, in English.")
    seniority: list[Seniority] = Field(
        default_factory=list,
        description=(
            "Levels named in the title or text: '(Senior)' → [mid, senior]. Empty if no level "
            "is named; never inferred from years of experience."
        ),
    )
    min_years_experience: int | None = Field(
        default=None,
        description=(
            "Lowest number of years of experience explicitly required ('3+ years' → 3). "
            "`null` for vague wording like 'several years'."
        ),
    )
    domain: str | None = Field(
        default=None,
        description="Industry or product area in 1–3 lowercase words: `travel`, `construction`.",
    )

    # Where and how
    locations: list[str] = Field(
        default_factory=list,
        description="Cities or countries of the job or office: ['Munich', 'Berlin'].",
    )
    work_mode: WorkMode | None = Field(
        default=None,
        description=(
            "`remote`, `hybrid` (regular weekly office days) or `onsite`. Remote-first with "
            "rare office visits counts as `remote`."
        ),
    )
    office_days_per_week: int | None = Field(
        default=None,
        description=(
            "Office days per week, only for a weekly rule: '3 days in office' → 3; 'home "
            "office 2 days per week' → 3. `null` for anything else."
        ),
    )
    work_mode_notes: str | None = Field(
        default=None,
        description=(
            "Short note on arrangements the fields above can't express: 'office about once "
            "a month', 'remote within Germany only', 'work from abroad 30 days a year'."
        ),
    )
    relocation_required: bool | None = Field(
        default=None, description="Whether the candidate must relocate; `null` if not stated."
    )
    visa_sponsorship: bool | None = Field(
        default=None, description="Whether a visa is sponsored; `null` if not stated."
    )
    work_authorization: str | None = Field(
        default=None,
        description="Required work permit or authorization, e.g. 'EU work permit'.",
    )

    # Money
    salary_min: int | None = Field(
        default=None,
        description=(
            "Lowest annual gross salary as a whole number ('€80K' → 80000; a monthly amount "
            "× 12). With separate bands per level, the lowest of all. `null` if no salary "
            "or only an hourly / daily rate is given."
        ),
    )
    salary_max: int | None = Field(
        default=None,
        description="Highest annual gross salary, same rules as `salary_min`.",
    )
    salary_currency: str | None = Field(
        default=None, description="ISO 4217 code of the salary: '€' → `EUR`, '$' → `USD`."
    )
    equity: bool | None = Field(
        default=None,
        description="`true` if equity, stock options or virtual shares are offered.",
    )

    # Skills
    required_skills: list[str] = Field(
        default_factory=list,
        description=(
            "Technical skills the posting requires: languages, frameworks, databases, cloud "
            "services, tools and technical areas (`distributed systems`). No soft skills. "
            "Short, common lowercase names: 'Postgres' → `postgresql`, 'Nest.js' → `nestjs`, "
            "'K8s' → `kubernetes`, 'Node' → `node.js`."
        ),
    )
    required_skills_one_of: list[list[str]] = Field(
        default_factory=list,
        description=(
            "Groups where any one skill is enough: 'fluency in one of Java, Go or Node.js' → "
            "[['java', 'go', 'node.js']]. These skills are not repeated in `required_skills`."
        ),
    )
    nice_to_have_skills: list[str] = Field(
        default_factory=list,
        description=(
            "Technical skills marked as a plus, bonus, preferred or nice to have, and the "
            "company's tech stack when it isn't stated as a requirement. Same naming rules."
        ),
    )
    languages: list[LanguageRequirement] = Field(
        default_factory=list,
        description="Human languages asked for. Leave out languages marked 'not required'.",
    )

    # Process
    interview_process: list[str] = Field(
        default_factory=list,
        description=(
            "Interview rounds in order, one short entry each, with format and length if "
            "given: 'technical interview: live coding (remote, 90 min)'. Not the application "
            "or the offer."
        ),
    )

    @field_validator("required_skills", "nice_to_have_skills")
    @classmethod
    def normalize_skill_list(cls, value: list[str]) -> list[str]:
        """Stored the same way in every posting, so the `stack` filter and matching work."""
        return normalize_skills(value)

    @field_validator("required_skills_one_of")
    @classmethod
    def normalize_skill_groups(cls, value: list[list[str]]) -> list[list[str]]:
        """Normalize each group like the skill lists; groups left empty are dropped."""
        groups = (normalize_skills(group) for group in value)

        return [group for group in groups if group]

    @field_validator("locations", "interview_process")
    @classmethod
    def drop_blank_entries(cls, value: list[str]) -> list[str]:
        """Trimmed entries, with blank ones dropped like blank skills.

        Order and repeats are kept: an interview can have two technical rounds.
        """
        entries = (entry.strip() for entry in value)

        return [entry for entry in entries if entry]

    @field_validator("company", "title", "domain", "work_mode_notes", "work_authorization")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        """Trimmed, with a blank answer stored as `null`."""
        return blank_to_none(value)

    @field_validator("salary_currency")
    @classmethod
    def uppercase_currency(cls, value: str | None) -> str | None:
        """ISO 4217 codes are uppercase; a blank answer is stored as `null`."""
        currency = blank_to_none(value)

        return None if currency is None else currency.upper()
