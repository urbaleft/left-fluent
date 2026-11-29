"""Bidirectional Live Voice WebSocket Proxy (`/api/v1/live/ws`) — Production Hardened.

Security, Budget & Cloud Run Invariants:
- Authenticates JWT server-side; `GEMINI_API_KEY` NEVER leaves Cloud Run.
- Enforces `ALLOWED_ORIGINS` on WebSocket `Origin` header in `production`.
- Enforces `LiveSessionBudgetGuard`:
  1. Cuts connection automatically after `LIVE_SILENCE_TIMEOUT_SECONDS` (90s) of acoustic silence.
  2. Cuts connection automatically after `MAX_LIVE_MINUTES_PER_SESSION` (default 15m).
- Emits 20-second `ping/pong` application heartbeats to keep Cloud Run proxies alive during study.
"""

import asyncio
import base64
import json
import time
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status
from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.ai.live_tutor import (
    ConversationalMode,
    LiveToolExecutor,
    build_live_system_instruction,
    build_live_tutor_tools,
    gather_live_learner_context,
)
from app.core.config import Settings, get_settings
from app.core.database import get_session_factory
from app.core.rate_limit import LiveSessionBudgetGuard
from app.core.security import TokenVerificationError, decode_access_token
from app.models.entities import CurriculumNode, User
from app.services.curriculum_catalog import ensure_starter_curriculum_seeded

router = APIRouter(prefix="/live", tags=["live"])


