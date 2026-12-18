from app.workflows.hashing import step_hashes
from app.workflows.schema import WorkflowDefinition


def test_hashes_stable_and_per_step():
    a = WorkflowDefinition(name="a", steps=[{"type": "webhook"}, {"type": "ai", "prompt": "x"}])
    b = WorkflowDefinition(name="b", steps=[{"type": "webhook"}, {"type": "ai", "prompt": "y"}])
    ha, hb = step_hashes(a), step_hashes(b)
    assert len(ha) == 2 and ha[0] == hb[0] and ha[1] != hb[1]
    assert step_hashes(a) == ha
