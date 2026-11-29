"""Idempotent Curriculum Loader & Validator (`/backend/scripts/load_curriculum.py`).

Validates 100% of `/backend/curriculum_data/*.json` against strict Pydantic v2 schemas
(`CurriculumBatchFileSchema`), verifies global `node_slug` and `item_id` uniqueness across
A1..C2, and idempotently upserts into `curriculum_nodes` via unique `node_slug`.

Usage:
    python scripts/load_curriculum.py --validate-only
    DATABASE_URL="postgresql+asyncpg://..." python scripts/load_curriculum.py
"""

import argparse
import asyncio
import json
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Base, CurriculumNode
from app.schemas.curriculum import CEFRBand, CurriculumBatchFileSchema, CurriculumNodeSchema

CURRICULUM_DATA_DIR = BACKEND_ROOT / "curriculum_data"
EXPECTED_LEVELS: tuple[CEFRBand, ...] = ("A1", "A2", "B1", "B2", "C1", "C2")


def load_and_validate_curriculum_files(
    data_dir: Path = CURRICULUM_DATA_DIR,
) -> list[CurriculumNodeSchema]:
    """Read and validate all CEFR JSON batches from disk (0 DB calls)."""
    if not data_dir.exists():
        raise FileNotFoundError(f"Curriculum data directory not found: {data_dir}")

    all_nodes: list[CurriculumNodeSchema] = []
    seen_slugs: set[str] = set()
    seen_item_ids: set[str] = set()
    levels_found: set[str] = set()

    for json_path in sorted(data_dir.glob("*_nodes.json")):
        raw_data = json.loads(json_path.read_text(encoding="utf-8"))
        batch = CurriculumBatchFileSchema.model_validate(raw_data)
        levels_found.add(batch.cefr_level)

        for node in batch.nodes:
            if node.node_slug in seen_slugs:
                raise ValueError(f"Global duplicate node_slug detected: {node.node_slug}")
            seen_slugs.add(node.node_slug)

            for ex in node.exercises:
                if ex.item_id in seen_item_ids:
                    raise ValueError(
                        f"Global duplicate exercise item_id detected: {ex.item_id} in {node.node_slug}"
                    )
                seen_item_ids.add(ex.item_id)

            all_nodes.append(node)

    missing_levels = set(EXPECTED_LEVELS) - levels_found
    if missing_levels:
        raise ValueError(f"Missing CEFR level batches: {sorted(missing_levels)}")

    return all_nodes


async def upsert_curriculum_nodes(
    session: AsyncSession,
    nodes: list[CurriculumNodeSchema] | None = None,
) -> dict[str, int]:
    """Idempotently insert or update validated curriculum nodes by `node_slug`."""
    validated_nodes = nodes if nodes is not None else load_and_validate_curriculum_files()

    existing_rows = (await session.execute(select(CurriculumNode))).scalars().all()
    by_slug: dict[str, CurriculumNode] = {row.node_slug: row for row in existing_rows}

    inserted = 0
    updated = 0

    for schema_node in validated_nodes:
        payload_dict = schema_node.model_dump(mode="json")
        current = by_slug.get(schema_node.node_slug)
        if current is None:
            session.add(
                CurriculumNode(
                    node_slug=schema_node.node_slug,
                    cefr_level=schema_node.cefr_level,
                    skill_focus=schema_node.skill_focus,
                    order_index=schema_node.order_index,
                    title=schema_node.title,
                    node_payload=payload_dict,
                )
            )
            inserted += 1
        else:
            current.cefr_level = schema_node.cefr_level
            current.skill_focus = schema_node.skill_focus
            current.order_index = schema_node.order_index
            current.title = schema_node.title
            current.node_payload = payload_dict
            updated += 1

    await session.commit()
    return {
        "total_nodes": len(validated_nodes),
        "total_exercises": sum(len(n.exercises) for n in validated_nodes),
        "inserted": inserted,
        "updated": updated,
    }


async def _run_cli(database_url: str, create_tables: bool = False) -> None:
    from app.core.config import build_async_engine_connect_args, normalize_database_url

    normalized_url = normalize_database_url(database_url)
    nodes = load_and_validate_curriculum_files()
    engine = create_async_engine(
        normalized_url,
        future=True,
        connect_args=build_async_engine_connect_args(normalized_url),
    )
    if create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with factory() as session:
        stats = await upsert_curriculum_nodes(session, nodes)
        print(json.dumps(stats, indent=2))
    await engine.dispose()


def main() -> None:
    import os

    parser = argparse.ArgumentParser(description="Validate and load LEFT Fluent curriculum JSONs.")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate all JSON files against Pydantic v2 without connecting to PostgreSQL.",
    )
    parser.add_argument(
        "--create-tables",
        action="store_true",
        help="Create tables automatically (useful for local SQLite/dev verification).",
    )
    args = parser.parse_args()

    nodes = load_and_validate_curriculum_files()
    by_level: dict[str, tuple[int, int]] = {}
    for lvl in EXPECTED_LEVELS:
        lvl_nodes = [n for n in nodes if n.cefr_level == lvl]
        by_level[lvl] = (len(lvl_nodes), sum(len(n.exercises) for n in lvl_nodes))

    print("=== LEFT Fluent Curriculum Validation Report ===")
    for lvl, (n_count, ex_count) in by_level.items():
        print(f"  {lvl}: {n_count} nodes | {ex_count} exercises")
    print(
        f"  TOTAL: {len(nodes)} nodes | {sum(len(n.exercises) for n in nodes)} exercises — 100% VALID"
    )

    if args.validate_only:
        return

    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        raise SystemExit("Set DATABASE_URL environment variable or pass --validate-only.")
    asyncio.run(_run_cli(db_url, create_tables=args.create_tables))


if __name__ == "__main__":
    main()
