/**
 * Company Intel — Frontend Application
 * Handles search, autocomplete, results rendering, and knowledge base management.
 */

(function () {
  'use strict';

  // ── DOM References ──────────────────────────────────────────────
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => document.querySelectorAll(sel);

  const dom = {
    companyInput: $('#companyInput'),
    positionInput: $('#positionInput'),
    companySuggestions: $('#companySuggestions'),
    positionSuggestions: $('#positionSuggestions'),
    companySource: $('#companySource'),
    positionSource: $('#positionSource'),
    btnSearch: $('#btnSearch'),
    btnRetry: $('#btnRetry'),
    webSearchToggle: $('#webSearchToggle'),

    loadingState: $('#loadingState'),
    errorState: $('#errorState'),
    errorMessage: $('#errorMessage'),
    emptyState: $('#emptyState'),
    resultsContent: $('#resultsContent'),

    resultHeader: $('#resultHeader'),
    resultAvatar: $('#resultAvatar'),
    resultCompanyName: $('#resultCompanyName'),
    resultMeta: $('#resultMeta'),
    resultSource: $('#resultSource'),

    businessMeta: $('#businessMeta'),
    businessDesc: $('#businessDesc'),
    fundingBlock: $('#fundingBlock'),
    newsTimeline: $('#newsTimeline'),
    scoreBadge: $('#scoreBadge'),
    reputationSummary: $('#reputationSummary'),
    prosBlock: $('#prosBlock'),
    consBlock: $('#consBlock'),
    salaryChart: $('#salaryChart'),
    salaryPosition: $('#salaryPosition'),
    questionsList: $('#questionsList'),
    summaryContent: $('#summaryContent'),

    kbModal: $('#kbModal'),
    kbForm: $('#kbForm'),
    kbList: $('#kbList'),
    aboutModal: $('#aboutModal'),
    quickSearchModal: $('#quickSearchModal'),
    quickTextInput: $('#quickTextInput'),
    btnQuickSubmit: $('#btnQuickSubmit'),
    quickResultSection: $('#quickResultSection'),
    quickResultContent: $('#quickResultContent'),
    bookmarkletLink: $('#bookmarkletLink'),
    llmSettingsModal: $('#llmSettingsModal'),
    llmSettingsForm: $('#llmSettingsForm'),
    llmApiKey: $('#llmApiKey'),
    llmApiBase: $('#llmApiBase'),
    llmModel: $('#llmModel'),
    llmStatus: $('#llmStatus'),
    bingApiKey: $('#bingApiKey'),
    searchStatus: $('#searchStatus'),
    btnLlmSettings: $('#btnLlmSettings'),
    toastContainer: $('#toastContainer'),
    statusDbCount: $('#statusDbCount'),
    statusTimestamp: $('#statusTimestamp'),
  };

  // ── State ───────────────────────────────────────────────────────
  let companiesCache = [];
  let selectedCompanyIndex = -1;
  let selectedPositionIndex = -1;
  let currentResults = null;

  // ── Constants ───────────────────────────────────────────────────
  const POSITIONS = [
    '软件工程师', '算法工程师', '产品经理', '数据分析师',
    '运营', '游戏开发', '游戏策划', '硬件工程师',
    '芯片设计', '自动驾驶工程师', '物流/供应链',
  ];

  // ── Initialize ──────────────────────────────────────────────────
  function init() {
    bindEvents();
    fetchHealth();
    // Preload company list for autocomplete
    fetchCompanies();
  }

  // ── Event Binding ───────────────────────────────────────────────
  function bindEvents() {
    // Search
    dom.btnSearch.addEventListener('click', handleSearch);
    dom.btnRetry.addEventListener('click', handleSearch);
    dom.companyInput.addEventListener('keydown', onCompanyKeydown);
    dom.positionInput.addEventListener('keydown', onPositionKeydown);
    dom.companyInput.addEventListener('input', debounce(onCompanyInput, 150));
    dom.positionInput.addEventListener('input', debounce(onPositionInput, 150));
    dom.companyInput.addEventListener('focus', () => { if (companiesCache.length) showCompanySuggestions(companiesCache); });
    dom.positionInput.addEventListener('focus', () => { showPositionSuggestions(POSITIONS); });

    // Web search toggle
    dom.webSearchToggle.addEventListener('change', () => {
      const isWeb = dom.webSearchToggle.checked;
      dom.btnSearch.classList.toggle('web-mode', isWeb);
      dom.btnSearch.querySelector('span').textContent = isWeb ? '联网查询' : '查询';
      localStorage.setItem('webSearchMode', isWeb ? '1' : '0');
    });

    // Restore toggle state
    if (localStorage.getItem('webSearchMode') === '1') {
      dom.webSearchToggle.checked = true;
      dom.btnSearch.classList.add('web-mode');
      dom.btnSearch.querySelector('span').textContent = '联网查询';
    }

    // Enter key on either input triggers search
    dom.companyInput.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !dom.companySuggestions.classList.contains('active')) handleSearch(); });
    dom.positionInput.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !dom.positionSuggestions.classList.contains('active')) handleSearch(); });

    // Click outside closes suggestions
    document.addEventListener('click', (e) => {
      if (!e.target.closest('.search-field')) {
        hideAllSuggestions();
      }
    });

    // Hint chips
    $$('.hint-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        dom.companyInput.value = chip.dataset.company;
        dom.positionInput.value = chip.dataset.position;
        handleSearch();
      });
    });

    // Modals
    $('#btnKbManage').addEventListener('click', openKbModal);
    $('#btnKbClose').addEventListener('click', closeKbModal);
    $('#btnAbout').addEventListener('click', openAboutModal);
    $('#btnAboutClose').addEventListener('click', closeAboutModal);
    $('#btnQuickSearch').addEventListener('click', openQuickModal);
    $('#btnQuickClose').addEventListener('click', closeQuickModal);
    dom.kbModal.addEventListener('click', (e) => { if (e.target === dom.kbModal) closeKbModal(); });
    dom.aboutModal.addEventListener('click', (e) => { if (e.target === dom.aboutModal) closeAboutModal(); });
    dom.quickSearchModal.addEventListener('click', (e) => { if (e.target === dom.quickSearchModal) closeQuickModal(); });
    dom.llmSettingsModal.addEventListener('click', (e) => { if (e.target === dom.llmSettingsModal) closeSettingsModal(); });

    // LLM Settings
    $('#btnLlmSettings').addEventListener('click', openSettingsModal);
    $('#btnLlmClose').addEventListener('click', closeSettingsModal);
    dom.llmSettingsForm.addEventListener('submit', handleLlmSave);
    $('#toggleKeyVis').addEventListener('click', () => {
      dom.llmApiKey.type = dom.llmApiKey.type === 'password' ? 'text' : 'password';
    });
    $('#toggleBingVis').addEventListener('click', () => {
      dom.bingApiKey.type = dom.bingApiKey.type === 'password' ? 'text' : 'password';
    });

    // Bing API Key auto-save on blur
    dom.bingApiKey.addEventListener('blur', () => {
      const key = dom.bingApiKey.value.trim();
      if (key && key.length > 20) {
        handleBingSave(key);
      }
    });

    // Quick search
    dom.btnQuickSubmit.addEventListener('click', handleQuickSearch);
    dom.quickTextInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleQuickSearch(); }
    });

    // LLM preset chips
    $$('.preset-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        dom.llmApiBase.value = chip.dataset.base;
        dom.llmModel.value = chip.dataset.model;
      });
    });

    // KB Form
    dom.kbForm.addEventListener('submit', handleKbSubmit);

    // Bookmarklet
    initBookmarklet();
  }

  // ── API Calls ───────────────────────────────────────────────────
  async function apiCall(url, options = {}) {
    try {
      const res = await fetch(url, {
        headers: { 'Content-Type': 'application/json' },
        ...options,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error || `HTTP ${res.status}`);
      }
      return await res.json();
    } catch (err) {
      if (err.message.includes('Failed to fetch') || err.message.includes('NetworkError')) {
        throw new Error('无法连接到服务器，请确认后端已启动');
      }
      throw err;
    }
  }

  async function fetchHealth() {
    try {
      const data = await apiCall('/api/health');
      dom.statusDbCount.textContent = data.database_companies || 10;
      const webEmoji = data.web_search === 'available' ? '🌐' : '📡';
      const llmEmoji = data.llm === 'available' ? '🧠' : '📋';
      dom.statusTimestamp.textContent = `${webEmoji} 联网:${data.web_search === 'available' ? 'on' : 'off'} ${llmEmoji} LLM:${data.llm === 'available' ? 'on' : 'off'} · ${new Date().toLocaleDateString('zh-CN')}`;
    } catch (e) {
      dom.statusTimestamp.textContent = '后端未连接';
    }
  }

  async function fetchCompanies(query = '') {
    try {
      const data = await apiCall(`/api/companies?q=${encodeURIComponent(query)}`);
      companiesCache = data;
      return data;
    } catch (e) {
      console.warn('Failed to fetch companies:', e.message);
      return [];
    }
  }

  async function searchCompanyPosition(company, position) {
    return apiCall('/api/search', {
      method: 'POST',
      body: JSON.stringify({ company, position }),
    });
  }

  async function searchWeb(company, position) {
    return apiCall('/api/search/web', {
      method: 'POST',
      body: JSON.stringify({ company, position }),
    });
  }

  // ── Search Handler ──────────────────────────────────────────────
  async function handleSearch() {
    const company = dom.companyInput.value.trim();
    const position = dom.positionInput.value.trim();
    const useWeb = dom.webSearchToggle.checked;

    if (!company) {
      showToast('请输入公司名称', 'error');
      dom.companyInput.focus();
      return;
    }

    // UI: loading state
    setUIState('loading');
    dom.btnSearch.disabled = true;
    hideAllSuggestions();

    // Web search takes longer — show extra feedback
    if (useWeb) {
      showToast('正在联网搜索，可能需要5-15秒...', 'info');
    }

    try {
      let data;
      if (useWeb) {
        data = await searchWeb(company, position);
        currentResults = data;
        renderWebResults(data);
      } else {
        data = await searchCompanyPosition(company, position);
        currentResults = data;
        renderResults(data);
      }
      setUIState('results');
    } catch (err) {
      dom.errorMessage.textContent = err.message;
      setUIState('error');
    } finally {
      dom.btnSearch.disabled = false;
    }
  }

  // ── UI State Management ─────────────────────────────────────────
  function setUIState(state) {
    dom.loadingState.classList.toggle('active', state === 'loading');
    dom.errorState.classList.toggle('active', state === 'error');
    dom.emptyState.style.display = state === 'empty' ? 'flex' : 'none';
    dom.resultsContent.classList.toggle('active', state === 'results');

    if (state === 'results') {
      // Re-trigger card animations
      dom.resultsContent.querySelectorAll('.intel-card').forEach(card => {
        card.style.animation = 'none';
        card.offsetHeight; // force reflow
        card.style.animation = '';
      });
    }
  }

  // ── Results Rendering ───────────────────────────────────────────
  function renderResults(data) {
    const q = data.query;
    const bo = data.business_overview;
    const fn = data.funding_and_news;
    const rep = data.reputation;
    const sal = data.salary;
    const iq = data.interview_questions;

    // Header
    const initials = (bo.name || q.company).substring(0, 2);
    dom.resultAvatar.textContent = initials;
    dom.resultCompanyName.textContent = bo.name || q.company;
    dom.resultMeta.textContent = [bo.industry, bo.headquarters, bo.employees].filter(Boolean).join(' · ') || bo.name_en || '';
    dom.resultSource.textContent = data.source === 'database' ? '📦 内置数据' : data.source === 'knowledge_base' ? '📚 自建资料库' : '🔍 基础信息';

    // Card 1: Business Overview
    dom.businessMeta.innerHTML = [
      bo.industry && { label: '行业', val: bo.industry },
      bo.founded && { label: '成立', val: bo.founded },
      bo.headquarters && { label: '总部', val: bo.headquarters },
      bo.employees && { label: '规模', val: bo.employees },
    ].filter(Boolean).map(t => `<span class="meta-tag">${t.label}: ${t.val}</span>`).join('');
    dom.businessDesc.textContent = bo.description || '暂无业务介绍';

    // Card 2: Funding & News
    dom.fundingBlock.textContent = fn.funding || '暂无融资信息';
    if (fn.recent_news && fn.recent_news.length > 0) {
      dom.newsTimeline.innerHTML = fn.recent_news.map(n => `
        <div class="news-item">
          <span class="news-date">${n.date}</span>
          <span class="news-content">${n.event}<span class="news-source">— ${n.source}</span></span>
        </div>
      `).join('');
    } else {
      dom.newsTimeline.innerHTML = '<p style="color:var(--text-muted);font-size:0.83rem;">暂无近期动态</p>';
    }

    // Card 3: Reputation
    const score = rep.score || 0;
    dom.scoreBadge.textContent = score > 0 ? `★ ${score.toFixed(1)}` : '暂无';
    dom.scoreBadge.className = 'score-badge';
    if (score >= 4.0) dom.scoreBadge.classList.add('high');
    else if (score >= 3.5) dom.scoreBadge.classList.add('mid');
    else if (score > 0) dom.scoreBadge.classList.add('low');

    dom.reputationSummary.textContent = rep.summary || '暂无口碑数据';
    dom.prosBlock.innerHTML = rep.pros && rep.pros.length > 0
      ? `<h4>👍 优点</h4><ul>${rep.pros.map(p => `<li>${p}</li>`).join('')}</ul>`
      : '';
    dom.consBlock.innerHTML = rep.cons && rep.cons.length > 0
      ? `<h4>👎 槽点</h4><ul>${rep.cons.map(c => `<li>${c}</li>`).join('')}</ul>`
      : '';

    // Card 4: Salary
    dom.salaryPosition.textContent = q.matched_position || q.position || '未指定';
    if (sal) {
      const levels = [
        { key: 'junior', label: '初级', cls: 'junior' },
        { key: 'mid', label: '中级', cls: 'mid' },
        { key: 'senior', label: '高级', cls: 'senior' },
        { key: 'staff', label: '专家', cls: 'staff' },
      ];
      dom.salaryChart.innerHTML = levels
        .filter(l => sal[l.key])
        .map(l => `
          <div class="salary-bar-group">
            <span class="salary-level-label">${l.label}</span>
            <div class="salary-bar-wrapper">
              <div class="salary-bar-fill ${l.cls}"></div>
            </div>
            <span class="salary-amount">${sal[l.key]}/月</span>
          </div>
        `).join('');
    } else {
      dom.salaryChart.innerHTML = '<p style="color:var(--text-muted);font-size:0.85rem;">该岗位暂无薪资数据，请参考同行业相似岗位</p>';
    }

    // Card 5: Interview Questions
    if (iq && iq.length > 0) {
      dom.questionsList.innerHTML = iq.map((item, i) => `
        <div class="question-item">
          <span class="question-num">0${i + 1}</span>
          <span class="question-text">${item.q}</span>
          <span class="question-category">${item.category}</span>
        </div>
      `).join('');
    } else {
      dom.questionsList.innerHTML = '<p style="color:var(--text-muted);font-size:0.85rem;">暂无面试问题数据</p>';
    }

    // Card 6: Summary
    dom.summaryContent.innerHTML = generateSummary(data);

    // Scroll to results
    document.querySelector('.results-section').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // ── Web Results Rendering ────────────────────────────────────────
  function renderWebResults(data) {
    const wd = data.web_data || {};
    const le = data.local_enhancement || {};
    const q = data.query;

    // Header
    const initials = q.company.substring(0, 2);
    dom.resultAvatar.textContent = initials;
    dom.resultCompanyName.textContent = q.matched_company || q.company;
    dom.resultMeta.textContent = wd.from_cache ? '🟢 缓存命中 · ' : '🔴 实时搜索 · ';
    dom.resultMeta.textContent += wd.searched_at ? `搜索时间: ${new Date(wd.searched_at).toLocaleString('zh-CN')}` : '';
    dom.resultSource.textContent = data.local_data_available ? '🌐 联网 + 📦 本地增强' : '🌐 纯联网搜索';

    // Card 1: Business Overview — LLM优先 > Wiki > 本地 > 网络
    const wiki = wd.wikipedia || {};
    const hasLLM = wd.llm_summary && wd.llm_summary.length > 20;

    dom.businessMeta.innerHTML = '';
    if (hasLLM) {
      dom.businessMeta.innerHTML += '<span class="meta-tag" style="background:var(--accent-glow);color:var(--accent);">🧠 LLM 智能提取</span>';
      if (wd.llm_confidence) {
        dom.businessMeta.innerHTML += `<span class="meta-tag">置信度: ${wd.llm_confidence}</span>`;
      }
    }
    if (wd.llm_industry) {
      dom.businessMeta.innerHTML += `<span class="meta-tag">行业: ${wd.llm_industry}</span>`;
    } else if (le.business_overview && le.business_overview.industry) {
      dom.businessMeta.innerHTML += `<span class="meta-tag">行业: ${le.business_overview.industry}</span>`;
    }
    if (!dom.businessMeta.innerHTML) {
      dom.businessMeta.innerHTML = '<span class="meta-tag">来自网络搜索</span>';
    }

    let desc = '';
    if (hasLLM) {
      desc = wd.llm_summary;
    } else {
      desc = le.business_overview?.description || '';
      if (wiki.summary) {
        desc = wiki.summary.substring(0, 800);
      }
      if (wd.web_overview && wd.web_overview.length > 0) {
        desc += '\n\n🔗 网络信息:\n' + wd.web_overview.map(r =>
          `• ${r.title}: ${r.snippet.substring(0, 200)}`
        ).join('\n');
      }
    }
    dom.businessDesc.textContent = desc || '未找到相关信息';

    // Card 2: Funding & News — LLM优先
    dom.fundingBlock.textContent = le.funding || '搜索中未找到明确融资信息';
    if (wd.llm_news && wd.llm_news.length > 0) {
      dom.newsTimeline.innerHTML = wd.llm_news.map(n => `
        <div class="news-item">
          <span class="news-date">🧠</span>
          <span class="news-content">${n}</span>
        </div>
      `).join('');
    } else if (wd.web_news && wd.web_news.length > 0) {
      dom.newsTimeline.innerHTML = wd.web_news.map(n => `
        <div class="news-item">
          <span class="news-date">🌐</span>
          <span class="news-content">
            <a href="${n.url || '#'}" target="_blank" rel="noopener" style="color:var(--text-secondary);text-decoration:none;">${n.title}</a>
            <br><small style="color:var(--text-muted);">${n.snippet.substring(0, 150)}</small>
          </span>
        </div>
      `).join('');
    } else {
      dom.newsTimeline.innerHTML = '<p style="color:var(--text-muted);font-size:0.83rem;">未找到相关动态</p>';
    }

    // Card 3: Reputation — LLM优先
    const llmRep = wd.llm_reputation || {};
    const rep = le.reputation || {};
    const score = rep.score || 0;
    dom.scoreBadge.textContent = hasLLM ? `🧠 LLM` : (score > 0 ? `★ ${score.toFixed(1)} (本地)` : '联网中');
    dom.scoreBadge.className = 'score-badge';
    if (score >= 4.0) dom.scoreBadge.classList.add('high');
    else if (score >= 3.5) dom.scoreBadge.classList.add('mid');
    else if (score > 0) dom.scoreBadge.classList.add('low');

    dom.reputationSummary.textContent = rep.summary || '联网搜索未获取到结构化口碑数据';

    if (llmRep.positive?.length) {
      dom.prosBlock.innerHTML = `<h4>👍 优点 (LLM)</h4><ul>${llmRep.positive.map(p => `<li>${p}</li>`).join('')}</ul>`;
    } else if (rep.pros?.length) {
      dom.prosBlock.innerHTML = `<h4>👍 优点</h4><ul>${rep.pros.map(p => `<li>${p}</li>`).join('')}</ul>`;
    } else {
      dom.prosBlock.innerHTML = '';
    }

    if (llmRep.negative?.length) {
      dom.consBlock.innerHTML = `<h4>👎 槽点 (LLM)</h4><ul>${llmRep.negative.map(c => `<li>${c}</li>`).join('')}</ul>`;
    } else if (wd.web_reputation && wd.web_reputation.length > 0) {
      dom.consBlock.innerHTML = '<h4>🌐 网络评价</h4><ul>' +
        wd.web_reputation.map(r => `<li><a href="${r.url || '#'}" target="_blank" style="color:var(--text-secondary);">${r.title}</a></li>`).join('') +
        '</ul>';
    } else if (rep.cons?.length) {
      dom.consBlock.innerHTML = `<h4>👎 槽点</h4><ul>${rep.cons.map(c => `<li>${c}</li>`).join('')}</ul>`;
    }

    // Card 4: Salary — LLM优先
    dom.salaryPosition.textContent = q.position || '未指定';
    if (wd.llm_salary && wd.llm_salary !== '暂无数据') {
      dom.salaryChart.innerHTML = `<div class="field-value" style="padding:8px 0;">🧠 ${wd.llm_salary}</div>`;
    } else {
      const sal = le.salary;
      if (sal) {
        const levels = [
          { key: 'junior', label: '初级', cls: 'junior' },
          { key: 'mid', label: '中级', cls: 'mid' },
          { key: 'senior', label: '高级', cls: 'senior' },
          { key: 'staff', label: '专家', cls: 'staff' },
        ];
        dom.salaryChart.innerHTML = levels
          .filter(l => sal[l.key])
          .map(l => `
            <div class="salary-bar-group">
              <span class="salary-level-label">${l.label}</span>
              <div class="salary-bar-wrapper">
                <div class="salary-bar-fill ${l.cls}"></div>
              </div>
              <span class="salary-amount">${sal[l.key]}/月</span>
            </div>
          `).join('');
      } else if (wd.web_salary && wd.web_salary.length > 0) {
        dom.salaryChart.innerHTML = wd.web_salary.map(r => `
          <div class="news-item" style="margin-bottom:6px;">
            <span style="font-size:0.75rem;color:var(--text-muted);">🌐</span>
            <span style="font-size:0.82rem;color:var(--text-secondary);">
              <a href="${r.url || '#'}" target="_blank" style="color:var(--text-secondary);">${r.title}</a>
              <br><small>${r.snippet.substring(0, 120)}</small>
            </span>
          </div>
        `).join('');
      } else {
        dom.salaryChart.innerHTML = '<p style="color:var(--text-muted);font-size:0.85rem;">未找到薪资数据</p>';
      }
    }

    // Card 5: Interview Questions — LLM优先
    if (wd.llm_interview && wd.llm_interview.length > 0) {
      dom.questionsList.innerHTML = wd.llm_interview.map((item, i) => `
        <div class="question-item">
          <span class="question-num">0${i + 1}</span>
          <span class="question-text">${item}</span>
          <span class="question-category">LLM</span>
        </div>
      `).join('');
    } else {
      const iq = le.interview_questions || [];
      if (iq.length > 0) {
        dom.questionsList.innerHTML = iq.map((item, i) => `
          <div class="question-item">
            <span class="question-num">0${i + 1}</span>
            <span class="question-text">${item.q}</span>
            <span class="question-category">${item.category}</span>
          </div>
        `).join('');
      } else if (wd.web_interview && wd.web_interview.length > 0) {
        dom.questionsList.innerHTML = wd.web_interview.map((r, i) => `
          <div class="question-item">
            <span class="question-num">0${i + 1}</span>
            <span class="question-text">
              <a href="${r.url || '#'}" target="_blank" style="color:var(--text-secondary);">${r.title}</a>
              <br><small style="color:var(--text-muted);">${r.snippet.substring(0, 150)}</small>
            </span>
          </div>
        `).join('');
      } else {
        dom.questionsList.innerHTML = '<p style="color:var(--text-muted);font-size:0.85rem;">未找到面试相关内容</p>';
      }
    }

    // Card 6: Summary — LLM-generated one-liner
    if (hasLLM) {
      const industry = wd.llm_industry || '';
      const salary = (wd.llm_salary && wd.llm_salary !== '暂无数据') ? ` · 薪资参考: ${wd.llm_salary}` : '';
      const conf = wd.llm_confidence === 'high' ? '高置信度' : '基于模型知识';
      dom.summaryContent.innerHTML = `
        <span class="highlight">${wd.llm_summary ? wd.llm_summary.substring(0, 150) : ''}</span>
        ${industry ? `<br><span style="color:var(--text-secondary);">行业: ${industry}</span>` : ''}${salary}
        <br><span style="font-size:0.7rem;color:var(--text-muted);">🧠 LLM 提取 (${conf}) · ${(wd.sources||[]).length} 个来源</span>
      `;
    } else {
      const cacheNote = wd.from_cache ? ' (缓存数据)' : ' (实时搜索)';
      const sourceCount = (wd.sources || []).length;
      dom.summaryContent.innerHTML = `
        <span class="highlight">🌐 联网搜索完成</span>${cacheNote}，检索到 <span class="highlight">${sourceCount}</span> 个信息来源。
        ${data.local_data_available ? '已结合本地数据库增强结果。' : '该公司未在本地数据库中，建议添加到「自建资料库」。'}
      `;
    }

    // Scroll to results
    document.querySelector('.results-section').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function generateSummary(data) {
    const bo = data.business_overview;
    const rep = data.reputation;
    const sal = data.salary;
    const source = data.source;

    let parts = [];

    if (source === 'fallback') {
      return `<span class="highlight">${bo.name}</span> 的资料尚未收录。建议通过「自建资料库」功能添加该公司信息，或使用脉脉、看准网、Glassdoor等渠道查询。`;
    }

    // Company one-liner
    if (bo.industry && bo.name) {
      parts.push(`<span class="highlight">${bo.name}</span> 是${bo.industry}领域的${rep.score >= 4 ? '领先企业' : '知名企业'}。`);
    }

    // Reputation takeaway
    if (rep.score > 0) {
      const sentiment = rep.score >= 4.2 ? '整体口碑优秀' : rep.score >= 3.8 ? '整体口碑良好' : rep.score >= 3.5 ? '口碑中等偏上' : '口碑存在争议';
      parts.push(`${sentiment}（综合评分 <span class="highlight">${rep.score.toFixed(1)}/5.0</span>）。`);
    }

    // Salary highlight
    if (sal) {
      const mid = sal.mid || sal.senior || Object.values(sal)[0];
      if (mid) {
        parts.push(`目标岗位中高级别薪资约 <span class="highlight">${mid}/月</span>。`);
      }
    }

    // Source note
    if (source === 'knowledge_base') {
      parts.push('数据来源于自建资料库。');
    }

    return parts.join('');
  }

  // ── Autocomplete / Suggestions ──────────────────────────────────
  function showCompanySuggestions(companies) {
    if (!companies.length) {
      dom.companySuggestions.classList.remove('active');
      return;
    }
    dom.companySuggestions.innerHTML = companies.map((c, i) => `
      <div class="suggestion-item" data-index="${i}" data-name="${c.name}">
        <span class="suggestion-name">${c.name}</span>
        <span class="suggestion-meta">${c.industry || ''}</span>
        <span class="suggestion-source ${c.source === 'knowledge_base' ? 'kb' : 'db'}">${c.source === 'knowledge_base' ? '自建' : '内置'}</span>
      </div>
    `).join('');
    dom.companySuggestions.classList.add('active');
    selectedCompanyIndex = -1;

    // Click handler
    dom.companySuggestions.querySelectorAll('.suggestion-item').forEach(item => {
      item.addEventListener('mousedown', (e) => {
        e.preventDefault();
        const name = item.dataset.name;
        dom.companyInput.value = name;
        updateSourceBadge('company', item.querySelector('.suggestion-source').classList.contains('kb') ? 'kb' : 'db');
        hideAllSuggestions();
        dom.positionInput.focus();
      });
    });
  }

  function showPositionSuggestions(positions) {
    if (!positions.length) return;
    const inputVal = dom.positionInput.value.trim().toLowerCase();
    const filtered = inputVal
      ? positions.filter(p => p.toLowerCase().includes(inputVal))
      : positions;

    if (!filtered.length) {
      dom.positionSuggestions.classList.remove('active');
      return;
    }

    dom.positionSuggestions.innerHTML = filtered.map((p, i) => `
      <div class="suggestion-item" data-index="${i}" data-name="${p}">
        <span class="suggestion-name">${p}</span>
      </div>
    `).join('');
    dom.positionSuggestions.classList.add('active');
    selectedPositionIndex = -1;

    dom.positionSuggestions.querySelectorAll('.suggestion-item').forEach(item => {
      item.addEventListener('mousedown', (e) => {
        e.preventDefault();
        dom.positionInput.value = item.dataset.name;
        hideAllSuggestions();
        handleSearch();
      });
    });
  }

  function hideAllSuggestions() {
    dom.companySuggestions.classList.remove('active');
    dom.positionSuggestions.classList.remove('active');
    selectedCompanyIndex = -1;
    selectedPositionIndex = -1;
  }

  function updateSourceBadge(field, source) {
    const badge = field === 'company' ? dom.companySource : dom.positionSource;
    badge.className = 'suffix-badge';
    if (source === 'db') { badge.classList.add('db'); badge.textContent = '内置'; }
    else if (source === 'kb') { badge.classList.add('kb'); badge.textContent = '自建'; }
    badge.classList.add('visible');
    setTimeout(() => badge.classList.remove('visible'), 3000);
  }

  // ── Input Handlers ─────────────────────────────────────────────
  async function onCompanyInput() {
    const val = dom.companyInput.value.trim();
    if (val.length >= 1) {
      const companies = await fetchCompanies(val);
      showCompanySuggestions(companies);
    } else if (val.length === 0) {
      const companies = await fetchCompanies();
      showCompanySuggestions(companies);
    }
  }

  function onPositionInput() {
    showPositionSuggestions(POSITIONS);
  }

  function onCompanyKeydown(e) {
    const items = dom.companySuggestions.querySelectorAll('.suggestion-item');
    if (!items.length || !dom.companySuggestions.classList.contains('active')) return;

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      selectedCompanyIndex = Math.min(selectedCompanyIndex + 1, items.length - 1);
      updateSuggestionHighlight(items, selectedCompanyIndex);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      selectedCompanyIndex = Math.max(selectedCompanyIndex - 1, 0);
      updateSuggestionHighlight(items, selectedCompanyIndex);
    } else if (e.key === 'Enter' && selectedCompanyIndex >= 0) {
      e.preventDefault();
      const item = items[selectedCompanyIndex];
      dom.companyInput.value = item.dataset.name;
      hideAllSuggestions();
      dom.positionInput.focus();
    } else if (e.key === 'Escape') {
      hideAllSuggestions();
    }
  }

  function onPositionKeydown(e) {
    const items = dom.positionSuggestions.querySelectorAll('.suggestion-item');
    if (!items.length || !dom.positionSuggestions.classList.contains('active')) return;

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      selectedPositionIndex = Math.min(selectedPositionIndex + 1, items.length - 1);
      updateSuggestionHighlight(items, selectedPositionIndex);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      selectedPositionIndex = Math.max(selectedPositionIndex - 1, 0);
      updateSuggestionHighlight(items, selectedPositionIndex);
    } else if (e.key === 'Enter' && selectedPositionIndex >= 0) {
      e.preventDefault();
      dom.positionInput.value = items[selectedPositionIndex].dataset.name;
      hideAllSuggestions();
      handleSearch();
    } else if (e.key === 'Escape') {
      hideAllSuggestions();
    }
  }

  function updateSuggestionHighlight(items, activeIndex) {
    items.forEach((item, i) => item.classList.toggle('active', i === activeIndex));
  }

  // ── Knowledge Base Modal ────────────────────────────────────────
  async function openKbModal() {
    dom.kbModal.classList.add('active');
    await loadKbList();
  }

  function closeKbModal() {
    dom.kbModal.classList.remove('active');
  }

  function openAboutModal() {
    dom.aboutModal.classList.add('active');
  }

  function closeAboutModal() {
    dom.aboutModal.classList.remove('active');
  }

  async function loadKbList() {
    try {
      const data = await apiCall('/api/knowledge-base');
      if (data.length === 0) {
        dom.kbList.innerHTML = '<p style="color:var(--text-muted);font-size:0.83rem;">资料库为空，添加第一条公司资料吧</p>';
      } else {
        dom.kbList.innerHTML = data.map(c => `
          <div class="kb-list-item">
            <div class="kb-list-item-info">
              <strong>${c.name}</strong>
              <span>${c.industry || ''}</span>
              ${c.updated_at ? `<span>更新: ${c.updated_at}</span>` : ''}
            </div>
            <button class="btn-delete" data-name="${c.name}">删除</button>
          </div>
        `).join('');

        dom.kbList.querySelectorAll('.btn-delete').forEach(btn => {
          btn.addEventListener('click', async () => {
            const name = btn.dataset.name;
            try {
              await apiCall('/api/knowledge-base', {
                method: 'DELETE',
                body: JSON.stringify({ name }),
              });
              showToast(`已删除 ${name}`, 'info');
              await loadKbList();
            } catch (err) {
              showToast(`删除失败: ${err.message}`, 'error');
            }
          });
        });
      }
    } catch (err) {
      dom.kbList.innerHTML = `<p style="color:var(--red);font-size:0.83rem;">加载失败: ${err.message}</p>`;
    }
  }

  async function handleKbSubmit(e) {
    e.preventDefault();
    const data = {
      name: $('#kbName').value.trim(),
      name_en: $('#kbNameEn').value.trim(),
      industry: $('#kbIndustry').value.trim(),
      founded: $('#kbFounded').value.trim(),
      headquarters: $('#kbHQ').value.trim(),
      employees: $('#kbEmployees').value.trim(),
      business_overview: $('#kbOverview').value.trim(),
      funding: $('#kbFunding').value.trim(),
      reputation: {
        score: parseFloat($('#kbRepScore').value) || 0,
        summary: $('#kbRepSummary').value.trim(),
        pros: $('#kbPros').value.split(',').map(s => s.trim()).filter(Boolean),
        cons: $('#kbCons').value.split(',').map(s => s.trim()).filter(Boolean),
      },
      salaries: {},
      recent_news: [],
      interview_questions: [],
    };

    if (!data.name) {
      showToast('请输入公司名称', 'error');
      return;
    }

    try {
      await apiCall('/api/knowledge-base', {
        method: 'POST',
        body: JSON.stringify(data),
      });
      showToast(`已保存 ${data.name} 到资料库`, 'success');
      dom.kbForm.reset();
      await loadKbList();
      // Refresh company cache
      fetchCompanies();
    } catch (err) {
      showToast(`保存失败: ${err.message}`, 'error');
    }
  }

  // ── Quick Search / 划词 ─────────────────────────────────────────
  function openQuickModal() {
    dom.quickSearchModal.classList.add('active');
    // Reset state
    dom.quickResultSection.style.display = 'none';
    dom.quickTextInput.value = '';
    dom.quickTextInput.focus();
  }

  function closeQuickModal() {
    dom.quickSearchModal.classList.remove('active');
  }

  async function handleQuickSearch() {
    const text = dom.quickTextInput.value.trim();
    if (!text || text.length < 2) {
      showToast('请输入至少2个字符的公司名称', 'error');
      return;
    }

    dom.quickResultSection.style.display = 'block';
    dom.quickResultContent.innerHTML = '<div class="quick-loading"><div class="mini-spinner"></div> 正在联网搜索...</div>';
    dom.btnQuickSubmit.disabled = true;

    try {
      const data = await apiCall('/api/quick-search', {
        method: 'POST',
        body: JSON.stringify({ text }),
      });
      renderQuickResult(data);
    } catch (err) {
      dom.quickResultContent.innerHTML = `<p style="color:var(--red);">查询失败: ${err.message}</p>`;
    } finally {
      dom.btnQuickSubmit.disabled = false;
    }
  }

  function renderQuickResult(data) {
    const confidence = data.confidence || 'none';
    const rel = data.relevant;
    const s = data.structured || {};

    let html = '';

    // Confidence badge
    const confLabels = { high: '高置信度 ✅', low: '低置信度 ⚠️', none: '无匹配 ❌' };
    const llmNote = s.llm_used ? ' · 🧠 LLM' : ' · 📋 启发式';
    html += `<span class="confidence-line ${confidence}">${confLabels[confidence] || confidence}${llmNote}</span>`;

    if (rel) {
      // Summary
      if (s.summary) {
        html += `<div class="field-block"><div class="field-label">📊 公司简介</div><div class="field-value">${escapeHTML(s.summary)}</div></div>`;
      }
      // Industry
      if (s.industry && s.industry !== '未识别') {
        html += `<div class="field-block"><div class="field-label">🏷️ 主营业务/行业</div><div class="field-value">${escapeHTML(s.industry)}</div></div>`;
      }
      // Recent news
      if (s.recent_news && s.recent_news.length > 0) {
        html += `<div class="field-block"><div class="field-label">📰 近期动态</div><ul class="field-list">`;
        s.recent_news.forEach(n => { html += `<li>${escapeHTML(n)}</li>`; });
        html += `</ul></div>`;
      }
      // Reputation
      const rep = s.reputation || {};
      if (rep.positive?.length || rep.negative?.length) {
        html += `<div class="field-block"><div class="field-label">💬 口碑关键词</div><div class="field-value">`;
        if (rep.positive?.length) html += `👍 ${escapeHTML(rep.positive.join('、'))}<br>`;
        if (rep.negative?.length) html += `👎 ${escapeHTML(rep.negative.join('、'))}<br>`;
        html += `整体：${escapeHTML(rep.sentiment || '未知')}</div></div>`;
      }
      // Interview
      if (s.interview_questions && s.interview_questions.length > 0) {
        html += `<div class="field-block"><div class="field-label">🎯 常见面试问题（搜索片段）</div><ul class="field-list">`;
        s.interview_questions.forEach(q => { html += `<li>${escapeHTML(q)}</li>`; });
        html += `</ul></div>`;
      }
    } else {
      // No results
      html += `<div class="field-value">${escapeHTML(s.summary || '未找到相关信息')}</div>`;
      if (s.note) {
        html += `<div class="field-value" style="margin-top:8px;color:var(--text-muted);font-size:0.8rem;">${escapeHTML(s.note)}</div>`;
      }
    }

    // Sources
    if (s.sources && s.sources.length > 0) {
      html += `<div class="field-block" style="margin-top:12px;border-top:1px solid var(--border);padding-top:10px;">`;
      html += `<div class="field-label" style="color:var(--text-muted);">📎 信息来源</div>`;
      s.sources.slice(0, 3).forEach(src => {
        html += `<a href="${escapeHTML(src.url)}" target="_blank" rel="noopener" class="source-link">${escapeHTML(src.title)}</a>`;
      });
      html += `</div>`;
    }

    dom.quickResultContent.innerHTML = html;
    dom.quickResultSection.scrollIntoView({ behavior: 'smooth' });
  }

  function initBookmarklet() {
    // Generate bookmarklet based on current server
    const serverUrl = window.location.origin;
    const bookmarkletCode = `javascript:(function(){
      var t=window.getSelection().toString().trim()||prompt('请输入公司名称：');
      if(!t||t.length<2)return;
      var w=window.open('','companyIntel','width=520,height=700,left='+((screen.width-520)/2)+',top='+((screen.height-700)/2));
      w.document.write('<html><head><title>查询: '+t+'</title><style>body{font-family:sans-serif;background:#111119;color:#e8e4e0;padding:20px;line-height:1.7;margin:0} .loader{text-align:center;padding:40px;color:#a09b96} .spinner{width:36px;height:36px;border:3px solid #262630;border-top-color:#d4a574;border-radius:50%;margin:0 auto 12px;animation:spin .7s linear infinite} @keyframes spin{to{transform:rotate(360deg)}} .result{white-space:pre-wrap;font-size:14px} .conf{display:inline-block;padding:4px 12px;border-radius:4px;font-weight:700;font-size:12px;margin-bottom:12px} .conf.high{background:rgba(92,184,142,.15);color:#5cb88e} .conf.low{background:rgba(212,160,64,.15);color:#d4a040} .conf.none{background:rgba(224,85,106,.15);color:#e0556a} a{color:#6b9fd4}</style></head><body><div class=loader id=loader><div class=spinner></div><p>正在联网搜索...</p></div><pre class=result id=result></pre><script>
      fetch("${serverUrl}/api/quick-search",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text:t})})
      .then(r=>r.json()).then(d=>{
        document.getElementById("loader").style.display="none";
        var c=d.confidence||"none";
        var h='<span class=\"conf '+c+'\">'+({high:'高置信度',low:'低置信度',none:'无匹配'}[c]||c)+'</span><br><br>';
        document.getElementById("result").innerHTML=h+(d.plain_text||"无结果");
      }).catch(e=>{
        document.getElementById("loader").innerHTML="<p>查询失败: "+e.message+"</p>";
      });
      <\/script></body></html>');
    })();`.replace(/\n\s*/g, '');

    dom.bookmarkletLink.href = bookmarkletCode;

    // Also handle right-click copy scenario: show raw code
    dom.bookmarkletLink.addEventListener('contextmenu', (e) => {
      e.preventDefault();
      navigator.clipboard.writeText(bookmarkletCode).then(() => {
        showToast('书签代码已复制到剪贴板！在浏览器中创建新书签并粘贴URL', 'success');
      }).catch(() => {
        showToast('复制失败，请在弹窗中手动复制', 'error');
      });
    });
  }

  function escapeHTML(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  // ── Settings Modal ──────────────────────────────────────────────
  async function openSettingsModal() {
    dom.llmSettingsModal.classList.add('active');
    // Load search config
    try {
      const sc = await apiCall('/api/config/search');
      dom.searchStatus.innerHTML = sc.has_bing_api
        ? `<span style="color:var(--green);">●</span> Bing API 已配置 (${sc.source}) — ${sc.bing_key_preview}`
        : '<span style="color:var(--yellow);">○</span> Bing API 未配置 — 使用网页抓取（质量较低）';
      dom.searchStatus.className = 'llm-status ' + (sc.has_bing_api ? 'active' : 'inactive');
    } catch (e) {
      dom.searchStatus.innerHTML = '<span style="color:var(--text-muted);">搜索源状态未知</span>';
    }
    // Load LLM config
    try {
      const cfg = await apiCall('/api/config/llm');
      dom.llmStatus.innerHTML = cfg.has_key
        ? `<span style="color:var(--green);">●</span> 已配置 (${cfg.source}) — ${cfg.key_preview} @ ${cfg.model}`
        : '<span style="color:var(--text-muted);">○</span> 未配置 — 使用启发式提取';
      dom.llmStatus.className = 'llm-status ' + (cfg.has_key ? 'active' : 'inactive');
      if (!dom.llmApiKey.value) {
        dom.llmApiBase.value = cfg.api_base || '';
        dom.llmModel.value = cfg.model || '';
      }
      dom.btnLlmSettings.classList.toggle('unconfigured', !cfg.has_key && !dom.bingApiKey.value);
    } catch (e) {
      dom.llmStatus.innerHTML = '<span style="color:var(--red);">⚠️ 无法获取配置</span>';
      dom.llmStatus.className = 'llm-status inactive';
    }
  }

  function closeSettingsModal() {
    dom.llmSettingsModal.classList.remove('active');
  }

  async function handleBingSave(key) {
    try {
      await apiCall('/api/config/search', {
        method: 'POST',
        body: JSON.stringify({ bing_api_key: key }),
      });
      dom.searchStatus.innerHTML = '<span style="color:var(--green);">●</span> Bing API 已保存';
      dom.searchStatus.className = 'llm-status active';
      showToast('Bing API Key 已保存 🔍', 'success');
    } catch (err) {
      showToast(`保存失败: ${err.message}`, 'error');
    }
  }

  async function handleLlmSave(e) {
    e.preventDefault();
    const apiKey = dom.llmApiKey.value.trim();
    if (!apiKey) {
      showToast('请输入 API Key', 'error');
      return;
    }

    dom.llmStatus.innerHTML = '<span style="color:var(--yellow);">⏳ 正在验证...</span>';
    dom.llmStatus.className = 'llm-status inactive';

    try {
      const resp = await apiCall('/api/config/llm', {
        method: 'POST',
        body: JSON.stringify({
          api_key: apiKey,
          api_base: dom.llmApiBase.value.trim(),
          model: dom.llmModel.value.trim(),
        }),
      });

      if (resp.available) {
        dom.llmStatus.innerHTML = '<span style="color:var(--green);">✅ 验证成功！LLM 已就绪</span>';
        dom.llmStatus.className = 'llm-status active';
        dom.btnLlmSettings.classList.remove('unconfigured');
        showToast('LLM 配置保存成功 🧠', 'success');
        fetchHealth(); // Refresh status bar
      } else {
        dom.llmStatus.innerHTML = '<span style="color:var(--yellow);">⚠️ 配置已保存但验证失败，请检查 Key 和网络</span>';
        dom.llmStatus.className = 'llm-status inactive';
        showToast('配置已保存但验证未通过', 'error');
      }
    } catch (err) {
      dom.llmStatus.innerHTML = `<span style="color:var(--red);">❌ 保存失败: ${err.message}</span>`;
      dom.llmStatus.className = 'llm-status inactive';
    }
  }

  // ── Toast Notifications ─────────────────────────────────────────
  function showToast(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    dom.toastContainer.appendChild(toast);

    setTimeout(() => {
      toast.classList.add('removing');
      toast.addEventListener('animationend', () => toast.remove());
    }, 3000);
  }

  // ── Utilities ───────────────────────────────────────────────────
  function debounce(fn, delay) {
    let timer;
    return function (...args) {
      clearTimeout(timer);
      timer = setTimeout(() => fn.apply(this, args), delay);
    };
  }

  // ── Start ───────────────────────────────────────────────────────
  init();
})();
