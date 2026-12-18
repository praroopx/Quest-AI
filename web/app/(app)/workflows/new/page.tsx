"use client";

import { useState, useTransition } from "react";

import { FlowView } from "@/components/FlowView";
import type { WorkflowDefinition } from "@/lib/types";

import { createAction, generateAction } from "../actions";

export default function NewWorkflowPage() {
  const [prompt, setPrompt] = useState("");
  const [definition, setDefinition] = useState<WorkflowDefinition | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const run = (fn: () => Promise<{ definition?: WorkflowDefinition; error?: string }>) =>
    start(async () => {
      setError(null);
      const r = await fn();
      if (r.error) setError(r.error);
      if (r.definition) setDefinition(r.definition);
    });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">New workflow</h1>
      <textarea
        className="w-full rounded-lg border p-3"
        rows={3}
        maxLength={2000}
        placeholder="When a GitHub issue is opened, rate its severity with AI and post the high ones to Slack"
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
      />
      <button
        className="rounded bg-foreground px-4 py-2 text-background disabled:opacity-50"
        disabled={pending || !prompt.trim()}
        onClick={() => run(() => generateAction(prompt))}
      >
        {pending ? "Working…" : "Generate"}
      </button>
      {error && <p className="whitespace-pre-line text-sm text-red-600">{error}</p>}
      {definition && (
        <div className="space-y-4">
          <h2 className="text-lg font-semibold">{definition.name}</h2>
          <FlowView definition={definition} />
          <button
            className="rounded border px-4 py-2 disabled:opacity-50"
            disabled={pending}
            onClick={() => run(() => createAction(definition))}
          >
            Save
          </button>
        </div>
      )}
    </div>
  );
}
