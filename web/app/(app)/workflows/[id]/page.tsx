import { notFound } from "next/navigation";

import { apiFetch } from "@/lib/api";
import type { Workflow } from "@/lib/types";

import { WorkflowEditor } from "./WorkflowEditor";

export default async function WorkflowPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const res = await apiFetch(`/workflows/${id}`);
  if (res.status === 404 || res.status === 422) notFound();
  const workflow: Workflow = await res.json();
  return <WorkflowEditor workflow={workflow} />;
}
