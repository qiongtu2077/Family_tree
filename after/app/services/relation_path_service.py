"""
关系路径服务
负责查询两人关系路径并生成中文关系说明。
"""
from __future__ import annotations

from ..graph_schemas import GraphEdge, GraphPerson, GraphViewResponse, RelationPathResponse
from ..repositories.graph_repository import GraphRepository


# --- 路径读取和响应 --- #


class RelationPathService:
    """计算两个人物之间的亲缘路径。"""

    def __init__(self, repository: GraphRepository):
        """保存图谱 repository。"""
        self.repository = repository

    def get_relation_path(self, from_person_id: str, to_person_id: str) -> RelationPathResponse | None:
        """返回两人最短关系路径和中文解释。"""
        raw_path = self.repository.get_relation_path(from_person_id, to_person_id)
        if not raw_path:
            return None

        persons = [_to_path_person(node) for node in raw_path.get("persons", []) if node is not None]
        edges = [_to_path_edge(rel) for rel in raw_path.get("relations", []) if rel is not None]
        relation_text, relation_kind = _explain_relation(persons, edges)

        return RelationPathResponse(
            from_person_id=str(from_person_id),
            to_person_id=str(to_person_id),
            relation_text=relation_text,
            relation_kind=relation_kind,
            path_description=_describe_path(persons, edges),
            path=GraphViewResponse(
                view_mode="path",
                center_person_id=str(from_person_id),
                nodes=persons,
                edges=edges,
                hidden_relation_count=0,
                warnings=[],
            ),
            alternative_count=0,
        )


def _to_path_person(node) -> GraphPerson:
    """把路径人物节点转换为前端节点。"""
    data = dict(node)
    return GraphPerson(
        id=str(data.get("personId") or data.get("id")),
        name=str(data.get("name", "未命名")),
        gender=data.get("gender", "U") or "U",
        birth_date=str(data.get("birthDate") or data.get("birth_date") or "") or None,
        death_date=str(data.get("deathDate") or data.get("death_date") or "") or None,
        is_alive=bool(data.get("isAlive", data.get("is_alive", True))),
        avatar=data.get("avatar"),
        occupation=data.get("occupation"),
        address=data.get("address"),
        biography=data.get("biography"),
        motto=data.get("motto"),
        achievements=data.get("achievements"),
    )


def _to_path_edge(relationship) -> GraphEdge:
    """把关系仓库路径字典转换为高亮连线，保留真实亲子方向。"""
    relation_type = relationship["type"]
    return GraphEdge(
        id=f"path:{relationship['id']}",
        source=relationship["source"],
        target=relationship["target"],
        relation=_normalize_relation_type(relation_type),
        label=_path_label(relation_type),
        style="highlight",
        metadata={key: value for key, value in relationship.items() if key not in {"id", "type", "source", "target"}},
    )


def _normalize_relation_type(relation_type: str) -> str:
    """把 PostgreSQL 关系类型转换为前端稳定关系名。"""
    mappings = {
        "PARENT_OF": "parent_of",
        "SPOUSE_OF": "spouse_of",
    }
    return mappings.get(relation_type, relation_type.lower())


def _path_label(relation_type: str) -> str:
    """返回路径关系中文标签。"""
    labels = {
        "PARENT_OF": "亲子",
        "SPOUSE_OF": "配偶",
    }
    return labels.get(relation_type, relation_type)


# --- 中文关系说明 --- #


