"""族谱工作簿、批量导入、图谱查询及跨表事务回归。"""
from datetime import date
from io import BytesIO

from openpyxl import load_workbook
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database import Base
from app.graph_models import FamilyUnit, GenealogyPerson, ParentChild, Spouse
from app.repositories.graph_repository import GraphRepository
from app.repositories.person_repository import PersonRepository
from app.services.archive_import import ArchiveImport
from app.services.archive_sheets import MAX_BYTES, make_archive, read_archive
from app.services.family_tree import get_close_relatives, get_parent_links


# --- 工作簿读写与字段约束 --- #


def _workbook(rows):
    """用下载的真实模板填入指定单元格，保留未填写工作表的表头。"""
    workbook = load_workbook(BytesIO(make_archive()))
    for name, entries in rows.items():
        sheet = workbook[name]
        for entry in entries:
            sheet.append([entry.get(cell.value) for cell in sheet[1]])
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def _csv(db, source):
    """模拟电子表格应用导出的含中文表头和 BOM 的 UTF-8 文件。"""
    return ArchiveImport(db, "成员.csv", source.encode("utf-8-sig"))


def test_template_and_literal_cells(repository_session):
    """允许前导零编号、Excel 日期和引号；导出文本不被求值为公式。"""
    content = _workbook({"人物": [{"人物编号": "001", "姓名": "禾", "出生日期": date(1991, 10, 1), "性别": "女"}]})
    plan = ArchiveImport(repository_session, "资料.xlsx", content)
    assert plan.report()["errors"] == []
    plan.apply()
    assert repository_session.get(GenealogyPerson, "001").properties["birthDate"] == "1991-10-01"
    record = _csv(repository_session, '人物编号,姓名,生平\nP2,田园,"=文本,非公式"\n')
    record.apply()
    exported = make_archive(repository_session)
    rows = read_archive("导出.xlsx", exported)
    assert rows["人物"][1][1]["生平"] == "=文本,非公式"


@pytest.mark.parametrize("filename,content,reason", [
    ("a.csv", b"", "非空"), pytest.param("a.csv", b"X" * (MAX_BYTES + 1), "5 MiB", id="oversize"),
    ("a.csv", b"\xff", "UTF-8"), ("a.xls", b"1", "仅支持"), ("a.xlsx", b"broken", "无法读取"),
    ("a.csv", "人物编号,姓名\n".encode(), "请填写"),
    ("a.csv", "人物编号,姓名,姓名\n".encode(), "重复"), ("a.csv", "姓名\n张\n".encode(), "缺少列"),
    ("a.csv", "人物编号,姓名,别的栏\n".encode(), "无法识别列"),
    ("a.csv", "人物编号,姓名\n001,张,李\n".encode(), "多出"),
])
def test_invalid_files_are_not_partially_read(filename, content, reason):
    """异常上传、缺失或重复列、超长记录必须给出可见原因。"""
    with pytest.raises(ValueError, match=reason):
        read_archive(filename, content)


def test_no_formulas():
    """公式不能充当人物资料。"""
    content = _workbook({"人物": [{"人物编号": "P", "姓名": "=1+2"}]})
    with pytest.raises(ValueError, match="公式"):
        read_archive("资料.xlsx", content)


@pytest.mark.parametrize("data,reason", [
    ("a,甲,男,1970-02-30", "有效日期"), ("a,甲,男,1970-01-02,1960-02-01", "不能早于"),
    ("a,甲,男,1970-01-02,2000-02-01,是", "在世应为否"), ("a,甲,男,2999-01-01", "晚于今天"),
    ("a,甲,男\nb,乙,女,,,,b", "不可重复"), ("a,甲,男\nb,乙,女,,,,x", "找不到人物"),
    ("a,甲,男\na,乙,女", "已存在"), ("a,,男", "姓名必填"), ("a,甲,错", "性别"),
    ("a,甲,男,,,,,,a", "本人"), ("a,甲,女\nb,乙,女,,,,a", "性别冲突"),
    ("a,甲,男,,,,b\nb,乙,男,,,,a", "亲子循环"),
    ("a,甲,男,2000-01-01\nb,乙,男,1980-01-01,,,a", "生父母"),
])
def test_invalid_rows_report_the_problem_and_block_the_batch(repository_session, data, reason):
    """错误不导致同批次内的正确人物提前落库。"""
    plan = _csv(repository_session, "人物编号,姓名,性别,出生日期,逝世日期,在世,父亲编号,母亲编号,配偶编号\n" + data)
    assert reason in str(plan.report()["errors"])
    with pytest.raises(ValueError, match="未通过"):
        plan.apply()
    assert repository_session.scalar(select(func.count()).select_from(GenealogyPerson)) == 0


# --- 关系、预览和重复导入 --- #


