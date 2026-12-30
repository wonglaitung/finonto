from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class CfContextTerm:
    id: str
    key: str
    label: str
    statement: str
    section: str | None = None
    canonical_node: str | None = None
    page: int | None = None
    occurrence: int = 1
    transform: str = "none"
    sign: float = 1.0


def load_cf_context(path: str | Path) -> tuple[dict[str, Any], list[CfContextTerm]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError(f"CF context schema version 必須為 1: {path}")
    contexts = data.get("contexts") or {}
    if not isinstance(contexts, dict) or "CF" not in contexts:
        raise ValueError(f"CF context schema 缺少 CF context: {path}")
    terms: list[CfContextTerm] = []
    seen: set[str] = set()
    for raw in data.get("terms") or []:
        if not isinstance(raw, dict) or not raw.get("id") or not raw.get("key"):
            raise ValueError(f"CF context term 必須有 id/key: {path}")
        term_id = str(raw["id"])
        if term_id in seen:
            raise ValueError(f"CF context term id 重複: {term_id}")
        seen.add(term_id)
        terms.append(
            CfContextTerm(
                id=term_id,
                key=str(raw["key"]),
                label=str(raw.get("label") or ""),
                statement=str(raw.get("statement") or "CF"),
                section=str(raw["section"]) if raw.get("section") is not None else None,
                canonical_node=str(raw["canonical_node"])
                if raw.get("canonical_node") is not None
                else None,
                page=int(raw["page"]) if raw.get("page") is not None else None,
                occurrence=int(raw.get("occurrence") or 1),
                transform=str(raw.get("transform") or "none"),
                sign=float(raw.get("sign", 1)),
            )
        )
    return contexts, terms
