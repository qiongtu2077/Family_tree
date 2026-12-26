"""读取 UTF-8 GEDCOM 5.5.1 / 7.0 的人物及家庭子集，转为统一导入行。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import re

from .archive_sheets import COLUMNS, MAX_BYTES, MAX_ROWS

MONTHS = {name: number for number, name in enumerate(
    "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), start=1
)}
LINE = re.compile(r"(\d{1,2}) (?:(@[^@\s]+@) )?([A-Z_][A-Z_0-9]*)(?: (.*))?")


# --- 记录结构与边界 --- #


@dataclass
class Record:
    """保存原始行号、标记和值，重复的同级结构按原顺序保留。"""

    number: int
    tag: str
    value: str
    reference: str = ""
    children: list[Record] = field(default_factory=list)

    def all(self, tag: str) -> list[Record]:
        """读取当前层的全部指定标记，不越级采集其他事件的字段。"""
        return [child for child in self.children if child.tag == tag]

    def text(self, *path: str) -> str:
        """沿明确的结构路径读取首选值。"""
        current = self
        for tag in path:
            matches = current.all(tag)
            if not matches:
                return ""
            current = matches[0]
        return current.value.strip()


def _parse_records(content: bytes) -> tuple[list[Record], str]:
    """检查文本编码、文件头尾与层级；禁止将标为受限的记录带入普通名册。"""
    if not content or len(content) > MAX_BYTES:
        raise ValueError("请上传非空且不超过 5 MiB 的文件")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("请从原族谱软件导出 UTF-8 编码的 GEDCOM 文件") from exc
    stack = []
    roots = []
    identifiers = set()
    for number, line in enumerate(text.splitlines(), 1):
        if number > 100000 or len(line) > 32767 or "\x00" in line:
            raise ValueError(f"GEDCOM 第 {number} 行超出限制或含有非法字符")
        match = LINE.fullmatch(line)
        if not match:
            raise ValueError(f"GEDCOM 第 {number} 行格式不正确")
        level, xref, tag, payload = match.groups()
        level = int(level)
        if level > len(stack) or level > 24:
            raise ValueError(f"GEDCOM 第 {number} 行层级不正确")
        if tag == "RESN":
            raise ValueError(f"GEDCOM 第 {number} 行含访问限制，请在原软件中排除受限记录后导出")
        if xref:
            if xref in identifiers or level != 0 or xref == "@VOID@":
                raise ValueError(f"GEDCOM 第 {number} 行的记录编号重复或不合法")
            identifiers.add(xref)
        record = Record(number, tag, payload or "", xref or "")
        stack = stack[:level]
        if level == 0:
            roots.append(record)
        elif tag in {"CONT", "CONC"}:
            stack[-1].value += ("\n" if tag == "CONT" else "") + record.value
        else:
            stack[-1].children.append(record)
        stack.append(record)
    if len(roots) < 3 or roots[0].tag != "HEAD" or roots[-1].tag != "TRLR":
        raise ValueError("GEDCOM 缺少完整的 HEAD 文件头或 TRLR 文件尾")
    version = roots[0].text("GEDC", "VERS")
    if not re.fullmatch(r"5\.5\.1|7\.0(?:\.\d+)?", version):
        raise ValueError("仅支持 GEDCOM 5.5.1 或 7.0 的基础资料")
    if version == "5.5.1" and roots[0].text("CHAR") not in {"UTF-8", "ASCII"}:
        raise ValueError("GEDCOM 5.5.1 请使用 UTF-8 或 ASCII 字符集导出")
    return roots[1:-1], version


def _record_id(record: Record) -> str:
    """以文件内显式编号建立可重现且与普通人物编号隔离的引用。"""
    if not record.reference:
        raise ValueError(f"GEDCOM 第 {record.number} 行缺少记录编号")
    return "ged:" + record.reference[1:-1]


def _exact_date(value: str) -> str:
    """仅转换有完整日月年的公历日期，年份或范围不补造月份和日期。"""
    match = re.fullmatch(r"(?:GREGORIAN )?(\d{1,2}) ([A-Z]{3}) (\d{4})", value)
    if not match or match[2] not in MONTHS:
        return ""
    try:
        return date(int(match[3]), MONTHS[match[2]], int(match[1])).isoformat()
    except ValueError as exc:
        raise ValueError(f"GEDCOM 日期无效 · {value}") from exc


# --- 人物、家庭和证据 --- #


def _person(record: Record, warnings: list[str]) -> dict:
    """保留首选姓名、性别、职业、住地、内联笔记和日期，原文日期不丢失。"""
    code = _record_id(record)
    name = record.text("NAME").replace("/", "").strip()
    if not name:
        raise ValueError(f"GEDCOM 第 {record.number} 行的 {code} 缺少 NAME 姓名")
    sex = record.text("SEX")
    result = {
        "人物编号": code, "姓名": name, "性别": {"M": "男", "F": "女"}.get(sex, "未知"),
        "职业": record.text("OCCU"), "居住地": record.text("RESI", "PLAC"),
        "在世": "否" if record.all("DEAT") else "是",
    }
    notes = [note.value.replace("@@", "@") for note in record.all("NOTE") if not re.fullmatch(r"@[^@]+@", note.value)]
    for event, field_name in (("BIRT", "出生日期"), ("DEAT", "逝世日期")):
        value = record.text(event, "DATE")
        if not value:
            continue
        exact = _exact_date(value)
        if exact:
            result[field_name] = exact
        else:
            warnings.append(f"{code} · {field_name}不是完整公历日期，已把原文写入生平")
            notes.append(f"{field_name}原文 {value}")
    result["生平"] = "\n".join(notes)
    if any(len(value) > 32767 for value in result.values()):
        raise ValueError(f"GEDCOM 第 {record.number} 行的资料过长，请拆分后导入")
    return {field_name: value for field_name, value in result.items() if value}


def _child_kind(link: Record, version: str) -> str:
    """按 PEDI 的版本含义处理。7.0 的 BIRTH 不能单独证明生物学亲子关系。"""
    pedigree = link.text("PEDI").upper()
    if link.text("STAT").upper() in {"CHALLENGED", "DISPROVEN"}:
        raise ValueError(f"GEDCOM 第 {link.number} 行的亲子关系有争议或已否定，请在原软件核对")
    if pedigree == "ADOPTED":
        return "收养"
    if version == "5.5.1" and pedigree == "BIRTH":
        return "生育"
    return "未知"


def read_gedcom(content: bytes, warnings: list[str]) -> dict:
    """核对双向人物家庭引用并生成与表格相同的四类行，不解析附件或外部资源。"""
    records, version = _parse_records(content)
    tables = {name: [] for name in COLUMNS}
    people = {row.reference: row for row in records if row.tag == "INDI"}
    families = {row.reference: row for row in records if row.tag == "FAM"}
    if not people or len(people) + len(families) > MAX_ROWS:
        raise ValueError(f"GEDCOM 需要包含人物，人数和家庭数合计不超过 {MAX_ROWS}")
    warnings.append(f"GEDCOM {version} · 只读取人物、家庭和常用资料，不包含媒体、来源、共享笔记和自定义标签")
    if any(not person.all("DEAT") for person in people.values()):
        warnings.append("没有逝世记录的人物按当前系统默认值标为在世，导入后请核对")
    pointers = {}
    for person in people.values():
        tables["人物"].append((person.number, _person(person, warnings)))
        for link in person.children:
            if link.tag not in {"FAMC", "FAMS"}:
                continue
            key = (link.value, person.reference, link.tag)
            if key in pointers:
                raise ValueError(f"GEDCOM 第 {link.number} 行重复引用同一家庭")
            pointers[key] = link

    unknown = 0
    for family in families.values():
        code = _record_id(family)
        parents = family.all("HUSB") + family.all("WIFE")
        if len(family.all("HUSB")) > 1 or len(family.all("WIFE")) > 1:
            raise ValueError(f"GEDCOM 第 {family.number} 行有重复的家庭成员角色")
        # HUSB / WIFE 只标识成员，不用它推断性别或婚姻。只有明确的婚姻事件才建立配偶。
        married = bool(family.all("MARR") and len(parents) == 2)
        family_type = "婚姻" if married else "单亲" if len(parents) == 1 else "未知父母"
        attributes = {"家庭编号": code, "家庭类型": family_type}
        if len(parents) == 2 and not married:
            warnings.append(f"{code} · 未记录婚姻事件，保留家庭成员，不推断配偶")
        for event, field_name in (("MARR", "开始日期"), ("DIV", "结束日期")):
            value = family.text(event, "DATE")
            if not value:
                continue
            exact = _exact_date(value)
            if exact:
                attributes[field_name] = exact
            else:
                warnings.append(f"{code} · 不完整的{field_name}未导入，请手动核对")
        tables["家庭"].append((family.number, attributes))
        for role, members in (("家长", parents), ("子女", family.all("CHIL"))):
            for index, member in enumerate(members, 1):
                if member.value == "@VOID@" and role == "子女":
                    warnings.append(f"{code} · 第 {index} 位子女为占位符，保留排行，不创建人物")
                    continue
                key = (family.reference, member.value, "FAMC" if role == "子女" else "FAMS")
                link = pointers.pop(key, None)
                if not link or member.value not in people:
                    raise ValueError(f"GEDCOM 第 {member.number} 行无法核对人物和家庭的双向引用")
                row = {"家庭编号": code, "人物编号": _record_id(people[member.value]), "身份": role, "顺序": str(index)}
                if role == "子女":
                    row["亲子类型"] = _child_kind(link, version)
                    unknown += int(row["亲子类型"] == "未知")
                tables["家庭成员"].append((member.number, row))
    if pointers:
        link = next(iter(pointers.values()))
        raise ValueError(f"GEDCOM 第 {link.number} 行指向的家庭缺失对应成员，请先核对")
    if sum(len(rows) for rows in tables.values()) > MAX_ROWS:
        raise ValueError(f"GEDCOM 记录合计超过 {MAX_ROWS} 行，请按家族分批导入")
    if unknown:
        warnings.append(f"{unknown} 条子女记录未能确认生养类型，将按未知关系保存，不进入父系主干")
    return tables
