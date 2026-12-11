import { useMemo, useState } from "react";
import type { Workflow } from "../types";
import { useI18n } from "../i18n";
import { exportWorkflowFile } from "../exportWorkflow";

interface WorkflowLibraryProps {
  workflows: Workflow[];
  currentWorkflowId: string | null;
  onOpen: (workflow: Workflow) => void;
  onDelete: (id: string) => Promise<void>;
  onSaveCurrent: () => Promise<Workflow | null>;
  onSaveAsCopy: () => Promise<Workflow | null>;
  onBack: () => void;
}

export function WorkflowLibrary({
  workflows,
  currentWorkflowId,
  onOpen,
  onDelete,
  onSaveCurrent,
  onSaveAsCopy,
  onBack,
}: WorkflowLibraryProps) {
  const { t } = useI18n();
  const [saving, setSaving] = useState(false);
  const [savingCopy, setSavingCopy] = useState(false);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);

  const sorted = useMemo(
    () =>
      [...workflows].sort((left, right) => {
        if (left.id === currentWorkflowId) return -1;
        if (right.id === currentWorkflowId) return 1;
        return (right.updatedAt ?? "").localeCompare(left.updatedAt ?? "");
      }),
    [currentWorkflowId, workflows],
  );

  const saveCurrent = async () => {
    setSaving(true);
    setSavedMessage(null);
    try {
      const saved = await onSaveCurrent();
      if (saved) {
        setSavedMessage(t("lib.changesApplied", { name: saved.name }));
      }
    } finally {
      setSaving(false);
    }
  };

  const saveCopy = async () => {
    setSavingCopy(true);
    setSavedMessage(null);
    try {
      const saved = await onSaveAsCopy();
      if (saved) {
        setSavedMessage(t("lib.savedAs", { name: saved.name }));
      }
    } finally {
      setSavingCopy(false);
    }
  };

  return (
    <div className="library-page">
      <header className="library-header">
        <div>
          <h1>{t("lib.title")}</h1>
          <p>{t("lib.desc")}</p>
        </div>
        <div className="library-header-actions">
          <button
            className="primary"
            disabled={saving || !currentWorkflowId}
            onClick={() => void saveCurrent()}
          >
            {saving ? t("lib.saving") : t("lib.save")}
          </button>
          <button
            disabled={savingCopy || !currentWorkflowId}
            onClick={() => void saveCopy()}
            title={t("lib.saveCopyTitle")}
          >
            {savingCopy ? t("lib.saving") : t("lib.saveWorkflow")}
          </button>
          <button onClick={onBack}>{t("lib.back")}</button>
        </div>
      </header>

      {savedMessage && <div className="library-saved">{savedMessage}</div>}

      <div className="library-grid">
        {sorted.map((workflow) => {
          const triggers = workflow.nodes.filter((node) =>
            node.type.startsWith("trigger."),
          );
          return (
            <article
              className={`library-card ${
                workflow.id === currentWorkflowId ? "is-current" : ""
              }`}
              key={workflow.id}
            >
              <div className="library-card-head">
                <h2>{workflow.name}</h2>
                <span className={`status-pill ${workflow.active ? "success" : ""}`}>
                  {workflow.active ? t("lib.active") : t("lib.inactive")}
                </span>
              </div>

              {workflow.description && (
                <p className="library-description">{workflow.description}</p>
              )}

              <div className="library-meta">
                <span>
                  {workflow.nodes.length} {t("lib.nodes")}
                </span>
                <span>
                  {workflow.connections.length} {t("lib.connections")}
                </span>
                <span>
                  {t("lib.updated")}{" "}
                  {workflow.updatedAt
                    ? new Date(workflow.updatedAt).toLocaleString()
                    : "—"}
                </span>
              </div>

              <div className="library-triggers">
                {triggers.length === 0 ? (
                  <span className="library-trigger">{t("lib.noTrigger")}</span>
                ) : (
                  triggers.map((node) => (
                    <span className="library-trigger" key={node.id}>
                      {node.type}
                    </span>
                  ))
                )}
              </div>

              <div className="library-actions">
                <button onClick={() => onOpen(workflow)}>{t("lib.open")}</button>
                <button onClick={() => exportWorkflowFile(workflow)}>
                  {t("lib.export")}
                </button>
                <button
                  className="danger"
                  onClick={() => void onDelete(workflow.id)}
                >
                  {t("lib.delete")}
                </button>
              </div>

              <details className="library-details">
                <summary>{t("lib.settings")}</summary>
                <pre>{JSON.stringify(workflow, null, 2)}</pre>
              </details>
            </article>
          );
        })}
      </div>

      {sorted.length === 0 && (
        <div className="library-empty">{t("lib.empty")}</div>
      )}
    </div>
  );
}
