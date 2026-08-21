const TOKEN = document.querySelector('meta[name="interview-token"]').content;
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[char]);

let state = { positions: [], candidates: [], questions: [], interviews: [], system: {} };
let section = 'overview';
let positionId = null;
let candidateId = null;
let candidateTab = 'evidence';

async function request(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { 'X-Interview-Token': TOKEN, ...(options.headers || {}) }
  });
  const body = await response.json();
  if (!response.ok || body.ok === false) throw new Error(body.error || '操作失败');
  return body.result ?? body;
}

async function load({ quiet = false } = {}) {
  try {
    state = await request('/api/snapshot');
    if (!positionId && state.positions.length) positionId = state.positions[0].id;
    render();
    if (!quiet) showNotice('数据已更新');
  } catch (error) {
    showNotice(error.message, true);
  }
}

function showNotice(text, error = false) {
  $('#notice').innerHTML = text ? `<div class="notice ${error ? 'error' : ''}">${escapeHtml(text)}</div>` : '';
  if (text && !error) setTimeout(() => { if ($('#notice')) $('#notice').innerHTML = ''; }, 2200);
}

function render() {
  updateChrome();
  renderSidebar();
  const position = state.positions.find((item) => item.id === positionId);
  const candidate = state.candidates.find((item) => item.id === candidateId);

  if (candidate && position) {
    setHeading('候选人详情', candidate.name);
    $('#content').innerHTML = candidateDetail(position, candidate);
    wireCandidate(candidate);
    return;
  }
  if (section === 'candidates') {
    setHeading('人才库', '所有候选人');
    $('#content').innerHTML = allCandidatesView();
    wireCandidateCards();
    return;
  }
  if (section === 'interviews') {
    setHeading('日程中心', '面试安排');
    $('#content').innerHTML = interviewsView();
    wireInterviewList();
    return;
  }
  if (section === 'position' && position) {
    setHeading('招聘岗位', position.title);
    $('#content').innerHTML = positionView(position);
    wirePosition(position);
    return;
  }
  setHeading('招聘工作台', '面试流程总览');
  $('#content').innerHTML = overviewView();
  wireOverview();
}

function updateChrome() {
  $('#today').textContent = new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric', month: 'long', day: 'numeric', weekday: 'short'
  }).format(new Date());
  $('#candidate-count').textContent = state.candidates.length;
  $('#interview-count').textContent = state.interviews.length;
  const tmeetReady = Boolean(state.system?.tmeet_available);
  $('#tmeet-dot').classList.toggle('ok', tmeetReady);
  $('#tmeet-status').textContent = tmeetReady ? '已检测到本机工具' : '未检测到，请运行 doctor';
  $$('.main-nav button').forEach((button) => button.classList.toggle('active', button.dataset.section === section));
}

function setHeading(kicker, title) {
  $('#breadcrumb').textContent = kicker;
  $('#page-title').textContent = title;
}

function renderSidebar() {
  $('#positions').innerHTML = state.positions.length
    ? state.positions.map((position) => {
        const count = state.candidates.filter((candidate) => candidate.position_id === position.id).length;
        return `<button class="position-link ${section === 'position' && position.id === positionId ? 'active' : ''}" data-position="${position.id}">
          <i class="position-dot ${position.status === 'active' ? 'active' : ''}"></i>
          <span>${escapeHtml(position.title)}</span><small>${count}</small>
        </button>`;
      }).join('')
    : '<div class="sidebar-label">暂无岗位</div>';
  $$('[data-position]').forEach((button) => {
    button.onclick = () => {
      positionId = button.dataset.position;
      candidateId = null;
      section = 'position';
      render();
    };
  });
}

