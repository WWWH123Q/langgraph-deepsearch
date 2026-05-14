<template>
  <main class="app-shell">
    <div class="aurora" aria-hidden="true">
      <span></span>
      <span></span>
      <span></span>
    </div>

    <section class="workspace">
      <!-- 左侧控制台 -->
      <aside class="control-panel">
        <div class="brand">
          <div class="brand-icon">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path
                d="M12 2.5c-.7 0-1.4.2-2 .6L4.6 7C3.6 7.6 3 8.7 3 9.9v4.2c0 1.2.6 2.3 1.6 2.9l5.4 3.9c1.2.8 2.8.8 4 0l5.4-3.9c1-.7 1.6-1.7 1.6-2.9V9.9c0-1.2-.6-2.3-1.6-2.9L14 3.1a3.6 3.6 0 0 0-2-.6Z"
              />
            </svg>
          </div>
          <div>
            <h1>DeepResearch Agent</h1>
            <p>本地知识库 + 网络搜索的自动化研究助手</p>
          </div>
        </div>

        <form class="research-form" @submit.prevent="handleSubmit">
          <label class="field">
            <span>研究主题</span>
            <textarea
              v-model="form.topic"
              placeholder="例如：qingyi_local_rag_test_2026 是什么意思？同时简单解释 RAG 是什么。"
              rows="6"
              required
            ></textarea>
          </label>

          <label class="field">
            <span>搜索模式</span>
            <select v-model="form.searchApi">
              <option value="">沿用后端配置</option>
              <option value="hybrid_rag">hybrid_rag｜本地知识库 + 网络搜索</option>
              <option value="local_rag">local_rag｜仅本地知识库</option>
              <option value="duckduckgo">duckduckgo｜仅网络搜索</option>
              <option value="advanced">advanced｜高级网络搜索</option>
              <option value="tavily">tavily</option>
              <option value="perplexity">perplexity</option>
              <option value="searxng">searxng</option>
            </select>
          </label>

          <div class="form-actions">
            <button class="primary-btn" type="submit" :disabled="loading">
              <svg
                v-if="loading"
                class="spinner"
                viewBox="0 0 24 24"
                aria-hidden="true"
              >
                <circle cx="12" cy="12" r="9" stroke-width="3" />
              </svg>
              {{ loading ? "研究进行中..." : "开始研究" }}
            </button>

            <button
              v-if="loading"
              type="button"
              class="ghost-btn"
              @click="cancelResearch"
            >
              取消
            </button>

            <button
              v-if="!loading && (todoTasks.length || reportMarkdown)"
              type="button"
              class="ghost-btn"
              @click="startNewResearch"
            >
              新研究
            </button>
          </div>
        </form>

        <div class="quick-status">
          <div class="status-card">
            <span class="status-label">当前模式</span>
            <strong>{{ form.searchApi || "后端默认配置" }}</strong>
          </div>

          <div class="status-card">
            <span class="status-label">任务进度</span>
            <strong>{{ completedTasks }} / {{ totalTasks || 0 }}</strong>
          </div>
        </div>

        <div v-if="totalTasks > 0" class="progress-section">
          <div class="progress-header">
            <span>完成进度</span>
            <span>{{ progressPercent }}%</span>
          </div>
          <div class="progress-bar">
            <div class="progress-fill" :style="{ width: `${progressPercent}%` }"></div>
          </div>
        </div>

        <p v-if="error" class="error-chip">
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path
              d="M10 3.2c-.3 0-.6.2-.8.5L3.4 15c-.4.7.1 1.6.8 1.6h11.6c.7 0 1.2-.9.8-1.6L10.8 3.7c-.2-.3-.5-.5-.8-.5Zm0 4.3c.4 0 .7.3.7.7v4c0 .4-.3.7-.7.7s-.7-.3-.7-.7V8.2c0-.4.3-.7.7-.7Zm0 6.6a1 1 0 1 1 0 2 1 1 0 0 1 0-2Z"
            />
          </svg>
          {{ error }}
        </p>

        <div class="tips-card">
          <h3>测试建议</h3>
          <p>
            测试双来源时，使用
            <code>hybrid_rag</code>，问题中同时包含本地暗号和公开概念。
          </p>
        </div>
      </aside>

      <!-- 右侧结果区 -->
      <section class="result-panel">
        <header class="result-header">
          <div>
            <p class="eyebrow">Research Workspace</p>
            <h2>{{ loading ? "正在执行研究流程" : "研究结果" }}</h2>
          </div>

          <div class="run-state" :class="{ active: loading }">
            <span class="run-dot"></span>
            {{ loading ? "运行中" : reportMarkdown ? "已完成" : "待开始" }}
          </div>
        </header>

        <div v-if="!todoTasks.length && !reportMarkdown && !progressLogs.length" class="empty-state">
          <div class="empty-icon">⌁</div>
          <h3>还没有研究结果</h3>
          <p>在左侧输入研究主题，选择搜索模式，然后点击“开始研究”。</p>
        </div>

        <template v-else>
          <!-- 流程日志 -->
          <section class="card flow-card">
            <div class="card-head">
              <div>
                <h3>流程记录</h3>
                <p>{{ progressLogs.length }} 条阶段记录</p>
              </div>
              <button class="small-btn" @click="logsCollapsed = !logsCollapsed">
                {{ logsCollapsed ? "展开" : "收起" }}
              </button>
            </div>

            <transition name="fade">
              <ul v-if="!logsCollapsed" class="flow-list">
                <li v-for="(log, index) in progressLogs" :key="`${log}-${index}`">
                  <span></span>
                  <p>{{ log }}</p>
                </li>
              </ul>
            </transition>
          </section>

          <!-- 主体：任务 + 详情 -->
          <section v-if="todoTasks.length" class="main-grid">
            <aside class="card task-list-card">
              <div class="card-head compact">
                <h3>任务清单</h3>
                <p>{{ completedTasks }} / {{ totalTasks }} 已完成</p>
              </div>

              <ul class="task-list">
                <li
                  v-for="task in todoTasks"
                  :key="task.id"
                  :class="[
                    'task-item',
                    {
                      active: task.id === activeTaskId,
                      completed: task.status === 'completed'
                    }
                  ]"
                >
                  <button type="button" @click="activeTaskId = task.id">
                    <span class="task-index">#{{ task.id }}</span>
                    <span class="task-main">
                      <strong>{{ task.title }}</strong>
                      <small>{{ task.intent }}</small>
                    </span>
                    <span class="task-status" :class="task.status">
                      {{ formatTaskStatus(task.status) }}
                    </span>
                  </button>
                </li>
              </ul>
            </aside>

            <article class="card task-detail-card" v-if="currentTask">
              <div class="task-detail-head">
                <div>
                  <p class="eyebrow">Current Task</p>
                  <h3>{{ currentTaskTitle || "当前任务" }}</h3>
                  <p class="muted" v-if="currentTaskIntent">{{ currentTaskIntent }}</p>
                </div>
                <span class="query-chip">查询：{{ currentTaskQuery || "暂无" }}</span>
              </div>

              <section v-if="currentTask.notices.length" class="notice-box">
                <h4>系统提示</h4>
                <ul>
                  <li v-for="(notice, idx) in currentTask.notices" :key="`${notice}-${idx}`">
                    {{ notice }}
                  </li>
                </ul>
              </section>

              <section class="sub-card" :class="{ highlight: sourcesHighlight }">
                <div class="sub-card-head">
                  <h4>资料来源</h4>
                  <span>{{ currentTaskSources.length }} 条</span>
                </div>

                <div v-if="currentTaskSources.length" class="source-list">
                  <a
                    v-for="(item, index) in currentTaskSources"
                    :key="`${item.title}-${index}`"
                    class="source-card"
                    :class="item.type"
                    :href="item.url || '#'"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <span class="source-type">
                      {{ sourceTypeText(item.type) }}
                    </span>
                    <strong>{{ item.title || item.url || `来源 ${index + 1}` }}</strong>
                    <small>{{ item.url }}</small>
                    <p v-if="item.snippet">{{ item.snippet }}</p>
                  </a>
                </div>

                <p v-else class="muted">暂无可用来源</p>
              </section>

              <section class="sub-card" :class="{ highlight: summaryHighlight }">
                <div class="sub-card-head">
                  <h4>任务总结</h4>
                </div>
                <pre class="content-pre">{{ currentTaskSummary || "暂无可用信息" }}</pre>
              </section>

              <section
                v-if="currentTaskToolCalls.length"
                class="sub-card"
                :class="{ highlight: toolHighlight }"
              >
                <div class="sub-card-head">
                  <h4>工具调用</h4>
                  <span>{{ currentTaskToolCalls.length }} 次</span>
                </div>

                <ul class="tool-list">
                  <li
                    v-for="entry in currentTaskToolCalls"
                    :key="`${entry.eventId}-${entry.timestamp}`"
                  >
                    <div class="tool-line">
                      <strong>#{{ entry.eventId }} {{ entry.agent }} → {{ entry.tool }}</strong>
                      <span v-if="entry.noteId">笔记：{{ entry.noteId }}</span>
                    </div>
                    <pre>{{ formatToolParameters(entry.parameters) }}</pre>
                    <pre v-if="entry.result">{{ formatToolResult(entry.result) }}</pre>
                  </li>
                </ul>
              </section>
            </article>
          </section>

          <!-- 最终报告 -->
          <section v-if="reportMarkdown" class="card report-card" :class="{ highlight: reportHighlight }">
            <div class="card-head">
              <div>
                <h3>最终研究报告</h3>
                <p>由任务总结与来源信息合成</p>
              </div>
              <button class="small-btn" @click="copyReport">复制报告</button>
            </div>
            <pre class="report-pre">{{ reportMarkdown }}</pre>
          </section>
        </template>
      </section>
    </section>
  </main>
