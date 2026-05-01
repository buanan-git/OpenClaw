// ===== DevMaster - App Logic =====

const $ = sel => document.querySelector(sel);
const $$ = sel => document.querySelectorAll(sel);

const pageTitles = {
  dashboard: '我的工作台',
  kanban: '项目看板',
  pmo: 'PMO会议',
  programs: '项目集',
  opportunities: '商机管理',
  projects: '项目管理',
  approval: '流程审批',
  procurement: '采购管理',
  contracts: '合同管理',
  knowledge: '知识管理',
  dev: '开发管理',
  testing: '测试管理',
  reports: '新建报表',
  settings: '其他配置',
  usergroups: '用户组',
  enterprise: '企业设置'
};

// Demo Data
const projectsData = [
  { name: '智能客服系统V3.0', code: 'PRJ-2026-001', type: '软件开发', owner: '张伟', progress: 78, status: '进行中', start: '2026-01-15', end: '2026-06-30', priority: 'high', systemType: '项目一体化', enterprise: '某股份制银行', contractAmount: 320, paymentAmount: 180, paymentPlanDate: '2026-05-15' },
  { name: '数据中台建设', code: 'PRJ-2026-002', type: '系统集成', owner: '李娜', progress: 45, status: '进行中', start: '2026-02-01', end: '2026-08-15', priority: 'high', systemType: '数据平台', enterprise: '某零售集团', contractAmount: 580, paymentAmount: 200, paymentPlanDate: '2026-06-20' },
  { name: '官网重构', code: 'PRJ-2026-003', type: '软件开发', owner: '王强', progress: 92, status: '测试中', start: '2026-03-01', end: '2026-04-30', priority: 'medium', systemType: '基础设施', enterprise: '某科技公司', contractAmount: 35, paymentAmount: 30, paymentPlanDate: '2026-04-28' },
  { name: 'OA系统迁移', code: 'PRJ-2026-004', type: '运维服务', owner: '赵敏', progress: 30, status: '进行中', start: '2026-03-10', end: '2026-07-20', priority: 'medium', systemType: '人力一体化', enterprise: '某制造企业', contractAmount: 120, paymentAmount: 60, paymentPlanDate: '2026-07-10' },
  { name: '云成本优化', code: 'PRJ-2026-005', type: '咨询服务', owner: '刘洋', progress: 100, status: '已完结', start: '2026-01-05', end: '2026-03-20', priority: 'low', systemType: '基础设施', enterprise: '某某科技', contractAmount: 48, paymentAmount: 48, paymentPlanDate: '2026-03-15' },
  { name: '移动端APP升级', code: 'PRJ-2026-006', type: '软件开发', owner: '陈静', progress: 12, status: '待启动', start: '2026-04-15', end: '2026-09-30', priority: 'high', systemType: '项目一体化', enterprise: '某电商公司', contractAmount: 260, paymentAmount: 80, paymentPlanDate: '2026-08-05' },
  { name: 'ERP财务模块', code: 'PRJ-2026-007', type: '软件开发', owner: '周涛', progress: 55, status: '进行中', start: '2026-02-20', end: '2026-07-10', priority: 'high', systemType: '财务一体化', enterprise: '某集团公司', contractAmount: 450, paymentAmount: 150, paymentPlanDate: '2026-06-01' },
  { name: '供应链协同平台', code: 'PRJ-2026-008', type: '系统集成', owner: '吴芳', progress: 38, status: '进行中', start: '2026-03-05', end: '2026-09-15', priority: 'medium', systemType: '供应链一体化', enterprise: '某物流公司', contractAmount: 380, paymentAmount: 120, paymentPlanDate: '2026-07-01' },
  { name: '固定资产管理系统', code: 'PRJ-2026-009', type: '软件开发', owner: '郑明', progress: 85, status: '测试中', start: '2026-01-20', end: '2026-05-20', priority: 'medium', systemType: '资产一体化', enterprise: '某地产公司', contractAmount: 180, paymentAmount: 90, paymentPlanDate: '2026-05-20' },
  { name: '零信任安全架构', code: 'PRJ-2026-010', type: '系统集成', owner: '孙磊', progress: 20, status: '待启动', start: '2026-04-10', end: '2026-11-30', priority: 'high', systemType: '网络安全', enterprise: '某金融公司', contractAmount: 520, paymentAmount: 260, paymentPlanDate: '2026-09-10' },
  { name: '数据湖建设', code: 'PRJ-2026-011', type: '软件开发', owner: '钱敏', progress: 65, status: '进行中', start: '2026-02-15', end: '2026-10-15', priority: 'high', systemType: '数据平台', enterprise: '某医疗机构', contractAmount: 680, paymentAmount: 340, paymentPlanDate: '2026-10-15' },
  { name: 'HR共享服务中心', code: 'PRJ-2026-012', type: '软件开发', owner: '李华', progress: 40, status: '进行中', start: '2026-03-25', end: '2026-08-30', priority: 'medium', systemType: '人力一体化', enterprise: '某互联网公司', contractAmount: 290, paymentAmount: 100, paymentPlanDate: '2026-06-30' }
];

const kanbanData = {
  todo: [
    { title: '需求评审：会员体系', tag: '需求', priority: 'high', assignees: ['Felix','Annie'] },
    { title: '设计稿确认：首页改版', tag: '设计', priority: 'medium', assignees: ['Bob'] },
    { title: '技术选型：实时推送方案', tag: '技术', priority: 'high', assignees: ['Charlie'] },
    { title: '第三方接口对接文档', tag: '文档', priority: 'low', assignees: ['David'] }
  ],
  doing: [
    { title: '用户登录模块开发', tag: '前端', priority: 'high', assignees: ['Felix'] },
    { title: '订单中心API重构', tag: '后端', priority: 'high', assignees: ['Annie','Charlie'] },
    { title: '支付网关压力测试', tag: '测试', priority: 'medium', assignees: ['Eve'] }
  ],
  testing: [
    { title: '消息通知中心集成测试', tag: '测试', priority: 'medium', assignees: ['Eve'] },
    { title: '管理后台权限模块', tag: '前端', priority: 'medium', assignees: ['Bob'] }
  ],
  done: [
    { title: '数据库迁移脚本', tag: '运维', priority: 'high', assignees: ['David'] },
    { title: 'Docker部署流程', tag: '运维', priority: 'medium', assignees: ['Charlie'] },
    { title: 'Swagger接口文档生成', tag: '文档', priority: 'low', assignees: ['Annie'] }
  ]
};

const approvals = [
  { title: 'Q2季度采购申请-服务器', applicant: '张伟', type: '采购审批', time: '2026-04-23 10:30', status: 'pending', flow: ['申请人','直属经理','部门总监','财务'] },
  { title: '项目立项：智能客服V3.0', applicant: '李娜', type: '立项审批', time: '2026-04-22 14:00', status: 'pending', flow: ['申请人','直属经理','CTO','CEO'] },
  { title: '出差申请-北京客户拜访', applicant: '王强', type: '行政审批', time: '2026-04-21 09:15', status: 'done', flow: ['申请人','直属经理','行政'] },
  { title: '合同用印-数据中台二期', applicant: '赵敏', type: '合同审批', time: '2026-04-20 16:45', status: 'rejected', flow: ['申请人','法务','财务','总经理'] }
];

const SYSTEM_TYPES = [
  '财务一体化', '人力一体化', '供应链一体化', '项目一体化',
  '资产一体化', '基础设施', '网络安全', '数据平台'
];

const ALL_METRICS = [
  { key: 'total', label: '项目总数' },
  { key: 'running', label: '进行中' },
  { key: 'finished', label: '已完结' },
  { key: 'contractAmount', label: '合同总金额' },
  { key: 'paymentAmount', label: '已付款金额' },
  { key: 'newThisMonth', label: '本月新增' },
  { key: 'delayed', label: '延期' }
];

