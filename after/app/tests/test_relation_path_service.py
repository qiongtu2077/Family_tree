"""
RelationPathService 单元测试
验证关系路径中文解释和路径图 DTO。
"""
from collections import UserDict

from app.services.relation_path_service import RelationPathService


class FakeNode(UserDict):
    """模拟 Neo4j Person 节点。"""

    def __init__(self, data):
        """保存人物属性。"""
        super().__init__(data)


def FakeRelationship(start_node, end_node):
    """构造保留真实亲子方向的普通路径关系。"""
    return {"id": "parent-1", "type": "PARENT_OF", "source": start_node["personId"],
            "target": end_node["personId"]}


class FakeRepository:
    """返回固定路径的 repository。"""

    def get_relation_path(self, from_person_id, to_person_id):
        """返回父亲到孩子的路径。"""
        father = FakeNode({"personId": "p1", "name": "父亲", "gender": "M"})
        child = FakeNode({"personId": "p2", "name": "孩子", "gender": "F"})
        return {
            "persons": [father, child],
            "relations": [FakeRelationship(father, child)],
        }


def test_relation_path_explains_parent_relationship():
    """父亲到孩子的一跳亲子边应解释为父亲。"""
    service = RelationPathService(FakeRepository())

    result = service.get_relation_path("p1", "p2")

    assert result.relation_text == "父亲"
    assert result.path.view_mode == "path"
    assert len(result.path.nodes) == 2
    assert len(result.path.edges) == 1


# --- 方向和不同类型的亲子路径 --- #


def _relation(people, connections):
    """以明确方向的亲子事实构建最短路径服务输入。"""
    class PathRepository:
        """仅提供本用例所需的已排序路径。"""

        def get_relation_path(self, start, end):
            """按传入顺序返回人物和事实，不根据性别推断行进方向。"""
            return {
                "persons": [{"personId": code, "name": code, "gender": gender} for code, gender in people],
                "relations": [
                    {"id": str(index), "type": "PARENT_OF", "source": parent, "target": child, **details}
                    for index, (parent, child, details) in enumerate(connections)
                ],
            }

    return RelationPathService(PathRepository()).get_relation_path(people[0][0], people[-1][0])


def test_unknown_gender_and_explicit_role():
    """未录性别不能默认解释成女性，已录父亲角色仍可查询。"""
    people = [("甲", "U"), ("乙", "U")]
    fact = [("甲", "乙", {"relationKind": "biological"})]
    assert _relation(people, fact).relation_text == "父母之一"
    assert _relation(people[::-1], fact).relation_text == "子女"
    assert _relation(people, [("甲", "乙", {"side": "father"})]).relation_text == "父亲"


def test_maternal_grandparents_in_both_directions():
    """同一条母系路径正反查询，亲子角色和起终点的方向保持一致。"""
    people = [("祖", "M"), ("母", "F"), ("孙", "F")]
    facts = [("祖", "母", {"side": "father"}), ("母", "孙", {"side": "mother"})]
    result = _relation(people, facts)
    assert result.relation_text == "外祖父"
    assert result.relation_kind == "blood_lineal"
    assert result.path_description == "祖的女儿是母，母的女儿是孙。"
    reverse = _relation(people[::-1], facts[::-1])
    assert reverse.relation_text == "外孙女"
    assert reverse.path_description == "孙的母亲是母，母的父亲是祖。"


def test_caregivers_and_unconfirmed_facts_are_not_blood_relations():
    """收养、继亲、共同子女和存疑事实不推断为血亲。"""
    people = [("甲", "M"), ("子", "F")]
    for kind, term in (("adoptive", "养父"), ("step", "继父"), ("unknown", "亲子类型待确认")):
        result = _relation(people, [("甲", "子", {"relationKind": kind})])
        assert result.relation_text == term
        assert result.relation_kind == "unknown"
    unconfirmed = _relation(people, [("甲", "子", {"certainty": .4})])
    assert "待核实" in unconfirmed.path_description and unconfirmed.relation_kind == "unknown"
    co_parents = _relation([*people, ("乙", "F")], [("甲", "子", {}), ("乙", "子", {})])
    assert co_parents.relation_text == "有共同子女"
    assert co_parents.relation_kind == "unknown"
