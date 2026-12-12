import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { ReactNode } from "react";

export type Lang = "ru" | "en";

const STORAGE_KEY = "customN8n.lang";

type Entry = { en: string; ru: string };

const DICT: Record<string, Entry> = {
  // topbar / app
  "app.active": { en: "active", ru: "активно" },
  "app.noWorkflow": { en: "no workflow", ru: "нет workflow" },
  "app.guide": { en: "Guide", ru: "Справочник" },
  "app.library": { en: "Library", ru: "Библиотека" },
  "app.import": { en: "Import", ru: "Импорт" },
  "app.saveWorkflow": { en: "Save workflow", ru: "Сохранить workflow" },
  "app.save": { en: "Save", ru: "Сохранить" },
  "app.export": { en: "Export", ru: "Экспорт" },
  "app.exportTitle": {
    en: "Download this workflow as JSON (all nodes, connections, parameters)",
    ru: "Скачать этот workflow как JSON (все ноды, связи, параметры)",
  },
  "app.exported": {
    en: "Workflow exported: {name}",
    ru: "Workflow экспортирован: {name}",
  },
  "app.imported": {
    en: "Workflow imported: {name}",
    ru: "Workflow импортирован: {name}",
  },
  "app.importInvalid": {
    en: "Invalid workflow file: expected a JSON object with a 'nodes' array.",
    ru: "Некорректный файл workflow: нужен JSON-объект с массивом 'nodes'.",
  },
  "app.run": { en: "Run", ru: "Запустить" },
  "app.starting": { en: "Starting…", ru: "Запуск…" },
  "app.cancel": { en: "Cancel", ru: "Отменить" },
  "app.unsaved": { en: "Unsaved changes", ru: "Есть несохранённые изменения" },
  "app.empty": {
    en: "Create or import a workflow to start.",
    ru: "Создайте или импортируйте workflow, чтобы начать.",
  },
  "app.discard": {
    en: "Discard unsaved changes?",
    ru: "Отменить несохранённые изменения?",
  },
  "app.deleteWorkflow": {
    en: "Delete this workflow?",
    ru: "Удалить этот workflow?",
  },
  "app.saveAsPrompt": {
    en: "Save workflow as (copy with all settings)",
    ru: "Сохранить workflow как (копия со всеми настройками)",
  },
  "app.copySuffix": { en: "(saved)", ru: "(копия)" },
  "app.newWorkflowName": { en: "New workflow", ru: "Новый workflow" },
  "app.changesApplied": { en: "Changes applied: {name}", ru: "Изменения применены: {name}" },
  "app.copySaved": {
    en: "Workflow saved to My workflows: {name}",
    ru: "Workflow сохранён в «Мои workflow»: {name}",
  },
  "app.saveCopyTitle": {
    en: "Save a copy with all settings to My workflows",
    ru: "Сохранить копию со всеми настройками в «Мои workflow»",
  },
  "app.applyTitle": {
    en: "Apply current changes to this workflow",
    ru: "Применить изменения к этому workflow",
  },
  "app.status.idle": { en: "idle", ru: "ожидание" },
  "app.status.running": { en: "running", ru: "выполняется" },
  "app.status.success": { en: "success", ru: "успешно" },
  "app.status.error": { en: "error", ru: "ошибка" },
  "app.status.canceled": { en: "canceled", ru: "отменено" },
  "app.status.starting": { en: "starting", ru: "запуск" },

  // credentials
  "cred.title": { en: "Credentials", ru: "Credentials" },
  "cred.name": { en: "Name", ru: "Название" },
  "cred.add": { en: "Add credential", ru: "Добавить credential" },
  "cred.delete": { en: "Delete this credential?", ru: "Удалить этот credential?" },

  // palette
  "palette.title": { en: "Nodes", ru: "Ноды" },
  "palette.search": { en: "Search nodes…", ru: "Поиск нод…" },

  // workflow list
  "wfList.title": { en: "Workflows", ru: "Workflow" },
  "wfList.new": { en: "+ New", ru: "+ Новый" },
  "wfList.delete": { en: "Delete workflow", ru: "Удалить workflow" },
  "wfList.empty": { en: "No workflows yet.", ru: "Пока нет workflow." },

  // inspector
  "insp.title": { en: "Inspector", ru: "Инспектор" },
  "insp.empty": {
    en: "Select a node on the canvas to edit its parameters.",
    ru: "Выберите ноду на канвасе, чтобы изменить её параметры.",
  },
  "insp.delete": { en: "Delete", ru: "Удалить" },
  "insp.lastRun": { en: "Last run", ru: "Последний запуск" },
  "insp.in": { en: "in", ru: "вход" },
  "insp.out": { en: "out", ru: "выход" },
  "insp.nodeName": { en: "Node name", ru: "Имя ноды" },
  "insp.disabled": {
    en: "Disabled (pass items through)",
    ru: "Отключена (пропускать items)",
  },
  "insp.retry": { en: "Retry", ru: "Повтор" },
  "insp.maxAttempts": { en: "Max attempts", ru: "Макс. попыток" },
  "insp.delay": { en: "Delay (sec)", ru: "Пауза (сек)" },
  "insp.retryHint": {
    en: "AI nodes default to 5 attempts with a 10s pause. Other nodes: 1 attempt unless set.",
    ru: "AI-ноды по умолчанию: 5 попыток с паузой 10 с. Остальные: 1 попытка, если не указано иное.",
  },
  "insp.aiActivity": { en: "AI activity (live)", ru: "Работа AI (онлайн)" },
  "insp.aiFinished": { en: "finished", ru: "завершено" },
  "insp.aiWorking": { en: "working", ru: "работает" },
  "insp.aiIdle": { en: "idle", ru: "ожидание" },
  "insp.aiHanging": { en: "no updates", ru: "нет обновлений" },
  "insp.credNone": { en: "— none —", ru: "— нет —" },
  "insp.credAddHint": {
    en: "Add a credential in the left sidebar.",
    ru: "Добавьте credential в левой панели.",
  },

  // run panel
  "run.payload": { en: "Test payload (optional)", ru: "Тестовый payload (опционально)" },
  "run.runWorkflow": { en: "Run workflow", ru: "Запустить workflow" },
  "run.showResults": { en: "Show results", ru: "Показать результаты" },
  "run.hideResults": { en: "Hide results", ru: "Скрыть результаты" },
  "run.waitingListener": {
    en: "Waiting for reports… Listener is active.",
    ru: "Ждём отчёты… Слушатель активен.",
  },
  "run.waitingNodes": { en: "Waiting for nodes…", ru: "Ждём выполнения нод…" },
  "run.runToSee": {
    en: "Run the workflow to see node results here.",
    ru: "Запустите workflow, чтобы увидеть результаты нод.",
  },
  "run.liveLogs": { en: "Live logs will appear here.", ru: "Здесь появятся live-логи." },

  // library
  "lib.title": { en: "My workflows", ru: "Мои workflow" },
  "lib.desc": {
    en: "Saved workflows with all nodes, connections and parameters. Open to edit or export JSON.",
    ru: "Сохранённые workflow со всеми нодами, связями и параметрами. Откройте для редактирования или выгрузите JSON.",
  },
  "lib.save": { en: "Save", ru: "Сохранить" },
  "lib.saving": { en: "Saving…", ru: "Сохранение…" },
  "lib.saveWorkflow": { en: "Save workflow", ru: "Сохранить workflow" },
  "lib.back": { en: "Back to editor", ru: "Назад в редактор" },
  "lib.active": { en: "active", ru: "активно" },
  "lib.inactive": { en: "inactive", ru: "неактивно" },
  "lib.nodes": { en: "nodes", ru: "нод" },
  "lib.connections": { en: "connections", ru: "связей" },
  "lib.updated": { en: "updated", ru: "обновлено" },
  "lib.noTrigger": { en: "no trigger", ru: "нет триггера" },
  "lib.open": { en: "Open", ru: "Открыть" },
  "lib.export": { en: "Export JSON", ru: "Экспорт JSON" },
  "lib.delete": { en: "Delete", ru: "Удалить" },
  "lib.settings": { en: "All settings (JSON)", ru: "Все настройки (JSON)" },
  "lib.empty": {
    en: "No saved workflows yet. Go back to the editor and press Save workflow.",
    ru: "Пока нет сохранённых workflow. Вернитесь в редактор и нажмите «Сохранить workflow».",
  },
  "lib.changesApplied": { en: "Changes applied: {name}", ru: "Изменения применены: {name}" },
  "lib.savedAs": { en: "Workflow saved: {name}", ru: "Workflow сохранён: {name}" },
  "lib.saveCopyTitle": {
    en: "Save a copy with all settings",
    ru: "Сохранить копию со всеми настройками",
  },

  // help
  "help.title": { en: "TestOps n8n: guide", ru: "TestOps n8n: справочник" },
  "help.subtitle": {
    en: "Hands-on guide to workflows, triggers, nodes, branches and AI analysis.",
    ru: "Практическое руководство по workflow, триггерам, нодам, ветвям и AI-анализу.",
  },
  "help.back": { en: "Back to workflows", ru: "Назад к workflow" },
  "help.tabBasics": { en: "Basics", ru: "Основы" },
  "help.tabExamples": { en: "Node examples", ru: "Примеры нод" },
  "help.ruOnly": {
    en: "Guide content is written in Russian.",
    ru: "Содержимое справочника — на русском.",
  },
  "help.examplesLead": {
    en: "Examples for every node: inputs, outputs, parameters and correct connections. Start with a trigger and finish with publish or a report.",
    ru: "Примеры для каждой ноды: входы, выходы, параметры и корректные связи. Начинайте с триггера, заканчивайте publish или отчётом.",
  },
  "help.readyWorkflows": { en: "Ready-made workflows", ru: "Готовые workflow" },
  "help.readyHint": {
    en: "Import a template in one click. After import, open it, check paths and press Run.",
    ru: "Импортируйте шаблон в один клик. После импорта откройте его, проверьте пути и нажмите Run.",
  },
  "help.whatDoes": { en: "What it does", ru: "Что делает" },
  "help.howToConnect": { en: "How to connect", ru: "Как соединить" },
  "help.params": { en: "Parameters", ru: "Параметры" },
  "help.purpose": { en: "Purpose", ru: "Для чего" },
  "help.import": { en: "Import", ru: "Импортировать" },
  "help.importing": { en: "Importing…", ru: "Импорт…" },

  // history
  "history.title": { en: "Run history", ru: "История запусков" },
};