</template>

<script lang="ts" setup>
import { computed, onBeforeUnmount, reactive, ref } from "vue";

import {
  runResearchStream,
  type ResearchStreamEvent
} from "./services/api";

interface SourceItem {
  title: string;
  url: string;
  snippet: string;
  raw: string;
  type: "local" | "web" | "other";
}

interface ToolCallLog {
  eventId: number;
  agent: string;
  tool: string;
  parameters: Record<string, unknown>;
  result: string;
  noteId: string | null;
  notePath: string | null;
  timestamp: number;
}

interface TodoTaskView {
  id: number;
  title: string;
  intent: string;
  query: string;
  status: string;
  summary: string;
  sourcesSummary: string;
  sourceItems: SourceItem[];
  notices: string[];
  noteId: string | null;
  notePath: string | null;
  toolCalls: ToolCallLog[];
}

const form = reactive({
  topic: "",
  searchApi: "hybrid_rag"
});

const loading = ref(false);
const error = ref("");
const progressLogs = ref<string[]>([]);
const logsCollapsed = ref(false);

const todoTasks = ref<TodoTaskView[]>([]);
const activeTaskId = ref<number | null>(null);
const reportMarkdown = ref("");

const summaryHighlight = ref(false);
const sourcesHighlight = ref(false);
const reportHighlight = ref(false);
const toolHighlight = ref(false);

