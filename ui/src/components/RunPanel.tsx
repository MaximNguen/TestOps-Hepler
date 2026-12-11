import type { LogEntry, Run } from "../types";
import { useI18n } from "../i18n";

const NODE_COLORS = [
  "#0074cc",
  "#0f766e",
  "#b45309",
  "#7c3aed",
  "#be123c",
  "#15803d",
  "#4338ca",
  "#c2410c",
  "#0e7490",
  "#a21caf",
  "#4d7c0f",
  "#1d4ed8",
];

function nodeColor(nodeId: string): string {
  let hash = 0;
  for (let index = 0; index < nodeId.length; index += 1) {
    hash = (hash * 31 + nodeId.charCodeAt(index)) >>> 0;
  }
  return NODE_COLORS[hash % NODE_COLORS.length];
}

interface RunPanelProps {
  run: Run | null;
  logs: LogEntry[];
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

        <div className="run-logs">
          {logs.length === 0 ? (
            <div className="log-empty">{t("run.liveLogs")}</div>
          ) : (
            logs.slice(-200).map((entry, index) => (
              <div
                className="log-line"
                key={`${entry.nodeId}-${index}-${entry.time ?? ""}`}
              >
                {entry.time && <span className="log-time">{entry.time}</span>}
                <span
                  className="log-node"
                  style={{ color: nodeColor(entry.nodeId) }}
                  title={entry.label}
                >
                  [{entry.label}]
                </span>
                <span className="log-text">{entry.text}</span>
              </div>
            ))
          )}
        </div>
      </div>
    </section>
  );
}