def _explain_relation(persons: list[GraphPerson], edges: list[GraphEdge]) -> tuple[str, str]:
    """给出起点相对于终点的称谓，区分血亲、姻亲、收养及待核实记录。"""
    if len(persons) == 1:
        return "本人", "self"
    if not edges or len(persons) != len(edges) + 1:
        return "暂无法确定具体关系", "unknown"
    if len(edges) == 1 and edges[0].relation == "spouse_of":
        return "配偶", "spouse"
    if any(edge.metadata.get("certainty", 1) < 1 for edge in edges):
        return "亲缘关系待核实", "unknown"
    if any(edge.relation == "spouse_of" for edge in edges):
        return "姻亲关系路径", "inlaw"
    if any(edge.relation != "parent_of" for edge in edges):
        return "亲缘关系路径", "unknown"

    directions = _parent_step_directions(persons, edges)
    kinds = {edge.metadata.get("relationKind", "biological") for edge in edges}
    if not directions or "unknown" in kinds:
        return "亲子类型待确认", "unknown"
    if kinds != {"biological"}:
        if len(edges) == 1:
            return _parent_role(persons[0], edges[0], directions[0] == "down"), "unknown"
        special = "、".join(name for kind, name in (("adoptive", "收养"), ("step", "继亲")) if kind in kinds)
        return f"含{special}的亲缘路径", "unknown"

    if len(edges) == 1:
        return _parent_role(persons[0], edges[0], directions[0] == "down"), "blood_lineal"
    if len(set(directions)) == 1:
        ancestor = directions[0] == "down"
        return _lineal_label(persons[0], edges, ancestor), "blood_lineal"
    if directions == ["up", "down"]:
        if persons[0].birth_date and persons[2].birth_date and persons[0].birth_date != persons[2].birth_date:
            older = persons[0].birth_date < persons[2].birth_date
            terms = {"M": "哥哥" if older else "弟弟", "F": "姐姐" if older else "妹妹"}
        else:
            terms = {"M": "兄弟", "F": "姐妹"}
        return terms.get(persons[0].gender, "兄弟姐妹"), "blood_sibling"
    # 两人通过共同子女相连，不据此推断二人是血亲或配偶。
    if directions == ["down", "up"]:
        return "有共同子女", "unknown"
    if "up" in directions[directions.index("down"):]:
        return "亲缘关系路径", "unknown"
    if directions == ["up", "down", "down"]:
        side = {"father": "父亲", "mother": "母亲"}.get(edges[-1].metadata.get("side"), "父母")
        return side + "的兄弟姐妹", "blood_collateral"
    if directions == ["up", "up", "down"]:
        return "兄弟姐妹的子女", "blood_collateral"
    if directions == ["up", "up", "down", "down"]:
        return "堂表兄弟姐妹", "blood_collateral"
    return "血缘旁支关系路径", "blood_collateral"


def _parent_step_directions(persons: list[GraphPerson], edges: list[GraphEdge]) -> list[str]:
    """按真实关系端点判断各段是沿父母上行还是沿子女下行。"""
    directions = []
    for start, end, edge in zip(persons, persons[1:], edges):
        if edge.source == start.id and edge.target == end.id:
            directions.append("down")
        elif edge.source == end.id and edge.target == start.id:
            directions.append("up")
        else:
            return []
    return directions


def _parent_role(person: GraphPerson, edge: GraphEdge, parent: bool) -> str:
    """一代亲子称谓优先使用记录的角色，未知性别不默认归为女性。"""
    kind = edge.metadata.get("relationKind", "biological")
    prefix = {"adoptive": "养", "step": "继"}.get(kind, "")
    if parent:
        side = edge.metadata.get("side")
        gender = {"father": "M", "mother": "F"}.get(side, person.gender)
        if prefix:
            return prefix + {"M": "父", "F": "母"}.get(gender, "父母")
        return {"M": "父亲", "F": "母亲"}.get(gender, "父母之一")
    if prefix:
        return prefix + {"M": "子", "F": "女"}.get(person.gender, "子女")
    return {"M": "儿子", "F": "女儿"}.get(person.gender, "子女")


def _lineal_label(person: GraphPerson, edges: list[GraphEdge], ancestor: bool) -> str:
    """直系称谓考虑母系祖孙与未知性别，在代数较远时用代差表述。"""
    steps = len(edges)
    if steps > 4:
        return f"{steps} 代" + ("祖先" if ancestor else "后代")
    if ancestor:
        side = edges[0].metadata.get("side")
        gender = {"father": "M", "mother": "F"}.get(side, person.gender)
        title = {2: "祖", 3: "曾祖", 4: "高祖"}[steps]
        if steps == 2 and edges[1].metadata.get("side") == "mother":
            title = "外祖"
        return title + {"M": "父", "F": "母"}.get(gender, "辈")
    title = {2: "孙", 3: "曾孙", 4: "玄孙"}[steps]
    if steps == 2 and edges[0].metadata.get("side") == "mother":
        title = "外孙"
    return title + {"M": "子" if title == "孙" else "", "F": "女"}.get(person.gender, "辈")


def _describe_path(persons: list[GraphPerson], edges: list[GraphEdge]) -> str:
    """明确说明查询方向和每一跳的依据，复杂路径也能逐段核对。"""
    parts = []
    for start, end, edge in zip(persons, persons[1:], edges):
        if edge.relation == "spouse_of":
            role = "伴侣"
        elif edge.relation == "parent_of":
            role = _parent_role(end, edge, end.id == edge.source)
            if edge.metadata.get("relationKind") == "unknown":
                role += "（类型待确认）"
            if edge.metadata.get("certainty", 1) < 1:
                role += "（待核实）"
        else:
            role = edge.label or "亲属"
        parts.append(f"{start.name}的{role}是{end.name}")
    return "，".join(parts) + "。" if parts else ""