function overviewView() {
  const activePositions = state.positions.filter((item) => item.status === 'active').length;
  const readyCandidates = state.candidates.filter((item) => item.status === 'ready').length;
  const completedInterviews = state.interviews.filter((item) => item.status === 'ready').length;
  const pending = state.candidates.filter((item) => ['pending_analysis', 'needs_text'].includes(item.status)).length
    + state.interviews.filter((item) => item.status === 'pending_evaluation').length;
  const recentCandidates = [...state.candidates].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 5);
  const upcoming = [...state.interviews].sort((a, b) => a.start_at.localeCompare(b.start_at)).slice(0, 5);

  return `
    <section class="panel welcome-hero">
      <div class="welcome-copy"><p class="kicker">EVIDENCE-BASED HIRING</p><h2>让每场面试都有清晰依据</h2>
        <p>从岗位标准、简历证据到腾讯会议转写，把候选人的完整评估过程放在同一个本地工作台中。</p>
        <div class="hero-actions"><button class="primary light" data-new-position>创建第一个岗位</button><button class="quiet" data-open-codex>复制 Codex 指令</button></div>
      </div>
      <div class="hero-visual"><div class="orbit"><span class="orbit-node node-a">JD</span><span class="orbit-node node-b">会</span><span class="orbit-node node-c">历</span><div class="orbit-core">AI</div></div></div>
    </section>
    <section class="metrics">
      ${metric('招聘中岗位', activePositions, '岗位标准已确认', '◇')}
      ${metric('候选人', state.candidates.length, `${readyCandidates} 人已完成初筛`, '◎')}
      ${metric('面试', state.interviews.length, `${completedInterviews} 场已完成评估`, '▣')}
      ${metric('待处理', pending, pending ? '需要回到 Codex 处理' : '当前流程无积压', '✦')}
    </section>
    <section class="panel panel-pad"><div class="section-head"><div><h3>招聘流程</h3><p>面试助手会在每个阶段保留可复核证据</p></div></div>
      <div class="pipeline">${pipelineStep(1, '定义岗位', '拆解必备项和加分项')}${pipelineStep(2, '简历初筛', '逐项引用简历证据')}${pipelineStep(3, '结构化面试', '问题清单避免遗漏')}${pipelineStep(4, '会后评估', '基于转写生成结论')}</div>
    </section>
    <section class="dashboard-grid">
      <div class="panel panel-pad"><div class="section-head"><div><h3>最近候选人</h3><p>按最近添加时间展示</p></div><button class="text-button" data-nav="candidates">查看全部</button></div>
        ${recentCandidates.length ? `<div class="activity-list">${recentCandidates.map(activityCandidate).join('')}</div>` : emptyInline('还没有候选人', '先创建岗位并上传简历')}
      </div>
      <div class="panel panel-pad"><div class="section-head"><div><h3>接下来</h3><p>近期面试安排</p></div><button class="text-button" data-nav="interviews">日程中心</button></div>
        ${upcoming.length ? `<div class="meeting-list">${upcoming.map(activityMeeting).join('')}</div>` : `<div class="onboarding">${onboardingItem(1,'创建岗位','粘贴JD并确认评分标准')}${onboardingItem(2,'添加候选人','批量上传PDF或DOCX简历')}${onboardingItem(3,'安排面试','由本机tmeet创建会议')}</div>`}
      </div>
    </section>`;
}

function metric(label, value, note, icon) {
  return `<div class="panel metric"><div><small>${label}</small><strong>${value}</strong><p>${note}</p></div><span class="metric-icon">${icon}</span></div>`;
}
function pipelineStep(number, title, note) { return `<div class="pipeline-step"><span>0${number}</span><strong>${title}</strong><small>${note}</small></div>`; }
function onboardingItem(number, title, note) { return `<div class="onboarding-item"><span>${number}</span><div><strong>${title}</strong><small>${note}</small></div></div>`; }
function emptyInline(title, note) { return `<div class="empty-block"><div><div class="empty-illustration">＋</div><h3>${title}</h3><p>${note}</p></div></div>`; }

function activityCandidate(candidate) {
  const position = state.positions.find((item) => item.id === candidate.position_id);
  return `<button class="activity-item" data-candidate="${candidate.id}"><span class="avatar">${escapeHtml(candidate.name.slice(0, 1))}</span><span><strong>${escapeHtml(candidate.name)}</strong><small>${escapeHtml(position?.title || '未知岗位')} · ${statusLabel(candidate.status)}</small></span><b class="mini-score">${candidate.resume_score ?? '—'}</b></button>`;
}

function activityMeeting(interview) {
  const candidate = state.candidates.find((item) => item.id === interview.candidate_id);
  return `<button class="meeting-item" data-interview-candidate="${interview.candidate_id}"><span class="avatar">${formatDay(interview.start_at)}</span><span><strong>${escapeHtml(candidate?.name || interview.subject)}</strong><small>${formatTime(interview.start_at)} · ${statusLabel(interview.status)}</small></span><span>›</span></button>`;
}

