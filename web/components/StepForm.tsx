"use client";

import type { Step } from "@/lib/types";

/** Edits a step's text fields. Non-text fields (e.g. headers) are shown read-only. */
export function StepForm({ step, onChange }: { step: Step; onChange: (step: Step) => void }) {
  return (
    <div className="space-y-3">
      <div className="text-sm font-semibold">{step.type}</div>
      {Object.entries(step).filter(([k]) => k !== "type").map(([key, value]) => (
        <label key={key} className="block text-sm">
          <span className="mb-1 block opacity-70">{key}</span>
          {typeof value === "string" || value === null ? (
            <textarea
              className="w-full rounded border p-2 font-mono text-xs"
              rows={key === "prompt" || key === "body" || key === "text" ? 4 : 1}
              value={value ?? ""}
              onChange={(e) => onChange({ ...step, [key]: e.target.value || null })}
            />
          ) : (
            <pre className="rounded border p-2 text-xs opacity-70">{JSON.stringify(value)}</pre>
          )}
        </label>
      ))}
    </div>
  );
}