let currentController: AbortController | null = null;

const TASK_STATUS_LABEL: Record<string, string> = {
  pending: "待执行",
  in_progress: "进行中",
  completed: "已完成",
  skipped: "已跳过",
  failed: "失败"
};

function formatTaskStatus(status: string): string {
  return TASK_STATUS_LABEL[status] ?? status;
}

function sourceTypeText(type: SourceItem["type"]): string {
  if (type === "local") return "本地知识库";
  if (type === "web") return "网络搜索";
  return "其他来源";
}

const totalTasks = computed(() => todoTasks.value.length);
const completedTasks = computed(() =>
  todoTasks.value.filter((task) => task.status === "completed").length
);

const progressPercent = computed(() => {
  if (!totalTasks.value) return 0;
  return Math.round((completedTasks.value / totalTasks.value) * 100);
});

const currentTask = computed(() => {
  if (activeTaskId.value !== null) {
    return todoTasks.value.find((task) => task.id === activeTaskId.value) ?? null;
  }
  return todoTasks.value[0] ?? null;
});

const currentTaskSources = computed(() => currentTask.value?.sourceItems ?? []);
const currentTaskSummary = computed(() => currentTask.value?.summary ?? "");
const currentTaskTitle = computed(() => currentTask.value?.title ?? "");
const currentTaskIntent = computed(() => currentTask.value?.intent ?? "");
const currentTaskQuery = computed(() => currentTask.value?.query ?? "");
const currentTaskToolCalls = computed(() => currentTask.value?.toolCalls ?? []);

const pulse = (flag: typeof summaryHighlight) => {
  flag.value = false;
  requestAnimationFrame(() => {
    flag.value = true;
    window.setTimeout(() => {
      flag.value = false;
    }, 1000);
  });
};

function parseSources(raw: string): SourceItem[] {
  if (!raw) return [];

  const items: SourceItem[] = [];
  const lines = raw.split("\n");
  let currentType: SourceItem["type"] = "other";

  const truncate = (value: string, max = 260) => {
    const trimmed = value.trim();
    return trimmed.length > max ? `${trimmed.slice(0, max)}…` : trimmed;
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) continue;

    if (trimmed.includes("本地知识库来源")) {
      currentType = "local";
      continue;
    }

    if (trimmed.includes("网络搜索来源")) {
      currentType = "web";
      continue;
    }

    if (trimmed.includes("其他来源")) {
      currentType = "other";
      continue;
    }

    if (/^\*/.test(trimmed) && trimmed.includes(" : ")) {
      const withoutBullet = trimmed.replace(/^\*\s*/, "");
      const [titlePart, urlPart] = withoutBullet.split(" : ");
      const url = urlPart?.trim() || "";
      let type = currentType;

      if (url.startsWith("local://")) type = "local";
      else if (url.startsWith("http://") || url.startsWith("https://")) type = "web";

      items.push({
        title: titlePart?.trim() || url,
        url,
        snippet: "",
        raw: "",
        type
      });
      continue;
    }

    const last = items[items.length - 1];
    if (last && !last.snippet) {
      last.snippet = truncate(trimmed);
    }
  }

  return items;
}

