"""族谱工作簿的公开列定义、文件读取、模板和文本资料导出。"""
from __future__ import annotations

import csv
from datetime import datetime
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from openpyxl import Workbook, load_workbook
from openpyxl.cell import Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..graph_models import FamilyChild, FamilyPartner, FamilyUnit, GenealogyPerson, ParentChild, Spouse

# --- 同一份列契约用于读取、模板和回读导出文件 --- #

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10000
COLUMNS = {
    "人物": ("人物编号", "姓名", "性别", "出生日期", "逝世日期", "在世", "父亲编号", "母亲编号", "配偶编号",
           "排行", "亲子类型", "职业", "居住地", "名言", "成就", "生平"),
    "家庭": ("家庭编号", "家庭类型", "开始日期", "结束日期", "显示顺序"),
    "家庭成员": ("家庭编号", "人物编号", "身份", "亲子类型", "顺序", "可信度"),
    "独立关系": ("人物编号", "关系", "对方编号", "亲子类型", "可信度", "显示顺序"),
}
REQUIRED_COLUMNS = {"人物": 2, "家庭": 2, "家庭成员": 3, "独立关系": 3}
GENDERS = {"男": "M", "女": "F", "未知": "U"}
FAMILY_TYPES = {"婚姻": "marriage", "伴侣": "partner", "单亲": "single_parent", "未知父母": "unknown_parent", "收养": "adoptive"}
KINDS = {"生育": "biological", "收养": "adoptive", "继亲": "step", "未知": "unknown"}
ROLES = {"父亲": "father", "母亲": "mother", "父母": "parent", "配偶": "spouse"}
OPTIONS = {
    "性别": GENDERS, "在世": ("是", "否"), "亲子类型": KINDS, "家庭类型": FAMILY_TYPES,
    "身份": ("家长", "子女"), "关系": ROLES,
}
PERSON_TEXT = {"职业": "occupation", "居住地": "address", "名言": "motto", "成就": "achievements", "生平": "biography"}


# --- 只读文件解析 --- #


def _excel_rows(sheet):
    """只接收字面值，拒绝公式和 Excel 错误值，保留日期与文本编号。"""
    if sheet.max_column and sheet.max_column > len(COLUMNS[sheet.title]):
        raise ValueError(f"{sheet.title}表多出了模板以外的列，请使用原始表头")
    if sheet.max_row and sheet.max_row > MAX_ROWS + 1:
        raise ValueError(f"{sheet.title}表超出 {MAX_ROWS} 行，请拆分文件")
    for row in sheet.iter_rows():
        values = []
        for cell in row:
            if cell.data_type in {"f", "e"}:
                raise ValueError(f"{sheet.title}表 {cell.coordinate} 包含公式或错误值，请粘贴为数值后导入")
            value = cell.value
            if isinstance(value, datetime):
                value = value.date()
            values.append("" if value is None else str(value).strip())
        yield values


def _read_rows(title: str, rows, result: dict) -> None:
    """校验必填列和未知列，记录工作表及实际行号以供错误定位。"""
    header = next(rows, [])
    while header and not header[-1]:
        header.pop()
    expected = COLUMNS[title]
    required = set(expected[:REQUIRED_COLUMNS[title]])
    if not required.issubset(header):
        raise ValueError(f"{title}表缺少列 {'、'.join(sorted(required - set(header)))}，请从模板第一行开始填写")
    if len(set(header)) != len(header) or "" in header:
        raise ValueError(f"{title}表的表头有重复或空白列")
    unknown = set(header) - set(expected)
    if unknown:
        raise ValueError(f"{title}表无法识别列 {'、'.join(sorted(unknown))[:150]}，请使用下载模板的表头")
    for number, values in enumerate(rows, start=2):
        if number > MAX_ROWS + 1:
            raise ValueError(f"单表最多 {MAX_ROWS} 行，请拆分后导入")
        if not any(values):
            continue
        if any(values[len(header):]):
            raise ValueError(f"{title}表第 {number} 行多出未命名的数据列")
        fields = {key: value for key, value in zip(header, values) if value}
        if any("\x00" in value or len(value) > 32767 for value in fields.values()):
            raise ValueError(f"{title}表第 {number} 行包含非法字符或过长的单元格")
        result[title].append((number, fields))