const NODE_RU: Record<string, string> = {
  "trigger.manual": "Ручной запуск",
  "trigger.webhook": "Webhook-триггер",
  "trigger.schedule": "Расписание (cron)",
  "trigger.testResults": "Триггер результатов тестов",
  "trigger.testResultsFile": "Триггер файлов с отчётами",
  "core.set": "Задать поля",
  "core.if": "Условие (If)",
  "core.code": "Python-код",
  "core.http": "HTTP-запрос",
  "core.merge": "Объединить ветки",
  "qa.openapiCases": "OpenAPI → тест-кейсы",
  "qa.testPlan": "Сгенерировать тест-план",
  "qa.runCollection": "Запустить Postman-коллекцию",
  "qa.report": "Собрать QA-отчёт",
  "qa.publish": "Опубликовать отчёт",
  "ai.summarizeResults": "AI: резюме результатов",
  "ai.agent": "AI-агент",
  "pr.context": "Прочитать PR / дифф",
  "qa.generateTestCases": "AI: сгенерировать тест-кейсы",
  "qa.generateAutotests": "AI: написать автотесты",
  "qa.runTests": "Запустить автотесты",
  "qa.fullReport": "Итоговый QA-отчёт",
};

const GROUP_RU: Record<string, string> = {
  trigger: "Триггеры",
  qa: "QA / AI",
  transform: "Преобразования",
  action: "Действия",
};

