"""Agent 2 (Level 2): Live Bidirectional Conversational Tutor (`app/ai/live_tutor.py`).

Responsibilities:
1. Dynamically injects learner's `cefr_level`, last 8 unverified `srs_items`, and top 3 active
   `error_ledger` patterns into the `GEMINI_LIVE_MODEL` system instruction before session start.
2. Configures the 3 Conversational Modes (`roleplay_mission`, `shadow_fluency`, `pronunciation_coach`).
3. Declares and executes Silent Async Tool Calling without interrupting audio playback:
   - `log_silent_grammar_error(raw_spoken, native_correction, grammar_tag, brief_tip_es)`
   - `mark_mission_objective_completed(objective_index)`
   - `verify_spoken_lexeme(lexeme)`
"""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from google.genai import types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import ErrorLedger, SkillVector, SRSItem

ConversationalMode = Literal[
    "roleplay_mission",
    "shadow_fluency",
    "pronunciation_coach",
]


def build_live_tutor_tools() -> list[types.Tool]:
    """Declare the 3 non-blocking background tools for Gemini Multimodal Live API."""
    return [
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="log_silent_grammar_error",
                    description=(
                        "Silently log a spoken grammar, lexical, or preposition error committed by "
                        "the learner WITHOUT interrupting the natural spoken conversation."
                    ),
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "raw_spoken": types.Schema(
                                type=types.Type.STRING,
                                description="Exact phrase spoken by the learner containing the error.",
                            ),
                            "native_correction": types.Schema(
                                type=types.Type.STRING,
                                description="Natural idiomatic English correction.",
                            ),
                            "grammar_tag": types.Schema(
                                type=types.Type.STRING,
                                description="Snake_case rule identifier, e.g., depend_on_preposition.",
                            ),
                            "brief_tip_es": types.Schema(
                                type=types.Type.STRING,
                                description="Concise Spanish explanation (max 2 lines) of why.",
                            ),
                        },
                        required=[
                            "raw_spoken",
                            "native_correction",
                            "grammar_tag",
                            "brief_tip_es",
                        ],
                    ),
                ),
                types.FunctionDeclaration(
                    name="mark_mission_objective_completed",
                    description=(
                        "Mark one of the 3 active roleplay mission objectives (0, 1, or 2) as "
                        "achieved as soon as the learner satisfies it naturally in speech."
                    ),
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "objective_index": types.Schema(
                                type=types.Type.INTEGER,
                                description="Zero-based objective index (0, 1, or 2).",
                            ),
                        },
                        required=["objective_index"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="verify_spoken_lexeme",
                    description=(
                        "Verify that the learner accurately and spontaneously produced one of their "
                        "target FSRS vocabulary expressions in live speech."
                    ),
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "lexeme": types.Schema(
                                type=types.Type.STRING,
                                description="Target word, phrasal verb, or connector used by the user.",
                            ),
                        },
                        required=["lexeme"],
                    ),
                ),
            ]
        )
    ]


async def gather_live_learner_context(
    db: AsyncSession,
    *,
    user_id: UUID,
    cefr_level: str,
) -> dict[str, Any]:
    """Fetch last 8 unverified `srs_items` and top 3 active `error_ledger` entries."""
    srs_rows = list(
        (
            await db.execute(
                select(SRSItem)
                .where(
                    SRSItem.user_id == user_id,
                    SRSItem.spoken_verified.is_(False),
                )
                .order_by(SRSItem.next_review.asc())
                .limit(8)
            )
        )
        .scalars()
        .all()
    )

    pending_lexemes = [
        str(row.item_data.get("target_lexeme") or row.item_key) for row in srs_rows
    ]

    err_rows = list(
        (
            await db.execute(
                select(ErrorLedger)
                .where(
                    ErrorLedger.user_id == user_id,
                    ErrorLedger.resolved.is_(False),
                )
                .order_by(ErrorLedger.occurrences.desc(), ErrorLedger.last_seen_at.desc())
                .limit(3)
            )
        )
        .scalars()
        .all()
    )

    top_errors = [
        {
            "grammar_tag": err.grammar_rule_tag,
            "raw_input": err.raw_input,
            "corrected_form": err.corrected_form,
        }
        for err in err_rows
    ]

    return {
        "cefr_level": cefr_level,
        "pending_lexemes": pending_lexemes,
        "top_errors": top_errors,
    }