function positionView(position) {
  const candidates = state.candidates.filter((item) => item.position_id === position.id).sort((a, b) => (b.resume_score ?? -1) - (a.resume_score ?? -1));
  const interviews = state.interviews.filter((interview) => candidates.some((candidate) => candidate.id === interview.candidate_id));
  const ready = candidates.filter((item) => item.status === 'ready').length;
  const rubric = position.rubric;
  return `
    <section class="panel position-hero"><div><span class="status-pill ${position.status}">${position.status === 'closed' ? '已关闭' : rubric ? '● 招聘进行中' : '准备评分标准'}</span><h2>${escapeHtml(position.title)}</h2><p>${escapeHtml(rubric?.role_summary || '岗位已经保存，下一步让 Codex 根据 JD 生成统一评分标准。')}</p></div>
      <div class="position-actions"><button class="secondary" data-upload ${position.status === 'closed' ? 'disabled' : ''}>上传简历</button>${position.status === 'closed' ? '<button class="secondary" data-extend>延长30天</button>' : '<button class="danger-button" data-close-position>关闭岗位</button>'}</div>
    </section>
    <section class="metrics">
      ${metric('候选人数', candidates.length, `${ready} 人已完成分析`, '◎')}
      ${metric('已安排面试', interviews.length, `${interviews.filter((item) => item.status === 'ready').length} 场已评估`, '▣')}
      ${metric('平均简历分', average(candidates.map((item) => item.resume_score)), '仅统计已分析候选人', '↗')}
      ${metric('待处理', candidates.filter((item) => item.status !== 'ready').length, '等待 Codex 分析', '✦')}
    </section>
    ${!rubric ? promptBox(`请用面试助手分析岗位 ${position.id}，生成并保存评分标准。`) : `
      <section class="panel panel-pad"><div class="section-head"><div><h3>岗位评分标准</h3><p>必备项占70%，加分项占30%</p></div><span class="status-pill active">✓ 已确认</span></div>
        <div class="rubric-grid">${rubric.criteria.map(rubricCard).join('')}</div>
      </section>`}
    <section class="panel candidate-table"><div class="section-head panel-pad"><div><h3>候选人排名</h3><p>排序用于快速查看，不代表自动淘汰</p></div><button class="primary" data-upload ${!rubric || position.status === 'closed' ? 'disabled' : ''}>＋ 添加候选人</button></div>
      ${candidates.length ? `<div class="table-head"><span>排名</span><span>候选人</span><span>简历分</span><span>完成度</span><span>状态</span><span></span></div>${candidates.map(candidateRow).join('')}` : emptyInline('还没有候选人', rubric ? '上传简历开始初筛' : '请先生成岗位评分标准')}
    </section>
    ${rubric && candidates.some((item) => item.status !== 'ready') ? promptBox(`请用面试助手分析岗位 ${position.id} 下所有待处理简历。`) : ''}
    ${position.status === 'closed' && position.delete_after ? `<div class="prompt-box"><span>该岗位资料将在 ${formatDate(position.delete_after)} 后自动删除。</span><button class="secondary" data-extend>延长30天</button></div>` : ''}`;
}

function rubricCard(criterion) {
  return `<div class="rubric-card"><span class="kind ${criterion.kind}">${criterion.kind === 'required' ? '必备' : '加分'}</span><div><strong>${escapeHtml(criterion.title)}</strong><small>${escapeHtml(criterion.description)}</small></div><b>${criterion.weight}%</b></div>`;
}

function candidateRow(candidate, index) {
  return `<button class="candidate-row" data-candidate="${candidate.id}"><span class="rank">${candidate.resume_score == null ? '—' : String(index + 1).padStart(2, '0')}</span><span class="candidate-main"><i class="avatar">${escapeHtml(candidate.name.slice(0, 1))}</i><span><strong>${escapeHtml(candidate.name)}</strong><small>${escapeHtml(candidate.resume_filename)}</small></span></span><span class="score-number">${candidate.resume_score ?? '—'}<small>/100</small></span><span><i class="progress-bar"><i style="width:${candidate.resume_score ?? 0}%"></i></i></span><span class="status-pill ${candidate.status}">${statusLabel(candidate.status)}</span><span class="row-arrow">›</span></button>`;
}

