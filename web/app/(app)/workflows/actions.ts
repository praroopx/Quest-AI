"use server";

import { redirect } from "next/navigation";

import { apiFetch, errorMessage } from "@/lib/api";
import type { WorkflowDefinition } from "@/lib/types";

type Result = { definition?: WorkflowDefinition; error?: string };

export async function generateAction(prompt: string): Promise<Result> {
  const res = await apiFetch("/workflows/generate", { method: "POST", body: JSON.stringify({ prompt }) });
  if (!res.ok) return { error: await errorMessage(res) };
  return { definition: (await res.json()).definition };
}

export async function createAction(definition: WorkflowDefinition): Promise<Result> {
  const res = await apiFetch("/workflows", { method: "POST", body: JSON.stringify({ definition }) });
  if (!res.ok) return { error: await errorMessage(res) };
  redirect(`/workflows/${(await res.json()).id}`);
}

export async function updateAction(id: string, definition: WorkflowDefinition): Promise<Result & { version?: number }> {
  const res = await apiFetch(`/workflows/${id}`, { method: "PUT", body: JSON.stringify({ definition }) });
  if (!res.ok) return { error: await errorMessage(res) };
  const body = await res.json();
  return { definition: body.definition, version: body.version };
}
