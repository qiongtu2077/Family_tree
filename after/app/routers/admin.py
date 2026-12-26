"""统一 PostgreSQL 数据库初始化和族谱诊断入口。"""
import csv
from io import StringIO
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

from ..database import get_db
from ..graph_schemas import GraphIssue
from ..repositories.graph_repository import GraphRepository
from ..repositories.person_repository import PersonRepository
from ..services.graph_view_service import GraphViewService
from ..services.seed_service import SeedService
from ..services.archive_import import ArchiveImport
from ..services.archive_sheets import COLUMNS, MAX_BYTES, make_archive
from ..security import require_admin

router = APIRouter(prefix="/api/admin", tags=["管理员"], dependencies=[Depends(require_admin)])

# --- 初始化与诊断 --- #


@router.post("/init-database")
def init_database(session=Depends(get_db)):
    """初始化 PostgreSQL 族谱表及其约束。"""
    PersonRepository(session).ensure_constraints()
    return {"success": True, "message": "PostgreSQL 表和约束已初始化"}


@router.get("/graph-issues", response_model=list[GraphIssue])
def get_graph_issues(session=Depends(get_db)):
    """获取族谱关系异常诊断。"""
    return GraphViewService(GraphRepository(session)).get_graph_issues()


@router.post("/seed-demo-family")
def seed_demo_family(session=Depends(get_db)):
    """初始化示例族谱，保留非演示人物。"""
    result = SeedService(PersonRepository(session)).seed_demo_family()
    return {"success": True, "message": "示例族谱已初始化", "result": result}


# --- 族谱文件导入和导出 --- #


@router.get("/archive/{kind}")
def download_archive(kind: Literal["template", "people", "export"], session=Depends(get_db)):
    """下载空 Excel、带 BOM 的 CSV 表头，或本族谱结构化资料。"""
    if kind == "people":
        buffer = StringIO(newline="")
        csv.writer(buffer).writerow(COLUMNS["人物"])
        return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=people.csv"})
    return Response(
        make_archive(session if kind == "export" else None),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=family-{kind}.xlsx", "Cache-Control": "no-store"},
    )


def _read_plan(file: UploadFile, session) -> ArchiveImport:
    """从上传流有界读取，不持久保存用户原文件。"""
    try:
        return ArchiveImport(session, file.filename or "", file.file.read(MAX_BYTES + 1))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/archive/preview")
def preview_archive(file: UploadFile = File(...), session=Depends(get_db)):
    """仅预览文件，返回新增数量、摘要和逐行校验结果。"""
    return _read_plan(file, session).report()


@router.post("/archive/import", status_code=201)
def import_archive(file: UploadFile = File(...), revision: str = Form(...), session=Depends(get_db)):
    """确认后重新验证原文件，拒绝过期预览，统一事务内落库。"""
    plan = _read_plan(file, session)
    if plan.revision != revision or plan.errors:
        raise HTTPException(status_code=409, detail="文件或族谱资料已变化，请重新预览并核对错误")
    plan.apply()
    return {"counts": plan.report()["counts"], "first_person_id": next(iter(plan.people), None)}