def test_quick_entry_round_trip_and_queries(repository_session):
    """子女先出现也能归组。两个配偶家庭分别展示，显式排行与姓名检索保持有效。"""
    content = ("人物编号,姓名,性别,出生日期,父亲编号,母亲编号,配偶编号,排行,亲子类型,职业,居住地\n"
               "P4,林芳,女,2002-05-04,P1,P2,,2,收养,教师,杭州\n"
               "P1,林岩,男,1970-06-05,,,P2、P3\nP2,孙梅,女,,,,P1\nP3,周敏,女\n"
               "P5,林芳,女,2000-10-11,P1,P2,,1,生育\n")
    plan = _csv(repository_session, content)
    assert not plan.errors
    assert len(plan.warnings) == 1
    assert plan.report()["counts"] == {"people": 5, "families": 2, "members": 6, "relations": 0}
    assert repository_session.get(GenealogyPerson, "P1") is None
    plan.apply()
    repository = GraphRepository(repository_session)
    context = repository.get_center_context("P1")
    assert len(context["available_spouses"]) == 2
    assert {person["personId"] for person in repository.get_mainline_graph("P1", 2, 2)["persons"]} == {"P1", "P2", "P3", "P4", "P5"}
    assert len(PersonRepository(repository_session).search_persons("lf")) == 2
    assert repository_session.get(ParentChild, ("P1", "P4", "adoptive"))
    assert repository_session.get(ParentChild, ("P1", "P4", "biological")) is None
    assert repository_session.get(Spouse, ("P2", "P3")) is None
    assert _csv(repository_session, content).errors
    _assert_export_reimports(repository_session, 5, 2, 4, 2)


def _assert_export_reimports(session, people, families, parentage, spouses):
    """把导出表复制到另一空库，核对真实人物、家庭和两类事实的数量。"""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as target:
        transfer = ArchiveImport(target, "资料.xlsx", make_archive(session))
        assert not transfer.errors, transfer.errors
        transfer.apply()
        for model, count in ((GenealogyPerson, people), (FamilyUnit, families), (ParentChild, parentage), (Spouse, spouses)):
            assert target.scalar(select(func.count()).select_from(model)) == count
    engine.dispose()


def test_full_workbook_preserves_families_and_independent_relations(repository_session):
    """家庭派生和独立事实分别保存，收养家庭不推断配偶，姓名首拼和近亲随写入更新。"""
    content = _workbook({
        "人物": [{"人物编号": code, "姓名": name, "性别": gender}
               for code, name, gender in [("01", "陈言", "男"), ("02", "孙墨", "女"), ("03", "陈星", "男"), ("04", "林泉", "女")]],
        "家庭": [{"家庭编号": "F1", "家庭类型": "收养", "开始日期": "2000-01-01"}],
        "家庭成员": [
            {"家庭编号": "F1", "人物编号": "01", "身份": "家长"},
            {"家庭编号": "F1", "人物编号": "02", "身份": "家长"},
            {"家庭编号": "F1", "人物编号": "03", "身份": "子女", "亲子类型": "收养", "顺序": 1, "可信度": .8},
        ],
        "独立关系": [
            {"人物编号": "01", "对方编号": "04", "关系": "配偶"},
            {"人物编号": "04", "对方编号": "03", "关系": "母亲", "亲子类型": "生育"},
        ],
    })
    plan = ArchiveImport(repository_session, "结构.xlsx", content)
    assert plan.errors == []
    plan.apply()
    repo = GraphRepository(repository_session)
    assert [item["person"]["personId"] for item in repo.get_center_context("01")["available_spouses"]] == ["04"]
    assert repo.get_inlaw_graph("01", "02", 3) is None
    assert repo.get_bridge_graph("01", "04", 3)["spouse_edges"]
    assert repository_session.get(ParentChild, ("01", "03", "adoptive")).properties["certainty"] == .8
    parents = get_parent_links(repository_session, ["03"])["03"]
    relatives = get_close_relatives(repository_session, "03", parents)
    assert {(r["id"], r["relation_kind"]) for r in relatives} == {("01", "adoptive"), ("02", "adoptive"), ("04", "biological")}
    _assert_export_reimports(repository_session, 4, 1, 3, 1)


def test_add_to_existing_family_without_overwriting_members(repository_session):
    """补录新成员时既有家长记录仍在，重复或身份冲突不会覆盖原资料。"""
    first = _csv(repository_session, "人物编号,姓名,配偶编号\na,甲,b\nb,乙")
    first.apply()
    family = next(iter(first.households))
    content = _workbook({
        "人物": [{"人物编号": "c", "姓名": "丙"}],
        "家庭成员": [{"家庭编号": family, "人物编号": "c", "身份": "子女", "顺序": 1}],
    })
    new = ArchiveImport(repository_session, "补充.xlsx", content)
    assert new.report()["counts"]["members"] == 1 and not new.errors
    new.apply()
    assert repository_session.get(ParentChild, ("b", "c", "biological"))
    conflict = _workbook({"家庭成员": [{"家庭编号": family, "人物编号": "a", "身份": "子女"}]})
    assert "不能重复" in str(ArchiveImport(repository_session, "冲突.xlsx", conflict).errors)


