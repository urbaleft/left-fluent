"""Strict Pydantic v2 schemas for `curriculum_nodes` JSONB content (Phase 2).

Enforces `left-fluent-curriculum-factory` linguistic and structural invariants:
1. Exactly 5 real-world exercise types (`contextual_choice`, `sentence_bridge`,
   `listening_cloze`, `guided_rewrite`, `active_recall_typing`).
2. Mandatory `active_recall_typing` presence from CEFR B1 onwards (zero childish blocks).
3. Contrastive Spanish `explanation_es` strictly <= 2 lines (<= 220 chars, max 1 newline).
4. Mandatory `target_lexeme`, `grammar_tag`, `tts_text`, and verified `tts_sha256` on every item.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.ai.client import compute_tts_sha256_key

CEFRBand = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
SkillAxis = Literal["listening", "speaking", "writing", "grammar", "lexical_range"]
ExerciseType = Literal[
    "contextual_choice",
    "sentence_bridge",
    "listening_cloze",
    "guided_rewrite",
    "active_recall_typing",
]

FORBIDDEN_TEXTBOOK_SLOP: tuple[str, ...] = (
    "the cat is under the table",
    "the bear drinks milk",
    "el oso bebe leche",
    "my uncle has three green apples",
    "the boy eats an apple",
    "the dog is yellow",
)


def _validate_two_line_spanish_explanation(value: str) -> str:
    cleaned = "\n".join(line.strip() for line in value.strip().splitlines() if line.strip())
    if len(cleaned) < 12:
        raise ValueError("explanation_es must be a meaningful explanation (>= 12 chars).")
    if len(cleaned) > 220:
        raise ValueError(
            f"explanation_es exceeds 220 characters ({len(cleaned)} chars): {cleaned!r}"
        )
    if cleaned.count("\n") > 1:
        raise ValueError("explanation_es must have at most 2 lines (max 1 newline).")
    return cleaned


class GlossaryEntrySchema(BaseModel):
    """Live glossary item displayed in the Tablet/Desktop companion panel."""

    model_config = ConfigDict(extra="forbid")

    lexeme: str = Field(..., min_length=2, max_length=120)
    meaning_es: str = Field(..., min_length=2, max_length=140)
    example_en: str = Field(..., min_length=8, max_length=240)
    example_es: str = Field(default="", max_length=340)
    tts_sha256: str = Field(..., min_length=64, max_length=64)

    @model_validator(mode="after")
    def verify_glossary_hash(self) -> "GlossaryEntrySchema":
        expected = compute_tts_sha256_key(self.example_en)
        if self.tts_sha256 != expected:
            raise ValueError(
                f"Invalid tts_sha256 for glossary example {self.example_en!r}: "
                f"expected {expected}, got {self.tts_sha256}"
            )
        return self


class CurriculumExerciseSchema(BaseModel):
    """Strict schema for a single interactive micro-exercise inside a curriculum node."""

    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(..., min_length=4, max_length=100, pattern=r"^[a-z0-9_\-]+$")
    exercise_type: ExerciseType
    prompt_es: str = Field(..., min_length=6, max_length=200)
    prompt_en: str = Field(..., min_length=4, max_length=320)
    sentence_es: str = Field(default="", max_length=380)

    # Required pedagogical & FSRS / ErrorLedger linkage fields
    target_lexeme: str = Field(..., min_length=2, max_length=140)
    grammar_tag: str = Field(..., min_length=3, max_length=100, pattern=r"^[a-z0-9_]+$")
    explanation_es: str = Field(..., min_length=12, max_length=220)
    tts_text: str = Field(..., min_length=6, max_length=320)
    tts_sha256: str = Field(..., min_length=64, max_length=64)

    # Answer evaluation contract
    canonical_answer: str = Field(..., min_length=1, max_length=260)
    accepted_answers: list[str] = Field(default_factory=list)

    # Type-specific structured fields
    options: list[str] | None = None
    correct_index: int | None = None
    clause_a: str | None = None
    clause_b: str | None = None
    masked_sentence_en: str | None = None
    source_sentence: str | None = None

    @field_validator("explanation_es")
    @classmethod
    def check_explanation_two_lines(cls, value: str) -> str:
        return _validate_two_line_spanish_explanation(value)

    @field_validator("prompt_en", "tts_text", "canonical_answer")
    @classmethod
    def reject_artificial_slop(cls, value: str) -> str:
        lowered = value.strip().lower()
        for banned in FORBIDDEN_TEXTBOOK_SLOP:
            if banned in lowered:
                raise ValueError(f"Forbidden artificial textbook phrase detected: {banned!r}")
        return value.strip()

    @model_validator(mode="after")
    def validate_exercise_type_contract(self) -> "CurriculumExerciseSchema":
        expected_hash = compute_tts_sha256_key(self.tts_text)
        if self.tts_sha256 != expected_hash:
            raise ValueError(
                f"tts_sha256 mismatch on {self.item_id}: expected {expected_hash}, got {self.tts_sha256}"
            )

        if self.exercise_type in ("contextual_choice", "sentence_bridge"):
            if not self.options or not (3 <= len(self.options) <= 4):
                raise ValueError(
                    f"{self.exercise_type} ({self.item_id}) requires 3 or 4 realistic options."
                )
            if len(set(opt.strip().lower() for opt in self.options)) != len(self.options):
                raise ValueError(f"Duplicate options found in {self.item_id}.")
            if self.correct_index is None or not (0 <= self.correct_index < len(self.options)):
                raise ValueError(f"Invalid correct_index on {self.item_id}.")
            if self.options[self.correct_index].strip() != self.canonical_answer.strip():
                raise ValueError(
                    f"canonical_answer must match options[correct_index] on {self.item_id}."
                )
            if self.exercise_type == "sentence_bridge" and (
                not self.clause_a or not self.clause_b
            ):
                raise ValueError(
                    f"sentence_bridge ({self.item_id}) requires both clause_a and clause_b."
                )

        elif self.exercise_type == "listening_cloze":
            if not self.masked_sentence_en or "___" not in self.masked_sentence_en:
                raise ValueError(
                    f"listening_cloze ({self.item_id}) requires masked_sentence_en containing '___'."
                )
            if self.options is not None:
                raise ValueError(
                    f"listening_cloze ({self.item_id}) must use direct typing, not options."
                )

        elif self.exercise_type == "guided_rewrite":
            if not self.source_sentence or len(self.source_sentence.strip()) < 6:
                raise ValueError(
                    f"guided_rewrite ({self.item_id}) requires a non-empty source_sentence."
                )
            if self.options is not None:
                raise ValueError(
                    f"guided_rewrite ({self.item_id}) must use direct typing, not options."
                )

        elif self.exercise_type == "active_recall_typing":
            if self.options is not None:
                raise ValueError(
                    f"active_recall_typing ({self.item_id}) prohibits choice options."
                )

        return self


class CurriculumNodeSchema(BaseModel):
    """Complete pre-generated Curriculum Node document stored in `curriculum_nodes`."""

    model_config = ConfigDict(extra="forbid")

    node_slug: str = Field(..., min_length=8, max_length=120, pattern=r"^[a-z0-9\-]+$")
    cefr_level: CEFRBand
    skill_focus: SkillAxis
    order_index: int = Field(..., ge=1, le=100)
    domain: str = Field(..., min_length=3, max_length=80)
    title: str = Field(..., min_length=6, max_length=200)
    summary_es: str = Field(..., min_length=12, max_length=220)
    glossary: list[GlossaryEntrySchema] = Field(..., min_length=3, max_length=10)
    grammar_notes_es: list[str] = Field(..., min_length=2, max_length=5)
    missions_es: list[str] = Field(..., min_length=3, max_length=3)
    writing_prompt_en: str = Field(..., min_length=20, max_length=400)
    exercises: list[CurriculumExerciseSchema] = Field(..., min_length=6, max_length=12)

    @field_validator("summary_es")
    @classmethod
    def check_summary_two_lines(cls, value: str) -> str:
        return _validate_two_line_spanish_explanation(value)

    @field_validator("grammar_notes_es")
    @classmethod
    def check_notes_two_lines(cls, notes: list[str]) -> list[str]:
        return [_validate_two_line_spanish_explanation(note) for note in notes]

    @model_validator(mode="after")
    def enforce_level_progression_and_uniqueness(self) -> "CurriculumNodeSchema":
        seen_ids: set[str] = set()
        types_present: set[str] = set()
        for ex in self.exercises:
            if ex.item_id in seen_ids:
                raise ValueError(f"Duplicate item_id {ex.item_id!r} inside {self.node_slug}.")
            seen_ids.add(ex.item_id)
            types_present.add(ex.exercise_type)

        if len(types_present) < 3:
            raise ValueError(
                f"Node {self.node_slug} must contain at least 3 distinct exercise types."
            )

        if self.cefr_level in ("B1", "B2", "C1", "C2") and (
            "active_recall_typing" not in types_present
        ):
            raise ValueError(
                f"Node {self.node_slug} ({self.cefr_level}) MUST include at least one "
                "'active_recall_typing' exercise."
            )

        return self


class CurriculumBatchFileSchema(BaseModel):
    """Top-level JSON file wrapper for `/backend/curriculum_data/{level}_nodes.json`."""

    model_config = ConfigDict(extra="forbid")

    cefr_level: CEFRBand
    version: str = "2.0.0"
    nodes: list[CurriculumNodeSchema] = Field(..., min_length=6)

    @model_validator(mode="after")
    def verify_batch_consistency(self) -> "CurriculumBatchFileSchema":
        slugs: set[str] = set()
        for node in self.nodes:
            if node.cefr_level != self.cefr_level:
                raise ValueError(
                    f"Node {node.node_slug} has level {node.cefr_level}, expected {self.cefr_level}."
                )
            if node.node_slug in slugs:
                raise ValueError(f"Duplicate node_slug {node.node_slug} in batch.")
            slugs.add(node.node_slug)
        return self