const WIDTH_OPTIONS = [
  { label: '1/4', span: 3 },
  { label: '1/3', span: 4 },
  { label: '1/2', span: 6 },
  { label: '1/1', span: 12 }
];

const COLUMN_OPTIONS = [
  { key: 'name', label: '项目名称' },
  { key: 'code', label: '编码' },
  { key: 'systemType', label: '系统分类' },
  { key: 'enterprise', label: '所属企业' },
  { key: 'contractAmount', label: '合同金额（万元）' },
  { key: 'paymentAmount', label: '付款金额（万元）' },
  { key: 'paymentPlanDate', label: '付款计划日期' },
  { key: 'owner', label: '负责人' },
  { key: 'status', label: '状态' },
  { key: 'progress', label: '进度' }
];

const kanbanState = {
  filters: {
    paymentDateStart: '',
    paymentDateEnd: '',
    statusTag: 'all',
    systemTypes: []
  },
  config: {
    metrics: ALL_METRICS.map(m => ({ ...m, enabled: true, width: '1/4', span: 3 }))
  },
  fullscreen: false
};

let drillState = {
  projects: [],
  filtered: [],
  metricKey: ''
};

let visibleColumns = ['name','code','systemType','enterprise','contractAmount','paymentAmount','paymentPlanDate','owner','status','progress'];

// ===== Init =====
document.addEventListener('DOMContentLoaded', () => {
  initSidebar();
  initNav();
  const hash = window.location.hash;
  if (hash.includes('kanban')) {
    $$('.nav-item').forEach(n => n.classList.remove('active'));
    const nav = document.querySelector('[data-page="kanban"]');
    if (nav) nav.classList.add('active');
    renderPage('kanban');
    updateBreadcrumb('kanban');
    if (hash.includes('fullscreen')) toggleFullscreen(true);
  } else {
    renderPage('dashboard');
  }
});

function initSidebar() {
  $('#sidebarToggle').addEventListener('click', () => {
    $('#sidebar').classList.toggle('collapsed');
  });
}

function initNav() {
  $$('.nav-item').forEach(item => {
    item.addEventListener('click', e => {
      e.preventDefault();
      const page = item.dataset.page;
      if (!page) return;
      $$('.nav-item').forEach(n => n.classList.remove('active'));
      item.classList.add('active');
      renderPage(page);
      updateBreadcrumb(page);
    });
  });
}

function updateBreadcrumb(page) {
  $('#breadcrumb').innerHTML = `<span>${pageTitles[page] || '页面'}</span>`;
}

// ===== Router =====
function renderPage(page) {
  const container = $('#contentBody');
  container.innerHTML = '';
  switch (page) {
    case 'dashboard': container.innerHTML = renderDashboard(); break;
    case 'kanban': container.innerHTML = renderKanban(); break;
    case 'pmo': container.innerHTML = renderPMO(); break;
    case 'programs': container.innerHTML = renderPrograms(); break;
    case 'opportunities': container.innerHTML = renderOpportunities(); break;
    case 'projects': container.innerHTML = renderProjects(); break;
    case 'approval': container.innerHTML = renderApproval(); break;
    case 'procurement': container.innerHTML = renderProcurement(); break;
    case 'contracts': container.innerHTML = renderContracts(); break;
    case 'knowledge': container.innerHTML = renderKnowledge(); break;
    case 'dev': container.innerHTML = renderDev(); break;
    case 'testing': container.innerHTML = renderTesting(); break;
    case 'reports': container.innerHTML = renderReports(); break;
    case 'settings': container.innerHTML = renderSettings(); break;
    case 'usergroups': container.innerHTML = renderUserGroups(); break;
    case 'enterprise': container.innerHTML = renderEnterprise(); break;
    default: container.innerHTML = renderPlaceholder(page);
  }
}