function extractOptionalString(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function ensureRecord(value: unknown): Record<string, unknown> {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  return {};
}

function applyNoteMetadata(
  task: TodoTaskView,
  payload: Record<string, unknown>
): void {
  const noteId = extractOptionalString(payload.note_id);
  if (noteId) task.noteId = noteId;

  const notePath = extractOptionalString(payload.note_path);
  if (notePath) task.notePath = notePath;
}

function formatToolParameters(parameters: Record<string, unknown>): string {
  try {
    return JSON.stringify(parameters, null, 2);
  } catch (error) {
    console.warn("无法格式化工具参数", error, parameters);
    return Object.entries(parameters)
      .map(([key, value]) => `${key}: ${String(value)}`)
      .join("\n");
  }
}

function formatToolResult(result: string): string {
  const trimmed = result.trim();
  const limit = 900;
  return trimmed.length > limit ? `${trimmed.slice(0, limit)}…` : trimmed;
}

async function copyReport() {
  if (!reportMarkdown.value) return;
  try {
    await navigator.clipboard.writeText(reportMarkdown.value);
    progressLogs.value.push("已复制最终报告");
  } catch {
    window.prompt("复制以下报告内容", reportMarkdown.value);
  }
}

function resetWorkflowState() {
  todoTasks.value = [];
  activeTaskId.value = null;
  reportMarkdown.value = "";
  progressLogs.value = [];
  summaryHighlight.value = false;
  sourcesHighlight.value = false;
  reportHighlight.value = false;
  toolHighlight.value = false;
  logsCollapsed.value = false;
}

function findTask(taskId: unknown): TodoTaskView | undefined {
  const numeric =
    typeof taskId === "number"
      ? taskId
      : typeof taskId === "string"
      ? Number(taskId)
      : NaN;

  if (Number.isNaN(numeric)) return undefined;
  return todoTasks.value.find((task) => task.id === numeric);
}

function upsertTaskMetadata(task: TodoTaskView, payload: Record<string, unknown>) {
  if (typeof payload.title === "string" && payload.title.trim()) {
    task.title = payload.title.trim();
  }
  if (typeof payload.intent === "string" && payload.intent.trim()) {
    task.intent = payload.intent.trim();
  }
  if (typeof payload.query === "string" && payload.query.trim()) {
    task.query = payload.query.trim();
  }
}

const handleSubmit = async () => {
  if (!form.topic.trim()) {
    error.value = "请输入研究主题";
    return;
  }

  if (currentController) {
    currentController.abort();
    currentController = null;
  }

  loading.value = true;
  error.value = "";
  resetWorkflowState();

  const controller = new AbortController();
  currentController = controller;

  const payload = {
    topic: form.topic.trim(),
    search_api: form.searchApi || undefined
  };

  try {
    await runResearchStream(
      payload,
      (event: ResearchStreamEvent) => {
        if (event.type === "status") {
          const message =
            typeof event.message === "string" && event.message.trim()
              ? event.message
              : "流程状态更新";

          progressLogs.value.push(message);

          const payload = event as Record<string, unknown>;
          const task = findTask(payload.task_id);
          if (task && message) {
            task.notices.push(message);
            applyNoteMetadata(task, payload);
          }
          return;
        }

        if (event.type === "todo_list") {
          const tasks = Array.isArray(event.tasks)
            ? (event.tasks as Record<string, unknown>[])
            : [];

          todoTasks.value = tasks.map((item, index) => {
            const rawId =
              typeof item.id === "number"
                ? item.id
                : typeof item.id === "string"
                ? Number(item.id)
                : index + 1;

            const id = Number.isFinite(rawId) ? Number(rawId) : index + 1;

            return {
              id,
              title:
                typeof item.title === "string" && item.title.trim()
                  ? item.title.trim()
                  : `任务${id}`,
              intent:
                typeof item.intent === "string" && item.intent.trim()
                  ? item.intent.trim()
                  : "探索与主题相关的关键信息",
              query:
                typeof item.query === "string" && item.query.trim()
                  ? item.query.trim()
                  : form.topic.trim(),
              status:
                typeof item.status === "string" && item.status.trim()
                  ? item.status.trim()
                  : "pending",
              summary: "",
              sourcesSummary: "",
              sourceItems: [],
              notices: [],
              noteId: extractOptionalString(item.note_id),
              notePath: extractOptionalString(item.note_path),
              toolCalls: []
            };
          });

          if (todoTasks.value.length) {
            activeTaskId.value = todoTasks.value[0].id;
            progressLogs.value.push("已生成任务清单");
          } else {
            progressLogs.value.push("未生成任务清单，使用默认任务继续");
          }
          return;
        }

        if (event.type === "task_status") {
          const payload = event as Record<string, unknown>;
          const task = findTask(event.task_id);
          if (!task) return;

          upsertTaskMetadata(task, payload);
          applyNoteMetadata(task, payload);

          const status =
            typeof event.status === "string" && event.status.trim()
              ? event.status.trim()
              : task.status;

          task.status = status;

          if (status === "in_progress") {
            task.summary = "";
            task.sourcesSummary = "";
            task.sourceItems = [];
            task.notices = [];
            activeTaskId.value = task.id;
            progressLogs.value.push(`开始执行任务：${task.title}`);
          } else if (status === "completed") {
            if (typeof event.summary === "string" && event.summary.trim()) {
              task.summary = event.summary.trim();
            }
            if (
              typeof event.sources_summary === "string" &&
              event.sources_summary.trim()
            ) {
              task.sourcesSummary = event.sources_summary.trim();
              task.sourceItems = parseSources(task.sourcesSummary);
            }
            progressLogs.value.push(`完成任务：${task.title}`);
            if (activeTaskId.value === task.id) {
              pulse(summaryHighlight);
              pulse(sourcesHighlight);
            }
          } else if (status === "skipped") {
            progressLogs.value.push(`任务跳过：${task.title}`);
          } else if (status === "failed") {
            progressLogs.value.push(`任务失败：${task.title}`);
          }
          return;
        }

        if (event.type === "sources") {
          const payload = event as Record<string, unknown>;
          const task = findTask(event.task_id);
          if (!task) return;

          const textCandidates = [
            payload.latest_sources,
            payload.sources_summary,
            payload.raw_context
          ];

          const latestText = textCandidates
            .map((value) => (typeof value === "string" ? value.trim() : ""))
            .find((value) => value);

          if (latestText) {
            task.sourcesSummary = latestText;
            task.sourceItems = parseSources(latestText);
            if (activeTaskId.value === task.id) pulse(sourcesHighlight);
            progressLogs.value.push(`已更新任务来源：${task.title}`);
          }

          if (typeof payload.backend === "string") {
            progressLogs.value.push(`当前使用搜索后端：${payload.backend}`);
          }

          applyNoteMetadata(task, payload);
          return;
        }

        if (event.type === "task_summary_chunk") {
          const payload = event as Record<string, unknown>;
          const task = findTask(event.task_id);
          if (!task) return;

          const chunk = typeof event.content === "string" ? event.content : "";
          task.summary += chunk;
          applyNoteMetadata(task, payload);

          if (activeTaskId.value === task.id) pulse(summaryHighlight);
          return;
        }

        if (event.type === "tool_call") {
          const payload = event as Record<string, unknown>;
          const eventId =
            typeof payload.event_id === "number"
              ? payload.event_id
              : Date.now();

          const agent =
            typeof payload.agent === "string" && payload.agent.trim()
              ? payload.agent.trim()
              : "Agent";

          const tool =
            typeof payload.tool === "string" && payload.tool.trim()
              ? payload.tool.trim()
              : "tool";

          const parameters = ensureRecord(payload.parameters);
          const result = typeof payload.result === "string" ? payload.result : "";
          const noteId = extractOptionalString(payload.note_id);
          const notePath = extractOptionalString(payload.note_path);

          const task = findTask(payload.task_id);
          if (task) {
            task.toolCalls.push({
              eventId,
              agent,
              tool,
              parameters,
              result,
              noteId,
              notePath,
              timestamp: Date.now()
            });

            if (noteId) task.noteId = noteId;
            if (notePath) task.notePath = notePath;

            progressLogs.value.push(`${agent} 调用了 ${tool}（任务 ${task.id}）`);

            if (activeTaskId.value === task.id) pulse(toolHighlight);
          } else {
            progressLogs.value.push(`${agent} 调用了 ${tool}`);
          }
          return;
        }

        if (event.type === "final_report") {
          const report =
            typeof event.report === "string" && event.report.trim()
              ? event.report.trim()
              : "";

          reportMarkdown.value = report || "报告生成失败，未获得有效内容";
          pulse(reportHighlight);
          progressLogs.value.push("最终报告已生成");
          return;
        }

        if (event.type === "error") {
          const detail =
            typeof event.detail === "string" && event.detail.trim()
              ? event.detail
              : "研究过程中发生错误";

          error.value = detail;
          progressLogs.value.push("研究失败，已停止流程");
        }
      },
      { signal: controller.signal }
    );

    if (!reportMarkdown.value) {
      reportMarkdown.value = "暂无生成的报告";
    }
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      progressLogs.value.push("已取消当前研究任务");
    } else {
      error.value = err instanceof Error ? err.message : "请求失败";
    }
  } finally {
    loading.value = false;
    if (currentController === controller) {
      currentController = null;
    }
  }
};

