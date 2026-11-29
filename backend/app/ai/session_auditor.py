"""Agent 4 (Level 2): Post-Session Auditor & Gemini Ultra Bridge (`app/ai/session_auditor.py`).

Enables $0 API Cost extended 30-60 minute practice sessions in the official Gemini Ultra app:
1. `build_ultra_bridge_export_prompt`: Generates a 1-click copyable Mega-Prompt containing the
   learner's exact 5-axis `skill_vectors`, pending `srs_items`, recurring `error_ledger` rules,
   and strict instructions to emit a canonical JSON block (`LEFT_FLUENT_ULTRA_REPORT_V1`) at close.
2. `parse_and_apply_ultra_report`: Parses pasted JSON directly in 0 ms (or falls back to
   `settings.GEMINI_FAST_MODEL` structured extraction if free-form text is pasted), validates
   gains, updates `skill_vectors`, `srs_items`, `error_ledger`, and logs `gemini_ultra_import`
   in `session_logs`.
"""

from datetime import UTC, datetime, timedelta
import json
import re
from uuid import UUID

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.cat_evaluator import score_to_cefr_band
from app.ai.client import GeminiGateway, get_gemini_gateway
from app.models.entities import ErrorLedger, SessionLog, SkillVector, SRSItem


class UltraErrorEntrySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_input: str = Field(..., min_length=2, max_length=240)
    corrected_form: str = Field(..., min_length=2, max_length=240)
    grammar_tag: str = Field(..., min_length=3, max_length=100)
    explanation_es: str = Field(..., min_length=8, max_length=220)


class UltraBridgeReportSchema(BaseModel):
    """Canonical pedagogical report imported back from Gemini Ultra."""

    model_config = ConfigDict(extra="ignore")

    protocol: str = Field(default="LEFT_FLUENT_ULTRA_REPORT_V1")
    practice_minutes: int = Field(default=30, ge=1, le=240)
    verified_spoken_lexemes: list[str] = Field(default_factory=list, max_length=25)
    verified_written_lexemes: list[str] = Field(default_factory=list, max_length=25)
    resolved_grammar_tags: list[str] = Field(default_factory=list, max_length=15)
    new_errors: list[UltraErrorEntrySchema] = Field(default_factory=list, max_length=10)
    fluency_rating_0_to_100: int = Field(default=78, ge=0, le=100)
    summary_es: str = Field(
        default="Sesión extendida sincronizada con éxito desde Gemini Ultra.",
        min_length=6,
        max_length=300,
    )


async def build_ultra_bridge_export_prompt(
    db: AsyncSession,
    *,
    user_id: UUID,
    display_name: str,
    skill_vector: SkillVector,
) -> dict[str, object]:
    """Build a contextualized Mega-Prompt ready to paste in 1 click into Gemini Ultra."""
    srs_rows = list(
        (
            await db.execute(
                select(SRSItem)
                .where(
                    SRSItem.user_id == user_id,
                    (SRSItem.spoken_verified.is_(False)) | (SRSItem.written_verified.is_(False)),
                )
                .order_by(SRSItem.next_review.asc())
                .limit(10)
            )
        )
        .scalars()
        .all()
    )
    target_lexemes = [
        str(r.item_data.get("target_lexeme") or r.item_key) for r in srs_rows
    ] or [
        "having said that",
        "while I see the merit in",
        "trade-off",
        "follow up on",
        "account for",
    ]

    err_rows = list(
        (
            await db.execute(
                select(ErrorLedger)
                .where(ErrorLedger.user_id == user_id, ErrorLedger.resolved.is_(False))
                .order_by(ErrorLedger.occurrences.desc())
                .limit(5)
            )
        )
        .scalars()
        .all()
    )
    error_watch = [
        f"- {e.grammar_rule_tag}: dijo '{e.raw_input}' -> forma nativa '{e.corrected_form}' ({e.occurrences}x)"
        for e in err_rows
    ] or [
        "- depend_on_preposition: vigilar 'depend on' (jamás 'depend of')",
        "- present_perfect_duration: usar 'I have worked here for...' en duraciones abiertas",
    ]

    schema_template = json.dumps(
        {
            "protocol": "LEFT_FLUENT_ULTRA_REPORT_V1",
            "practice_minutes": 30,
            "verified_spoken_lexemes": target_lexemes[:2],
            "verified_written_lexemes": [],
            "resolved_grammar_tags": [],
            "new_errors": [
                {
                    "raw_input": "example phrase with slip",
                    "corrected_form": "natural native phrasing",
                    "grammar_tag": "preposition_collocation",
                    "explanation_es": "Breve explicación en español de máximo 2 líneas.",
                }
            ],
            "fluency_rating_0_to_100": 84,
            "summary_es": "Resumen ejecutivo de 2 líneas del desempeño alcanzado.",
        },
        ensure_ascii=False,
        indent=2,
    )

    mega_prompt = (
        f"# LEFT Fluent — Sesión Extendida en Gemini Ultra ($0 API Bridge)\n"
        f"Actúa como Tutor Ejecutivo de Inglés de LEFT Fluent para **{display_name}** "
        f"(Hablante nativo de español · Nivel consolidado **{skill_vector.cefr_level}**).\n\n"
        f"## 1. Perfil Exacto de Vectores (0..1000)\n"
        f"- Listening: {skill_vector.listening} | Speaking: {skill_vector.speaking} | "
        f"Writing: {skill_vector.writing} | Grammar: {skill_vector.grammar} | "
        f"Lexical Range: {skill_vector.lexical_range}\n\n"
        f"## 2. Expresiones FSRS Pendientes a Provocar Naturalmente\n"
        f"{', '.join(target_lexemes)}\n\n"
        f"## 3. Errores Recurrentes del Error Ledger a Vigilar\n"
        + "\n".join(error_watch)
        + "\n\n"
        "## 4. Dinámica Pedagógica\n"
        "1. Mantén una conversación o simulación de negocios 100% realista de 20 a 45 minutos.\n"
        "2. No interrumpas el flujo cada frase; registra mentalmente los deslices.\n"
        "3. Cuando yo escriba o diga **'CERRAR SESIÓN LEFT FLUENT'**, entrégame ÚNICAMENTE el "
        "siguiente bloque JSON válido para reimportar mi progreso en LEFT Fluent:\n\n"
        f"```json\n{schema_template}\n```"
    )

    return {
        "cefr_level": skill_vector.cefr_level,
        "target_lexemes": target_lexemes,
        "watched_errors_count": len(err_rows),
        "mega_prompt": mega_prompt,
    }