def test_cycle_through_stored_people_and_write_failure_rollback(repository_session, monkeypatch):
    """新关系不能闭合既有路径，模拟成员保存异常时回滚本批已创建的人物和家庭。"""
    repository = PersonRepository(repository_session)
    repository.create_person({"personId": "old1", "name": "长辈"})
    repository.create_person({"personId": "old2", "name": "晚辈"})
    repository.add_parent_child_relation("old1", "old2", {"side": "father"})
    cycle = _workbook({"独立关系": [{"人物编号": "old2", "对方编号": "old1", "关系": "父亲"}]})
    assert "亲子循环" in str(ArchiveImport(repository_session, "循环.xlsx", cycle).errors)
    plan = _csv(repository_session, "人物编号,姓名,父亲编号\nnew,新家人,old1")

    def fail(*args):
        """验证事务已经写入部分内容时仍会整体撤销。"""
        assert repository_session.get(GenealogyPerson, "new") is not None
        raise RuntimeError("成员写入失败")

    monkeypatch.setattr(PersonRepository, "insert_family_members", fail)
    with pytest.raises(RuntimeError, match="写入失败"):
        plan.apply()
    assert repository_session.get(GenealogyPerson, "new") is None
    assert repository_session.get(GenealogyPerson, "old1")
    assert repository_session.scalar(select(func.count()).select_from(FamilyUnit)) == 0


# --- GEDCOM 文件的明确子集 --- #


def _gedcom(version="7.0", pedigree="BIRTH"):
    """构建包含指针、已知婚姻、一名子女和原文日期的最小家系。"""
    return f"""0 HEAD
1 GEDC
2 VERS {version}
1 CHAR UTF-8
0 @I1@ INDI
1 NAME /汪/宁
1 SEX M
1 BIRT
2 DATE ABT 1960
1 OCCU 建筑师
1 NOTE 始修族谱
2 CONT 留有照片
1 FAMS @F1@
0 @I2@ INDI
1 NAME /孙/然
1 SEX F
1 FAMS @F1@
0 @I3@ INDI
1 NAME /汪/恬
1 SEX F
1 BIRT
2 DATE 7 MAY 1990
1 FAMC @F1@
2 PEDI {pedigree}
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 MARR
2 DATE 1 JAN 1987
1 CHIL @I3@
0 TRLR
"""


@pytest.mark.parametrize("version,pedi,expected", [
    ("7.0", "BIRTH", "unknown"), ("7.0.12", "ADOPTED", "adoptive"),
    ("5.5.1", "birth", "biological"), ("5.5.1", "foster", "unknown"),
])
def test_gedcom_supported_fields_and_ambiguous_parentage(repository_session, version, pedi, expected):
    """按版本保留亲子语义，文本日期不伪造月份和日期。"""
    plan = ArchiveImport(repository_session, "资料.ged", _gedcom(version, pedi).encode("utf-8-sig"))
    assert not plan.errors
    assert plan.report()["counts"] == {"people": 3, "families": 1, "members": 3, "relations": 0}
    assert ("生养类型" in str(plan.warnings)) == (expected == "unknown")
    plan.apply()
    father = repository_session.get(GenealogyPerson, "ged:I1")
    assert father.name == "汪宁" and "birthDate" not in father.properties
    assert "ABT 1960" in father.properties["biography"] and "始修族谱\n留有照片" in father.properties["biography"]
    assert repository_session.get(GenealogyPerson, "ged:I3").properties["birthDate"] == "1990-05-07"
    assert repository_session.get(ParentChild, ("ged:I1", "ged:I3", expected))
    assert repository_session.get(Spouse, ("ged:I1", "ged:I2"))
    _assert_export_reimports(repository_session, 3, 1, 2, 1)


@pytest.mark.parametrize("original,replacement,problem", [
    ("0 TRLR\n", "", "文件"), ("1 HUSB @I1@", "1 HUSB @I4@", "双向引用"),
    ("1 NAME /汪/宁", "1 RESN PRIVACY", "访问限制"), ("1 FAMS @F1@", "1 FAMS @F2@", "双向引用"),
    ("7 MAY 1990", "31 FEB 1990", "日期无效"), ("1 SEX M", "5 SEX M", "层级"),
    ("2 VERS 7.0", "2 VERS 4.0", "仅支持"), ("0 @I3@ INDI", "0 @I2@ INDI", "编号重复"),
    ("2 PEDI BIRTH", "2 PEDI BIRTH\n2 STAT DISPROVEN", "有争议"),
])
def test_gedcom_rejects_unresolved_or_restricted_records(repository_session, original, replacement, problem):
    """不接受未能核对的家系和带隐私限制的记录，不能半途导入。"""
    with pytest.raises(ValueError, match=problem):
        ArchiveImport(repository_session, "资料.ged", _gedcom().replace(original, replacement).encode())
    assert repository_session.get(GenealogyPerson, "ged:I1") is None