const cancelResearch = () => {
  if (!loading.value || !currentController) return;
  progressLogs.value.push("正在尝试取消当前研究任务…");
  currentController.abort();
};

const startNewResearch = () => {
  if (loading.value) {
    cancelResearch();
  }
  resetWorkflowState();
  form.topic = "";
  form.searchApi = "hybrid_rag";
  error.value = "";
};

onBeforeUnmount(() => {
  if (currentController) {
    currentController.abort();
    currentController = null;
  }
});
</script>

<style scoped>
.app-shell {
  min-height: 100vh;
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(circle at top left, rgba(79, 70, 229, 0.12), transparent 34%),
    radial-gradient(circle at top right, rgba(20, 184, 166, 0.1), transparent 30%),
    linear-gradient(135deg, #f7f4ee 0%, #eef2f6 46%, #f8fafc 100%);
  color: #111827;
  padding: 28px;
  box-sizing: border-box;
}

.aurora {
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0.62;
}

.aurora span {
  position: absolute;
  width: 420px;
  height: 420px;
  border-radius: 999px;
  filter: blur(96px);
  animation: float 28s infinite linear;
}

.aurora span:nth-child(1) {
  top: -160px;
  left: -120px;
  background: rgba(79, 70, 229, 0.18);
}

.aurora span:nth-child(2) {
  right: -140px;
  top: 120px;
  background: rgba(20, 184, 166, 0.14);
  animation-delay: -9s;
}

.aurora span:nth-child(3) {
  bottom: -150px;
  left: 40%;
  background: rgba(148, 163, 184, 0.16);
  animation-delay: -16s;
}

.workspace {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: 380px minmax(0, 1fr);
  gap: 22px;
  max-width: 1440px;
  margin: 0 auto;
  min-height: calc(100vh - 56px);
}

.control-panel,
.result-panel,
.card {
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid rgba(203, 213, 225, 0.68);
  box-shadow: 0 22px 60px rgba(15, 23, 42, 0.075);
  backdrop-filter: blur(18px);
}

.control-panel {
  border-radius: 28px;
  padding: 26px;
  display: flex;
  flex-direction: column;
  gap: 22px;
  align-self: stretch;
}

.brand {
  display: flex;
  gap: 14px;
  align-items: center;
}

.brand-icon {
  width: 54px;
  height: 54px;
  border-radius: 18px;
  display: grid;
  place-items: center;
  background: linear-gradient(135deg, #1e293b, #4f46e5);
  box-shadow: 0 16px 34px rgba(30, 41, 59, 0.22);
}

.brand-icon svg {
  width: 30px;
  height: 30px;
  fill: #fff;
}

.brand h1 {
  margin: 0;
  font-size: 25px;
  line-height: 1.1;
  letter-spacing: -0.04em;
  color: #111827;
}

.brand p {
  margin: 6px 0 0;
  font-size: 13px;
  color: #64748b;
  line-height: 1.5;
}

.research-form {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.field span {
  font-size: 13px;
  color: #475569;
  font-weight: 700;
}

textarea,
select {
  width: 100%;
  box-sizing: border-box;
  border-radius: 18px;
  border: 1px solid rgba(148, 163, 184, 0.34);
  background: rgba(255, 255, 255, 0.92);
  color: #111827;
  padding: 14px 15px;
  font-size: 14px;
  line-height: 1.65;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s, background 0.2s;
}

textarea {
  resize: vertical;
  min-height: 152px;
}

textarea:focus,
select:focus {
  border-color: rgba(79, 70, 229, 0.72);
  box-shadow: 0 0 0 4px rgba(79, 70, 229, 0.12);
  background: #fff;
}

.form-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.primary-btn,
.ghost-btn,
.small-btn {
  border: none;
  cursor: pointer;
  font-weight: 700;
  transition: transform 0.2s, box-shadow 0.2s, background 0.2s;
}

.primary-btn {
  min-height: 44px;
  padding: 0 20px;
  border-radius: 15px;
  display: inline-flex;
  gap: 10px;
  align-items: center;
  justify-content: center;
  color: #fff;
  background: linear-gradient(135deg, #1e293b, #4f46e5);
  box-shadow: 0 14px 28px rgba(30, 41, 59, 0.2);
}

.primary-btn:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 18px 36px rgba(30, 41, 59, 0.25);
}

.primary-btn:disabled {
  opacity: 0.7;
  cursor: not-allowed;
}

.ghost-btn,
.small-btn {
  min-height: 40px;
  padding: 0 16px;
  border-radius: 14px;
  color: #334155;
  background: rgba(148, 163, 184, 0.12);
  border: 1px solid rgba(148, 163, 184, 0.25);
}

.ghost-btn:hover,
.small-btn:hover {
  background: rgba(79, 70, 229, 0.09);
  color: #3730a3;
}

.small-btn {
  min-height: 34px;
  font-size: 13px;
}

.spinner {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: rgba(255, 255, 255, 0.9);
  stroke-linecap: round;
  animation: spin 1s linear infinite;
}

.quick-status {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.status-card {
  border-radius: 18px;
  background: rgba(248, 250, 252, 0.92);
  border: 1px solid rgba(226, 232, 240, 0.9);
  padding: 14px;
}

.status-label {
  display: block;
  color: #64748b;
  font-size: 12px;
  margin-bottom: 6px;
}

.status-card strong {
  font-size: 14px;
  color: #0f172a;
  word-break: break-all;
}

.progress-section {
  border-radius: 18px;
  padding: 16px;
  background: rgba(241, 245, 249, 0.82);
  border: 1px solid rgba(203, 213, 225, 0.7);
}

.progress-header {
  display: flex;
  justify-content: space-between;
  color: #334155;
  font-size: 13px;
  font-weight: 700;
  margin-bottom: 10px;
}

.progress-bar {
  width: 100%;
  height: 9px;
  border-radius: 999px;
  background: rgba(203, 213, 225, 0.72);
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #334155, #4f46e5);
  transition: width 0.4s ease;
}

.error-chip {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 12px 14px;
  border-radius: 16px;
  color: #b91c1c;
  background: rgba(254, 226, 226, 0.84);
  border: 1px solid rgba(248, 113, 113, 0.32);
  font-size: 13px;
}

.error-chip svg {
  width: 18px;
  height: 18px;
  fill: currentColor;
}

.tips-card {
  margin-top: auto;
  padding: 16px;
  border-radius: 20px;
  background: linear-gradient(135deg, #1e293b, #334155);
  color: #e5e7eb;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
}

.tips-card h3 {
  margin: 0 0 8px;
  font-size: 15px;
}

.tips-card p {
  margin: 0;
  color: #cbd5e1;
  font-size: 13px;
  line-height: 1.7;
}

.tips-card code {
  padding: 2px 7px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
}

.result-panel {
  border-radius: 28px;
  padding: 24px;
  overflow: auto;
  min-width: 0;
}

.result-header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: center;
  margin-bottom: 20px;
}

.eyebrow {
  margin: 0 0 6px;
  color: #4f46e5;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.12em;
  font-weight: 800;
}

.result-header h2 {
  margin: 0;
  font-size: 30px;
  letter-spacing: -0.04em;
  color: #111827;
}

.run-state {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  border-radius: 999px;
  padding: 9px 14px;
  background: rgba(148, 163, 184, 0.13);
  color: #475569;
  font-weight: 700;
  font-size: 13px;
}

.run-state.active {
  background: rgba(238, 242, 255, 0.95);
  color: #4338ca;
}

.run-dot {
  width: 9px;
  height: 9px;
  border-radius: 999px;
  background: #94a3b8;
}

.run-state.active .run-dot {
  background: #4f46e5;
  box-shadow: 0 0 0 6px rgba(79, 70, 229, 0.13);
  animation: pulse 1.6s infinite;
}

.empty-state {
  min-height: 560px;
  display: grid;
  place-items: center;
  text-align: center;
  color: #64748b;
}

.empty-icon {
  width: 72px;
  height: 72px;
  border-radius: 26px;
  display: grid;
  place-items: center;
  margin: 0 auto 16px;
  font-size: 42px;
  color: #4f46e5;
  background: rgba(238, 242, 255, 0.9);
}

.empty-state h3 {
  margin: 0 0 8px;
  color: #111827;
  font-size: 22px;
}

.empty-state p {
  margin: 0;
}

.card {
  border-radius: 22px;
  padding: 20px;
  margin-bottom: 18px;
}

.card-head,
.sub-card-head {
  display: flex;
  justify-content: space-between;
  gap: 14px;
  align-items: flex-start;
}

.card-head.compact {
  display: block;
}

.card-head h3,
.sub-card-head h4 {
  margin: 0;
  color: #111827;
}

.card-head p,
.sub-card-head span {
  margin: 6px 0 0;
  color: #64748b;
  font-size: 13px;
}

.flow-list {
  list-style: none;
  margin: 16px 0 0;
  padding: 0;
  max-height: 210px;
  overflow: auto;
}

.flow-list li {
  display: grid;
  grid-template-columns: 14px 1fr;
  gap: 10px;
  padding: 7px 0;
  color: #334155;
  font-size: 13px;
  line-height: 1.6;
}

.flow-list li span {
  width: 8px;
  height: 8px;
  margin-top: 7px;
  border-radius: 999px;
  background: linear-gradient(135deg, #334155, #4f46e5);
}

.flow-list p {
  margin: 0;
}

.main-grid {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}

.task-list {
  list-style: none;
  padding: 0;
  margin: 16px 0 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.task-item button {
  width: 100%;
  display: grid;
  grid-template-columns: auto 1fr auto;
  gap: 10px;
  align-items: center;
  padding: 13px;
  border: 1px solid rgba(226, 232, 240, 0.9);
  border-radius: 18px;
  background: rgba(248, 250, 252, 0.84);
  cursor: pointer;
  text-align: left;
  transition: border-color 0.2s, background 0.2s, transform 0.2s;
}

.task-item button:hover {
  transform: translateY(-1px);
  background: #fff;
}

.task-item.active button {
  border-color: rgba(79, 70, 229, 0.48);
  background: rgba(238, 242, 255, 0.86);
}

.task-index {
  color: #4f46e5;
  font-size: 12px;
  font-weight: 800;
}

.task-main {
  min-width: 0;
}

.task-main strong {
  display: block;
  color: #0f172a;
  font-size: 14px;
}

.task-main small {
  display: block;
  margin-top: 4px;
  color: #64748b;
  font-size: 12px;
  line-height: 1.5;
}

.task-status {
  white-space: nowrap;
  padding: 5px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 800;
  background: rgba(148, 163, 184, 0.18);
  color: #475569;
}

.task-status.in_progress {
  background: rgba(238, 242, 255, 0.95);
  color: #4338ca;
}

.task-status.completed {
  background: rgba(220, 252, 231, 0.95);
  color: #15803d;
}

.task-status.skipped,
.task-status.failed {
  background: rgba(254, 226, 226, 0.92);
  color: #b91c1c;
}

.task-detail-card {
  margin-bottom: 18px;
}

.task-detail-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 14px;
  margin-bottom: 16px;
}

.task-detail-head h3 {
  margin: 0;
  font-size: 20px;
  color: #111827;
}

.muted {
  color: #64748b;
  margin: 8px 0 0;
  line-height: 1.65;
}

.query-chip {
  max-width: 360px;
  border-radius: 999px;
  padding: 8px 12px;
  background: rgba(241, 245, 249, 0.92);
  color: #334155;
  border: 1px solid rgba(203, 213, 225, 0.85);
  font-size: 12px;
  line-height: 1.5;
}

.notice-box,
.sub-card {
  border-radius: 20px;
  padding: 16px;
  background: rgba(248, 250, 252, 0.88);
  border: 1px solid rgba(226, 232, 240, 0.88);
  margin-top: 14px;
}

.notice-box h4 {
  margin: 0 0 8px;
}

.notice-box ul {
  margin: 0;
  padding-left: 20px;
  color: #475569;
  line-height: 1.7;
}

.source-list {
  margin-top: 14px;
  display: grid;
  gap: 10px;
}

.source-card {
  display: block;
  text-decoration: none;
  color: inherit;
  border-radius: 18px;
  padding: 14px;
  border: 1px solid rgba(226, 232, 240, 0.94);
  background: #fff;
  transition: transform 0.2s, box-shadow 0.2s;
}

.source-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 14px 30px rgba(15, 23, 42, 0.08);
}

.source-card.local {
  border-color: rgba(47, 125, 98, 0.28);
  background: rgba(236, 248, 241, 0.82);
}

.source-card.web {
  border-color: rgba(79, 70, 229, 0.24);
  background: rgba(238, 242, 255, 0.82);
}

.source-type {
  display: inline-flex;
  margin-bottom: 8px;
  border-radius: 999px;
  padding: 4px 9px;
  font-size: 12px;
  font-weight: 800;
  color: #334155;
  background: rgba(255, 255, 255, 0.74);
}

.source-card strong {
  display: block;
  color: #0f172a;
  line-height: 1.45;
}

.source-card small {
  display: block;
  margin-top: 6px;
  color: #64748b;
  word-break: break-all;
}

.source-card p {
  margin: 8px 0 0;
  color: #475569;
  line-height: 1.6;
  font-size: 13px;
}

.content-pre,
.report-pre,
.tool-list pre {
  white-space: pre-wrap;
  word-break: break-word;
  margin: 14px 0 0;
  border-radius: 18px;
  padding: 16px;
  background: rgba(15, 23, 42, 0.04);
  border: 1px solid rgba(226, 232, 240, 0.86);
  color: #1f2937;
  font-size: 13px;
  line-height: 1.8;
  font-family: "JetBrains Mono", "Fira Code", Consolas, monospace;
  max-height: 420px;
  overflow: auto;
}

.report-card {
  margin-bottom: 0;
}

.report-pre {
  max-height: none;
  font-family: Inter, "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
  font-size: 14px;
  line-height: 1.9;
}

.tool-list {
  list-style: none;
  margin: 14px 0 0;
  padding: 0;
  display: grid;
  gap: 12px;
}

.tool-list li {
  border-radius: 16px;
  padding: 14px;
  background: #fff;
  border: 1px solid rgba(226, 232, 240, 0.9);
}

.tool-line {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  color: #334155;
  font-size: 13px;
}

.highlight {
  animation: glow 1s ease;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.22s ease, transform 0.22s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

@keyframes float {
  0% {
    transform: translate3d(0, 0, 0) rotate(0deg);
  }
  50% {
    transform: translate3d(8%, 5%, 0) rotate(6deg);
  }
  100% {
    transform: translate3d(0, 0, 0) rotate(0deg);
  }
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.55;
    transform: scale(1.35);
  }
}

@keyframes glow {
  0% {
    box-shadow: 0 0 0 rgba(79, 70, 229, 0);
    border-color: rgba(79, 70, 229, 0.58);
  }
  100% {
    box-shadow: 0 0 0 rgba(79, 70, 229, 0);
  }
}

@media (max-width: 1180px) {
  .workspace {
    grid-template-columns: 1fr;
  }

  .control-panel {
    position: relative;
  }

  .main-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .app-shell {
    padding: 14px;
  }

  .control-panel,
  .result-panel,
  .card {
    border-radius: 20px;
  }

  .quick-status {
    grid-template-columns: 1fr;
  }

  .result-header,
  .task-detail-head,
  .card-head {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>