def _extract_json_object(raw_text: str) -> dict[str, object] | None:
    """Extract JSON object directly or from markdown code fences in 0 ms."""
    stripped = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.DOTALL)
    candidate = fence_match.group(1) if fence_match else stripped

    if not candidate.startswith("{"):
        brace_match = re.search(r"(\{.*\})", candidate, flags=re.DOTALL)
        if brace_match:
            candidate = brace_match.group(1)

    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        return None
    return None


async def parse_ultra_report_input(
    raw_report: str,
    *,
    gateway: GeminiGateway | None = None,
) -> UltraBridgeReportSchema:
    """Parse pasted Gemini Ultra JSON in 0 ms, falling back to `GEMINI_FAST_MODEL` for free text."""
    direct_dict = _extract_json_object(raw_report)
    if direct_dict is not None:
        return UltraBridgeReportSchema.model_validate(direct_dict)

    gw = gateway or get_gemini_gateway()
    api_key = gw._settings.GEMINI_API_KEY
    if gw._settings.ENVIRONMENT in ("development", "test") and (
        api_key.startswith("REPLACE_WITH") or api_key.startswith("test-only")
    ):
        return UltraBridgeReportSchema(
            practice_minutes=25,
            fluency_rating_0_to_100=80,
            summary_es=(
                "Notas libres importadas localmente.\n"
                "Se acreditó progreso proporcional de fluidez y vocabulario."
            ),
        )

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=UltraBridgeReportSchema,
        system_instruction=(
            "Extract a structured LEFT Fluent pedagogical summary from these raw session notes."
        ),
        temperature=0.1,
    )
    response = await gw.client.aio.models.generate_content(
        model=gw.fast_model,
        contents=raw_report[:8000],
        config=config,
    )
    if not response.text:
        raise ValueError("Could not parse free-form report via GEMINI_FAST_MODEL.")
    return UltraBridgeReportSchema.model_validate_json(response.text)


