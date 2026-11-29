<template>
  <div class="agent-page">
    <PageContainer title="AI 问答">
      <template #actions>
        <span v-if="status?.configured" class="tiny agent-model">模型：{{ status.model }}</span>
        <el-button v-if="canGenerate" @click="jobsVisible = true">生成记录<span v-if="activeJobCount"> · {{ activeJobCount }} 进行中</span></el-button>
        <el-button :loading="threadsLoading" @click="loadThreads">刷新</el-button>
      </template>

    <el-drawer v-if="canGenerate" v-model="jobsVisible" title="研报生成记录" size="min(560px, 100vw)">
    <section class="report-workbench">
      <div class="report-workbench-head">
        <div><b>最近生成任务</b></div>
        <el-button :loading="jobsLoading" @click="loadReportJobs">刷新任务</el-button>
      </div>
      <p v-if="jobsError" role="alert">{{ jobsError }}</p>
      <p v-else-if="!reportJobs.length" class="caption">还没有生成任务。可在对话里指定已有草稿生成候选，也可从研报编辑器发起。</p>
      <div v-for="job in reportJobs" :key="job.id" class="report-job">
        <div><b>{{ job.title }}</b><span v-if="job.shared" class="caption"> · 协作任务 / {{ job.initiator }}</span><p class="caption">{{ (job.created_at || '').replace(/\.\d+(?= UTC$)/, '') }} · {{ job.result.stage || job.status }} · {{ job.result.completed || 0 }}/{{ job.result.total || 0 }} 章</p><p v-if="job.error" class="report-job-error">{{ job.error }}</p></div>
        <el-tag>{{ ['已完成','部分采用'].includes(job.status) ? '候选待确认' : job.status }}</el-tag>
        <el-button @click="openReportJob(job)">{{ ['已完成','部分采用'].includes(job.status) ? '查看候选' : '打开研报' }}</el-button>
      </div>
    </section>
    </el-drawer>

    <el-alert
      v-if="status && !status.configured"
      type="warning"
      show-icon
      :closable="false"
      class="agent-alert"
    >
      <template #title>Agent 模型未配置</template>
      管理员请在项目根目录 .env 设置 AGENT_API_KEY 与 AGENT_MODEL（未设置的项会回落到「系统设置 → 外部模型」的平台配置），重启后端后即可使用。
    </el-alert>

    <div v-if="status" class="agent-body">
      <aside class="panel agent-threads" aria-label="历史对话">
        <div class="agent-threads-head">
          <b>历史对话</b>
          <el-button size="small" type="primary" plain :disabled="streaming" @click="newThread">＋ 新对话</el-button>
        </div>
        <div v-if="threads.length" class="agent-thread-search">
          <el-input v-model="threadSearch" clearable size="small" placeholder="搜索对话标题" aria-label="搜索对话标题" />
        </div>
        <div class="agent-threads-scroll" :aria-busy="threadsLoading">
          <div
            v-for="t in filteredThreads"
            :key="t.id"
            class="agent-thread"
            :class="{ on: t.id === threadId }"
          >
            <button type="button" class="agent-thread-open" :disabled="streaming"
              :aria-current="t.id === threadId ? 'true' : undefined" @click="openThread(t)">
              <span class="ellipsis agent-thread-title" :title="t.title || '新对话'">{{ t.title || '新对话' }}</span>
              <span class="tiny">{{ shortTime(t.updated_at) }}</span>
            </button>
            <button class="agent-thread-del" type="button" :disabled="streaming"
              :aria-label="'删除对话 ' + (t.title || '新对话')" @click="removeThread(t)">删除</button>
          </div>
          <p v-if="threads.length && !filteredThreads.length" class="caption agent-threads-empty">没有匹配的对话</p>
          <p v-else-if="!threads.length && !threadsLoading" class="caption agent-threads-empty">
            还没有对话，点上方「＋ 新对话」开始
          </p>
        </div>
      </aside>

      <section class="panel agent-chat" aria-label="AI 对话">
        <header class="agent-chat-head">
          <div class="agent-chat-title"><el-icon><ChatDotRound /></el-icon><strong class="ellipsis">{{ activeThreadTitle }}</strong></div>
          <span v-if="readingThread || streaming" class="caption" role="status">{{ readingThread ? '正在加载历史对话' : '正在回答' }}</span>
          <el-button v-if="threadRecords.length" size="small" link @click="recordsVisible = !recordsVisible">
            {{ recordsVisible ? '收起操作记录' : '操作记录（' + threadRecords.length + '）' }}
          </el-button>
        </header>
        <div class="agent-messages" ref="scroller">
          <section v-if="recordsVisible && threadRecords.length" class="agent-records" aria-label="操作记录">
            <p class="caption">当前标签页记录 · {{ threadRecords.length }} 项</p>
            <article v-for="record in threadRecords" :key="record.id">
              <strong>{{ actionNames[record.action] }}</strong>
              <el-tag size="small">{{ actionStates[record.status] }}</el-tag>
              <span class="caption">{{ record.at ? new Date(record.at).toLocaleString('zh-CN') : '' }}</span>
              <p v-if="record.message">{{ record.message }}</p>
              <router-link v-if="record.route" :to="record.route">查看结果</router-link>
              <AgentActionCard v-if="record.status === 'pending' && !liveActionIds.has(record.id)"
                :proposal="record" :reference="{ id:record.id, userId:user.id, threadId }"
                @receipt="receipt => updateAction({ id:record.id, userId:user.id, threadId }, receipt)" />
            </article>
          </section>
          <div v-if="!messages.length && !readingThread" class="agent-welcome">
            <h3>{{ greeting }}，{{ userName }}</h3>
            <div class="agent-suggest" aria-label="常用请求">
              <button v-for="item in visibleSuggestions" :key="item.label" type="button" :disabled="!status.configured" @click="quick(item.prompt)">
                <el-icon><component :is="item.icon" /></el-icon>
                <span><strong>{{ item.label }}</strong><small>{{ item.prompt }}</small></span>
              </button>
            </div>
          </div>

          <template v-for="(m, i) in messages" :key="i">
            <div v-if="m.role === 'user'" class="agent-msg agent-msg-user">
              <div class="agent-bubble">{{ m.content }}</div>
            </div>
            <div v-else class="agent-msg agent-msg-ai">
              <div v-if="m.tools?.length" class="agent-tools">
                <span v-for="(t, j) in m.tools" :key="j" class="agent-tool" :title="t.output || '执行中…'">
                  {{ toolLabel(t.name) }}
                  <b v-if="t.output">{{ toolResultLabel(t.output) }}</b>
                  <span v-else class="agent-tool-running">…</span>
                </span>
              </div>
              <div v-if="m.content" class="agent-bubble" v-html="render(m.content)"></div>
              <div v-if="m.boards?.length" class="agent-action-list">
                <p>打开研究看板后，点击「取数并预览」核对变化，再选取研报素材。</p>
                <router-link v-for="board in m.boards" :key="board.id"
                  :to="{name:'weeklyCharts', query:{group:board.id}}">{{ board.name }}</router-link>
              </div>
              <div v-if="m.actions?.length" class="agent-action-list" aria-label="操作确认">
                <strong>操作确认</strong>
                <AgentActionCard v-for="(proposal, index) in m.actions" :key="index"
                  :proposal="proposal" :reference="proposal.reference" :disabled="m.streaming || !!m.error || blockedActionIds.has(proposal.reference.id)"
                  @receipt="receipt => updateAction(proposal.reference, receipt)" />
              </div>
              <div v-if="m.streaming && !m.content" class="agent-typing">
                <span></span><span></span><span></span>
              </div>
              <div v-if="m.error" class="agent-bubble agent-bubble-error">{{ m.error }}</div>
            </div>
          </template>
        </div>

        <div class="agent-input">
          <el-input
            ref="composer"
            v-model="input"
            aria-label="输入问题或操作请求"
            type="textarea"
            :autosize="{ minRows: 2, maxRows: 6 }"
            placeholder="输入问题或操作请求…"
            :disabled="streaming || readingThread || !status.configured"
            @keydown="onKey"
          />
          <div class="agent-input-bar">
            <span class="tiny">Ctrl / ⌘ + Enter 发送 · 系统操作需确认</span>
            <span class="grow"></span>
            <el-button v-if="streaming" @click="stop">停止</el-button>
            <el-button v-else type="primary" :disabled="!input.trim() || readingThread || !status.configured" @click="send">发送</el-button>
          </div>
        </div>
      </section>
    </div>
    </PageContainer>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue';
