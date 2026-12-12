import { useEffect, useRef, useState } from "react";
import type {
  AiEventLog,
  CredentialSummary,
  NodeCatalogEntry,
  NodeProperty,
  NodeRun,
  WorkflowNode,
} from "../types";
import { useI18n } from "../i18n";

interface InspectorProps {
  node: WorkflowNode | null;
  definition: NodeCatalogEntry | undefined;
  credentials: CredentialSummary[];
  nodeRun: NodeRun | undefined;
  aiEvents: AiEventLog[];
  onChange: (id: string, patch: Partial<WorkflowNode>) => void;
  onDelete: (id: string) => void;
}

function formatTime(ts: string): string {
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) return "--:--:--";
  return date.toLocaleTimeString();
}

function AiActivityPanel({
  events,
  running,
}: {
  events: AiEventLog[];
  running: boolean;
}) {
  const { t } = useI18n();
  const [now, setNow] = useState(() => Date.now());
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [running]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "nearest" });
  }, [events.length]);

  if (events.length === 0) return null;

  const last = events[events.length - 1];
  const lastTs = last?.ts ? new Date(last.ts).getTime() : now;
  const since = Math.max(0, Math.floor((now - lastTs) / 1000));
  const hanging = running && since >= 20;

  return (
    <div className="ai-panel">
      <div className="ai-panel-head">
        <span className="ai-panel-title">{t("insp.aiActivity")}</span>
        <span
          className={[
            "ai-live",
            running ? "is-running" : "is-idle",
            hanging ? "is-hanging" : "",
          ]
            .filter(Boolean)
            .join(" ")}
        >
          {running
            ? hanging
              ? `${t("insp.aiHanging")} · ${since}s`
              : `${t("insp.aiWorking")} · ${since}s`
            : t("insp.aiFinished")}
        </span>
        <span className="ai-panel-count">{events.length}</span>
      </div>
      <div className="ai-log">
        {events.map((event, index) => (
          <div
            key={`${event.ts}-${index}`}
            className={`ai-row kind-${event.kind}`}
          >
            <span className="ai-time">{formatTime(event.ts)}</span>
            <span className={`ai-stage stage-${event.stage}`}>{event.stage}</span>
            <span className="ai-kind">{event.kind}</span>
            <span className="ai-text">{event.text || "…"}</span>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}

function formatJson(value: unknown): string {
  if (typeof value === "string") return value;
  if (value === undefined || value === null) return "";
  return JSON.stringify(value, null, 2);
}

function JsonField({
  value,
  rows,
  onChange,
}: {
  value: unknown;
  rows: number;
  onChange: (value: unknown) => void;
}) {
  const [text, setText] = useState(() => formatJson(value));

  useEffect(() => {
    setText(formatJson(value));
  }, [value]);

  return (
    <textarea
      className="field-input mono"
      rows={rows}
      value={text}
      onChange={(event) => setText(event.target.value)}
      onBlur={() => {
        const trimmed = text.trim();
        if (!trimmed) {
          onChange("");
          return;
        }
        try {
          onChange(JSON.parse(trimmed));
        } catch {
          onChange(text);
        }
      }}
    />
  );
}

function PropertyField({
  property,
  value,
  credentials,
  onChange,
}: {
  property: NodeProperty;
  value: unknown;
  credentials: CredentialSummary[];
  onChange: (value: unknown) => void;
}) {
  const { propName, optionName, t } = useI18n();
  const rows = property.rows ?? 4;
  const label = propName(property.name, property.displayName);

  if (property.type === "boolean") {
    return (
      <label className="switch-row">
        <input
          type="checkbox"
          checked={Boolean(value)}
          onChange={(event) => onChange(event.target.checked)}
        />
        <span>{label}</span>
      </label>
    );
  }

  if (property.type === "options") {
    return (
      <label className="field">
        <span className="field-label">{label}</span>
        <select
          className="field-input"
          value={String(value ?? "")}
          onChange={(event) => {
            const option = property.options?.find(
              (entry) => entry.value === event.target.value,
            );
            onChange(option ? option.value : event.target.value);
          }}
        >
          {(property.options ?? []).map((option) => (
            <option key={option.value} value={option.value}>
              {optionName(option.label)}
            </option>
          ))}
        </select>
      </label>
    );
  }

  if (property.type === "credential") {
    return (
      <label className="field">
        <span className="field-label">{label}</span>
        <select
          className="field-input"
          value={String(value ?? "")}
          onChange={(event) => onChange(event.target.value)}
        >
          <option value="">{t("insp.credNone")}</option>
          {credentials.map((credential) => (
            <option key={credential.id} value={credential.id}>
              {credential.name} · {credential.type}
            </option>
          ))}
        </select>
        {credentials.length === 0 && (
          <span className="field-hint">{t("insp.credAddHint")}</span>
        )}
      </label>
    );
  }

  if (property.type === "json") {
    return (
      <label className="field">
        <span className="field-label">{label}</span>
        <JsonField value={value} rows={rows} onChange={onChange} />
      </label>
    );
  }

  if (property.type === "code" || property.type === "text") {
    return (
      <label className="field">
        <span className="field-label">{label}</span>
        <textarea
          className="field-input mono"
          rows={rows}
          value={typeof value === "string" ? value : formatJson(value)}
          onChange={(event) => onChange(event.target.value)}
        />
      </label>
    );
  }

  if (property.type === "number") {
    return (
      <label className="field">
        <span className="field-label">{label}</span>
        <input
          className="field-input"
          type="number"
          value={value === undefined || value === null ? "" : String(value)}
          onChange={(event) => {
            const raw = event.target.value;
            onChange(raw === "" ? "" : Number(raw));
          }}
        />
      </label>
    );
  }

  return (
    <label className="field">
      <span className="field-label">{label}</span>
      <input
        className="field-input"
        value={value === undefined || value === null ? "" : String(value)}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

export function Inspector({
  node,
  definition,
  credentials,
  nodeRun,
  aiEvents,
  onChange,
  onDelete,
}: InspectorProps) {
  const { t, nodeName } = useI18n();
  if (!node) {
    return (
      <div className="inspector-empty">
        <h2>{t("insp.title")}</h2>
        <p>{t("insp.empty")}</p>
      </div>
    );
  }

  const parameters = node.parameters ?? {};
  const updateParameter = (name: string, value: unknown) => {
    onChange(node.id, { parameters: { ...parameters, [name]: value } });
  };

  const webhookPath =
    definition?.isTrigger && typeof parameters.path === "string"
      ? parameters.path
      : null;
  const isAiNode =
    node.type.startsWith("ai.") ||
    (node.type === "qa.testPlan" && parameters.mode === "llm");

  return (
    <div className="inspector">
      <div className="inspector-head">
        <div>
          <h2>
            {definition
              ? nodeName(definition.type, definition.displayName)
              : node.type}
          </h2>
          <code>{node.type}</code>
        </div>
        <button className="icon-button danger" onClick={() => onDelete(node.id)}>
          {t("insp.delete")}
        </button>
      </div>

      {definition?.description && (
        <p className="inspector-description">{definition.description}</p>
      )}

      {webhookPath !== null && (
        <div className="webhook-hint">
          <span>Webhook</span>
          <code>POST /webhook/{webhookPath.replace(/^\/+/, "")}</code>
        </div>
      )}

      {nodeRun && (
        <div className={`node-run-box status-${nodeRun.status}`}>
          <strong>
            {t("insp.lastRun")}: {t(`app.status.${nodeRun.status}`)}
          </strong>
          <span>
            {t("insp.in")} {nodeRun.itemsIn} · {t("insp.out")} {nodeRun.itemsOut}
          </span>
          {nodeRun.error && <code>{nodeRun.error}</code>}
        </div>
      )}

      <AiActivityPanel
        events={aiEvents}
        running={nodeRun?.status === "running"}
      />

      <div className="field-group">
        <label className="field">
          <span className="field-label">{t("insp.nodeName")}</span>
          <input
            className="field-input"
            value={node.name}
            onChange={(event) => onChange(node.id, { name: event.target.value })}
          />
        </label>

        <label className="switch-row">
          <input
            type="checkbox"
            checked={Boolean(node.disabled)}
            onChange={(event) =>
              onChange(node.id, { disabled: event.target.checked })
            }
          />
          <span>{t("insp.disabled")}</span>
        </label>

        <div className="retry-settings">
          <h3>{t("insp.retry")}</h3>
          <div className="retry-row">
            <label className="field">
              <span className="field-label">{t("insp.maxAttempts")}</span>
              <input
                className="field-input"
                type="number"
                min={1}
                placeholder={isAiNode ? "5" : "1"}
                value={node.retryMaxAttempts ?? ""}
                onChange={(event) =>
                  onChange(node.id, {
                    retryMaxAttempts:
                      event.target.value === ""
                        ? null
                        : Math.max(1, Number(event.target.value)),
                  })
                }
              />
            </label>
            <label className="field">
              <span className="field-label">{t("insp.delay")}</span>
              <input
                className="field-input"
                type="number"
                min={0}
                placeholder={isAiNode ? "10" : "0"}
                value={node.retryDelaySeconds ?? ""}
                onChange={(event) =>
                  onChange(node.id, {
                    retryDelaySeconds:
                      event.target.value === ""
                        ? null
                        : Math.max(0, Number(event.target.value)),
                  })
                }
              />
            </label>
          </div>
          <span className="field-hint">{t("insp.retryHint")}</span>
        </div>

        {(definition?.properties ?? []).map((property) => (
          <div key={property.name}>
            <PropertyField
              property={property}
              value={parameters[property.name] ?? property.default}
              credentials={credentials}
              onChange={(value) => updateParameter(property.name, value)}
            />
            {property.description && (
              <span className="field-hint">{property.description}</span>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