const PROP_RU: Record<string, string> = {
  sample: "Тестовый payload (JSON)",
  path: "Путь",
  method: "Метод",
  cron: "Cron-выражение",
  source: "Источник",
  directory: "Папка с отчётами",
  patterns: "Маски файлов",
  intervalSeconds: "Интервал опроса (сек)",
  values: "Поля (JSON)",
  keepOnlySet: "Только заданные поля",
  left: "Левое значение",
  operator: "Оператор",
  right: "Правое значение",
  caseSensitive: "Учитывать регистр",
  mode: "Режим",
  code: "Python-код",
  url: "URL",
  headers: "Заголовки (JSON)",
  query: "Query (JSON)",
  bodyType: "Тип тела",
  body: "Тело запроса",
  credentialId: "Credential",
  timeout: "Таймаут (сек)",
  failOnError: "Падать при HTTP ≥ 400",
  specUrl: "URL спецификации",
  spec: "Спецификация (JSON/YAML)",
  baseUrl: "Base URL",
  include: "Фильтр путей",
  maxCases: "Макс. кейсов",
  includeDeprecated: "Включать deprecated",
  title: "Заголовок",
  requirements: "Требования / контекст",
  provider: "Провайдер",
  model: "Модель",
  agent: "agent opencode",
  opencodeBin: "Бинарник opencode",
  fallbackToTemplate: "Fallback на шаблон",
  collection: "Коллекция",
  environment: "Environment",
  extraArgs: "Доп. аргументы",
  runner: "Раннер",
  newmanBin: "Бинарник newman",
  postmanBin: "Бинарник postman",
  failOnTestFailure: "Падать при failed-тестах",
  channel: "Канал",
  slackChannel: "Канал Slack",
  chatId: "Telegram chat ID",
  spaceKey: "Space key Confluence",
  parentPageId: "ID родительской страницы",
  projectKey: "Ключ проекта Jira",
  issueType: "Тип задачи Jira",
  issueKey: "Ключ задачи Jira",
  useAi: "Использовать AI",
  language: "Язык",
  systemPrompt: "Системный промпт",
  prompt: "Промпт",
  responseFormat: "Формат ответа",
  temperature: "Температура",
  cwd: "Рабочая папка",
  allowTools: "Разрешить инструменты",
  timeoutSeconds: "Таймаут (сек)",
  repo: "GitHub repo (owner/name)",
  prNumber: "Номер PR",
  token: "Токен",
  localPath: "Путь к репозиторию",
  baseRef: "Base ref",
  headRef: "Head ref",
  descriptionFile: "Файл описания",
  diffFile: "Файл диффа",
  maxDiffChars: "Макс. символов диффа",
  maxTestCases: "Макс. тест-кейсов",
  extraInstructions: "Доп. инструкции",
  framework: "Фреймворк",
  testsDir: "Папка автотестов",
  projectRoot: "Корень проекта",
  cleanFirst: "Очистить папку",
  command: "Команда",
  contextProfile: "Профиль архитектуры",
  outputDirs: "Папки вывода (через запятую)",
  dryRun: "Dry-run (без записи)",
  validateGenerated: "Валидировать сгенерированное",
  failOnValidationError: "Падать при ошибке валидации",
  requireParametrize: "Требовать parametrize",
  forbidClasses: "Запретить классы тестов",
  forbidNetwork: "Запретить сеть/subprocess",
  readProjectContext: "Читать структуру проекта",
  contextFiles: "Файлы конвенций",
  includeExistingTests: "Включать существующие тесты",
  contextMaxFiles: "Макс. файлов контекста",
  contextMaxChars: "Макс. символов контекста (0 = все)",
  contextFileChars: "Макс. символов на файл",
  contextTreeDepth: "Глубина дерева",
  contextTreeEntries: "Макс. строк дерева",
};