import { useRouter } from 'vue-router';
import { ChatDotRound, DataLine, DocumentAdd, Search, Refresh, Tickets, FolderOpened } from '@element-plus/icons-vue';
import AgentActionCard from '../components/AgentActionCard.vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import PageContainer from '../components/PageContainer.vue';
import { api, del } from '../api';
import { user } from '../store/session';
import { actionNames, actionStates, actionRecords, clearActions, registerAction, updateAction, recordCandidateResult } from '../utils/agentActionRecords';

const TOOL_LABELS = {
  prepare_system_action: '准备系统操作',
  find_weekly_boards: '查找研究看板',
  list_reports: '检索研报',
  get_report: '读取研报',
  search_indicators: '检索指标',
  query_indicator: '查询指标数据',
  list_commodities: '查询品种库',
  search_library: '检索资料库',
  save_chapter_draft: '保存章节候选',
};

const suggestions = [
  { label:'查指标', prompt:'查一下铜库存最近的走势，标出来源和日期', icon:DataLine },
  { label:'查研报', prompt:'找出最近发布的铜研报并总结观点', icon:Search },
  { label:'新建草稿', writer:true, prompt:'帮我新建一篇铜周报草稿', icon:DocumentAdd },
  { label:'同步数据', writer:true, prompt:'帮我同步同花顺数据', icon:Refresh },
  { label:'提取观点', writer:true, prompt:'提取最近一周已发布研报的候选观点', icon:Tickets },
  { label:'更新周报', writer:true, prompt:'帮我打开铜周报看板，准备更新本周研报', icon:Tickets },
  { label:'插入素材', prompt:'把素材篮里的内容插入《铜周报》', icon:FolderOpened },
];

