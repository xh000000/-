export const REPORT_BLOCK_LIMIT = 150;
const KEY = 'research.analysis.pending';

export function stageAnalysis(reportId, sectionId, analysis) {
  sessionStorage.setItem(KEY, JSON.stringify({ reportId, sectionId, analysis }));
}

export function stageAnalysisBatch(reportId, sectionId, analyses) {
  sessionStorage.setItem(KEY, JSON.stringify({ reportId, sectionId, analyses }));
}

export function stageResearchBasket(reportId, sectionId, materials, actionReference) {
  sessionStorage.setItem(KEY, JSON.stringify({ reportId, sectionId, materials, actionReference }));
}

export function stageCalendarCitation(reportId, sectionId, text) {
  sessionStorage.setItem(KEY, JSON.stringify({ reportId, sectionId, calendarText: text }));
}

export function editableReportTargets(reports, userId) {
  function parse(value) {
    try { return typeof value === 'string' ? JSON.parse(value) : value; } catch { return null; }
  }
  return reports.flatMap(report => {
    if (!['草稿', '已退回'].includes(report.status) || report.can_edit === false) return [];
    const shared = parse(report.metadata)?.collaboration === 'shared';
    const allSections = parse(report.document)?.sections || [];
    const sections = allSections.filter(item =>
      shared ? item.state !== '已提交' && (item.editors || []).includes(userId) : report.author === userId);
    const blockCount = allSections.reduce((count, section) => count + (section.blocks?.length || 0), 0);
    return sections.length ? [{ id: report.id, title: report.title, sections, blockCount }] : [];
  });
}

export function takeAnalysis(reportId) {
  const raw = sessionStorage.getItem(KEY);
  if (!raw) return null;
  try {
    const item = JSON.parse(raw);
    if (String(item.reportId) !== String(reportId)) return null;
    sessionStorage.removeItem(KEY);
    return item;
  } catch {
    sessionStorage.removeItem(KEY);
    return null;
  }
}

export function analysisPlot(samples, kind, fit) {
  if (!samples.length) return null;
  const timeline = kind === 'spread' || kind === 'term';
  const points = samples.map((sample, i) => [kind === 'term' ? Date.parse(sample[0]) : timeline ? i : sample[1], timeline ? sample[3] : sample[2]]);
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const [x, y] of points) {
    minX = Math.min(minX, x); maxX = Math.max(maxX, x);
    minY = Math.min(minY, y); maxY = Math.max(maxY, y);
  }
  const fitY = fit ? [fit.slope * minX + fit.intercept, fit.slope * maxX + fit.intercept] : null;
  if (fitY?.every(Number.isFinite)) {
    minY = Math.min(minY, ...fitY); maxY = Math.max(maxY, ...fitY);
  }
  const x = value => 40 + (maxX === minX ? 240 : (value - minX) / (maxX - minX) * 480);
  const y = value => 192 - (maxY === minY ? 90 : (value - minY) / (maxY - minY) * 180);
  const step = Math.ceil(points.length / 599);
  const coordinates = points.filter((_, i) => i % step === 0 || i === points.length - 1)
    .map(([a, b]) => [x(a), y(b)]).filter(row => row.every(Number.isFinite));
  return { points: coordinates, line: fitY?.every(Number.isFinite) ? [y(fitY[0]), y(fitY[1])] : null,
    timeline, low: minY, high: maxY };
}