const OPTION_RU: Record<string, string> = {
  Text: "Текст",
  JSON: "JSON",
  Russian: "Русский",
  English: "Английский",
  "Auto-detect": "Авто-определение",
  "Template (offline)": "Шаблон (офлайн)",
  "LLM (OpenAI-compatible)": "LLM (OpenAI-совместимый)",
  "Local file": "Локальный файл",
  "Newman (no login)": "Newman (без логина)",
  "Auto (opencode, then DeepSeek, then OpenAI)": "Авто (opencode → DeepSeek → OpenAI)",
  "opencode CLI (local auth)": "opencode CLI (локальная авторизация)",
  "DeepSeek API (API key)": "DeepSeek API (ключ)",
  "Anthropic Claude API (API key)": "Anthropic Claude API (ключ)",
  "OpenAI-compatible API (GPT, local)": "OpenAI-совместимый API (GPT, локальный)",
  "Local git diff": "Локальный git-дифф",
  "GitHub PR (API)": "GitHub PR (API)",
  "pytest (Python)": "pytest (Python)",
  "Jest (JS/TS)": "Jest (JS/TS)",
  Playwright: "Playwright",
  "Postman/Newman": "Postman/Newman",
  "Custom command": "Своя команда",
  Custom: "Своя",
  "Python API (clients/factories)": "Python API (clients/factories)",
  "Python POM (pages/components)": "Python POM (pages/components)",
  "Playwright POM": "Playwright POM",
  Postman: "Postman",
  "Auto (newman, then postman)": "Авто (newman, затем postman)",
  "greater than": "больше",
  "greater or equal": "больше или равно",
  "less than": "меньше",
  "less or equal": "меньше или равно",
  "not equals": "не равно",
  "not contains": "не содержит",
  "starts with": "начинается с",
  "case sensitive": "учитывать регистр",
  "Report (main + extra sections)": "Report (основной + секции)",
  "Merge objects": "Слияние объектов",
  "Append as items array": "Добавить массивом items",
  "Run once for all items": "Один раз для всех items",
  "Run once for each item": "Для каждого item",
  "Run branches in order": "Ветки по порядку",
  "Merge branches into one item": "Свести ветки в один item",
};