const status = ref(null);
const threads = ref([]);
const threadsLoading = ref(false);
const threadId = ref('');
const messages = ref([]);
const recordsVisible = ref(false);
const threadRecords = computed(() => actionRecords(user.value.id, threadId.value));
const blockedActionIds = computed(() => new Set(threadRecords.value.filter(record =>
  ['unknown','interrupted','staged'].includes(record.status)).map(record => record.id)));
const liveActionIds = computed(() => new Set(messages.value.flatMap(message =>
  (message.actions || []).map(proposal => proposal.reference.id))));

const input = ref('');
const composer = ref(null), threadSearch = ref(''), readingThread = ref(false);
let threadLoad = 0;
const filteredThreads = computed(() => {
  const query = threadSearch.value.trim().toLowerCase();
  return threads.value.filter(item => !query || (item.title || '新对话').toLowerCase().includes(query));
});
const activeThreadTitle = computed(() => threads.value.find(item => item.id === threadId.value)?.title || '新对话');
const streaming = ref(false);
const router = useRouter();
const jobsVisible = ref(false);
const activeJobCount = computed(() => reportJobs.value.filter(j => ['排队中','运行中'].includes(j.status)).length);
const canGenerate = computed(() => ['admin', 'researcher'].includes(user.value.role));
const visibleSuggestions = computed(() => suggestions.filter(item => !item.writer || canGenerate.value));
const reportJobs = ref([]);
const jobsLoading = ref(false);
const jobsError = ref('');
let jobsTimer;
let disposed = false;
const openReportJob = job => router.push({name:'editor',params:{id:job.report_id},query:job.editable ? {ai:'1'} : {}});
async function loadReportJobs() {
  if (!canGenerate.value || jobsLoading.value || disposed) return;
  jobsLoading.value = true;
  try {
    const result = await api('report-ai/recent-jobs');
    if (!disposed) { reportJobs.value = result.jobs || []; jobsError.value = ''; }
  } catch (error) {
    if (!disposed) jobsError.value = error.message || '生成任务加载失败';
  } finally {
    jobsLoading.value = false;
    clearTimeout(jobsTimer);
    if (!disposed && reportJobs.value.some(j => ['排队中','运行中'].includes(j.status))) jobsTimer = setTimeout(loadReportJobs, 5000);
  }
}
const scroller = ref(null);
let controller = null;

