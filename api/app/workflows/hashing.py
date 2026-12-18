import hashlib
import json

from app.workflows.schema import WorkflowDefinition


def step_hashes(defn: WorkflowDefinition) -> list[str]:
    """One sha256 per step; replay compares these to tell whether earlier steps changed."""
    return [
        hashlib.sha256(
            json.dumps(step.model_dump(), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        for step in defn.steps
    ]
