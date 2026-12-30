from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .expr import ExprError, referenced_names
from .units import normalize_label


class OntologyError(ValueError):
    pass


@dataclass
class Relation:
    id: str
    kind: str
    expr: str
    result_node: str | None = None
    severity: str = "medium"
    description: str = ""


@dataclass
class NodeDef:
    id: str
    name_zh: str
    statement: str
    aliases: dict[str, list[str]] = field(default_factory=dict)
    section_aliases: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    statement_aliases: dict[str, dict[str, list[str]]] = field(default_factory=dict)


@dataclass
class Ontology:
    version: str
    domain: str
    markets: list[str]
    required_attributes: list[str]
    nodes: dict[str, NodeDef]
    relations: list[Relation]

    def alias_index(self, market: str) -> dict[str, str]:
        if market not in self.markets:
            raise OntologyError(f"未知市场 {market!r}，可选: {self.markets}")
        index: dict[str, str] = {}
        conflicts: dict[str, set[str]] = {}
        for node in self.nodes.values():
            for alias in self._aliases_for(node, market):
                key = normalize_label(alias)
                if not key:
                    continue
                existing = index.get(key)
                if existing is not None and existing != node.id:
                    conflicts.setdefault(key, {existing}).add(node.id)
                    continue
                index[key] = node.id
        if conflicts:
            detail = "; ".join(
                f"{alias} -> {sorted(nodes)}" for alias, nodes in sorted(conflicts.items())
            )
            raise OntologyError(f"本体别名冲突: {detail}")
        return index

    def node_ids(self) -> list[str]:
        return sorted(self.nodes)

    def result_node_ids(self) -> list[str]:
        return sorted({r.result_node for r in self.relations if r.result_node})

    def known_symbols(self) -> set[str]:
        return set(self.nodes) | set(self.result_node_ids())

    def formulas(self) -> list[Relation]:
        return [r for r in self.relations if r.kind == "formula"]

    def constraints(self) -> list[Relation]:
        return [r for r in self.relations if r.kind == "constraint"]

    def validate(self) -> None:
        if not self.version:
            raise OntologyError("本体缺少 version")
        if not self.nodes:
            raise OntologyError("本体没有节点")
        for node in self.nodes.values():
            if not node.aliases:
                raise OntologyError(f"节点 {node.id} 缺少别名")
            for market in self.markets:
                if market not in node.aliases and "common" not in node.aliases:
                    raise OntologyError(f"节点 {node.id} 缺少市场 {market} 的别名")
        _validate_relations(self)
        for market in self.markets:
            self.alias_index(market)
            self.section_alias_index(market)
            self.statement_alias_index(market)

    def section_alias_index(self, market: str) -> dict[tuple[str, str], str]:
        if market not in self.markets:
            raise OntologyError(f"未知市场 {market!r}，可选: {self.markets}")
        index: dict[tuple[str, str], str] = {}
        conflicts: dict[tuple[str, str], set[str]] = {}
        for node in self.nodes.values():
            for section, markets in node.section_aliases.items():
                for alias in self._section_aliases_for(markets, market):
                    key = (normalize_label(section), normalize_label(alias))
                    if not key[0] or not key[1]:
                        continue
                    existing = index.get(key)
                    if existing is not None and existing != node.id:
                        conflicts.setdefault(key, {existing}).add(node.id)
                        continue
                    index[key] = node.id
        if conflicts:
            detail = "; ".join(
                f"{section}/{alias} -> {sorted(nodes)}"
                for (section, alias), nodes in sorted(conflicts.items())
            )
            raise OntologyError(f"本体 section 别名冲突: {detail}")
        return index

    def statement_alias_index(self, market: str) -> dict[tuple[str, str], str]:
        if market not in self.markets:
            raise OntologyError(f"未知市场 {market!r}，可选: {self.markets}")
        index: dict[tuple[str, str], str] = {}
        conflicts: dict[tuple[str, str], set[str]] = {}
        for node in self.nodes.values():
            for statement, markets in node.statement_aliases.items():
                for alias in self._section_aliases_for(markets, market):
                    key = (normalize_label(statement), normalize_label(alias))
                    if not key[0] or not key[1]:
                        continue
                    existing = index.get(key)
                    if existing is not None and existing != node.id:
                        conflicts.setdefault(key, {existing}).add(node.id)
                        continue
                    index[key] = node.id
        if conflicts:
            detail = "; ".join(
                f"{statement}/{alias} -> {sorted(nodes)}"
                for (statement, alias), nodes in sorted(conflicts.items())
            )
            raise OntologyError(f"本体 statement 别名冲突: {detail}")
        return index

    def _section_aliases_for(self, markets: dict[str, list[str]], market: str) -> list[str]:
        aliases = list(markets.get(market, []))
        aliases.extend(markets.get("common", []))
        if not aliases:
            aliases.extend(
                alias for key, values in markets.items() if key != "common" for alias in values
            )
        return aliases

    def _aliases_for(self, node: NodeDef, market: str) -> list[str]:
        aliases = list(node.aliases.get(market, []))
        aliases.extend(node.aliases.get("common", []))
        if not aliases:
            aliases.extend(
                alias for key, values in node.aliases.items() if key != "common" for alias in values
            )
        return aliases