const userName = computed(() => user.value.name || '同事');
const greeting = computed(() => {
  const hour = new Date().getHours();
  if (hour < 6) return '夜深了';
  if (hour < 12) return '早上好';
  if (hour < 18) return '下午好';
  return '晚上好';
});

function toolLabel(name) {
  return TOOL_LABELS[name] || name;
}

function toolResultLabel(output) {
  try { return JSON.parse(output)?.error ? '失败' : '已返回'; }
  catch { return '已返回'; }
}

function shortTime(value) {
  if (!value) return '';
  // 线程时间是 UTC 文本（YYYY-MM-DD HH:MM:SS UTC），展示成年月日即可
  return (value || '').slice(0, 10);
}

/* 极简 Markdown：标题加粗、**加粗**、- 列表；先转义再替换，不引入渲染库。 */
function render(text) {
  const esc = String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  return esc.replace(/^#{2,4}\s*(.+)$/gm, '<b>$1</b>')
    .replace(/^[-*]\s+(.+)$/gm, '· $1')
    .replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>');
}

function scrollBottom() {
  nextTick(() => {
    const el = scroller.value;
    if (el) el.scrollTop = el.scrollHeight;
  });
}

async function loadStatus() {
  try {
    status.value = await api('agent/status');
  } catch (error) {
    ElMessage.error(error.message || '读取 Agent 状态失败');
    status.value = { configured: false };
  }
}

async function loadThreads() {
  threadsLoading.value = true;
  try {
    threads.value = (await api('agent/threads')).threads || [];
  } catch (error) {
    ElMessage.error(error.message || '读取对话线程失败');
  } finally {
    threadsLoading.value = false;
  }
}

async function openThread(t) {
  if (streaming.value) return;
  const request = ++threadLoad;
  readingThread.value = true;
  threadId.value = t.id;
  recordsVisible.value = false;
  messages.value = [];
  try {
    const result = await api(`agent/threads/${t.id}/messages`);
    if (request !== threadLoad) return;
    messages.value = (result.messages || []).map(m => ({ role: m.role, content: m.content }));
    scrollBottom();
  } catch (error) {
    if (request === threadLoad) ElMessage.error(error.message || '读取历史消息失败');
  } finally {
    if (request === threadLoad) readingThread.value = false;
  }
}

async function newThread() {
  if (streaming.value) return;
  threadLoad++;
  readingThread.value = false;
  threadId.value = '';
  recordsVisible.value = false;
  messages.value = [];
  input.value = '';
  nextTick(() => composer.value?.focus?.());
}

async function removeThread(t) {
  try {
    await ElMessageBox.confirm(`删除对话「${t.title || '新对话'}」？记忆一并清除，不可恢复。`, '删除线程', {
      confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning',
    });
  } catch {
    return;
  }
  try {
    await del(`agent/threads/${t.id}`);
    clearActions(user.value.id, t.id);
    if (threadId.value === t.id) await newThread();
    await loadThreads();
  } catch (error) {
    ElMessage.error(error.message || '删除失败');
  }
}

function quick(text) {
  if (streaming.value) return;
  input.value = text;
  nextTick(() => composer.value?.focus?.());
}

function onKey(event) {
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
    event.preventDefault();
    send();
  }
}

