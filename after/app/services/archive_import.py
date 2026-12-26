"""先构建族谱导入计划，再按同一个事务写入；预览阶段绝不修改业务数据。"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
import re
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..graph_models import FamilyChild, FamilyPartner, FamilyUnit, GenealogyPerson, ParentChild, Spouse
from ..repositories.person_repository import PersonRepository
from .archive_sheets import FAMILY_TYPES, GENDERS, KINDS, PERSON_TEXT, ROLES, read_archive
from .gedcom_import import read_gedcom

# --- 公开模板字段 --- #


def _code(row: dict, field_name: str) -> str:
    """读取可在现有图谱和人物路由中稳定寻址的文本编号。"""
    value = row.get(field_name, "")
    if not re.fullmatch(r"[\w:-][\w.:-]{0,127}", value) or value in {"search", "__proto__", "constructor", "prototype"}:
        raise ValueError(f"{field_name}不能为空，限 128 个字母、数字、中文、短横线、下划线、点或冒号")
    return value


def _choice(row: dict, column: str, choices: dict, default: str = "") -> str:
    """仅接受模板公布的选项。"""
    value = row.get(column, default)
    if value not in choices:
        raise ValueError(f"{column}请填写{'、'.join(choices)}")
    return choices[value]


def _order(row: dict, column: str) -> int:
    """校验排行和顺序，未填写时沿用系统的 0。"""
    value = row.get(column, "0")
    if not value.isdecimal() or len(value) > 9:
        raise ValueError(f"{column}请填写非负整数")
    return int(value)


def _certainty(row: dict) -> float:
    """将可信度限制在 0 至 1，拒绝非数值、无穷及 NaN。"""
    try:
        certainty = float(row.get("可信度", "1"))
    except ValueError as exc:
        raise ValueError("可信度请填写 0 至 1 的小数") from exc
    if not 0 <= certainty <= 1:
        raise ValueError("可信度必须在 0 至 1 之间")
    return certainty


def _dates(row: dict, start: str, end: str) -> tuple[str | None, str | None]:
    """验证两个日期和先后顺序，不推断月日或区域格式。"""
    for field_name in (start, end):
        if field_name not in row:
            continue
        try:
            value = date.fromisoformat(row[field_name])
            if value.isoformat() != row[field_name]:
                raise ValueError
        except ValueError as exc:
            raise ValueError(f"{field_name}请填写有效日期，格式为 YYYY-MM-DD") from exc
    if start in row and end in row and row[start] > row[end]:
        raise ValueError(f"{end}不能早于{start}")
    return row.get(start), row.get(end)


@dataclass
class Household:
    """同一家庭的全部成员先在内存中合并，以便发现跨行身份冲突。"""

    location: str
    attributes: dict
    parents: dict[str, int] = field(default_factory=dict)
    children: dict[str, dict] = field(default_factory=dict)
    existing: set[str] = field(default_factory=set)


# --- 导入计划与交叉验证 --- #


class ArchiveImport:
    """每次请求独立解析数据库与文件，提交时重新执行所有检查。"""

    def __init__(self, db: Session, filename: str, content: bytes):
        """按依赖顺序处理四张表，允许父母或家庭出现在引用行之后。"""
        self.db = db
        self.people: dict[str, dict] = {}
        self.households: dict[str, Household] = {}
        self.facts: dict[tuple, dict] = {}
        self.fast_links = []
        self.errors = []
        self.warnings = []
        self.preview = []
        gedcom = filename.lower().endswith(".ged")
        tables = read_gedcom(content, self.warnings) if gedcom else read_archive(filename, content)
        self.known = {row.person_id: (row.name, row.gender, row.properties.get("birthDate"))
                      for row in db.scalars(select(GenealogyPerson))}
        self.existing_units = set(db.scalars(select(FamilyUnit.family_unit_id)))
        self.existing_parentage = set(db.execute(select(
            ParentChild.parent_id, ParentChild.child_id, ParentChild.relation_kind,
        )).tuples())
        self.existing_spouses = set(db.execute(select(Spouse.person_a_id, Spouse.person_b_id)).tuples())
        self.referenced = set()
        names = {name for name, _, _ in self.known.values()}
        for title, handler in (("人物", self._person), ("家庭", self._family),
                               ("家庭成员", self._member), ("独立关系", self._fact)):
            for number, row in tables[title]:
                location = f"GEDCOM 第 {number} 行" if gedcom else f"{title}表第 {number} 行"
                try:
                    detail = handler(location, row)
                    if title == "人物":
                        if row["姓名"] in names:
                            self.warnings.append(f"{location} · {row['姓名']} 存在同名人物，将按不同编号分别保存")
                        names.add(row["姓名"])
                    self.preview.append({"location": location, "description": detail})
                except ValueError as exc:
                    self.errors.append(f"{location} · {exc}")

        self._link_people()
        self._validate_families()
        # 预览和确认绑定同一份文件，并检测引用的既有人物是否已改变。
        references = [(code, self.known[code]) for code in sorted(self.referenced)]
        self.revision = sha256(content + repr(references).encode()).hexdigest()

    def _person(self, location: str, row: dict) -> str:
        """读取人物基础资料，等所有编号建立后再解析快捷关系。"""
        code = _code(row, "人物编号")
        if code in self.known or code in self.people:
            raise ValueError(f"人物编号 {code} 已存在，不会覆盖")
        if not 1 <= len(row.get("姓名", "")) <= 100:
            raise ValueError("姓名必填且不能超过 100 字")
        birth, death = _dates(row, "出生日期", "逝世日期")
        alive = _choice(row, "在世", {"是": True, "否": False}, "否" if death else "是")
        if alive and death:
            raise ValueError("已填写逝世日期，在世应为否")
        if (birth and birth > date.today().isoformat()) or (death and death > date.today().isoformat()):
            raise ValueError("出生或逝世日期不能晚于今天")
        gender = _choice(row, "性别", GENDERS, "未知")
        self.people[code] = {
            "personId": code, "name": row["姓名"], "gender": gender, "birth_date": birth, "death_date": death,
            "is_alive": alive, **{key: row[column] for column, key in PERSON_TEXT.items() if column in row},
        }
        if any(key in row for key in ("父亲编号", "母亲编号", "配偶编号", "排行", "亲子类型")):
            self.fast_links.append((location, code, row))
        return " · ".join(filter(None, [code, row["姓名"], row.get("性别"), birth, row.get("职业"), row.get("居住地")]))

    def _family(self, location: str, row: dict) -> str:
        """只新增明确编号的家庭，既有家庭通过成员表引用。"""
        code = _code(row, "家庭编号")
        if code in self.existing_units or code in self.households:
            raise ValueError(f"家庭编号 {code} 已存在，不会覆盖")
        begin, end = _dates(row, "开始日期", "结束日期")
        self.households[code] = Household(location, {
            "familyUnitId": code, "family_type": _choice(row, "家庭类型", FAMILY_TYPES),
            "start_date": begin, "end_date": end, "display_order": _order(row, "显示顺序"),
        })
        return f"{code} · {row['家庭类型']}"

    def _lookup(self, code: str) -> tuple:
        """只按稳定编号查找，既有家人可被新记录引用，同名不会自动合并。"""
        if code in self.people:
            person = self.people[code]
            return person["name"], person["gender"], person["birth_date"]
        if code not in self.known:
            raise ValueError(f"找不到人物编号 {code}")
        self.referenced.add(code)
        return self.known[code]

    def _member(self, location: str, row: dict) -> str:
        """合并同一家庭的家长与子女，阻止覆盖或把本人登记成自己的父母。"""
        code = _code(row, "人物编号")
        name, _, _ = self._lookup(code)
        unit_id = _code(row, "家庭编号")
        if unit_id not in self.households:
            if unit_id not in self.existing_units:
                raise ValueError(f"找不到家庭编号 {unit_id}")
            unit = self.db.get(FamilyUnit, unit_id)
            family = Household(location, {"family_type": unit.family_type})
            family.parents = {member.person_id: member.properties.get("displayOrder", 0)
                              for member in self.db.scalars(select(FamilyPartner).where(FamilyPartner.family_unit_id == unit_id))}
            family.children = {member.child_id: member.properties
                               for member in self.db.scalars(select(FamilyChild).where(FamilyChild.family_unit_id == unit_id))}
            family.existing = set(family.parents) | set(family.children)
            self.referenced.update(family.existing)
            self.households[unit_id] = family
        family = self.households[unit_id]
        if code in family.parents or code in family.children:
            raise ValueError(f"{name} 已在家庭 {unit_id} 中，不能重复登记或兼任家长与子女")
        order = _order(row, "顺序")
        if row.get("身份") == "家长":
            if "亲子类型" in row or "可信度" in row:
                raise ValueError("家长行不填写亲子类型或可信度，请填在子女行")
            family.parents[code] = order
        elif row.get("身份") == "子女":
            family.children[code] = {"birthOrder": order, "relationKind": _choice(row, "亲子类型", KINDS, "生育"),
                                     "certainty": _certainty(row)}
        else:
            raise ValueError("身份请填写家长或子女")
        return f"{unit_id} · {row['身份']} · {name}（{code}）"

    def _fact(self, location: str, row: dict) -> str:
        """解析独立的亲子或无向配偶事实，不默默更新已有事实。"""
        source, target = _code(row, "人物编号"), _code(row, "对方编号")
        left, _, _ = self._lookup(source)
        right, _, _ = self._lookup(target)
        role = _choice(row, "关系", ROLES)
        if source == target:
            raise ValueError("亲缘关系两端不能是同一人")
        if role == "spouse":
            if "亲子类型" in row or "可信度" in row:
                raise ValueError("配偶关系无需填写亲子类型或可信度")
            key = tuple(sorted((source, target)))
            attributes = {"displayOrder": _order(row, "显示顺序")}
        else:
            kind = _choice(row, "亲子类型", KINDS, "生育")
            key = (source, target, kind)
            attributes = {"side": role, "relationKind": kind, "certainty": _certainty(row)}
        if key in self.existing_parentage or key in self.existing_spouses or key in self.facts:
            raise ValueError(f"{left} 和 {right} 的该类关系已存在")
        self.facts[key] = attributes
        return f"{left}（{source}）是 {right}（{target}）的{row['关系']}"

    # --- 人物表快捷录入 --- #

    def _link_people(self) -> None:
        """按明确的家长组合组建家庭。共同育儿不会自动变成婚姻。"""
        pairs = {}
        children = []
        for location, code, row in self.fast_links:
            try:
                for spouse in row.get("配偶编号", "").split("、") if "配偶编号" in row else []:
                    spouse = spouse.strip()
                    self._lookup(spouse)
                    if spouse == code:
                        raise ValueError("不能把本人登记为配偶")
                    pairs[tuple(sorted((code, spouse)))] = location
                parents = []
                for column, conflict in (("父亲编号", "F"), ("母亲编号", "M")):
                    if column not in row:
                        continue
                    parent = _code(row, column)
                    name, gender, _ = self._lookup(parent)
                    if parent == code or parent in parents:
                        raise ValueError("父亲、母亲和子女编号不可重复")
                    if gender == conflict:
                        raise ValueError(f"{column}与 {name} 的已录性别冲突")
                    parents.append(parent)
                    # 未录性别仍保留明确填写的父亲或母亲事实。
                    if gender == "U":
                        self._fact(location, {"人物编号": parent, "对方编号": code, "关系": column[:2],
                                              "亲子类型": row.get("亲子类型", "生育")})
                if parents:
                    children.append((location, tuple(sorted(parents)), code, {
                        "birthOrder": _order(row, "排行"), "relationKind": _choice(row, "亲子类型", KINDS, "生育"),
                        "certainty": 1.0,
                    }))
                elif "排行" in row or "亲子类型" in row:
                    raise ValueError("请先填写父亲或母亲编号，再填写排行或亲子类型")
            except ValueError as exc:
                self.errors.append(f"{location} · {exc}")

        grouped = {}
        for members, location in pairs.items():
            grouped[members] = Household(location, {"family_type": "marriage"})
        for location, members, code, link in children:
            if members not in grouped:
                kind = "single_parent" if len(members) == 1 else "unknown_parent"
                grouped[members] = Household(location, {"family_type": kind})
            grouped[members].children[code] = link
        occupied = {tuple(sorted(family.parents)) for family in self.households.values()}
        for members, family in grouped.items():
            # 同一组快捷家长有可重复的家庭编号，后续文件不能意外建立第二个相同家庭。
            unit_id = "sheet-" + uuid5(NAMESPACE_URL, "family/" + "/".join(members)).hex
            if members in occupied or unit_id in self.households or unit_id in self.existing_units:
                self.errors.append(f"{family.location} · 已有同组家庭，请改用家庭成员表指定家庭编号")
                continue
            family.attributes["familyUnitId"] = unit_id
            family.parents = {code: index for index, code in enumerate(members, 1)}
            self.households[unit_id] = family
            names = "、".join(self._lookup(code)[0] for code in members)
            relation = "婚姻" if members in pairs else "家长"
            self.preview.append({"location": "自动归组", "description": f"{relation} · {names} · {len(family.children)} 位子女"})

    def _validate_families(self) -> None:
        """校验家庭语义、人物编号空间以及新增亲子边是否形成回路。"""
        additions = {key for key in self.facts if len(key) == 3}
        relation_count = 0
        for unit_id, household in self.households.items():
            parents = household.parents
            relation_count += len(parents) * len(household.children)
            if relation_count > 30000:
                self.errors.append("本次派生的亲子关系超过 30000 条，请分批导入")
                return
            if len(parents) > 2 and household.attributes["family_type"] in {"marriage", "partner"}:
                self.errors.append(f"{household.location} · 多段伴侣关系请分别建家庭，避免自动生成两两配偶关系")
            if household.attributes["family_type"] == "single_parent" and len(parents) > 1:
                self.errors.append(f"{household.location} · 单亲家庭只能有一位家长")
            if "family:" + unit_id in self.people or "family:" + unit_id in self.known:
                self.errors.append(f"{household.location} · 家庭编号与人物图谱编号冲突")
            for parent in parents:
                for child, attributes in household.children.items():
                    if parent not in household.existing or child not in household.existing:
                        additions.add((parent, child, attributes.get("relationKind", "biological")))
        for code in self.people:
            if code.startswith("family:") and code[7:] in self.existing_units:
                self.errors.append(f"人物编号 {code} 与现有家庭冲突")
        outgoing = defaultdict(set)
        for parent, child, _ in self.existing_parentage:
            outgoing[parent].add(child)
        for parent, child, kind in sorted(additions):
            origin = self._lookup(parent)
            target = self._lookup(child)
            if kind == "biological" and origin[2] and target[2] and origin[2] >= target[2]:
                self.errors.append(f"{parent} 与 {child} · 生父母的出生日期必须在子女之前")
            # 只检查新增边闭合的回路，旧资料中的独立异常由原诊断面板处理。
            visited = set()
            stack = [child]
            while stack:
                current = stack.pop()
                if current == parent:
                    self.errors.append(f"亲子循环 · {origin[0]}（{parent}）和 {target[0]}（{child}）互为祖先")
                    break
                if current not in visited:
                    visited.add(current)
                    stack.extend(outgoing[current] - visited)
            outgoing[parent].add(child)

    # --- 预览与提交 --- #

    def report(self) -> dict:
        """返回可确认的清单和有限错误样本，明确完整行数。"""
        counts = {
            "people": len(self.people),
            "families": len(set(self.households) - self.existing_units),
            "members": sum(len(item.parents) + len(item.children) - len(item.existing) for item in self.households.values()),
            "relations": len(self.facts),
        }
        return {
            "counts": counts, "preview": self.preview[:100], "total": len(self.preview),
            "errors": self.errors[:100], "error_count": len(self.errors),
            "warnings": self.warnings[:100], "warning_count": len(self.warnings),
            "revision": self.revision,
        }

    def apply(self) -> None:
        """在请求事务内新增人物和家庭，再写入独立事实；任一约束失败时整批回滚。"""
        if self.errors:
            raise ValueError("资料未通过检查，未写入任何记录")
        repository = PersonRepository(self.db)
        with self.db.begin_nested():
            repository.insert_people(list(self.people.values()))
            repository.insert_families([household.attributes for unit_id, household in self.households.items()
                                        if unit_id not in self.existing_units])
            repository.insert_family_members({
                unit_id: (
                    {code: order for code, order in household.parents.items() if code not in household.existing},
                    {code: link for code, link in household.children.items() if code not in household.existing},
                ) for unit_id, household in self.households.items()
            })
            for key, attributes in self.facts.items():
                if len(key) == 2:
                    repository.add_spouse_relation(*key, attributes)
                else:
                    repository.add_parent_child_relation(key[0], key[1], attributes)