async def import_ultra_bridge_report(
    db: AsyncSession,
    *,
    user_id: UUID,
    skill_vector: SkillVector,
    raw_report: str,
    gateway: GeminiGateway | None = None,
) -> dict[str, object]:
    """Validate imported report and atomically update vectors, SRS, ErrorLedger, and SessionLogs."""
    report = await parse_ultra_report_input(raw_report, gateway=gateway)
    now = datetime.now(UTC)

    before_snapshot = {
        "listening": skill_vector.listening,
        "speaking": skill_vector.speaking,
        "writing": skill_vector.writing,
        "grammar": skill_vector.grammar,
        "lexical_range": skill_vector.lexical_range,
        "cefr_level": skill_vector.cefr_level,
    }

    # 1. Mark spoken & written lexemes verified in `srs_items`
    user_srs = list(
        (await db.execute(select(SRSItem).where(SRSItem.user_id == user_id))).scalars().all()
    )

    verified_count = 0
    for lex in report.verified_spoken_lexemes:
        low = lex.strip().lower()
        if not low:
            continue
        matched = next(
            (
                item
                for item in user_srs
                if low == item.item_key.lower()
                or low in str(item.item_data.get("target_lexeme", "")).lower()
            ),
            None,
        )
        if matched is not None:
            matched.spoken_verified = True
            matched.spoken_verified_at = now
            matched.reps += 1
            verified_count += 1
        else:
            safe_key = f"ultra_spoken_{re.sub(r'[^a-z0-9]+', '_', low).strip('_')[:70]}"
            db.add(
                SRSItem(
                    user_id=user_id,
                    item_key=safe_key,
                    item_data={"target_lexeme": lex, "prompt_en": lex},
                    stability=5.0,
                    difficulty=4.5,
                    scheduled_days=5,
                    reps=1,
                    lapses=0,
                    state="review",
                    last_review=now,
                    next_review=now + timedelta(days=5),
                    passive_recognized=True,
                    passive_recognized_at=now,
                    spoken_verified=True,
                    spoken_verified_at=now,
                )
            )
            verified_count += 1

    for lex in report.verified_written_lexemes:
        low = lex.strip().lower()
        if not low:
            continue
        matched = next(
            (
                item
                for item in user_srs
                if low == item.item_key.lower()
                or low in str(item.item_data.get("target_lexeme", "")).lower()
            ),
            None,
        )
        if matched is not None:
            matched.written_verified = True
            matched.written_verified_at = now
            verified_count += 1

    # 2. Resolve mastered grammar tags & append new errors in `error_ledger`
    resolved_count = 0
    if report.resolved_grammar_tags:
        active_errs = list(
            (
                await db.execute(
                    select(ErrorLedger).where(
                        ErrorLedger.user_id == user_id,
                        ErrorLedger.resolved.is_(False),
                        ErrorLedger.grammar_rule_tag.in_(report.resolved_grammar_tags),
                    )
                )
            )
            .scalars()
            .all()
        )
        for err in active_errs:
            err.resolved = True
            resolved_count += 1

    for new_err in report.new_errors:
        db.add(
            ErrorLedger(
                user_id=user_id,
                modality="speaking",
                raw_input=new_err.raw_input,
                corrected_form=new_err.corrected_form,
                grammar_rule_tag=new_err.grammar_tag,
                explanation_es=new_err.explanation_es[:220],
                occurrences=1,
                resolved=False,
                last_seen_at=now,
            )
        )

    # 3. Credit calibrated progress to `skill_vectors`
    time_factor = min(2.0, report.practice_minutes / 20.0)
    quality_factor = report.fluency_rating_0_to_100 / 100.0
    base_gain = max(4, int(round(10 * time_factor * quality_factor)))

    skill_vector.speaking = min(1000, skill_vector.speaking + base_gain + len(report.verified_spoken_lexemes) * 2)
    skill_vector.listening = min(1000, skill_vector.listening + max(3, int(round(base_gain * 0.8))))
    skill_vector.lexical_range = min(1000, skill_vector.lexical_range + max(2, verified_count * 3))
    skill_vector.grammar = min(1000, skill_vector.grammar + max(2, resolved_count * 4 + 3))
    if report.verified_written_lexemes:
        skill_vector.writing = min(1000, skill_vector.writing + len(report.verified_written_lexemes) * 3)

    composite = (
        skill_vector.listening * 0.18
        + skill_vector.speaking * 0.28
        + skill_vector.writing * 0.24
        + skill_vector.grammar * 0.15
        + skill_vector.lexical_range * 0.15
    )
    skill_vector.cefr_level = score_to_cefr_band(composite)
    skill_vector.updated_at = now

    # 4. Audit entry in `session_logs`
    session_log = SessionLog(
        user_id=user_id,
        session_type="gemini_ultra_import",
        duration_seconds=report.practice_minutes * 60,
        summary_payload={
            "protocol": report.protocol,
            "verified_items": verified_count,
            "resolved_errors": resolved_count,
            "new_errors_logged": len(report.new_errors),
            "fluency_rating": report.fluency_rating_0_to_100,
            "summary_es": report.summary_es,
        },
        started_at=now - timedelta(minutes=report.practice_minutes),
        completed_at=now,
    )
    db.add(session_log)
    await db.commit()
    await db.refresh(skill_vector)
    await db.refresh(session_log)

    return {
        "session_log_id": session_log.id,
        "report": report,
        "verified_items_count": verified_count,
        "resolved_errors_count": resolved_count,
        "before_vector": before_snapshot,
        "after_vector": skill_vector,
    }
