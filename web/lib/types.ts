export type Step = { type: string; [field: string]: unknown };
export type WorkflowDefinition = { name: string; steps: Step[] };
export type WorkflowSummary = { id: string; name: string; version: number; updated_at: string };
export type Workflow = { id: string; name: string; version: number; definition: WorkflowDefinition };
