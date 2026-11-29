"""0-ms Curriculum Catalog Service backed by `/backend/curriculum_data/*.json` (36 nodes, A1-C2)."""

from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import CurriculumNode
from app.schemas.curriculum import CurriculumBatchFileSchema, CurriculumNodeSchema

CURRICULUM_DATA_DIR = Path(__file__).resolve().parents[2] / "curriculum_data"


@lru_cache(maxsize=1)
def get_validated_curriculum_catalog() -> tuple[CurriculumNodeSchema, ...]:
    """Load and validate all 36 A1-C2 curriculum nodes once in memory."""
    nodes: list[CurriculumNodeSchema] = []
    for json_path in sorted(CURRICULUM_DATA_DIR.glob("*_nodes.json")):
        raw = json.loads(json_path.read_text(encoding="utf-8"))
        batch = CurriculumBatchFileSchema.model_validate(raw)
        nodes.extend(batch.nodes)
    return tuple(nodes)


@lru_cache(maxsize=1)
def get_tts_hash_lookup() -> dict[str, str]:
    """Map every known `tts_sha256` across exercises and glossaries to its exact `tts_text`."""
    mapping: dict[str, str] = {}
    for node in get_validated_curriculum_catalog():
        for g_entry in node.glossary:
            mapping[g_entry.tts_sha256] = g_entry.example_en
        for ex in node.exercises:
            mapping[ex.tts_sha256] = ex.tts_text
    return mapping


def adapt_node_payload_for_session_builder(payload: dict[str, Any]) -> dict[str, Any]:
    """Provide backward-compatible consolidated/friction slices from Phase-2 `exercises`."""
    if "consolidated_items" in payload and "friction_items" in payload:
        return payload

    exercises: list[dict[str, Any]] = list(payload.get("exercises", []))
    consolidated = [
        {
            "item_key": ex["item_id"],
            "prompt_en": ex["tts_text"],
            "explanation_es": ex["explanation_es"],
        }
        for ex in exercises[:4]
    ]
    friction = [
        {
            "item_key": ex["item_id"],
            "prompt_en": ex["tts_text"],
            "explanation_es": ex["explanation_es"],
        }
        for ex in exercises[4:]
    ]
    enriched = dict(payload)
    enriched["consolidated_items"] = consolidated
    enriched["friction_items"] = friction or consolidated[:1]
    return enriched


async def ensure_starter_curriculum_seeded(session: AsyncSession) -> list[CurriculumNode]:
    """Ensure all 36 A1-C2 curriculum nodes exist in `curriculum_nodes` (idempotent)."""
    catalog = get_validated_curriculum_catalog()
    count = int((await session.execute(select(func.count(CurriculumNode.id)))).scalar_one())

    if count < len(catalog):
        existing_rows = (await session.execute(select(CurriculumNode))).scalars().all()
        existing_slugs = {row.node_slug for row in existing_rows}
        for schema_node in catalog:
            if schema_node.node_slug not in existing_slugs:
                session.add(
                    CurriculumNode(
                        node_slug=schema_node.node_slug,
                        cefr_level=schema_node.cefr_level,
                        skill_focus=schema_node.skill_focus,
                        order_index=schema_node.order_index,
                        title=schema_node.title,
                        node_payload=schema_node.model_dump(mode="json"),
                    )
                )
        await session.commit()

    rows = (
        await session.execute(
            select(CurriculumNode).order_by(
                CurriculumNode.cefr_level, CurriculumNode.order_index
            )
        )
    ).scalars().all()
    return list(rows)
