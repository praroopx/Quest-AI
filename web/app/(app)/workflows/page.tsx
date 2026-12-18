import Link from "next/link";

import { apiFetch } from "@/lib/api";
import type { WorkflowSummary } from "@/lib/types";

export default async function WorkflowsPage() {
  const workflows: WorkflowSummary[] = await (await apiFetch("/workflows")).json();
  return (
    <div>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Your workflows</h1>
        <Link href="/workflows/new" className="rounded bg-foreground px-4 py-2 text-background">New</Link>
      </div>
      {workflows.length === 0 ? (
        <p className="opacity-70">No workflows yet. Describe your first one.</p>
      ) : (
        <ul className="divide-y rounded-lg border">
          {workflows.map((w) => (
            <li key={w.id}>
              <Link href={`/workflows/${w.id}`} className="flex justify-between px-4 py-3 hover:bg-black/5">
                <span>{w.name}</span>
                <span className="text-sm tabular-nums opacity-60">v{w.version}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
