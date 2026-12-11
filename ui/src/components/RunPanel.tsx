import type { Run } from "../types";
import { useI18n } from "../i18n";

interface RunPanelProps {
  run: Run | null;
  logs: string[];
  starting: boolean;
  sample: string;
  collapsed: boolean;
  onToggleCollapsed: () => void;
  onSampleChange: (value: string) => void;
  onRun: () => void;
  onCancel: () => void;
}

export function RunPanel({
  run,
  logs,
  starting,
  sample,
  collapsed,
  onToggleCollapsed,
  onSampleChange,
  onRun,
  onCancel,
}: RunPanelProps) {
  const { t } = useI18n();
  const running = run?.status === "running";

  return (
    <section className="run-panel">
      <div className="run-controls">
        <details className="sample-box">
          <summary>{t("run.payload")}</summary>
          <textarea
            className="field-input mono"
            rows={5}
            placeholder='{"results": [ ... ]}'
            value={sample}
            onChange={(event) => onSampleChange(event.target.value)}
          />
        </details>
        <button className="primary" onClick={onRun} disabled={starting || running}>
          {starting ? t("app.starting") : t("run.runWorkflow")}
        </button>
        {running && (
          <button className="danger" onClick={onCancel}>
            {t("app.cancel")}
          </button>
        )}
        {run && (
          <div className="run-meta">
            <span className={`status-pill ${run.status}`}>
              {t(`app.status.${run.status}`)}
            </span>
            <span>{run.trigger}</span>
            <code>{run.id.slice(0, 8)}</code>
          </div>
        )}
        <button className="run-toggle" onClick={onToggleCollapsed}>
          {collapsed ? t("run.showResults") : t("run.hideResults")}
        </button>
      </div>

      <div className="run-body">
        <div className="run-nodes">
          {run ? (
            run.nodeRuns.length === 0 ? (
              <p className="muted">
                {run.status === "running"
                  ? t("run.waitingListener")
                  : t("run.waitingNodes")}
              </p>
            ) : (
              run.nodeRuns.map((nodeRun) => (
                <details key={nodeRun.nodeId} className={`run-node status-${nodeRun.status}`}>
                  <summary>
                    <span className="run-node-name">{nodeRun.name}</span>
                    <span className={`chip ${nodeRun.status}`}>
                      {t(`app.status.${nodeRun.status}`)}
                    </span>
                    <span className="muted">
                      {t("insp.in")} {nodeRun.itemsIn} / {t("insp.out")}{" "}
                      {nodeRun.itemsOut}
                    </span>
                  </summary>
                  {nodeRun.error && <pre className="error-text">{nodeRun.error}</pre>}
                  {nodeRun.logs.length > 0 && (
                    <pre className="log-text">{nodeRun.logs.join("\n")}</pre>
                  )}
                  <pre className="log-text">{JSON.stringify(nodeRun.output, null, 2)}</pre>
                </details>
              ))
            )
          ) : (
            <p className="muted">{t("run.runToSee")}</p>
          )}
          {run?.error && <pre className="error-text">{run.error}</pre>}
        </div>

        <pre className="run-logs">
          {logs.slice(-200).join("\n") || t("run.liveLogs")}
        </pre>
      </div>
    </section>
  );
}