function allCandidatesView() {
  const candidates = [...state.candidates].sort((a, b) => (b.resume_score ?? -1) - (a.resume_score ?? -1));
  return `<section class="panel panel-pad"><div class="section-head"><div><h3>候选人总览</h3><p>跨岗位查看所有人才及当前阶段</p></div><span class="status-pill">共 ${candidates.length} 人</span></div>
    ${candidates.length ? `<div class="all-candidates-grid">${candidates.map(personCard).join('')}</div>` : emptyInline('人才库还是空的', '从任一招聘岗位中上传候选人简历')}
  </section>`;
}

function personCard(candidate) {
  const position = state.positions.find((item) => item.id === candidate.position_id);
  const interview = state.interviews.find((item) => item.candidate_id === candidate.id);
  return `<button class="panel person-card" data-candidate="${candidate.id}"><div class="person-top"><div class="person-info"><span class="avatar">${escapeHtml(candidate.name.slice(0,1))}</span><span><strong>${escapeHtml(candidate.name)}</strong><small>${escapeHtml(position?.title || '')}</small></span></div><span class="person-score">${candidate.resume_score ?? '—'}<small>/100</small></span></div><div class="person-footer"><span class="status-pill ${candidate.status}">${statusLabel(candidate.status)}</span><span>${interview ? statusLabel(interview.status) : '尚未面试'} ›</span></div></button>`;
}

function interviewsView() {
  const interviews = [...state.interviews].sort((a, b) => b.start_at.localeCompare(a.start_at));
  return `<section class="panel panel-pad"><div class="section-head"><div><h3>面试时间线</h3><p>会议、转写与评估状态集中查看</p></div><span class="status-pill">${interviews.length} 场</span></div>
    ${interviews.length ? `<div class="meeting-timeline">${interviews.map(timelineItem).join('')}</div>` : emptyInline('还没有面试安排', '进入候选人详情即可创建腾讯会议')}
  </section>`;
}

function timelineItem(interview) {
  const candidate = state.candidates.find((item) => item.id === interview.candidate_id);
  const position = state.positions.find((item) => item.id === candidate?.position_id);
  return `<button class="panel timeline-item" data-interview-candidate="${interview.candidate_id}"><span class="timeline-date"><strong>${formatDay(interview.start_at)}</strong><small>${formatMonth(interview.start_at)}</small></span><i class="timeline-line"></i><span class="timeline-content"><strong>${escapeHtml(candidate?.name || interview.subject)}</strong><small>${escapeHtml(position?.title || '')} · ${formatTime(interview.start_at)}</small></span><span class="status-pill ${interview.status}">${statusLabel(interview.status)}</span></button>`;
}

function candidateDetail(position, candidate) {
  const interview = state.interviews.find((item) => item.candidate_id === candidate.id);
  const questions = state.questions.filter((item) => item.candidate_id === candidate.id);
  return `
    <button class="back-link" data-back>← 返回候选人列表</button>
    <section class="panel candidate-hero"><div class="profile"><span class="avatar">${escapeHtml(candidate.name.slice(0,1))}</span><div><p class="kicker">${escapeHtml(position.title)}</p><h2>${escapeHtml(candidate.name)}</h2><small>${escapeHtml(candidate.resume_filename)}</small></div></div>
      <div class="score-cards">${scoreCard('简历匹配',candidate.resume_score)}${scoreCard('面试表现',interview?.interview_score)}${scoreCard('综合评分',interview?.composite_score,true)}</div>
    </section>
    <nav class="tabs"><button data-candidate-tab="evidence" class="${candidateTab === 'evidence' ? 'active' : ''}">简历证据</button><button data-candidate-tab="questions" class="${candidateTab === 'questions' ? 'active' : ''}">问题清单 · ${questions.filter((item) => item.status === 'pending').length}</button><button data-candidate-tab="meeting" class="${candidateTab === 'meeting' ? 'active' : ''}">腾讯会议与评估</button></nav>
    <section id="candidate-tab-body">${candidateTab === 'evidence' ? evidenceView(position,candidate) : candidateTab === 'questions' ? questionsView(questions) : meetingView(candidate,interview)}</section>`;
}