def load_ontology(path: str | Path) -> Ontology:
    path = Path(path)
    data = _load_yaml(path)
    try:
        version = str(data["version"])
        domain = str(data["domain"])
        markets = [str(m) for m in data["markets"]]
        required = [str(a) for a in data["required_attributes"]]
        nodes_raw = data["nodes"]
        relations_raw = data.get("relations", [])
    except KeyError as exc:
        raise OntologyError(f"本体缺少字段: {exc.args[0]}") from exc

    nodes: dict[str, NodeDef] = {}
    for raw in nodes_raw:
        node = NodeDef(
            id=str(raw["id"]),
            name_zh=str(raw["name_zh"]),
            statement=str(raw.get("statement", "")),
            aliases={str(k): [str(a) for a in v] for k, v in (raw.get("aliases") or {}).items()},
            statement_aliases={
                str(statement): {str(k): [str(a) for a in v] for k, v in (markets or {}).items()}
                for statement, markets in (raw.get("statement_aliases") or {}).items()
            },
            section_aliases={
                str(section): {str(k): [str(a) for a in v] for k, v in (markets or {}).items()}
                for section, markets in (raw.get("section_aliases") or {}).items()
            },
        )
        if node.id in nodes:
            raise OntologyError(f"重复节点 id: {node.id}")
        nodes[node.id] = node

    relations: list[Relation] = []
    relation_ids: set[str] = set()
    for raw in relations_raw:
        relation = Relation(
            id=str(raw["id"]),
            kind=str(raw["kind"]),
            expr=str(raw["expr"]),
            result_node=str(raw["result_node"]) if raw.get("result_node") else None,
            severity=str(raw.get("severity", "medium")),
            description=str(raw.get("description", "")),
        )
        if relation.id in relation_ids:
            raise OntologyError(f"重复关系 id: {relation.id}")
        relation_ids.add(relation.id)
        relations.append(relation)

    ontology = Ontology(
        version=version,
        domain=domain,
        markets=markets,
        required_attributes=required,
        nodes=nodes,
        relations=relations,
    )
    ontology.validate()
    return ontology


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise OntologyError(f"本体文件不存在: {path}") from exc
    except yaml.YAMLError as exc:
        raise OntologyError(f"本体 YAML 解析失败: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise OntologyError(f"本体顶层必须为映射: {path}")
    return data


def _validate_relations(ontology: Ontology) -> None:
    symbols = ontology.known_symbols()
    overlap = set(ontology.nodes) & set(ontology.result_node_ids())
    if overlap:
        raise OntologyError(f"派生节点与本体节点重名: {sorted(overlap)}")
    for relation in ontology.relations:
        if relation.kind not in {"formula", "constraint"}:
            raise OntologyError(f"未知关系类型 {relation.kind!r}: {relation.id}")
        if relation.kind == "formula" and not relation.result_node:
            raise OntologyError(f"公式关系缺少 result_node: {relation.id}")
        try:
            names = referenced_names(relation.expr)
        except ExprError as exc:
            raise OntologyError(f"关系 {relation.id} 表达式非法: {exc}") from exc
        unknown = sorted(set(names) - symbols)
        if unknown:
            raise OntologyError(f"关系 {relation.id} 引用未知节点: {unknown}")
