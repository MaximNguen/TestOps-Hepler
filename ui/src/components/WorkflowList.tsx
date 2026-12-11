import type { Workflow } from "../types";
import { useI18n } from "../i18n";

interface WorkflowListProps {
  workflows: Workflow[];
  currentId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
}

export function WorkflowList({
  workflows,
  currentId,
  onSelect,
  onNew,
  onDelete,
}: WorkflowListProps) {
  const { t } = useI18n();
  return (
    <section className="workflow-list">
      <div className="section-head">
        <h3>{t("wfList.title")}</h3>
        <button className="icon-button" onClick={onNew}>
          {t("wfList.new")}
        </button>
      </div>
      <ul>
        {workflows.map((workflow) => (
          <li key={workflow.id}>
            <button
              className={`workflow-item ${workflow.id === currentId ? "is-active" : ""}`}
              onClick={() => onSelect(workflow.id)}
            >
              <span className={`dot ${workflow.active ? "on" : "off"}`} />
              <span className="workflow-name">{workflow.name}</span>
            </button>
            <button
              className="icon-button subtle"
              title={t("wfList.delete")}
              onClick={() => onDelete(workflow.id)}
            >
              ×
            </button>
          </li>
        ))}
        {workflows.length === 0 && (
          <li className="muted">{t("wfList.empty")}</li>
        )}
      </ul>
    </section>
  );
}