function scoreCard(label, value, accent = false) { return `<div class="score-card ${accent ? 'accent' : ''}"><span>${label}</span><strong>${value ?? '—'}</strong><small>/100</small></div>`; }

function evidenceView(position, candidate) {
  if (!candidate.analysis) return `<div class="panel">${emptyInline('简历尚未分析','回到Codex完成证据化初筛')}${promptBox(`请用面试助手分析候选人 ${candidate.id} 的简历并保存结果。`)}</div>`;
  return `<div class="panel panel-pad"><div class="summary">${escapeHtml(candidate.analysis.summary)}</div>${(position.rubric?.criteria || []).map((criterion) => {
    const assessment = candidate.analysis.assessments.find((item) => (item.criterion_id || item.criterionId) === criterion.id);
    return `<div class="evidence-row"><div class="evidence-title"><span class="kind ${criterion.kind}">${criterion.kind === 'required' ? '必备' : '加分'}</span><strong>${escapeHtml(criterion.title)}</strong></div>${rating(assessment?.rating || 0)}<div class="evidence-copy">${(assessment?.evidence || []).map((line) => `<blockquote>“${escapeHtml(line)}”</blockquote>`).join('') || '<span class="muted">未找到直接证据</span>'}<p>${escapeHtml(assessment?.gap || '')}</p></div></div>`;
  }).join('')}</div>`;
}

function rating(value) { return `<div class="rating">${[1,2,3,4,5].map((item) => `<i class="${item <= value ? 'on' : ''}"></i>`).join('')}<small>${value}/5</small></div>`; }

function questionsView(questions) {
  if (!questions.length) return `<div class="panel">${emptyInline('还没有面试问题','完成简历分析后自动生成')}</div>`;
  const sorted = [...questions].sort((a,b) => statusOrder(a.status) - statusOrder(b.status) || a.sort_order - b.sort_order);
  return `<div class="panel panel-pad"><div class="section-head"><div><h3>结构化问题清单</h3><p>面试时手动标记，避免遗漏关键能力</p></div><span class="status-pill">${questions.filter((item) => item.status === 'pending').length} 个待问</span></div>${sorted.map((question,index) => `<div class="question-card ${question.status}"><span class="question-index">${String(index+1).padStart(2,'0')}</span><div class="question-copy"><strong>${escapeHtml(question.question)}</strong><p>建议追问：${escapeHtml(question.follow_up)}</p><textarea data-question-note="${question.id}" rows="2" placeholder="快速记录候选人的关键回答…">${escapeHtml(question.note)}</textarea></div><div class="question-actions"><button class="secondary ${question.status === 'asked' ? 'active' : ''}" data-question="${question.id}" data-status="asked">✓ 已问</button><button class="secondary" data-question="${question.id}" data-status="skipped">跳过</button></div></div>`).join('')}</div>`;
}

function meetingView(candidate, interview) {
  if (!interview) return `<div class="panel">${emptyInline('尚未安排腾讯会议','创建会议时会请求自动云录制和文字转写')}<div style="text-align:center;padding-bottom:25px"><button class="primary" data-create-meeting ${state.system?.tmeet_available ? '' : 'disabled'}>${state.system?.tmeet_available ? '创建腾讯会议' : '本机未检测到 tmeet'}</button></div></div>`;
  const link = interview.join_link ? `<a class="primary" href="${escapeHtml(interview.join_link)}" target="_blank" rel="noreferrer">进入会议</a>` : '';
  const header = `<div class="panel meeting-card"><div><span class="status-pill ${interview.status}">${statusLabel(interview.status)}</span><h3>${escapeHtml(interview.subject)}</h3><p>${formatDate(interview.start_at)} ${formatTime(interview.start_at)} · 会议号 ${escapeHtml(interview.meeting_code || '—')}</p></div><div class="meeting-actions">${link}<button class="secondary" data-sync-interview>同步会后记录</button></div></div>`;
  if (!interview.analysis) {
    const action = interview.status === 'pending_evaluation' ? promptBox(`请用面试助手评估面试 ${interview.id} 的转写并保存结果。`) : '<div class="prompt-box"><span>会议结束后，腾讯会议可能需要几分钟生成录制和转写。</span></div>';
    return `${header}${action}`;
  }
  const conflicts = (interview.analysis.contradictions || []);
  return `${header}<div class="analysis-grid"><div class="panel panel-pad"><div class="section-head"><div><p class="kicker">POST-INTERVIEW REVIEW</p><h3>${escapeHtml(interview.recommendation)}</h3></div><span class="score-number">${interview.composite_score}<small>/100</small></span></div><div class="summary">${escapeHtml(interview.analysis.summary)}</div>${conflicts.length ? `<div class="warning"><strong>需要核实的矛盾</strong>${conflicts.map((item) => `<p>${escapeHtml(item.topic)}：${escapeHtml(item.resume_claim || item.resumeClaim)} ↔ ${escapeHtml(item.interview_evidence || item.interviewEvidence)}</p>`).join('')}</div>` : ''}</div><div class="panel decision"><h3>人工最终决定</h3><p class="muted">AI建议只作为参考，请记录你的判断。</p><div class="decision-options">${['推进下一轮','补充核验','暂不推进'].map((value) => `<button class="secondary" data-decision="${value}">${value}</button>`).join('')}</div><textarea id="decision-note" rows="5" placeholder="记录判断依据…">${escapeHtml(interview.manual_note)}</textarea></div></div>`;
}