class BudgetExceededDisconnect(Exception):
    """Internal signal raised when 90s silence or max session minutes is reached."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


async def _authenticate_ws_user(token: str | None) -> UUID | None:
    if not token:
        return None
    try:
        claims = decode_access_token(token)
        return UUID(str(claims["sub"]))
    except (TokenVerificationError, ValueError, KeyError):
        return None


def is_ws_origin_allowed(
    origin: str | None,
    settings: Settings,
    *,
    request_host: str | None = None,
) -> bool:
    """Validate WebSocket Origin header against `ALLOWED_ORIGINS` (or same-host HTTPS when unset)."""
    if settings.ENVIRONMENT != "production":
        return True
    if not origin:
        return False
    normalized = origin.strip().rstrip("/")
    allowed = {o.rstrip("/") for o in settings.effective_allowed_origins}
    if "*" in allowed or normalized in allowed:
        return True
    if not settings.ALLOWED_ORIGINS.strip() and request_host:
        clean_host = request_host.strip().lower()
        if normalized.lower() == f"https://{clean_host}":
            return True
    return False


@router.websocket("/ws")
async def live_voice_websocket(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    mode: ConversationalMode = Query(default="roleplay_mission"),
    node_slug: str | None = Query(default=None),
) -> None:
    """Secure bidirectional WebSocket proxy between PWA WebAudio and Gemini Live API."""
    settings = get_settings()
    ws_host = websocket.headers.get("x-forwarded-host") or websocket.headers.get("host")
    if not is_ws_origin_allowed(
        websocket.headers.get("origin"),
        settings,
        request_host=ws_host,
    ):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    user_id = await _authenticate_ws_user(token)
    if user_id is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    budget_guard = LiveSessionBudgetGuard(
        silence_timeout_seconds=settings.LIVE_SILENCE_TIMEOUT_SECONDS,
        max_session_minutes=settings.MAX_LIVE_MINUTES_PER_SESSION,
    )
    session_factory = get_session_factory()

    async with session_factory() as db:
        user = (
            await db.execute(
                select(User)
                .options(selectinload(User.skill_vector))
                .where(User.id == user_id)
            )
        ).scalar_one_or_none()
        if user is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        cefr_level = user.skill_vector.cefr_level if user.skill_vector else "B1"
        learner_ctx = await gather_live_learner_context(
            db,
            user_id=user.id,
            cefr_level=cefr_level,
        )

        await ensure_starter_curriculum_seeded(db)
        node_row: CurriculumNode | None = None
        if node_slug:
            node_row = (
                await db.execute(
                    select(CurriculumNode).where(CurriculumNode.node_slug == node_slug)
                )
            ).scalar_one_or_none()
        if node_row is None:
            node_row = (
                await db.execute(
                    select(CurriculumNode)
                    .where(CurriculumNode.cefr_level == cefr_level)
                    .order_by(CurriculumNode.order_index.asc())
                    .limit(1)
                )
            ).scalar_one_or_none()

        scenario_title = node_row.title if node_row else "Executive Alignment Sync"
        missions_es: list[str] = (
            list(node_row.node_payload.get("missions_es", []))
            if node_row
            else [
                "Validar la prioridad del interlocutor con naturalidad",
                "Usar al menos una expresión pendiente de tu mazo FSRS",
                "Cerrar proponiendo un siguiente paso verificable",
            ]
        )

        system_instruction = build_live_system_instruction(
            mode=mode,
            cefr_level=cefr_level,
            pending_lexemes=learner_ctx["pending_lexemes"],
            top_errors=learner_ctx["top_errors"],
            scenario_title=scenario_title,
            missions_es=missions_es,
        )
        tool_executor = LiveToolExecutor(db, user_id=user.id)

        await websocket.send_json(
            {
                "type": "session_ready",
                "mode": mode,
                "cefr_level": cefr_level,
                "scenario_title": scenario_title,
                "missions_es": missions_es,
                "pending_lexemes": learner_ctx["pending_lexemes"],
                "max_live_minutes": settings.MAX_LIVE_MINUTES_PER_SESSION,
                "silence_timeout_seconds": settings.LIVE_SILENCE_TIMEOUT_SECONDS,
            }
        )

        is_placeholder_key = settings.ENVIRONMENT in ("development", "test") and (
            settings.GEMINI_API_KEY.startswith("REPLACE_WITH")
            or settings.GEMINI_API_KEY.startswith("test-only")
        )

        if is_placeholder_key:
            await _run_local_dev_live_loop(
                websocket=websocket,
                tool_executor=tool_executor,
                pending_lexemes=learner_ctx["pending_lexemes"],
                budget_guard=budget_guard,
                heartbeat_interval=settings.WS_HEARTBEAT_INTERVAL_SECONDS,
            )
            return

        from app.ai.client import build_genai_client

        genai_client = build_genai_client(settings.GEMINI_API_KEY)
        live_config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=types.Content(
                parts=[types.Part.from_text(text=system_instruction)]
            ),
            tools=build_live_tutor_tools(),
        )

        max_seconds = settings.MAX_LIVE_MINUTES_PER_SESSION * 60
        try:
            async with asyncio.timeout(max_seconds):
                async with genai_client.aio.live.connect(
                    model=settings.GEMINI_LIVE_MODEL,
                    config=live_config,
                ) as live_session:
                    async with asyncio.TaskGroup() as tg:
                        tg.create_task(
                            _heartbeat_and_budget_watchdog(
                                websocket=websocket,
                                budget_guard=budget_guard,
                                heartbeat_interval=settings.WS_HEARTBEAT_INTERVAL_SECONDS,
                            )
                        )
                        tg.create_task(
                            _forward_browser_to_gemini(
                                websocket=websocket,
                                live_session=live_session,
                                budget_guard=budget_guard,
                            )
                        )
                        tg.create_task(
                            _forward_gemini_to_browser(
                                websocket=websocket,
                                live_session=live_session,
                                tool_executor=tool_executor,
                                budget_guard=budget_guard,
                            )
                        )
        except* (WebSocketDisconnect, TimeoutError, BudgetExceededDisconnect):
            pass
        finally:
            try:
                await websocket.close(code=1000)
            except Exception:
                pass


async def _heartbeat_and_budget_watchdog(
    *,
    websocket: WebSocket,
    budget_guard: LiveSessionBudgetGuard,
    heartbeat_interval: int,
) -> None:
    """Emit 20s Cloud Run keepalive pings and enforce 90s silence / max-minute cutoff."""
    last_ping = time.monotonic()
    while True:
        await asyncio.sleep(2.0)
        violation = budget_guard.check_violation()
        if violation is not None:
            await websocket.send_json(
                {"type": "session_closed", "reason": violation}
            )
            raise BudgetExceededDisconnect(violation)

        now = time.monotonic()
        if (now - last_ping) >= heartbeat_interval:
            await websocket.send_json({"type": "ping", "ts": int(time.time())})
            last_ping = now


async def _forward_browser_to_gemini(
    *,
    websocket: WebSocket,
    live_session: Any,
    budget_guard: LiveSessionBudgetGuard,
) -> None:
    """Receive 16kHz PCM mono audio or control JSON from PWA and stream to Gemini Live."""
    while True:
        msg = await asyncio.wait_for(
            websocket.receive(),
            timeout=budget_guard.silence_timeout_seconds,
        )
        if msg.get("type") == "websocket.disconnect":
            raise WebSocketDisconnect()

        raw_bytes = msg.get("bytes")
        if raw_bytes:
            budget_guard.record_pcm_chunk(raw_bytes)
            await live_session.send(
                input={"data": raw_bytes, "mime_type": "audio/pcm;rate=16000"}
            )
            continue

        raw_text = msg.get("text")
        if not raw_text:
            continue

        payload = json.loads(raw_text)
        msg_type = payload.get("type")
        if msg_type == "audio_pcm16" and payload.get("data_b64"):
            pcm_bytes = base64.b64decode(payload["data_b64"])
            budget_guard.record_pcm_chunk(pcm_bytes)
            await live_session.send(
                input={"data": pcm_bytes, "mime_type": "audio/pcm;rate=16000"}
            )
        elif msg_type == "user_text" and payload.get("text"):
            budget_guard.record_meaningful_activity()
            await live_session.send(
                input=str(payload["text"]),
                end_of_turn=True,
            )
        elif msg_type == "ping":
            await websocket.send_json({"type": "pong"})
        elif msg_type == "pong":
            # Heartbeat reply keeps TCP socket open; does NOT reset 90s vocal silence guard!
            continue


async def _forward_gemini_to_browser(
    *,
    websocket: WebSocket,
    live_session: Any,
    tool_executor: LiveToolExecutor,
    budget_guard: LiveSessionBudgetGuard,
) -> None:
    """Stream 24kHz PCM audio + barge-in interruptions + silent tool cards to PWA."""
    async for response in live_session.receive():
        server_content = getattr(response, "server_content", None)
        if server_content is not None:
            if getattr(server_content, "interrupted", False):
                await websocket.send_json({"type": "barge_in_interrupted"})

            model_turn = getattr(server_content, "model_turn", None)
            parts = getattr(model_turn, "parts", None) or []
            for part in parts:
                inline_data = getattr(part, "inline_data", None)
                audio_bytes = getattr(inline_data, "data", None)
                if isinstance(audio_bytes, (bytes, bytearray)) and len(audio_bytes) > 0:
                    budget_guard.record_meaningful_activity()
                    await websocket.send_json(
                        {
                            "type": "audio_pcm24",
                            "sample_rate": 24000,
                            "data_b64": base64.b64encode(bytes(audio_bytes)).decode("ascii"),
                        }
                    )
                text_part = getattr(part, "text", None)
                if text_part:
                    await websocket.send_json(
                        {"type": "tutor_transcript", "text": str(text_part)}
                    )

        tool_call = getattr(response, "tool_call", None)
        function_calls = getattr(tool_call, "function_calls", None) or []
        if function_calls:
            function_responses: list[types.FunctionResponse] = []
            for fc in function_calls:
                fn_name = str(getattr(fc, "name", ""))
                fn_args = dict(getattr(fc, "args", {}) or {})
                fn_id = getattr(fc, "id", None)

                result_dict, ui_event = await tool_executor.execute_tool_call(
                    fn_name, fn_args
                )
                await websocket.send_json(ui_event)
                function_responses.append(
                    types.FunctionResponse(
                        id=fn_id,
                        name=fn_name,
                        response=result_dict,
                    )
                )

            await live_session.send(
                input=types.LiveClientToolResponse(
                    function_responses=function_responses
                )
            )


async def _run_local_dev_live_loop(
    *,
    websocket: WebSocket,
    tool_executor: LiveToolExecutor,
    pending_lexemes: list[str],
    budget_guard: LiveSessionBudgetGuard,
    heartbeat_interval: int,
) -> None:
    """Interactive dev/test loop with identical 90s silence guard & 20s heartbeat."""
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(
                _heartbeat_and_budget_watchdog(
                    websocket=websocket,
                    budget_guard=budget_guard,
                    heartbeat_interval=heartbeat_interval,
                )
            )
            tg.create_task(
                _dev_receive_loop(
                    websocket=websocket,
                    tool_executor=tool_executor,
                    pending_lexemes=pending_lexemes,
                    budget_guard=budget_guard,
                )
            )
    except* (WebSocketDisconnect, TimeoutError, BudgetExceededDisconnect):
        pass
    finally:
        try:
            await websocket.close(code=1000)
        except Exception:
            pass


async def _dev_receive_loop(
    *,
    websocket: WebSocket,
    tool_executor: LiveToolExecutor,
    pending_lexemes: list[str],
    budget_guard: LiveSessionBudgetGuard,
) -> None:
    while True:
        msg = await asyncio.wait_for(
            websocket.receive(),
            timeout=budget_guard.silence_timeout_seconds,
        )
        if msg.get("type") == "websocket.disconnect":
            raise WebSocketDisconnect()

        raw_bytes = msg.get("bytes")
        if raw_bytes:
            budget_guard.record_pcm_chunk(raw_bytes)
            continue

        raw_text = msg.get("text")
        if not raw_text:
            continue

        payload = json.loads(raw_text)
        msg_type = payload.get("type")
        if msg_type == "ping":
            await websocket.send_json({"type": "pong"})
        elif msg_type == "pong":
            continue
        elif msg_type == "user_text":
            budget_guard.record_meaningful_activity()
            spoken = str(payload.get("text", "")).strip()
            if "depend of" in spoken.lower():
                _, card = await tool_executor.execute_tool_call(
                    "log_silent_grammar_error",
                    {
                        "raw_spoken": spoken,
                        "native_correction": spoken.replace("depend of", "depend on").replace(
                            "Depend of", "Depend on"
                        ),
                        "grammar_tag": "depend_on_preposition",
                        "brief_tip_es": "En inglés siempre es 'depend on', jamás el calco 'depend of'.",
                    },
                )
                await websocket.send_json(card)

            for lex in pending_lexemes:
                if lex.lower() in spoken.lower():
                    _, verified_ev = await tool_executor.execute_tool_call(
                        "verify_spoken_lexeme",
                        {"lexeme": lex},
                    )
                    await websocket.send_json(verified_ev)

            next_mission = len(tool_executor.completed_missions)
            if next_mission < 3 and len(spoken.split()) >= 5:
                _, m_ev = await tool_executor.execute_tool_call(
                    "mark_mission_objective_completed",
                    {"objective_index": next_mission},
                )
                await websocket.send_json(m_ev)

            await websocket.send_json(
                {
                    "type": "tutor_transcript",
                    "text": "Got it — that makes complete sense. How would you handle the timeline trade-off with the client?",
                }
            )
