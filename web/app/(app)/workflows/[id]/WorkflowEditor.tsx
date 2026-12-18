"use client";

import { useState, useTransition } from "react";

import { FlowView } from "@/components/FlowView";
import { StepForm } from "@/components/StepForm";
import type { Workflow } from "@/lib/types";

import { updateAction } from "../actions";

export function WorkflowEditor({ workflow }: { workflow: Workflow }) {
  const [definition, setDefinition] = useState(workflow.definition);
  const [version, setVersion] = useState(workflow.version);
  const [selected, setSelected] = useState(0);
  const [message, setMessage] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const save = () =>
    start(async () => {
      const r = await updateAction(workflow.id, definition);
      if (r.error) return setMessage(r.error);
      setVersion(r.version!);
      setMessage(`Saved as version ${r.version}`);
    });

  return (
    <div className="space-y-6">
      <div className="flex items-baseline justify-between">
        <h1 className="text-2xl font-semibold">{definition.name}</h1>
        <span className="text-sm tabular-nums opacity-60">v{version}</span>
      </div>
      <FlowView definition={definition} selected={selected} onSelect={setSelected} />
      <div className="max-w-xl rounded-lg border p-4">
        <StepForm
          step={definition.steps[selected]}
          onChange={(step) =>
            setDefinition({ ...definition, steps: definition.steps.map((s, i) => (i === selected ? step : s)) })
          }
        />
      </div>
      <button className="rounded bg-foreground px-4 py-2 text-background disabled:opacity-50" disabled={pending} onClick={save}>
        {pending ? "Saving…" : "Save"}
      </button>
      {message && <p className="whitespace-pre-line text-sm">{message}</p>}
    </div>
  );
}
