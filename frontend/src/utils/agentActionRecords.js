import { reactive } from 'vue';

const recordsByThread = reactive(new Map());
const keyOf = (userId, threadId) => userId && threadId ? 'agent.action-records.' + userId + '.' + threadId : '';
export const actionNames = {
  run_weekly_board:'周报看板取数', create_draft:'新建研报草稿', sync_source:'同步数据源', extract_viewpoints:'提取候选观点',
  insert_basket:'插入研报素材', report_transition:'研报流程操作',
  generate_report_with_skill:'生成研报候选', save_chapter_draft:'保存章节候选',
};
export const actionStates = {
  preparing:'收到提议', pending:'待确认', running:'正在执行', failed:'执行失败',
  saved:'已完成', queued:'已排队', unknown:'结果待核对', interrupted:'未完成确认',
  staged:'已插入，待保存',
};

export function actionRecords(userId, threadId) {
  const key = keyOf(userId, threadId);
  if (!key) return [];
  if (!recordsByThread.has(key)) {
    let saved = [];
    try {
      const parsed = JSON.parse(sessionStorage.getItem(key));
      if (Array.isArray(parsed)) saved = parsed.map(record => ['running','preparing','staged'].includes(record.status)
        ? { ...record, status:'unknown', message:'上次对话或请求已中断，请到对应页面核对。' } : record);
    } catch { /* 会话存储不可用时保留当前页记录 */ }
    recordsByThread.set(key, saved);
  }
  return recordsByThread.get(key);
}
function persist(userId, threadId, entries) {
  const key = keyOf(userId, threadId);
  if (!key) return;
  recordsByThread.set(key, entries);
  try { sessionStorage.setItem(key, JSON.stringify(entries)); }
  catch { /* 会话存储不可用时保留当前页记录 */ }
}

export function registerAction(userId, threadId, proposal) {
  const id = crypto.randomUUID();
  const record = { id, action:proposal.action, parameters:proposal.parameters, status:'preparing', at:new Date().toISOString() };
  const existing = actionRecords(userId, threadId);
  persist(userId, threadId, [...existing.slice(-99), record]);
  return { id, userId, threadId };
}
export function updateAction(reference, update) {
  if (!reference) return;
  const { userId, threadId, id } = reference;
  const entries = actionRecords(userId, threadId);
  if (!entries.some(record => record.id === id)) return;
  persist(userId, threadId, entries.map(record => record.id === id ? {
    ...record, ...update, at:new Date().toISOString(),
  } : record));
}
export function clearActions(userId, threadId) {
  const key = keyOf(userId, threadId);
  recordsByThread.delete(key);
  try { sessionStorage.removeItem(key); } catch { /* 会话存储不可用 */ }
}

export function actionFailure(error) {
  return Number.isInteger(error?.status) && error.status >= 400 && error.status < 500
    ? { status:'failed', message:error.message }
    : { status:'unknown', message:'没有收到明确的执行结果，请到对应页面核对后再操作。' };
}

export function recordCandidateResult(userId, threadId, name, output) {
  if (!['generate_report_with_skill','save_chapter_draft'].includes(name)) return;
  let response;
  try { response = JSON.parse(output); } catch { return; }
  if (!response || typeof response !== 'object') return;
  if (typeof response.error === 'string') {
    const ref = registerAction(userId, threadId, {action:name, parameters:{}});
    updateAction(ref, {status:'failed', message:response.error});
    return;
  }
  const queued = name === 'generate_report_with_skill';
  const task = queued ? response.id : response.ok && response.task_id;
  if (typeof task !== 'string' || !task || !Number.isInteger(response.report_id)) return;
  const ref = registerAction(userId, threadId, {action:name, parameters:{report_id:response.report_id}});
  const route = {name:'editor', params:{id:response.report_id}, query:{ai:'1'}};
  if (!queued && response.section_id) route.query.section = response.section_id;
  updateAction(ref, {status:queued ? 'queued' : 'saved', route,
    message:(queued ? '生成候选任务已排队' : '章节候选已保存，待采用') + ' · 任务 ' + task});
}