function promptBox(text) { return `<div class="prompt-box"><span>${escapeHtml(text)}</span><button class="secondary" data-copy-prompt="${escapeHtml(text)}">复制给 Codex</button></div>`; }

function wireOverview() {
  $$('[data-new-position]').forEach((button) => button.onclick = openPositionDialog);
  $('[data-open-codex]')?.addEventListener('click', () => copyPrompt('打开面试助手，帮我创建一个新岗位。'));
  $$('[data-nav]').forEach((button) => button.onclick = () => navigate(button.dataset.nav));
  wireCandidateCards();
  wireCopyButtons();
}

function wirePosition(position) {
  $$('[data-upload]').forEach((button) => button.onclick = () => openCandidateDialog(position.id));
  $('[data-close-position]')?.addEventListener('click', () => post(`/api/positions/${position.id}/close`, {}));
  $$('[data-extend]').forEach((button) => button.onclick = () => post(`/api/positions/${position.id}/extend`, {}));
  wireCandidateCards();
  wireCopyButtons();
}

function wireCandidate(candidate) {
  $('[data-back]').onclick = () => { candidateId = null; section = 'position'; render(); };
  $$('[data-candidate-tab]').forEach((button) => button.onclick = () => { candidateTab = button.dataset.candidateTab; render(); });
  $('[data-create-meeting]')?.addEventListener('click', () => openMeetingDialog(candidate));
  $('[data-sync-interview]')?.addEventListener('click', () => {
    const interview = state.interviews.find((item) => item.candidate_id === candidate.id);
    if (interview) post(`/api/interviews/${interview.id}/sync`, {});
  });
  $$('[data-question]').forEach((button) => button.onclick = () => {
    const note = document.querySelector(`[data-question-note="${button.dataset.question}"]`)?.value || '';
    post(`/api/questions/${button.dataset.question}`, { status: button.dataset.status, note });
  });
  $$('[data-decision]').forEach((button) => button.onclick = () => {
    const interview = state.interviews.find((item) => item.candidate_id === candidate.id);
    if (interview) post(`/api/interviews/${interview.id}/decision`, { decision: button.dataset.decision, note: $('#decision-note').value });
  });
  wireCopyButtons();
}

function wireCandidateCards() {
  $$('[data-candidate]').forEach((button) => button.onclick = () => {
    candidateId = button.dataset.candidate;
    const candidate = state.candidates.find((item) => item.id === candidateId);
    if (candidate) positionId = candidate.position_id;
    render();
  });
  $$('[data-interview-candidate]').forEach((button) => button.onclick = () => {
    candidateId = button.dataset.interviewCandidate;
    const candidate = state.candidates.find((item) => item.id === candidateId);
    if (candidate) positionId = candidate.position_id;
    candidateTab = 'meeting';
    render();
  });
}

function wireInterviewList() { wireCandidateCards(); }
function wireCopyButtons() { $$('[data-copy-prompt]').forEach((button) => button.onclick = () => copyPrompt(button.dataset.copyPrompt)); }
async function copyPrompt(text) { await navigator.clipboard.writeText(text); showNotice('已复制，请粘贴到 Codex。'); }

