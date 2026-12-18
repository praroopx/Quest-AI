import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Workflow, WorkflowVersion


def test_version_unique(db, user):
    w = Workflow(user_id=user.id, name="w", current_version=1)
    db.add(w)
    db.flush()
    db.add(WorkflowVersion(workflow_id=w.id, version=1, definition={}, step_hashes=[]))
    db.add(WorkflowVersion(workflow_id=w.id, version=1, definition={}, step_hashes=[]))
    with pytest.raises(IntegrityError):
        db.flush()