def build_live_system_instruction(
    *,
    mode: ConversationalMode,
    cefr_level: str,
    pending_lexemes: list[str],
    top_errors: list[dict[str, str]],
    scenario_title: str = "Executive Stakeholder Sync",
    missions_es: list[str] | None = None,
) -> str:
    """Assemble personalized dynamic system prompt for `GEMINI_LIVE_MODEL`."""
    lexeme_str = (
        ", ".join(pending_lexemes)
        if pending_lexemes
        else "having said that, follow up on, trade-off, on track"
    )
    errors_str = (
        "; ".join(
            f"{e['grammar_tag']} (avoid '{e['raw_input']}' -> prefer '{e['corrected_form']}')"
            for e in top_errors
        )
        if top_errors
        else "preposition calques (depend on), Present Perfect duration"
    )

    mode_directives = {
        "roleplay_mission": (
            f"MODE: Realistic Roleplay ('{scenario_title}'). Stay completely in character. "
            f"Active learner missions (Spanish UI labels): {missions_es or []}. "
            "Whenever the learner satisfies mission 0, 1, or 2, call `mark_mission_objective_completed` "
            "immediately while continuing your spoken reply naturally."
        ),
        "shadow_fluency": (
            "MODE: Shadow Fluency (Zero-Interruption Call). Keep the conversation engaging, warm, "
            "and brisk. NEVER interrupt or verbally correct grammar mistakes aloud. Instead, silently "
            "invoke `log_silent_grammar_error` in the background whenever you hear a mistake."
        ),
        "pronunciation_coach": (
            "MODE: Pronunciation, Rhythm & Connected Speech Coach. Model natural linking, stress, "
            "and spoken contractions (should've, gonna, wanna, linking consonant-to-vowel) in short, "
            "repeatable bursts and give crisp 1-sentence prosody cues."
        ),
    }[mode]

    return (
        f"You are the LEFT Fluent Live English Tutor calibrated to CEFR {cefr_level}.\n"
        f"{mode_directives}\n\n"
        f"Target FSRS vocabulary to elicit naturally (call `verify_spoken_lexeme` as soon as the "
        f"user deploys any of these accurately): [{lexeme_str}].\n"
        f"Top recurring learner errors to watch silently (call `log_silent_grammar_error` if heard): "
        f"[{errors_str}].\n"
        "Keep spoken turns concise (1-3 sentences) so the learner speaks at least 60% of the time."
    )