// ===== Dashboard =====
function renderDashboard() {
  return `
    <div class="stats-grid">
      <div class="stat-card"><div class="stat-icon blue"><i class="fas fa-folder-open"></i></div><div class="stat-info"><h3>12</h3><p>进行中项目</p></div></div>
      <div class="stat-card"><div class="stat-icon green"><i class="fas fa-check-circle"></i></div><div class="stat-info"><h3>86%</h3><p>本周任务完成率</p></div></div>
      <div class="stat-card"><div class="stat-icon orange"><i class="fas fa-clock"></i></div><div class="stat-info"><h3>5</h3><p>待审批事项</p></div></div>
      <div class="stat-card"><div class="stat-icon cyan"><i class="fas fa-users"></i></div><div class="stat-info"><h3>28</h3><p>团队成员</p></div></div>
    </div>

    <div class="section" style="margin-bottom:24px">
      <div class="section-header"><div class="section-title">快捷操作</div></div>
      <div class="section-body">
        <div class="quick-actions">
          <a href="#" class="quick-action" onclick="showModal('newProjectModal');return false;"><i class="fas fa-plus-circle" style="color:var(--primary)"></i><span>新建项目</span></a>
          <a href="#" class="quick-action" onclick="showModal('newReportModal');return false;"><i class="fas fa-chart-line" style="color:var(--success)"></i><span>新建报表</span></a>
          <a href="#" class="quick-action" onclick="showToast('已打开发起审批页面');return false;"><i class="fas fa-file-signature" style="color:var(--warning)"></i><span>发起审批</span></a>
          <a href="#" class="quick-action" onclick="showToast('已打开需求创建页面');return false;"><i class="fas fa-clipboard-list" style="color:var(--info)"></i><span>创建需求</span></a>
          <a href="#" class="quick-action" onclick="showToast('已打开缺陷提交页面');return false;"><i class="fas fa-bug" style="color:var(--danger)"></i><span>提交缺陷</span></a>
          <a href="#" class="quick-action" onclick="showToast('已打开周会纪要模板');return false;"><i class="fas fa-calendar-week" style="color:#8b5cf6"></i><span>周会纪要</span></a>
        </div>
      </div>
    </div>

    <div class="two-columns">
      <div class="section">
        <div class="section-header"><div class="section-title">进行中的项目</div><a href="#" class="btn btn-sm btn-default" onclick="renderPage('projects');updateBreadcrumb('projects');$$('.nav-item').forEach(n=>n.classList.remove('active'));document.querySelector('[data-page=projects]').classList.add('active');return false;">查看全部</a></div>
        <div class="section-body">
          <table class="data-table">
            <thead><tr><th>项目名称</th><th>负责人</th><th>进度</th><th>截止日期</th><th>状态</th></tr></thead>
            <tbody>
              ${projectsData.filter(p=>p.status!=='已完结').map(p=>`
                <tr>
                  <td><strong>${p.name}</strong><br><span style="font-size:12px;color:var(--text-secondary)">${p.code}</span></td>
                  <td><span class="tag tag-blue">${p.owner}</span></td>
                  <td><div class="progress-bar"><div class="progress-fill" style="width:${p.progress}%;background:${p.progress>80?'var(--success)':p.progress>40?'var(--primary)':'var(--warning)'}"></div></div><span style="font-size:12px;margin-left:8px">${p.progress}%</span></td>
                  <td>${p.end}</td>
                  <td><span class="tag ${p.status==='进行中'?'tag-green':p.status==='测试中'?'tag-orange':'tag-gray'}">${p.status}</span></td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
      <div>
        <div class="section" style="margin-bottom:24px">
          <div class="section-header"><div class="section-title">我的待办</div></div>
          <div class="section-body">
            <div class="timeline">
              <div class="timeline-item"><div class="timeline-dot" style="background:var(--danger)"></div><div class="timeline-content"><div class="timeline-time">今天 10:30</div><div>审批 <strong>Q2服务器采购申请</strong></div></div></div>
              <div class="timeline-item"><div class="timeline-dot" style="background:var(--warning)"></div><div class="timeline-content"><div class="timeline-time">今天 14:00</div><div>参加 <strong>智能客服V3.0</strong> 立项评审会</div></div></div>
              <div class="timeline-item"><div class="timeline-dot" style="background:var(--primary)"></div><div class="timeline-content"><div class="timeline-time">明天 09:00</div><div>提交 <strong>周报</strong>（4月第4周）</div></div></div>
              <div class="timeline-item"><div class="timeline-dot" style="background:var(--success)"></div><div class="timeline-content"><div class="timeline-time">4月28日</div><div>验收 <strong>官网重构</strong> 测试报告</div></div></div>
            </div>
          </div>
        </div>
        <div class="section">
          <div class="section-header"><div class="section-title">最近动态</div></div>
          <div class="section-body">
            <div class="timeline">
              <div class="timeline-item"><div class="timeline-dot"></div><div class="timeline-content"><div class="timeline-time">10分钟前</div><div>张伟 更新了 <strong>智能客服系统V3.0</strong> 进度至 78%</div></div></div>
              <div class="timeline-item"><div class="timeline-dot"></div><div class="timeline-content"><div class="timeline-time">1小时前</div><div>李娜 提交了 <strong>数据中台建设</strong> 阶段汇报</div></div></div>
              <div class="timeline-item"><div class="timeline-dot"></div><div class="timeline-content"><div class="timeline-time">3小时前</div><div>王强 完成了 <strong>官网重构</strong> 前端联调</div></div></div>
            </div>
          </div>
        </div>
      </div>
    </div>`;
}

// ===== Kanban =====
function renderKanban() {
  const today = '2026-04-25';
  const treeCounts = getTreeCounts(today);
  const filtered = getFilteredProjects(today);
  const metrics = calculateMetrics(filtered, today);

  return `
    <div class="section">
      <div class="section-header">
        <div class="section-title">项目看板</div>
        <div class="report-toolbar-right">
          <button class="btn btn-sm btn-default" onclick="showModal('kanbanConfigModal');renderKanbanConfigList()">
            <i class="fas fa-cog"></i> 报表配置
          </button>
          <a href="#" style="font-size:13px;color:var(--primary)" onclick="copyKanbanLink();return false;">
            <i class="fas fa-link"></i> 查看
          </a>
        </div>
      </div>
      <div class="section-body">
        <div class="report-filters-bar">
          <div class="date-range">
            <span style="font-size:12px;color:var(--text-secondary)">付款计划时间</span>
            <input type="date" id="kfDateStart" value="${kanbanState.filters.paymentDateStart}" onchange="onKanbanFilterChange()">
            <span style="font-size:12px;color:var(--text-secondary)">~</span>
            <input type="date" id="kfDateEnd" value="${kanbanState.filters.paymentDateEnd}" onchange="onKanbanFilterChange()">
          </div>
          <div style="display:flex;gap:6px">
            <span class="filter-tag ${kanbanState.filters.statusTag==='all'?'active':''}" onclick="setStatusTag('all')">全部</span>
            <span class="filter-tag ${kanbanState.filters.statusTag==='running'?'active':''}" onclick="setStatusTag('running')">进行中</span>
          </div>
          <select id="kfSystemFilter" multiple size="1" style="min-width:140px;padding:6px 10px;border:1px solid var(--border);border-radius:var(--radius);font-size:13px;outline:none;font-family:inherit" onchange="onKanbanFilterChange()">
            ${SYSTEM_TYPES.map(st => `<option value="${st}" ${kanbanState.filters.systemTypes.includes(st)?'selected':''}>${st}</option>`).join('')}
          </select>
        </div>

        <div id="kanbanDisplayArea">
          ${renderKanbanDisplay(metrics, filtered, treeCounts, today)}
        </div>
      </div>
    </div>`;
}

function renderKanbanDisplay(metrics, filtered, treeCounts, today) {
  const enabledMetrics = kanbanState.config.metrics.filter(m => m.enabled);
  const totalContract = filtered.reduce((s, p) => s + (p.contractAmount || 0), 0);
  const totalPayment = filtered.reduce((s, p) => s + (p.paymentAmount || 0), 0);

  return `
    <div class="summary-bar">
      <div class="summary-item">
        <span class="summary-label">项目合同总金额</span>
        <span class="summary-value">¥ ${totalContract.toLocaleString()} 万</span>
      </div>
      <div class="summary-item">
        <span class="summary-label">已付款总金额</span>
        <span class="summary-value" style="color:var(--success)">¥ ${totalPayment.toLocaleString()} 万</span>
      </div>
      <div class="summary-item">
        <span class="summary-label">匹配项目数</span>
        <span class="summary-value" style="color:var(--text)">${filtered.length} 个</span>
      </div>
    </div>

    <div class="kanban-report-layout">
      <div class="system-tree-panel">
        <div style="font-size:12px;color:var(--text-secondary);margin-bottom:8px;font-weight:600">系统分类</div>
        <div class="system-tree">
          <div class="system-tree-item ${kanbanState.filters.systemTypes.length===0?'active':''}" onclick="setSystemTypes([])">
            <span>全部</span><span class="st-count">${treeCounts.total}</span>
          </div>
          ${SYSTEM_TYPES.map(st => `
            <div class="system-tree-item ${kanbanState.filters.systemTypes.includes(st)?'active':''}" onclick="toggleSystemType('${st}')">
              <span>${st}</span><span class="st-count">${treeCounts[st] || 0}</span>
            </div>
          `).join('')}
        </div>
      </div>
      <div class="kanban-report-main">
        <div class="metric-grid" style="grid-template-columns:repeat(12,1fr)">
          ${enabledMetrics.map(m => {
            const val = metrics[m.key];
            const display = (m.key === 'contractAmount' || m.key === 'paymentAmount') ? `¥ ${(val || 0).toLocaleString()} 万` : (val || 0);
            return `
              <div class="metric-card" style="grid-column:span ${m.span}">
                <div class="metric-name">${m.label}</div>
                <a href="#" class="metric-value" onclick="openDrillModal('${m.key}');return false;">${display}</a>
                ${m.key === 'contractAmount' || m.key === 'paymentAmount' ? '<div class="metric-sub">点击查看明细</div>' : `<div class="metric-sub">${m.label}项目</div>`}
              </div>
            `;
          }).join('')}
        </div>
      </div>
    </div>`;
}

function getTreeCounts(today) {
  const base = getFilteredProjectsBase(today);
  const counts = { total: base.length };
  SYSTEM_TYPES.forEach(st => counts[st] = 0);
  base.forEach(p => { if (counts[p.systemType] !== undefined) counts[p.systemType]++; });
  return counts;
}

function getFilteredProjectsBase(today) {
  let list = [...projectsData];
  const fs = kanbanState.filters;
  if (fs.paymentDateStart) list = list.filter(p => p.paymentPlanDate >= fs.paymentDateStart);
  if (fs.paymentDateEnd) list = list.filter(p => p.paymentPlanDate <= fs.paymentDateEnd);
  if (fs.statusTag === 'running') list = list.filter(p => p.status === '进行中');
  return list;
}

function getFilteredProjects(today) {
  let list = getFilteredProjectsBase(today);
  const fs = kanbanState.filters;
  if (fs.systemTypes.length > 0) list = list.filter(p => fs.systemTypes.includes(p.systemType));
  return list;
}

function calculateMetrics(list, today) {
  const currentMonth = today.slice(0, 7);
  return {
    total: list.length,
    running: list.filter(p => p.status === '进行中').length,
    finished: list.filter(p => p.status === '已完结').length,
    contractAmount: list.reduce((s, p) => s + (p.contractAmount || 0), 0),
    paymentAmount: list.reduce((s, p) => s + (p.paymentAmount || 0), 0),
    newThisMonth: list.filter(p => p.start && p.start.startsWith(currentMonth)).length,
    delayed: list.filter(p => p.end < today && p.status !== '已完结').length
  };
}

function onKanbanFilterChange() {
  kanbanState.filters.paymentDateStart = document.getElementById('kfDateStart')?.value || '';
  kanbanState.filters.paymentDateEnd = document.getElementById('kfDateEnd')?.value || '';
  const sysSel = document.getElementById('kfSystemFilter');
  if (sysSel) {
    kanbanState.filters.systemTypes = Array.from(sysSel.selectedOptions).map(o => o.value);
  }
  refreshKanbanDisplay();
}

function setStatusTag(tag) {
  kanbanState.filters.statusTag = tag;
  renderPage('kanban');
}

function setSystemTypes(types) {
  kanbanState.filters.systemTypes = types;
  renderPage('kanban');
}

function toggleSystemType(st) {
  const arr = kanbanState.filters.systemTypes;
  const idx = arr.indexOf(st);
  if (idx >= 0) arr.splice(idx, 1); else arr.push(st);
  renderPage('kanban');
}

function refreshKanbanDisplay() {
  const today = '2026-04-25';
  const filtered = getFilteredProjects(today);
  const metrics = calculateMetrics(filtered, today);
  const treeCounts = getTreeCounts(today);
  const el = document.getElementById('kanbanDisplayArea');
  if (el) el.innerHTML = renderKanbanDisplay(metrics, filtered, treeCounts, today);
}

function copyKanbanLink() {
  const url = window.location.href.split('#')[0] + '#/kanban/fullscreen';
  if (navigator.clipboard) navigator.clipboard.writeText(url).then(() => showToast('链接已复制到剪贴板'));
  else showToast('链接已复制（模拟）');
  toggleFullscreen(true);
}

function toggleFullscreen(on) {
  kanbanState.fullscreen = on;
  document.querySelector('.app-container').classList.toggle('fullscreen', on);
  const btn = document.getElementById('exitFullscreenBtn');
  if (btn) btn.classList.toggle('visible', on);
  if (on) {
    window.location.hash = '#/kanban/fullscreen';
  } else {
    window.location.hash = '';
  }
}

// ===== Drill Modal =====
function openDrillModal(metricKey) {
  const today = '2026-04-25';
  let list = getFilteredProjects(today);
  if (metricKey === 'running') list = list.filter(p => p.status === '进行中');
  else if (metricKey === 'finished') list = list.filter(p => p.status === '已完结');
  else if (metricKey === 'newThisMonth') list = list.filter(p => p.start && p.start.startsWith(today.slice(0, 7)));
  else if (metricKey === 'delayed') list = list.filter(p => p.end < today && p.status !== '已完结');
  else if (metricKey === 'contractAmount' || metricKey === 'paymentAmount') {
    list = list.filter(p => (metricKey === 'contractAmount' ? p.contractAmount : p.paymentAmount) > 0);
  }

  drillState.projects = list;
  drillState.filtered = [...list];
  drillState.metricKey = metricKey;

  const metricLabel = ALL_METRICS.find(m => m.key === metricKey)?.label || '项目';
  document.getElementById('drillModalTitle').textContent = `${metricLabel} — 共 ${list.length} 个项目`;

  populateDrillFilters(list);
  renderDrillTable(drillState.filtered);
  showModal('drillModal');
}

function populateDrillFilters(list) {
  const sysSet = new Set(list.map(p => p.systemType));
  const entSet = new Set(list.map(p => p.enterprise));
  const sysSel = document.getElementById('drillSystemFilter');
  const entSel = document.getElementById('drillEnterpriseFilter');
  const curSys = sysSel?.value || '';
  const curEnt = entSel?.value || '';

  if (sysSel) {
    sysSel.innerHTML = '<option value="">全部系统分类</option>' +
      Array.from(sysSet).map(s => `<option value="${s}">${s}</option>`).join('');
    sysSel.value = curSys;
  }
  if (entSel) {
    entSel.innerHTML = '<option value="">全部企业</option>' +
      Array.from(entSet).map(e => `<option value="${e}">${e}</option>`).join('');
    entSel.value = curEnt;
  }
}

function applyDrillFilters() {
  const sys = document.getElementById('drillSystemFilter')?.value || '';
  const ent = document.getElementById('drillEnterpriseFilter')?.value || '';
  const kw = document.getElementById('drillKeyword')?.value.trim().toLowerCase() || '';

  drillState.filtered = drillState.projects.filter(p => {
    if (sys && p.systemType !== sys) return false;
    if (ent && p.enterprise !== ent) return false;
    if (kw && !p.name.toLowerCase().includes(kw) && !p.code.toLowerCase().includes(kw)) return false;
    return true;
  });

  const metricLabel = ALL_METRICS.find(m => m.key === drillState.metricKey)?.label || '项目';
  document.getElementById('drillModalTitle').textContent = `${metricLabel} — 共 ${drillState.filtered.length} 个项目`;
  renderDrillTable(drillState.filtered);
}

function renderDrillTable(list) {
  const cols = COLUMN_OPTIONS.filter(c => visibleColumns.includes(c.key));
  const statusColor = { '进行中': 'tag-green', '测试中': 'tag-orange', '待启动': 'tag-gray', '已完结': 'tag-blue' };

  const header = cols.map(c => `<th>${c.label}</th>`).join('');
  const rows = list.map(p => {
    const cells = cols.map(c => {
      if (c.key === 'status') return `<td><span class="tag ${statusColor[p.status] || 'tag-gray'}">${p.status}</span></td>`;
      if (c.key === 'progress') return `<td><div class="progress-bar"><div class="progress-fill" style="width:${p.progress}%;background:${p.progress>80?'var(--success)':p.progress>40?'var(--primary)':'var(--warning)'}"></div></div><span style="font-size:12px;margin-left:8px">${p.progress}%</span></td>`;
      if (c.key === 'contractAmount' || c.key === 'paymentAmount') return `<td style="font-weight:600">${p[c.key] !== undefined ? p[c.key] + ' 万' : '-'}</td>`;
      return `<td>${p[c.key] !== undefined ? p[c.key] : '-'}</td>`;
    }).join('');
    return `<tr>${cells}</tr>`;
  }).join('');

  document.getElementById('drillTableContainer').innerHTML = `
    <table class="data-table drill-table">
      <thead><tr>${header}</tr></thead>
      <tbody>${rows || '<tr><td colspan="'+cols.length+'" style="text-align:center;color:var(--text-secondary);padding:40px">暂无数据</td></tr>'}</tbody>
    </table>
  `;
}

// ===== Config Modals =====
function renderKanbanConfigList() {
  const container = document.getElementById('kanbanConfigList');
  if (!container) return;
  container.innerHTML = kanbanState.config.metrics.map((m, i) => `
    <div style="display:flex;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--border)">
      <label style="display:flex;align-items:center;gap:8px;cursor:pointer;flex:1">
        <input type="checkbox" ${m.enabled ? 'checked' : ''} onchange="toggleMetricEnabled(${i},this.checked)">
        <span>${m.label}</span>
      </label>
      <select style="padding:4px 8px;border:1px solid var(--border);border-radius:var(--radius);font-size:13px" onchange="setMetricWidth(${i},this.value)">
        ${WIDTH_OPTIONS.map(w => `<option value="${w.label}" ${m.width===w.label?'selected':''}>宽度 ${w.label}</option>`).join('')}
      </select>
    </div>
  `).join('');
}

function toggleMetricEnabled(idx, enabled) {
  kanbanState.config.metrics[idx].enabled = enabled;
  renderKanbanConfigList();
}

function setMetricWidth(idx, width) {
  const opt = WIDTH_OPTIONS.find(w => w.label === width);
  kanbanState.config.metrics[idx].width = width;
  kanbanState.config.metrics[idx].span = opt ? opt.span : 3;
  renderKanbanConfigList();
}

function saveKanbanConfig() {
  closeModal('kanbanConfigModal');
  refreshKanbanDisplay();
  showToast('报表配置已保存');
}

function renderColumnConfigList() {
  const container = document.getElementById('columnConfigList');
  if (!container) return;
  container.innerHTML = COLUMN_OPTIONS.map(c => `
    <label>
      <input type="checkbox" ${visibleColumns.includes(c.key)?'checked':''} onchange="toggleColumn('${c.key}',this.checked)">
      <span>${c.label}</span>
    </label>
  `).join('');
}

function toggleColumn(key, checked) {
  if (checked) {
    if (!visibleColumns.includes(key)) visibleColumns.push(key);
  } else {
    visibleColumns = visibleColumns.filter(k => k !== key);
  }
  renderColumnConfigList();
}

function saveColumnConfig() {
  closeModal('columnConfigModal');
  renderDrillTable(drillState.filtered);
  showToast('列配置已保存');
}

// Ensure column config modal renders when opened
const origShowModal = showModal;
showModal = function(id) {
  origShowModal(id);
  if (id === 'columnConfigModal') renderColumnConfigList();
};

// ===== PMO =====
function renderPMO() {
  return `
    <div class="stats-grid">
      <div class="stat-card"><div class="stat-icon blue"><i class="fas fa-calendar-alt"></i></div><div class="stat-info"><h3>3</h3><p>本周会议</p></div></div>
      <div class="stat-card"><div class="stat-icon orange"><i class="fas fa-exclamation-triangle"></i></div><div class="stat-info"><h3>7</h3><p>待决议项</p></div></div>
      <div class="stat-card"><div class="stat-icon red"><i class="fas fa-heartbeat"></i></div><div class="stat-info"><h3>2</h3><p>风险项目</p></div></div>
      <div class="stat-card"><div class="stat-icon green"><i class="fas fa-flag-checkered"></i></div><div class="stat-info"><h3>4</h3><p>本月里程碑</p></div></div>
    </div>
    <div class="two-columns">
      <div class="section">
        <div class="section-header"><div class="section-title">会议日程</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 预约会议</button></div>
        <div class="section-body">
          <table class="data-table">
            <thead><tr><th>会议主题</th><th>时间</th><th>参会人</th><th>状态</th></tr></thead>
            <tbody>
              <tr><td><strong>4月项目月度Review</strong></td><td>04-24 14:00</td><td>张伟、李娜、王强等8人</td><td><span class="tag tag-green">进行中</span></td></tr>
              <tr><td><strong>智能客服V3.0立项评审</strong></td><td>04-25 10:00</td><td>CTO、产品委员会</td><td><span class="tag tag-blue">待开始</span></td></tr>
              <tr><td><strong>数据中台阶段汇报</strong></td><td>04-26 15:30</td><td>赵敏、技术架构组</td><td><span class="tag tag-blue">待开始</span></td></tr>
            </tbody>
          </table>
        </div>
      </div>
      <div class="section">
        <div class="section-header"><div class="section-title">里程碑时间线</div></div>
        <div class="section-body">
          <div class="timeline">
            <div class="timeline-item"><div class="timeline-dot" style="background:var(--success)"></div><div class="timeline-content"><div class="timeline-time">4月20日</div><div><strong>官网重构</strong> 功能开发完成</div></div></div>
            <div class="timeline-item"><div class="timeline-dot" style="background:var(--primary)"></div><div class="timeline-content"><div class="timeline-time">4月25日</div><div><strong>智能客服V3.0</strong> 立项评审</div></div></div>
            <div class="timeline-item"><div class="timeline-dot" style="background:var(--warning)"></div><div class="timeline-content"><div class="timeline-time">4月30日</div><div><strong>Q1季度</strong> 项目结项审计</div></div></div>
            <div class="timeline-item"><div class="timeline-dot" style="background:var(--danger)"></div><div class="timeline-content"><div class="timeline-time">5月10日</div><div><strong>数据中台</strong> 一期交付（有风险）</div></div></div>
          </div>
        </div>
      </div>
    </div>`;
}

// ===== Programs =====
function renderPrograms() {
  const programs = [
    { name: '数字化转型项目群', count: 6, budget: '¥ 1,200万', progress: 55, owner: '张总' },
    { name: '产品技术中台建设', count: 4, budget: '¥ 800万', progress: 40, owner: '李总' },
    { name: '客户成功体系升级', count: 3, budget: '¥ 350万', progress: 80, owner: '王总' }
  ];
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">项目集概览</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 新建项目集</button></div>
      <div class="section-body">
        <div class="dev-grid">
          ${programs.map(pg => `
            <div class="dev-card">
              <div class="dev-card-header">
                <div><strong>${pg.name}</strong><br><span style="font-size:12px;color:var(--text-secondary)">包含 ${pg.count} 个项目 · 预算 ${pg.budget}</span></div>
                <span class="tag tag-blue">负责人：${pg.owner}</span>
              </div>
              <div style="margin:12px 0">
                <div style="display:flex;justify-content:space-between;margin-bottom:6px;font-size:12px"><span>整体进度</span><span>${pg.progress}%</span></div>
                <div class="progress-bar" style="width:100%"><div class="progress-fill" style="width:${pg.progress}%"></div></div>
              </div>
              <div style="display:flex;gap:8px;margin-top:12px">
                <button class="btn btn-sm btn-default">查看详情</button>
                <button class="btn btn-sm btn-default">资源报表</button>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    </div>`;
}

// ===== Opportunities =====
function renderOpportunities() {
  const ops = [
    { name: '某银行核心系统升级', client: '招商银行', amount: '¥ 500万', stage: '方案', owner: '张伟', date: '2026-06-15' },
    { name: '制造行业MES系统', client: '比亚迪', amount: '¥ 800万', stage: '谈判', owner: '李娜', date: '2026-05-30' },
    { name: '政府大数据平台', client: '市大数据局', amount: '¥ 1,200万', stage: '接触', owner: '王强', date: '2026-08-01' },
    { name: '电商平台重构咨询', client: '某跨境电商', amount: '¥ 120万', stage: '赢单', owner: '赵敏', date: '2026-04-30' }
  ];
  const stageColor = { '线索': 'tag-gray', '接触': 'tag-blue', '方案': 'tag-orange', '谈判': 'tag-green', '赢单': 'tag-green', '输单': 'tag-red' };
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">商机管理</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 新建商机</button></div>
      <div class="section-body">
        <div class="filters">
          <div class="filter-item"><select><option>全部阶段</option><option>线索</option><option>接触</option><option>方案</option><option>谈判</option></select></div>
          <div class="filter-item"><input type="text" placeholder="搜索客户/商机名称" style="width:200px"></div>
        </div>
        <table class="data-table">
          <thead><tr><th>商机名称</th><th>客户</th><th>预计金额</th><th>阶段</th><th>负责人</th><th>预计成交</th><th>操作</th></tr></thead>
          <tbody>
            ${ops.map(o=>`
              <tr>
                <td><strong>${o.name}</strong></td>
                <td>${o.client}</td>
                <td style="font-weight:600">${o.amount}</td>
                <td><span class="tag ${stageColor[o.stage]||'tag-gray'}">${o.stage}</span></td>
                <td>${o.owner}</td>
                <td>${o.date}</td>
                <td><a href="#" style="color:var(--primary);font-size:12px">跟进</a></td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
    </div>`;
}

// ===== Projects =====
function renderProjects() {
  const statusColor = { '进行中': 'tag-green', '测试中': 'tag-orange', '待启动': 'tag-gray', '已完结': 'tag-blue' };
  return `
    <div class="section">
      <div class="section-header">
        <div class="section-title">项目管理</div>
        <div style="display:flex;gap:8px">
          <div class="filters" style="margin:0">
            <div class="filter-item"><select><option>全部状态</option><option>进行中</option><option>测试中</option><option>待启动</option><option>已完结</option></select></div>
            <div class="filter-item"><select><option>全部类型</option><option>软件开发</option><option>系统集成</option><option>运维服务</option></select></div>
          </div>
          <button class="btn btn-primary btn-sm" onclick="showModal('newProjectModal')"><i class="fas fa-plus"></i> 新建项目</button>
        </div>
      </div>
      <div class="section-body">
        <table class="data-table">
          <thead><tr><th>项目名称</th><th>编码</th><th>类型</th><th>负责人</th><th>进度</th><th>状态</th><th>计划周期</th><th>操作</th></tr></thead>
          <tbody>
            ${projectsData.map(p=>`
              <tr>
                <td><strong>${p.name}</strong></td>
                <td>${p.code}</td>
                <td>${p.type}</td>
                <td><span class="tag tag-blue">${p.owner}</span></td>
                <td><div class="progress-bar"><div class="progress-fill" style="width:${p.progress}%;background:${p.progress>80?'var(--success)':p.progress>40?'var(--primary)':'var(--warning)'}"></div></div><span style="font-size:12px;margin-left:8px">${p.progress}%</span></td>
                <td><span class="tag ${statusColor[p.status]}">${p.status}</span></td>
                <td>${p.start} ~ ${p.end}</td>
                <td><a href="#" style="color:var(--primary);font-size:12px;margin-right:8px">详情</a><a href="#" style="color:var(--text-secondary);font-size:12px">编辑</a></td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
    </div>`;
}

// ===== Approval =====
function renderApproval() {
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">流程审批</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 发起审批</button></div>
      <div class="section-body">
        <div class="tabs">
          <button class="tab active">待我审批 <span class="tag tag-red" style="margin-left:4px">2</span></button>
          <button class="tab">我发起的</button>
          <button class="tab">已办结</button>
        </div>
        <table class="data-table">
          <thead><tr><th>审批标题</th><th>申请人</th><th>类型</th><th>提交时间</th><th>审批流程</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>
            ${approvals.map(a=>`
              <tr>
                <td><strong>${a.title}</strong></td>
                <td>${a.applicant}</td>
                <td>${a.type}</td>
                <td>${a.time}</td>
                <td>
                  <div class="approval-flow">
                    ${a.flow.map((node,i)=>`
                      <div class="approval-node">
                        <div class="approval-avatar ${i===0?'done':i===1?'current':''}">${node[0]}</div>
                        <div class="approval-name">${node}</div>
                      </div>
                      ${i < a.flow.length-1 ? '<div class="approval-arrow"><i class="fas fa-chevron-right"></i></div>' : ''}
                    `).join('')}
                  </div>
                </td>
                <td><span class="tag ${a.status==='pending'?'tag-orange':a.status==='done'?'tag-green':'tag-red'}">${a.status==='pending'?'审批中':a.status==='done'?'已通过':'已驳回'}</span></td>
                <td>
                  ${a.status==='pending' ? `<button class="btn btn-sm btn-success" onclick="showToast('审批已通过')"><i class="fas fa-check"></i> 同意</button> <button class="btn btn-sm btn-danger" onclick="showToast('审批已驳回')"><i class="fas fa-times"></i> 驳回</button>` : '<span style="font-size:12px;color:var(--text-secondary)">—</span>'}
                </td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
    </div>`;
}

// ===== Procurement =====
function renderProcurement() {
  const items = [
    { no: 'CG-2026-008', name: '云服务器ECS（16核64G）', qty: 10, budget: '¥ 240,000', applicant: '张伟', status: '审批中' },
    { no: 'CG-2026-007', name: 'MacBook Pro 16寸', qty: 5, budget: '¥ 75,000', applicant: '李娜', status: '已入库' },
    { no: 'CG-2026-006', name: '企业版JetBrains全家桶', qty: 20, budget: '¥ 120,000', applicant: '王强', status: '已入库' },
    { no: 'CG-2026-005', name: '华为交换机S6730', qty: 2, budget: '¥ 36,000', applicant: '赵敏', status: '审批中' }
  ];
  return `
    <div class="stats-grid">
      <div class="stat-card"><div class="stat-icon blue"><i class="fas fa-shopping-cart"></i></div><div class="stat-info"><h3>8</h3><p>本月采购申请</p></div></div>
      <div class="stat-card"><div class="stat-icon orange"><i class="fas fa-clock"></i></div><div class="stat-info"><h3>3</h3><p>审批中</p></div></div>
      <div class="stat-card"><div class="stat-icon green"><i class="fas fa-warehouse"></i></div><div class="stat-info"><h3>12</h3><p>已入库</p></div></div>
      <div class="stat-card"><div class="stat-icon cyan"><i class="fas fa-coins"></i></div><div class="stat-info"><h3>¥ 47.1万</h3><p>采购金额</p></div></div>
    </div>
    <div class="section">
      <div class="section-header"><div class="section-title">采购申请列表</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 新建申请</button></div>
      <div class="section-body">
        <table class="data-table">
          <thead><tr><th>申请单号</th><th>物品名称</th><th>数量</th><th>预算金额</th><th>申请人</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>
            ${items.map(it=>`
              <tr>
                <td>${it.no}</td>
                <td><strong>${it.name}</strong></td>
                <td>${it.qty}</td>
                <td>${it.budget}</td>
                <td>${it.applicant}</td>
                <td><span class="tag ${it.status==='审批中'?'tag-orange':'tag-green'}">${it.status}</span></td>
                <td><a href="#" style="color:var(--primary);font-size:12px">详情</a></td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
    </div>`;
}

// ===== Contracts =====
function renderContracts() {
  const contracts = [
    { no: 'HT-2026-001', name: '智能客服系统V3.0开发合同', client: '某股份制银行', amount: '¥ 320万', sign: '2026-01-10', expire: '2026-12-31', status: '履行中' },
    { no: 'HT-2026-002', name: '数据中台建设二期', client: '某零售集团', amount: '¥ 580万', sign: '2026-02-15', expire: '2026-08-15', status: '履行中' },
    { no: 'HT-2025-089', name: 'OA系统运维服务', client: '某制造企业', amount: '¥ 48万/年', sign: '2025-06-01', expire: '2026-05-31', status: '即将到期' },
    { no: 'HT-2025-076', name: '官网建设合同', client: '某科技公司', amount: '¥ 35万', sign: '2025-04-01', expire: '2025-10-01', status: '已终止' }
  ];
  const statusMap = { '履行中': 'tag-green', '即将到期': 'tag-orange', '已终止': 'tag-gray' };
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">合同管理</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 新建合同</button></div>
      <div class="section-body">
        <table class="data-table">
          <thead><tr><th>合同编号</th><th>合同名称</th><th>客户</th><th>金额</th><th>签订日期</th><th>到期日期</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>
            ${contracts.map(c=>`
              <tr>
                <td>${c.no}</td>
                <td><strong>${c.name}</strong></td>
                <td>${c.client}</td>
                <td style="font-weight:600">${c.amount}</td>
                <td>${c.sign}</td>
                <td>${c.expire}</td>
                <td><span class="tag ${statusMap[c.status]}">${c.status}</span></td>
                <td><a href="#" style="color:var(--primary);font-size:12px">详情</a> <a href="#" style="color:var(--text-secondary);font-size:12px">附件</a></td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
    </div>`;
}

// ===== Knowledge =====
function renderKnowledge() {
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">知识管理</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 新建文档</button></div>
      <div class="section-body" style="display:flex;gap:0;padding:0">
        <div class="wiki-sidebar" style="padding:20px">
          <div class="wiki-tree">
            <div class="wiki-tree-item active"><i class="fas fa-folder-open" style="color:var(--primary)"></i> 产品文档</div>
            <div class="wiki-tree-item" style="padding-left:32px"><i class="fas fa-file-alt"></i> 需求文档模板</div>
            <div class="wiki-tree-item" style="padding-left:32px"><i class="fas fa-file-alt"></i> PRD编写规范</div>
            <div class="wiki-tree-item"><i class="fas fa-folder"></i> 技术规范</div>
            <div class="wiki-tree-item" style="padding-left:32px"><i class="fas fa-file-code"></i> 前端开发规范</div>
            <div class="wiki-tree-item" style="padding-left:32px"><i class="fas fa-file-code"></i> API设计规范</div>
            <div class="wiki-tree-item" style="padding-left:32px"><i class="fas fa-file-code"></i> 数据库设计规范</div>
            <div class="wiki-tree-item"><i class="fas fa-folder"></i> 项目Wiki</div>
            <div class="wiki-tree-item" style="padding-left:32px"><i class="fas fa-file-alt"></i> 智能客服V3.0</div>
            <div class="wiki-tree-item" style="padding-left:32px"><i class="fas fa-file-alt"></i> 数据中台建设</div>
            <div class="wiki-tree-item"><i class="fas fa-folder"></i> 最佳实践</div>
            <div class="wiki-tree-item"><i class="fas fa-folder"></i> 培训资料</div>
          </div>
        </div>
        <div class="wiki-content" style="padding:24px;border-left:1px solid var(--border)">
          <h2 style="margin-bottom:16px">需求文档模板 v2.0</h2>
          <div style="color:var(--text-secondary);font-size:12px;margin-bottom:24px">最后更新：2026-04-20 · 作者：产品部 · 版本：v2.0</div>
          <div style="line-height:1.8">
            <h3 style="margin:16px 0 8px">1. 文档目的</h3>
            <p>本文档旨在统一产品需求文档的编写格式，确保研发、测试、设计等相关方能够快速理解需求背景与目标。</p>
            <h3 style="margin:16px 0 8px">2. 文档结构</h3>
            <ul style="padding-left:20px">
              <li>背景与目标</li>
              <li>需求范围（In Scope / Out of Scope）</li>
              <li>用户故事与验收标准</li>
              <li>业务流程图</li>
              <li>功能详细说明</li>
              <li>非功能需求（性能、安全、兼容性）</li>
              <li>数据埋点需求</li>
              <li>附录（原型链接、参考文档）</li>
            </ul>
            <h3 style="margin:16px 0 8px">3. 编写规范</h3>
            <p>所有需求必须包含明确的验收标准（Acceptance Criteria），采用 Given-When-Then 格式描述。</p>
          </div>
        </div>
      </div>
    </div>`;
}

// ===== Dev =====
function renderDev() {
  const repos = [
    { name: 'frontend-framework', lang: 'Vue3 / TypeScript', branch: 'develop', commits: [
      { msg: 'feat: 新增用户权限控制模块', hash: 'a1b2c3d', time: '2小时前' },
      { msg: 'fix: 修复路由守卫逻辑', hash: 'e4f5g6h', time: '5小时前' },
      { msg: 'refactor: 统一表单校验规则', hash: 'i7j8k9l', time: '1天前' }
    ]},
    { name: 'backend-service', lang: 'Go / Gin', branch: 'main', commits: [
      { msg: 'feat: 订单中心接口重构', hash: 'm1n2o3p', time: '3小时前' },
      { msg: 'perf: 优化数据库连接池', hash: 'q4r5s6t', time: '6小时前' }
    ]},
    { name: 'data-platform', lang: 'Python / Flink', branch: 'feature/realtime', commits: [
      { msg: 'feat: 实时数仓ETL链路', hash: 'u7v8w9x', time: '1小时前' },
      { msg: 'docs: 补充部署文档', hash: 'y1z2a3b', time: '2天前' }
    ]},
    { name: 'mobile-app', lang: 'Flutter', branch: 'release/2.5.0', commits: [
      { msg: 'fix: iOS推送适配', hash: 'c4d5e6f', time: '4小时前' }
    ]}
  ];
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">代码仓库</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 新建仓库</button></div>
      <div class="section-body">
        <div class="dev-grid">
          ${repos.map(r=>`
            <div class="dev-card">
              <div class="dev-card-header">
                <div><strong>${r.name}</strong><br><span style="font-size:12px;color:var(--text-secondary)">${r.lang}</span></div>
                <span class="branch-tag">${r.branch}</span>
              </div>
              <div class="commit-list">
                ${r.commits.map(c=>`
                  <div class="commit-item">
                    <div class="commit-msg">${c.msg}</div>
                    <div style="text-align:right">
                      <div class="commit-hash">${c.hash}</div>
                      <div style="font-size:11px;color:var(--text-secondary)">${c.time}</div>
                    </div>
                  </div>
                `).join('')}
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    </div>`;
}

// ===== Testing =====
function renderTesting() {
  return `
    <div class="stats-grid">
      <div class="stat-card"><div class="stat-icon blue"><i class="fas fa-vial"></i></div><div class="stat-info"><h3>1,240</h3><p>用例总数</p></div></div>
      <div class="stat-card"><div class="stat-icon green"><i class="fas fa-check-double"></i></div><div class="stat-info"><h3>92.5%</h3><p>通过率</p></div></div>
      <div class="stat-card"><div class="stat-icon red"><i class="fas fa-bug"></i></div><div class="stat-info"><h3>14</h3><p>阻塞缺陷</p></div></div>
      <div class="stat-card"><div class="stat-icon cyan"><i class="fas fa-play-circle"></i></div><div class="stat-info"><h3>186</h3><p>今日执行</p></div></div>
    </div>
    <div class="section">
      <div class="section-header"><div class="section-title">测试计划</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 新建计划</button></div>
      <div class="section-body">
        <div class="tabs">
          <button class="tab active">测试计划</button>
          <button class="tab">用例管理</button>
          <button class="tab">缺陷看板</button>
        </div>
        <table class="data-table">
          <thead><tr><th>计划名称</th><th>所属项目</th><th>用例数</th><th>通过</th><th>失败</th><th>阻塞</th><th>未执行</th><th>负责人</th></tr></thead>
          <tbody>
            <tr>
              <td><strong>智能客服V3.0 - 迭代3系统测试</strong></td>
              <td>智能客服系统V3.0</td>
              <td>420</td>
              <td style="color:var(--success);font-weight:600">380</td>
              <td style="color:var(--danger);font-weight:600">12</td>
              <td style="color:var(--warning);font-weight:600">5</td>
              <td>23</td>
              <td>陈静</td>
            </tr>
            <tr>
              <td><strong>官网重构 - 回归测试</strong></td>
              <td>官网重构</td>
              <td>186</td>
              <td style="color:var(--success);font-weight:600">172</td>
              <td style="color:var(--danger);font-weight:600">4</td>
              <td style="color:var(--warning);font-weight:600">1</td>
              <td>9</td>
              <td>刘洋</td>
            </tr>
            <tr>
              <td><strong>数据中台 - 接口自动化</strong></td>
              <td>数据中台建设</td>
              <td>634</td>
              <td style="color:var(--success);font-weight:600">580</td>
              <td style="color:var(--danger);font-weight:600">18</td>
              <td style="color:var(--warning);font-weight:600">8</td>
              <td>28</td>
              <td>赵敏</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>`;
}

// ===== Reports =====
function renderReports() {
  const templates = [
    { name: '项目进度报表', icon: 'fa-chart-bar', color: '#2563eb', desc: '多维度展示项目整体进度、延期风险、资源负载' },
    { name: '资源投入报表', icon: 'fa-users-cog', color: '#10b981', desc: '按人员/部门统计工时投入、任务饱和度分析' },
    { name: '缺陷趋势报表', icon: 'fa-bug', color: '#ef4444', desc: '缺陷发现/关闭趋势、严重级别分布、逃逸率' },
    { name: '成本分析报表', icon: 'fa-coins', color: '#f59e0b', desc: '项目预算执行、采购支出、人力成本分析' },
    { name: '工时汇总报表', icon: 'fa-clock', color: '#06b6d4', desc: '个人/团队工时填报汇总、考勤关联分析' },
    { name: '质量度量报表', icon: 'fa-tachometer-alt', color: '#8b5cf6', desc: '代码覆盖率、SonarQube指标、上线质量评分' }
  ];
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">报表中心</div><button class="btn btn-primary btn-sm" onclick="showModal('newReportModal')"><i class="fas fa-plus"></i> 新建报表</button></div>
      <div class="section-body">
        <div class="dev-grid">
          ${templates.map(t=>`
            <div class="dev-card" style="cursor:pointer;transition:transform .2s" onmouseenter="this.style.transform='translateY(-2px)'" onmouseleave="this.style.transform='none'">
              <div style="display:flex;align-items:center;gap:12px;margin-bottom:12px">
                <div style="width:40px;height:40px;border-radius:8px;background:${t.color}15;color:${t.color};display:flex;align-items:center;justify-content:center;font-size:18px"><i class="fas ${t.icon}"></i></div>
                <div><strong>${t.name}</strong></div>
              </div>
              <p style="font-size:13px;color:var(--text-secondary);line-height:1.6;margin-bottom:16px">${t.desc}</p>
              <div style="display:flex;gap:8px">
                <button class="btn btn-sm btn-primary" onclick="showToast('正在生成报表...')"><i class="fas fa-eye"></i> 查看</button>
                <button class="btn btn-sm btn-default" onclick="showToast('已开始导出')"><i class="fas fa-download"></i> 导出</button>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    </div>`;
}

// ===== Settings =====
function renderSettings() {
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">系统设置</div></div>
      <div class="section-body">
        <h3 style="margin-bottom:16px;font-size:14px">基本设置</h3>
        <div class="form-row">
          <div class="form-group"><label>系统主题</label><select><option>浅色模式</option><option>深色模式</option><option>跟随系统</option></select></div>
          <div class="form-group"><label>语言</label><select><option>简体中文</option><option>繁体中文</option><option>English</option></select></div>
        </div>
        <div class="form-row">
          <div class="form-group"><label>时区</label><select><option>Asia/Shanghai (UTC+8)</option><option>Asia/Tokyo (UTC+9)</option></select></div>
          <div class="form-group"><label>日期格式</label><select><option>YYYY-MM-DD</option><option>DD/MM/YYYY</option></select></div>
        </div>
        <h3 style="margin:24px 0 16px;font-size:14px">通知设置</h3>
        <div style="display:flex;flex-direction:column;gap:12px">
          <label style="display:flex;align-items:center;gap:10px;cursor:pointer"><input type="checkbox" checked> 邮件通知（任务分配、审批提醒）</label>
          <label style="display:flex;align-items:center;gap:10px;cursor:pointer"><input type="checkbox" checked> 站内信通知（项目动态、@提及）</label>
          <label style="display:flex;align-items:center;gap:10px;cursor:pointer"><input type="checkbox"> 企业微信通知</label>
          <label style="display:flex;align-items:center;gap:10px;cursor:pointer"><input type="checkbox" checked> 日报/周报推送</label>
        </div>
        <div style="margin-top:24px;text-align:right">
          <button class="btn btn-primary" onclick="showToast('设置已保存')"><i class="fas fa-save"></i> 保存设置</button>
        </div>
      </div>
    </div>`;
}

// ===== UserGroups =====
function renderUserGroups() {
  const groups = [
    { name: '超级管理员', count: 3, scope: '全部模块', desc: '系统最高权限，可管理所有配置与数据' },
    { name: '项目经理', count: 8, scope: '项目管理、审批、报表', desc: '负责项目全生命周期管理与资源协调' },
    { name: '产品经理', count: 6, scope: '需求、项目看板、知识库', desc: '负责需求管理与产品文档维护' },
    { name: '开发人员', count: 28, scope: '开发管理、测试管理、知识库', desc: '负责代码提交、用例执行与技术文档' },
    { name: '测试人员', count: 10, scope: '测试管理、缺陷管理', desc: '负责测试计划制定与缺陷跟踪' },
    { name: '财务人员', count: 4, scope: '采购、合同、报表', desc: '负责采购审批与合同审核' }
  ];
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">用户组管理</div><button class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> 新建用户组</button></div>
      <div class="section-body">
        <table class="data-table">
          <thead><tr><th>用户组名称</th><th>成员数</th><th>权限范围</th><th>说明</th><th>操作</th></tr></thead>
          <tbody>
            ${groups.map(g=>`
              <tr>
                <td><strong>${g.name}</strong></td>
                <td>${g.count} 人</td>
                <td><span class="tag tag-blue">${g.scope}</span></td>
                <td style="max-width:300px">${g.desc}</td>
                <td><a href="#" style="color:var(--primary);font-size:12px">成员</a> <a href="#" style="color:var(--text-secondary);font-size:12px">权限</a></td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>
    </div>`;
}

// ===== Enterprise =====
function renderEnterprise() {
  return `
    <div class="section">
      <div class="section-header"><div class="section-title">企业设置</div></div>
      <div class="section-body">
        <div class="form-row">
          <div class="form-group"><label>企业名称</label><input type="text" value="某某科技有限公司"></div>
          <div class="form-group"><label>企业简称</label><input type="text" value="某某科技"></div>
        </div>
        <div class="form-row">
          <div class="form-group"><label>所属行业</label><select><option>互联网/IT</option><option>金融</option><option>制造</option><option>政府/公共事业</option></select></div>
          <div class="form-group"><label>企业规模</label><select><option>50-100人</option><option>100-500人</option><option>500-1000人</option></select></div>
        </div>
        <div class="form-row">
          <div class="form-group"><label>联系人</label><input type="text" value="张经理"></div>
          <div class="form-group"><label>联系电话</label><input type="text" value="138-0000-0000"></div>
        </div>
        <div class="form-group"><label>企业地址</label><input type="text" value="北京市海淀区中关村软件园二期"></div>
        <div class="form-group"><label>企业简介</label><textarea rows="3">专注于企业数字化转型与智能化升级，为客户提供一站式技术解决方案。</textarea></div>
        <div style="margin-top:8px;text-align:right">
          <button class="btn btn-primary" onclick="showToast('企业信息已更新')"><i class="fas fa-save"></i> 保存</button>
        </div>
      </div>
    </div>`;
}

// ===== Placeholder =====
function renderPlaceholder(page) {
  return `
    <div class="section">
      <div class="section-body" style="text-align:center;padding:80px 20px">
        <i class="fas fa-cubes" style="font-size:64px;color:var(--border);margin-bottom:16px"></i>
        <h2 style="color:var(--text-secondary)">${pageTitles[page] || page}</h2>
        <p style="color:var(--text-secondary);margin-top:8px">该模块功能正在建设中，敬请期待</p>
      </div>
    </div>`;
}

// ===== Modal & Toast =====
function showModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add('active');
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove('active');
}

function showToast(msg) {
  const toast = document.getElementById('toast');
  toast.textContent = msg;
  toast.classList.add('active');
  setTimeout(() => toast.classList.remove('active'), 2500);
}