interface I18nValue {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
  nodeName: (type: string, fallback: string) => string;
  propName: (name: string, fallback: string) => string;
  groupName: (group: string, fallback: string) => string;
  optionName: (label: string) => string;
}

const I18nContext = createContext<I18nValue | null>(null);

function initialLang(): Lang {
  const stored = window.localStorage.getItem(STORAGE_KEY);
  if (stored === "ru" || stored === "en") return stored;
  return navigator.language.toLowerCase().startsWith("ru") ? "ru" : "en";
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    window.localStorage.setItem(STORAGE_KEY, next);
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const value = useMemo<I18nValue>(() => {
    const t = (key: string, vars?: Record<string, string | number>) => {
      const entry = DICT[key];
      let text = entry ? entry[lang] : key;
      if (vars) {
        for (const [name, replacement] of Object.entries(vars)) {
          text = text.replace(`{${name}}`, String(replacement));
        }
      }
      return text;
    };
    return {
      lang,
      setLang,
      t,
      nodeName: (type, fallback) => (lang === "ru" ? NODE_RU[type] ?? fallback : fallback),
      propName: (name, fallback) => (lang === "ru" ? PROP_RU[name] ?? fallback : fallback),
      groupName: (group, fallback) => (lang === "ru" ? GROUP_RU[group] ?? fallback : fallback),
      optionName: (label) => (lang === "ru" ? OPTION_RU[label] ?? label : label),
    };
  }, [lang, setLang]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const value = useContext(I18nContext);
  if (!value) throw new Error("useI18n must be used inside I18nProvider");
  return value;
}

export function LanguageToggle() {
  const { lang, setLang } = useI18n();
  return (
    <div className="lang-toggle" role="group" aria-label="Interface language">
      <button
        className={lang === "ru" ? "is-active" : ""}
        onClick={() => setLang("ru")}
        title="Русский"
      >
        RU
      </button>
      <button
        className={lang === "en" ? "is-active" : ""}
        onClick={() => setLang("en")}
        title="English"
      >
        EN
      </button>
    </div>
  );
}
