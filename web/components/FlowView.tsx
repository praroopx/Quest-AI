"use client";

import { Background, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import type { WorkflowDefinition } from "@/lib/types";

const MAIN_FIELD: Record<string, string> = {
  webhook: "provider", schedule: "cron", ai: "prompt", http: "url",
  email: "to", slack: "text", filter: "left",
};

function label(step: WorkflowDefinition["steps"][number], i: number) {
  const main = String(step[MAIN_FIELD[step.type]] ?? "");
  return (
    <div className="text-left">
      <div className="text-[10px] uppercase tracking-wide opacity-60">{i === 0 ? "Trigger" : `Step ${i}`}</div>
      <div className="font-semibold">{step.type}</div>
      <div className="truncate text-xs opacity-70" title={main}>{main}</div>
    </div>
  );
}

export function FlowView({
  definition, selected, onSelect,
}: { definition: WorkflowDefinition; selected?: number; onSelect?: (index: number) => void }) {
  const nodes: Node[] = definition.steps.map((step, i) => ({
    id: String(i),
    position: { x: i * 220, y: 0 },
    data: { label: label(step, i) },
    style: { width: 180, borderWidth: selected === i ? 2 : 1 },
  }));
  const edges: Edge[] = definition.steps.slice(1).map((_, i) => ({
    id: `${i}-${i + 1}`, source: String(i), target: String(i + 1),
  }));
  return (
    <div className="h-48 w-full rounded-lg border">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodesDraggable={false}
        nodesConnectable={false}
        fitView
        onNodeClick={(_, node) => onSelect?.(Number(node.id))}
        proOptions={{ hideAttribution: true }}
      >
        <Background />
      </ReactFlow>
    </div>
  );
}