function navigate(target) {
  section = target;
  candidateId = null;
  render();
}

async function post(path, data) {
  try {
    showNotice('正在处理…');
    await request(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
    await load({ quiet: true });
    showNotice('已完成');
  } catch (error) {
    showNotice(error.message, true);
  }
}

function openPositionDialog() { $('#position-dialog').showModal(); }
function openCandidateDialog(id) { const dialog = $('#candidate-dialog'); dialog.querySelector('[name="position_id"]').value = id; dialog.showModal(); }
function openMeetingDialog(candidate) {
  const dialog = $('#meeting-dialog');
  const start = new Date(Date.now() + 3600000);
  start.setMinutes(0,0,0);
  const end = new Date(start.getTime() + 3600000);
  const local = (date) => new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0,16);
  dialog.querySelector('[name="candidate_id"]').value = candidate.id;
  dialog.querySelector('[name="subject"]').value = `${candidate.name} - 面试`;
  dialog.querySelector('[name="start_at"]').value = local(start);
  dialog.querySelector('[name="end_at"]').value = local(end);
  dialog.showModal();
}

function average(values) {
  const numbers = values.filter((value) => typeof value === 'number');
  return numbers.length ? Math.round(numbers.reduce((sum,value) => sum + value, 0) / numbers.length) : 0;
}

function statusOrder(status) { return status === 'pending' ? 0 : status === 'asked' ? 1 : 2; }
function statusLabel(status) {
  return ({
    draft:'待配置', active:'招聘中', closed:'已关闭', pending_analysis:'待分析', needs_text:'需提取文字',
    ready:'已完成', scheduled:'已安排', waiting_recording:'等待录制', processing:'生成转写中',
    pending_evaluation:'待评估', failed:'需重试', asked:'已问', skipped:'已跳过'
  })[status] || status;
}
function formatDate(value) { try { return new Intl.DateTimeFormat('zh-CN',{ dateStyle:'medium' }).format(new Date(value)); } catch { return value; } }
function formatTime(value) { try { return new Intl.DateTimeFormat('zh-CN',{ hour:'2-digit',minute:'2-digit' }).format(new Date(value)); } catch { return ''; } }
function formatDay(value) { try { return new Date(value).getDate(); } catch { return '—'; } }
function formatMonth(value) { try { return `${new Date(value).getMonth()+1}月`; } catch { return ''; } }

$('#new-position').onclick = openPositionDialog;
$('#position-shortcut').onclick = openPositionDialog;
$('#refresh').onclick = () => load();
$$('.main-nav button').forEach((button) => button.onclick = () => navigate(button.dataset.section));
$$('[data-close]').forEach((button) => button.onclick = () => button.closest('dialog').close());

$('#position-form').onsubmit = async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const created = await request('/api/positions', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ title:form.get('title'), jd_text:form.get('jd_text') }) });
    positionId = created.id; section = 'position'; event.target.closest('dialog').close(); event.target.reset(); await load({ quiet:true }); showNotice('岗位已创建');
  } catch (error) { showNotice(error.message,true); }
};

$('#candidate-form').onsubmit = async (event) => {
  event.preventDefault();
  const form = new FormData(event.target), file = form.get('resume');
  try {
    showNotice('正在保存简历…');
    await request(`/api/candidates/upload?position_id=${encodeURIComponent(form.get('position_id'))}&name=${encodeURIComponent(form.get('name'))}`, { method:'POST', headers:{'X-Filename':encodeURIComponent(file.name)}, body:file });
    event.target.closest('dialog').close(); event.target.reset(); await load({quiet:true}); showNotice('简历已保存，请回到 Codex 开始分析。');
  } catch (error) { showNotice(error.message,true); }
};

$('#meeting-form').onsubmit = async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    await request('/api/interviews', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ candidate_id:form.get('candidate_id'), subject:form.get('subject'), start_at:new Date(form.get('start_at')).toISOString(), end_at:new Date(form.get('end_at')).toISOString(), consent_confirmed:Boolean(form.get('consent')) }) });
    event.target.closest('dialog').close(); event.target.reset(); candidateTab='meeting'; await load({quiet:true}); showNotice('腾讯会议已创建');
  } catch (error) { showNotice(error.message,true); }
};

load({ quiet: true });
setInterval(() => load({ quiet: true }), 30000);
