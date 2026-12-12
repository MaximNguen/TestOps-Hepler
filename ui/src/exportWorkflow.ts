import type { Workflow } from "./types";

export function safeFileName(name: string): string {
  const slug = name
    .replace(/[^a-z0-9._-]+/gi, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "")
    .toLowerCase();
  return slug || "workflow";
}

export function buildExportPayload(workflow: Workflow): Record<string, unknown> {
  return {
    ...workflow,
    format: "testops-workflow@1",
    exportedAt: new Date().toISOString(),
  };
}

export function exportWorkflowFile(workflow: Workflow): void {
  const payload = buildExportPayload(workflow);
  const blob = new Blob([JSON.stringify(payload, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${safeFileName(workflow.name)}.json`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function unwrapImportedWorkflow(raw: unknown): Record<string, unknown> {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error("Workflow file must contain a JSON object");
  }
  const candidate =
    "workflow" in raw && raw.workflow && typeof raw.workflow === "object"
      ? (raw.workflow as Record<string, unknown>)
      : (raw as Record<string, unknown>);
  if (!Array.isArray(candidate.nodes)) {
    throw new Error("Workflow file has no 'nodes' array");
  }
  return candidate;
}