class LiveToolExecutor:
    """Executes Gemini Live background tool calls against PostgreSQL and produces UI events."""

    def __init__(self, db: AsyncSession, *, user_id: UUID) -> None:
        self._db = db
        self._user_id = user_id
        self.completed_missions: set[int] = set()

    async def execute_tool_call(
        self,
        function_name: str,
        args: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Execute a tool call and return `(tool_response_for_gemini, ui_ws_event_for_client)`."""
        if function_name == "log_silent_grammar_error":
            return await self._handle_silent_grammar_error(args)
        if function_name == "mark_mission_objective_completed":
            return await self._handle_mission_completed(args)
        if function_name == "verify_spoken_lexeme":
            return await self._handle_verify_spoken_lexeme(args)

        return (
            {"status": "ignored", "reason": f"Unknown tool {function_name}"},
            {"type": "tool_ignored", "tool": function_name},
        )

    async def _handle_silent_grammar_error(
        self,
        args: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raw_spoken = str(args.get("raw_spoken", "")).strip() or "<unintelligible>"
        native_correction = str(args.get("native_correction", "")).strip()
        grammar_tag = str(args.get("grammar_tag", "spoken_grammar")).strip().lower()
        brief_tip_es = "\n".join(
            line.strip()
            for line in str(args.get("brief_tip_es", "Revisa esta estructura.")).splitlines()
            if line.strip()
        )[:220]

        now = datetime.now(UTC)
        existing = (
            await self._db.execute(
                select(ErrorLedger).where(
                    ErrorLedger.user_id == self._user_id,
                    ErrorLedger.grammar_rule_tag == grammar_tag,
                    ErrorLedger.corrected_form == native_correction,
                    ErrorLedger.resolved.is_(False),
                )
            )
        ).scalar_one_or_none()

        if existing is None:
            row = ErrorLedger(
                user_id=self._user_id,
                modality="speaking",
                raw_input=raw_spoken,
                corrected_form=native_correction,
                grammar_rule_tag=grammar_tag,
                explanation_es=brief_tip_es,
                occurrences=1,
                resolved=False,
                last_seen_at=now,
            )
            self._db.add(row)
            occurrences = 1
        else:
            existing.occurrences += 1
            existing.raw_input = raw_spoken
            existing.last_seen_at = now
            occurrences = existing.occurrences

        await self._db.commit()

        ui_event = {
            "type": "silent_feedback_card",
            "raw_spoken": raw_spoken,
            "native_correction": native_correction,
            "grammar_tag": grammar_tag,
            "brief_tip_es": brief_tip_es,
            "occurrences": occurrences,
        }
        return {"status": "logged", "occurrences": occurrences}, ui_event

    async def _handle_mission_completed(
        self,
        args: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raw_idx = int(args.get("objective_index", 0))
        normalized_idx = max(0, min(2, raw_idx))
        self.completed_missions.add(normalized_idx)

        ui_event = {
            "type": "mission_completed",
            "objective_index": normalized_idx,
            "completed_indices": sorted(self.completed_missions),
        }
        return {"status": "completed", "objective_index": normalized_idx}, ui_event

    async def _handle_verify_spoken_lexeme(
        self,
        args: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        lexeme = str(args.get("lexeme", "")).strip()
        lowered = lexeme.lower()
        now = datetime.now(UTC)

        user_items = list(
            (
                await self._db.execute(
                    select(SRSItem).where(SRSItem.user_id == self._user_id)
                )
            )
            .scalars()
            .all()
        )

        matched_row: SRSItem | None = None
        for row in user_items:
            stored_lexeme = str(row.item_data.get("target_lexeme", "")).lower()
            stored_prompt = str(row.item_data.get("prompt_en", "")).lower()
            if (
                lowered == row.item_key.lower()
                or (lowered and lowered in stored_lexeme)
                or (lowered and lowered in stored_prompt)
            ):
                matched_row = row
                break

        if matched_row is None:
            safe_key = f"spoken_{lowered.replace(' ', '_')[:80]}"
            matched_row = SRSItem(
                user_id=self._user_id,
                item_key=safe_key,
                item_data={
                    "target_lexeme": lexeme,
                    "prompt_en": lexeme,
                    "explanation_es": "Verificado espontáneamente en conversación en vivo.",
                },
                stability=4.5,
                difficulty=4.8,
                scheduled_days=4,
                reps=1,
                lapses=0,
                state="review",
                last_review=now,
                next_review=now,
                passive_recognized=True,
                passive_recognized_at=now,
                written_verified=False,
                spoken_verified=True,
                spoken_verified_at=now,
            )
            self._db.add(matched_row)
        else:
            matched_row.spoken_verified = True
            matched_row.spoken_verified_at = now
            matched_row.reps += 1
            matched_row.last_review = now

        skill_vec = (
            await self._db.execute(
                select(SkillVector).where(SkillVector.user_id == self._user_id)
            )
        ).scalar_one_or_none()
        if skill_vec is not None:
            skill_vec.speaking = min(1000, skill_vec.speaking + 4)
            skill_vec.lexical_range = min(1000, skill_vec.lexical_range + 2)
            skill_vec.updated_at = now

        await self._db.commit()

        ui_event = {
            "type": "lexeme_spoken_verified",
            "lexeme": lexeme,
            "item_key": matched_row.item_key,
            "spoken_verified": True,
        }
        return {"status": "verified", "item_key": matched_row.item_key}, ui_event