async function ensureThread(title) {
  if (threadId.value) return threadId.value;
  const created = await api('agent/threads', { title: title.slice(0, 60) });
  threadId.value = created.id;
  await loadThreads();
  return created.id;
}

function workflowContext(tid) {
  const records = [...actionRecords(user.value.id, tid)].reverse();
  const run = records.find(item => item.action === 'run_weekly_board' && item.status === 'saved');
  const target = records.find(item => item.reportId && ['saved','staged'].includes(item.status));
  return {run_id:Number(run?.route?.query?.run) || null,
    report_id:target?.reportId || null, section_id:target?.sectionId || ''};
}

async function send() {
  const text = input.value.trim();
  if (!text || streaming.value || readingThread.value || !status.value?.configured) return;
  const reply = reactive({ role: 'assistant', content: '', tools: [], actions: [], boards: [], error: '', streaming: true });
  messages.value.push({ role: 'user', content: text });
  input.value = '';
  messages.value.push(reply);
  streaming.value = true;
  controller = new AbortController();
  scrollBottom();
  try {
    const tid = await ensureThread(text);
    const res = await fetch('/api/agent/chat', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ thread_id: tid, message: text, workflow_context:workflowContext(tid) }),
      signal: controller.signal,
    });
    if (!res.ok || !res.body) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || `请求失败（${res.status}）`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let ended = false;
    while (!ended) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buffer.indexOf('\n\n')) >= 0) {
        const chunk = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        for (const line of chunk.split('\n')) {
          if (!line.startsWith('data: ')) continue;
          let event;
          try {
            event = JSON.parse(line.slice(6));
          } catch {
            continue;
          }
          if (event.type === 'start') threadId.value = event.thread_id;
          else if (event.type === 'token') { reply.content += event.content; scrollBottom(); }
          else if (event.type === 'tool_start') reply.tools.push({ name: event.name, args: event.args, output: '' });
          else if (event.type === 'tool_end') {
            const tool = [...reply.tools].reverse().find(item => item.name === event.name && !item.output);
            if (tool) tool.output = event.output;
            recordCandidateResult(user.value.id, tid, event.name, event.output);
            if (event.name === 'find_weekly_boards') {
              try {
                const { boards } = JSON.parse(event.output);
                if (Array.isArray(boards)) reply.boards = boards.filter(board => typeof board.id === 'string' && typeof board.name === 'string');
              } catch { /* 无可核对的工具结果时不展示链接 */ }
            }
            if (event.name === 'prepare_system_action') {
              try {
                const proposal = JSON.parse(event.output);
                if (proposal.status === 'awaiting_confirmation' && proposal.parameters &&
                    ['create_draft','sync_source','extract_viewpoints','insert_basket','report_transition','run_weekly_board'].includes(proposal.action) &&
                    !reply.actions.some(item => item.action === proposal.action && JSON.stringify(item.parameters) === JSON.stringify(proposal.parameters))) {
                  reply.actions.push({ ...proposal, reference:registerAction(user.value.id, tid, proposal) });
                }
              } catch { /* 非结构化工具结果不生成操作卡 */ }
            }
          } else if (event.type === 'error') reply.error = event.message;
          else if (event.type === 'done') ended = true;
        }
      }
    }
    if (!ended) throw new Error('对话连接中断，未确认的操作已停用。');
    reply.streaming = false;
    for (const proposal of reply.actions) updateAction(proposal.reference, {
      status:reply.error ? 'interrupted' : 'pending',
    });
    loadThreads(); // 标题与活跃时间可能已更新
  } catch (error) {
    for (const proposal of reply.actions) updateAction(proposal.reference, { status:'interrupted' });
    if (reply.actions.length && error.name === 'AbortError') reply.error = '已停止回答，未确认的操作已停用。';
    reply.streaming = false;
    if (error.name === 'AbortError') {
      reply.error ||= reply.content ? '' : '已停止本次回答';
    } else {
      reply.error = error.message || '请求失败';
      ElMessage.error(reply.error);
    }
  } finally {
    streaming.value = false;
    controller = null;
    scrollBottom();
  }
}