def read_archive(filename: str, content: bytes) -> dict:
    """按模板解析 UTF-8 CSV 或 XLSX；不保存上传文件，不执行公式或读取外部链接。"""
    if not content or len(content) > MAX_BYTES:
        raise ValueError("请上传非空且不超过 5 MiB 的文件")
    tables = {name: [] for name in COLUMNS}
    extension = Path(filename).suffix.lower()
    if extension == ".csv":
        try:
            rows = csv.reader(StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
            _read_rows("人物", ([value.strip() for value in row] for row in rows), tables)
        except UnicodeDecodeError as exc:
            raise ValueError("请将 CSV 另存为 UTF-8 编码") from exc
        except csv.Error as exc:
            raise ValueError("CSV 格式有误，请检查英文逗号、引号和单元格长度") from exc
    elif extension == ".xlsx":
        try:
            with ZipFile(BytesIO(content)) as archive:
                if len(archive.infolist()) > 200 or sum(item.file_size for item in archive.infolist()) > 32 * 1024 * 1024:
                    raise ValueError("工作簿解压后过大，请删除图片或拆分表格")
                if any(item.flag_bits & 1 or item.filename.endswith("vbaProject.bin") for item in archive.infolist()):
                    raise ValueError("不支持加密或含宏的工作簿")
            book = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
            try:
                for sheet in book.worksheets:
                    if sheet.title == "填写说明":
                        continue
                    if sheet.title not in COLUMNS:
                        raise ValueError(f"无法识别工作表「{sheet.title}」，请使用下载模板")
                    _read_rows(sheet.title, _excel_rows(sheet), tables)
            finally:
                book.close()
        except (BadZipFile, InvalidFileException, KeyError, ParseError, DefusedXmlException, OSError) as exc:
            raise ValueError("无法读取 Excel 文件，请下载模板后另存为 .xlsx") from exc
    else:
        raise ValueError("仅支持 .xlsx 工作簿或 UTF-8 .csv 人物表")
    total = sum(len(rows) for rows in tables.values())
    if not total or total > MAX_ROWS:
        raise ValueError(f"请填写 1 至 {MAX_ROWS} 行资料，超出时请分批导入")
    return tables


# --- 模板和资料导出 --- #


def _append_text(sheet, values) -> None:
    """将姓名、生平等原样保存为文本，避免 Excel 把以等号开头的资料解释成公式。"""
    # 直接构造文本格，写入时不反复扫描已导出的整张工作表。
    cells = []
    for value in values:
        if isinstance(value, str):
            cell = Cell(sheet, value=value)
            cell.data_type = "s"
            cells.append(cell)
        else:
            cells.append(value)
    sheet.append(cells)


def _write_records(book: Workbook, db: Session) -> None:
    """按编号导出档案、家庭、成员和独立事实。派生关系由同一家庭再次生成。"""
    genders = {value: key for key, value in GENDERS.items()}
    families = {value: key for key, value in FAMILY_TYPES.items()}
    kinds = {value: key for key, value in KINDS.items()}
    roles = {value: key for key, value in ROLES.items()}
    for person in db.scalars(select(GenealogyPerson).order_by(GenealogyPerson.person_id)):
        data = person.properties
        _append_text(book["人物"], [
            person.person_id, person.name, genders[person.gender], data.get("birthDate"), data.get("deathDate"),
            "是" if data.get("isAlive", True) else "否", None, None, None, None, None,
            *(data.get(key) for key in PERSON_TEXT.values()),
        ])
    for unit in db.scalars(select(FamilyUnit).order_by(FamilyUnit.family_unit_id)):
        data = unit.properties
        _append_text(book["家庭"], [unit.family_unit_id, families[unit.family_type], data.get("startDate"),
                                data.get("endDate"), data.get("displayOrder", 0)])
    for row in db.scalars(select(FamilyPartner).order_by(FamilyPartner.family_unit_id, FamilyPartner.person_id)):
        _append_text(book["家庭成员"], [row.family_unit_id, row.person_id, "家长", None, row.properties.get("displayOrder", 0)])
    for row in db.scalars(select(FamilyChild).order_by(FamilyChild.family_unit_id, FamilyChild.child_id)):
        _append_text(book["家庭成员"], [row.family_unit_id, row.child_id, "子女",
                                  kinds[row.properties.get("relationKind", "biological")],
                                  row.properties.get("birthOrder", 0), row.properties.get("certainty", 1)])
    for row in db.scalars(select(ParentChild).order_by(ParentChild.parent_id, ParentChild.child_id, ParentChild.relation_kind)):
        if row.properties.get("_explicit", True):
            _append_text(book["独立关系"], [row.parent_id, roles[row.properties.get("side", "parent")], row.child_id,
                                      kinds[row.relation_kind], row.properties.get("certainty", 1)])
    for row in db.scalars(select(Spouse).order_by(Spouse.person_a_id, Spouse.person_b_id)):
        if row.properties.get("_explicit", True):
            _append_text(book["独立关系"], [row.person_a_id, "配偶", row.person_b_id, None, None,
                                      row.properties.get("displayOrder", 0)])


def make_archive(db: Session | None = None) -> bytes:
    """生成带说明和下拉选项的 Excel，传入会话时附上当前族谱的结构化资料。"""
    book = Workbook()
    book.remove(book.active)
    for title, columns in COLUMNS.items():
        sheet = book.create_sheet(title)
        sheet.append(columns)
        sheet.freeze_panes = "B2"
        sheet.row_dimensions[1].height = 28
        for index, column in enumerate(columns, 1):
            letter = get_column_letter(index)
            dimension = sheet.column_dimensions[letter]
            dimension.width = 32 if "编号" in column or column in PERSON_TEXT else 17
            if "编号" in column or column.endswith("日期"):
                dimension.number_format = "@"
            cell = sheet.cell(1, index)
            cell.fill = PatternFill("solid", fgColor="175E52")
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if column in OPTIONS:
                validation = DataValidation(type="list", formula1='"' + ",".join(OPTIONS[column]) + '"', allow_blank=True)
                sheet.add_data_validation(validation)
                validation.add(f"{letter}2:{letter}{MAX_ROWS + 1}")
    if db is not None:
        _write_records(book, db)
    instructions = book.create_sheet("填写说明")
    instructions.column_dimensions["A"].width = 22
    instructions.column_dimensions["B"].width = 112
    for label, text in [
        ("族谱资料", "仅填写所需工作表，保留首行列名。示例只在本页，系统不会导入本页。"),
        ("人物", "每人一个唯一编号和姓名。编号可包含字母、数字、中文、点、冒号、短横线和下划线。请用文本格式保留前导零。"),
        ("快速录入", "人物表可填写父亲编号、母亲编号、配偶编号。多位配偶用顿号分隔。不同关系请使用不同编号，允许先写子女。"),
        ("示例 1", "人物编号 A01，姓名 林岩，性别 男，配偶编号 A02。"),
        ("示例 2", "人物编号 A02，姓名 孙梅，性别 女。配偶关系只需填写一方。"),
        ("示例 3", "人物编号 A03，姓名 林月，性别 女，父亲编号 A01，母亲编号 A02，排行 1，亲子类型 生育。"),
        ("日期与状态", "使用 YYYY-MM-DD。未填性别记为未知，未填在世时按逝世日期判断，无日期默认在世。"),
        ("家庭与家庭成员", "复杂家庭使用这两张表。每个家庭编号一行，家庭成员每人一行，身份选家长或子女。不要同时用快速录入重复建立同一家庭。"),
        ("身份", "家长也用于登记暂无子女的配偶。只有婚姻、伴侣两类家庭自动建立配偶关系。顺序表示家长显示顺序或子女排行。"),
        ("独立关系", "人物编号是对方的父亲、母亲、父母之一或配偶。只有独立记录需要另填，家庭已派生的亲子关系无需重复。"),
        ("亲子类型与可信度", "亲子类型可选生育、收养、继亲、未知，空白默认生育。可信度填 0 至 1 的小数，空白为 1。"),
        ("注意", "只新增，不按姓名合并或覆盖。可用已有成员的编号建立新家庭。导出不包括账号、头像或照片文件。"),
    ]:
        instructions.append([label, text])
        instructions.row_dimensions[instructions.max_row].height = 38
        instructions.cell(instructions.max_row, 1).font = Font(color="175E52", bold=True)
        instructions.cell(instructions.max_row, 2).alignment = Alignment(wrap_text=True, vertical="center")
    output = BytesIO()
    book.save(output)
    return output.getvalue()
