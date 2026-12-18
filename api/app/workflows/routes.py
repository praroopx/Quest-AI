import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import User, Workflow, WorkflowVersion
from app.workflows.generator import (
    GenerationFailed,
    ProviderUnavailable,
    UnsupportedRequest,
    generate_workflow,
    get_llm_client,
)
from app.workflows.hashing import step_hashes
from app.workflows.schema import WorkflowDefinition, validate_workflow

router = APIRouter(prefix="/workflows", tags=["workflows"])


class WorkflowIn(BaseModel):
    definition: WorkflowDefinition


def _check(defn: WorkflowDefinition) -> None:
    if errors := validate_workflow(defn):
        raise HTTPException(422, errors)


def _own(db: Session, wid: uuid.UUID, user: User) -> Workflow:
    # 404 (not 403) for other users' workflows, so ids don't leak.
    wf = db.scalar(select(Workflow).where(Workflow.id == wid, Workflow.user_id == user.id))
    if wf is None:
        raise HTTPException(404, "Workflow not found")
    return wf


def _save_version(db: Session, wf: Workflow, defn: WorkflowDefinition) -> dict:
    db.add(WorkflowVersion(
        workflow_id=wf.id,
        version=wf.current_version,
        definition=defn.model_dump(),
        step_hashes=step_hashes(defn),
    ))
    db.commit()
    return {"id": str(wf.id), "name": wf.name, "version": wf.current_version,
            "definition": defn.model_dump()}


@router.post("", status_code=201)
def create(body: WorkflowIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _check(body.definition)
    wf = Workflow(user_id=user.id, name=body.definition.name, current_version=1)
    db.add(wf)
    db.flush()
    return _save_version(db, wf, body.definition)


class GenerateIn(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)


@router.post("/generate")
def generate(body: GenerateIn, user: User = Depends(get_current_user), client=Depends(get_llm_client)):
    """Returns a draft definition; nothing is saved until the user POSTs it to /workflows."""
    try:
        return {"definition": generate_workflow(body.prompt, client).model_dump()}
    except UnsupportedRequest as e:
        raise HTTPException(422, e.reason)
    except GenerationFailed as e:
        raise HTTPException(502, e.errors)
    except ProviderUnavailable as e:
        raise HTTPException(502, f"AI provider unavailable ({e}). Try again in a minute.")


@router.get("")
def list_workflows(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Workflow).where(Workflow.user_id == user.id).order_by(Workflow.updated_at.desc())
    )
    return [{"id": str(w.id), "name": w.name, "version": w.current_version,
             "updated_at": w.updated_at.isoformat()} for w in rows]


@router.get("/{wid}")
def get_workflow(wid: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wf = _own(db, wid, user)
    v = db.scalar(select(WorkflowVersion).where(
        WorkflowVersion.workflow_id == wf.id, WorkflowVersion.version == wf.current_version))
    return {"id": str(wf.id), "name": wf.name, "version": wf.current_version, "definition": v.definition}


@router.put("/{wid}")
def update(wid: uuid.UUID, body: WorkflowIn, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    wf = _own(db, wid, user)
    _check(body.definition)
    wf.name = body.definition.name
    wf.current_version += 1
    return _save_version(db, wf, body.definition)


@router.delete("/{wid}", status_code=204)
def delete(wid: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, wid, user))
    db.commit()
    return Response(status_code=204)