function stop() {
  if (controller) controller.abort();
}

onMounted(() => {
  loadReportJobs();
  loadStatus();
  loadThreads();
});
onUnmounted(() => { disposed = true; clearTimeout(jobsTimer); stop(); });
</script>

<style scoped>
.agent-model { padding: 5px 9px; border-radius: 16px; background: var(--el-fill-color-light); }
.agent-body { grid-template-columns: minmax(210px, 245px) minmax(0, 1fr); gap: 12px; }
.agent-threads, .agent-chat { min-width: 0; min-height: 0; }
.agent-thread-search { padding: 8px 12px 4px; }
.agent-thread { flex-direction: row; align-items: center; gap: 4px; padding: 2px 4px; }
.agent-thread-open { flex: 1; min-width: 0; display: grid; gap: 3px; padding: 7px 6px; border: 0; background: none; text-align: left; cursor: pointer; }
.agent-thread-del { display: inline; visibility: hidden; border: 0; background: none; font-size: 12px; }
.agent-thread:hover .agent-thread-del, .agent-thread:focus-within .agent-thread-del { visibility: visible; }
.agent-chat-head { flex: none; display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 11px 16px; border-bottom: 1px solid var(--el-border-color-lighter); }
.agent-chat-title { display: flex; align-items: center; gap: 8px; min-width: 0; }
.agent-chat-title .el-icon { color: var(--el-color-primary); }
.agent-messages { padding-inline: clamp(12px, 3vw, 35px); min-height: 0; }
.agent-msg-ai .agent-bubble { max-width: min(100%, 760px); }
.agent-records { padding: 12px; border: 1px solid var(--el-border-color-light); border-radius: 8px; }
.agent-records article { padding: 6px 0; border-top: 1px solid var(--el-border-color-lighter); }
.agent-records article strong, .agent-records article .el-tag { margin-right: 8px; }
.agent-action-list { width: min(100%, 760px); margin: 8px 0; padding: 10px; background: var(--el-color-primary-light-9); border-radius: 8px; }
.report-workbench-head,.report-job { display:flex; align-items:center; gap:12px; }
.report-workbench-head>div,.report-job>div { flex:1; min-width:0; }
.report-workbench p { margin:8px 0; line-height:1.6; }
.report-job { padding:18px 0; border-bottom:1px solid var(--el-border-color-lighter); flex-wrap:wrap; }
.report-job>div { flex-basis:100%; }
.report-job-error { color:var(--el-color-danger); overflow-wrap:anywhere; }
.agent-welcome { width: min(100%, 720px); max-width: 720px; text-align: left; padding-block: 14px; }
.agent-welcome h3 { font-size: clamp(19px, 2.5vw, 26px); font-weight: 600; color: var(--ink-1); }
.agent-suggest { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 16px; }
.agent-suggest button { display: flex; gap: 10px; align-items: flex-start; padding: 10px; text-align: left; }
.agent-suggest span { display: grid; gap: 3px; }
.agent-suggest button .el-icon { flex: none; padding-top: 2px; color: var(--el-color-primary); }
.agent-suggest small { color: var(--el-text-color-secondary); }
.agent-suggest button:disabled { cursor: default; opacity: .6; }
.agent-input-bar .tiny { overflow-wrap: anywhere; }
@media (max-width: 900px) {
  .agent-body { grid-template-columns: minmax(0, 1fr); height: auto; }
  .agent-threads { max-height: 220px; }
  .agent-thread-del { visibility: visible; }
  .agent-chat { min-height: 450px; }
}
@media (max-width: 560px) {
  .agent-suggest { grid-template-columns: minmax(0, 1fr); }
}
</style>
