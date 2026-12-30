/* 番茄小说 Antigravity 状态与快捷入口面板（原生 JS，无外部依赖） */
(() => {
  'use strict';

  const sidecar = window.sidecar || null;
  const $ = (id) => document.getElementById(id);

  const QUICK_ACTIONS = [
    {
      label: '查看榜单目录',
      title: '查看番茄榜单目录',
      prompt: '先调用 fanqie 的 catalog 查看可用榜单，再查女频阅读榜前 10 本，并报告实际条数与分页状态。',
    },
    {
      label: '搜索书籍',
      title: '搜索番茄小说',
      prompt: '用 fanqie MCP 搜索《斗破苍穹》前 10 条结果，列出书名、作者和书号。',
    },
    {
      label: '查详情与书评',
      title: '查询书籍详情与书评',
      prompt: '用 fanqie MCP 查书号 7297316760233970688 的详情、点评人数、书评条数和热门书评前 5 条。',
    },
    {
      label: '查看本地书架',
      title: '查看本地书架',
      prompt: '用 fanqie MCP 列出本地书架里的书，告诉我数量和最近加入的作品。',
    },
    {
      label: '导出榜单 CSV',
      title: '导出番茄榜单',
      prompt: '用 fanqie MCP 查女频阅读榜前 2 页并准备快照，然后导出为 CSV（不要覆盖已有文件）。',
    },
    {
      label: '查看后台任务',
      title: '查看后台下载任务',
      prompt: '用 fanqie MCP 的 download_job(action="list") 查看当前后台下载任务状态，并告诉我是否有运行中或失败的任务。',
    },
  ];

  const JOB_LABELS = {
    queued: '排队中',
    running: '下载中',
    cancelling: '取消中',
    succeeded: '已完成',
    partial: '部分完成',
    cancelled: '已取消',
    failed: '失败',
    interrupted: '已中断',
    unknown: '未知',
  };

  const OFFLINE_LABELS = {
    none: '未离线',
    queued: '排队中',
    saving: '保存中',
    ready: '已离线',
    failed: '离线失败',
    stale: '需更新',
  };

  let loading = false;
  let toastTimer = null;

  function esc(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function toast(message, kind = '') {
    const el = $('toast');
    if (!el) return;
    el.textContent = message;
    el.className = 'toast show' + (kind ? ' ' + kind : '');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = 'toast'; }, 2600);
  }

  function formatBytes(value) {
    const n = Number(value);
    if (!Number.isFinite(n) || n < 0) return '--';
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
    return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  }

  function formatTime(value) {
    if (value === null || value === undefined || value === '') return '--';
    let ms;
    if (typeof value === 'number') {
      ms = value < 1e12 ? value * 1000 : value;
    } else if (/^\d+$/.test(String(value))) {
      const num = Number(value);
      ms = num < 1e12 ? num * 1000 : num;
    } else {
      ms = Date.parse(String(value));
    }
    if (!Number.isFinite(ms)) return String(value);
    const d = new Date(ms);
    const pad = (x) => String(x).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  }

  function setPill(id, text, kind) {
    const el = $(id);
    if (!el) return;
    el.textContent = text;
    el.className = 'pill ' + (kind || 'neutral');
  }

  function jobStatusClass(status) {
    if (status === 'succeeded') return 'ok';
    if (status === 'partial') return 'warn';
    if (status === 'running' || status === 'queued' || status === 'cancelling') return 'info';
    if (status === 'failed' || status === 'interrupted') return 'bad';
    return 'neutral';
  }

  function offlineClass(status) {
    if (status === 'ready') return 'ok';
    if (status === 'failed') return 'bad';
    if (status === 'queued' || status === 'saving' || status === 'stale') return 'warn';
    return 'neutral';
  }

  function renderQuickActions() {
    const grid = $('quick-grid');
    if (!grid) return;
    grid.innerHTML = QUICK_ACTIONS.map((action, index) => (
      `<button type="button" class="quick-btn" data-quick-index="${index}">${esc(action.label)}</button>`
    )).join('');
  }

  function renderStatus(data) {
    const plugin = data.plugin || {};
    const mcp = data.mcp || {};
    const web = data.web || {};
    const paths = data.paths || {};

    if (mcp.configured) {
      setPill('pill-mcp', `MCP 已配置 · ${plugin.toolCount ?? 0} 工具`, 'ok');
    } else {
      setPill('pill-mcp', 'MCP 未配置', 'bad');
    }
    if (web.running) {
      setPill('pill-web', `Web 运行中${web.version ? ' v' + web.version : ''}`, 'ok');
    } else {
      setPill('pill-web', 'Web 未启动 (8766)', 'neutral');
    }
    if (plugin.skillPresent) {
      setPill('pill-skill', 'Skill 已就绪', 'ok');
    } else {
      setPill('pill-skill', 'Skill 缺失', 'bad');
    }

    $('plugin-version').textContent = plugin.pluginVersion || '--';
    $('mcp-version').textContent = plugin.mcpVersion || '--';
    $('tool-count').textContent = String(plugin.toolCount ?? '--');
    $('server-name').textContent = mcp.serverName || 'fanqie';

    const tools = Array.isArray(plugin.tools) ? plugin.tools : [];
    $('tool-chips').innerHTML = tools.map((tool) => (
      `<span class="tool-chip" title="${esc(tool.label || tool.name)}">${esc(tool.name)}</span>`
    )).join('');

    const pathRows = [
      ['书架目录', 'bookshelf'],
      ['下载 TXT 目录', 'downloads'],
      ['后台任务状态', 'jobs'],
      ['导出目录', 'exports'],
      ['匿名设备缓存', 'deviceCache'],
      ['插件数据根目录', 'pluginData'],
      ['插件安装目录', 'pluginRoot'],
    ];
    $('data-init-state').textContent = data.dataInitialized ? 'MCP 数据目录已初始化' : '等待首次 MCP 写入';
    $('path-list').innerHTML = pathRows.map(([label, key]) => {
      const info = paths[key] || {};
      const exists = Boolean(info.exists);
      return `
        <div class="path-row">
          <div class="path-label">
            <span>${esc(label)}</span>
            <span class="badge ${exists ? 'ok' : 'neutral'}">${exists ? '已创建' : '未创建'}</span>
          </div>
          <div class="path-value">
            <code class="path-text" title="${esc(info.path || '')}">${esc(info.display || info.path || '--')}</code>
            <button type="button" class="copy-btn" data-copy="${esc(info.path || '')}">复制</button>
          </div>
        </div>`;
    }).join('');

    const shelf = data.bookshelf || {};
    const shelfBooks = Array.isArray(shelf.books) ? shelf.books : [];
    $('bookshelf-summary').textContent = `共 ${shelf.count || 0} 本` +
      (shelf.offlineReady ? ` · 已离线 ${shelf.offlineReady} 本` : '');
    if (!shelfBooks.length) {
      $('bookshelf-list').innerHTML = '<div class="empty">本地书架为空。可在对话中让 Agent 调用 local_bookshelf(action="add", book_id="...") 添加。</div>';
    } else {
      $('bookshelf-list').innerHTML = shelfBooks.map((book) => {
        const offline = book.offline_status || 'none';
        const meta = [book.author, book.category, book.book_id].filter(Boolean).map(esc).join(' · ');
        const badges = [];
        if (book.score !== null && book.score !== undefined) badges.push(`评分 ${esc(book.score)}`);
        if (book.word_count_text) badges.push(esc(book.word_count_text));
        if (book.offline_file) badges.push(esc(book.offline_file));
        if (book.offline_chapters) badges.push(`${esc(book.offline_chapters)} 章`);
        if (book.offline_bytes) badges.push(formatBytes(book.offline_bytes));
        return `
          <div class="item">
            <div class="item-main">
              <div class="item-title">${esc(book.title || '未命名')}</div>
              <div class="item-meta">${meta}</div>
              ${badges.length ? `<div class="item-meta">${badges.join(' · ')}</div>` : ''}
              ${book.offline_error ? `<div class="item-error">${esc(book.offline_error)}</div>` : ''}
            </div>
            <div class="item-side">
              <span class="badge ${offlineClass(offline)}">${esc(OFFLINE_LABELS[offline] || offline)}</span>
              <button type="button" class="mini-btn" data-book-detail="${esc(book.book_id)}">查详情</button>
            </div>
          </div>`;
      }).join('');
    }

    const jobs = data.jobs || {};
    const jobCounts = jobs.counts || {};
    const jobList = Array.isArray(jobs.jobs) ? jobs.jobs : [];
    $('jobs-summary').textContent = `共 ${jobCounts.total || 0} 个任务`;
    const statDefs = [
      ['running', '运行中'],
      ['queued', '排队'],
      ['succeeded', '成功'],
      ['partial', '部分'],
      ['failed', '失败'],
      ['cancelled', '取消'],
      ['interrupted', '中断'],
    ];
    $('job-stats').innerHTML = statDefs.map(([key, label]) => (
      `<span class="stat-chip ${key}${jobCounts[key] ? ' active' : ''}">${label} ${jobCounts[key] || 0}</span>`
    )).join('');

    if (!jobList.length) {
      $('jobs-list').innerHTML = '<div class="empty">暂无 MCP 后台下载任务（download_job）。</div>';
    } else {
      $('jobs-list').innerHTML = jobList.map((job) => {
        const status = job.status || 'unknown';
        const progress = job.progress;
        const hasProgress = progress && Number(progress.total) > 0;
        const percent = hasProgress
          ? Math.max(0, Math.min(100, Math.round((Number(progress.processed || 0) / Number(progress.total)) * 100)))
          : 0;
        const resultBits = [];
        if (job.result?.filename) resultBits.push(esc(job.result.filename));
        if (job.result?.bytes) resultBits.push(formatBytes(job.result.bytes));
        if (job.result?.chapters) resultBits.push(`${esc(job.result.chapters)} 章`);
        if (job.result?.missing) resultBits.push(`缺失 ${esc(job.result.missing)}`);
        return `
          <div class="item">
            <div class="item-main">
              <div class="item-title">
                <span class="badge ${jobStatusClass(status)}">${esc(JOB_LABELS[status] || status)}</span>
                <span>书号 ${esc(job.book_id || '--')}</span>
              </div>
              <div class="item-meta">任务 ${esc(job.job_id || '--')} · 创建 ${esc(formatTime(job.created_at))}${job.finished_at ? ' · 结束 ' + esc(formatTime(job.finished_at)) : ''}</div>
              ${hasProgress ? `
                <div class="progress-wrap">
                  <div class="progress-track"><div class="progress-bar" style="width:${percent}%"></div></div>
                  <span class="progress-text">${esc(progress.processed)}/${esc(progress.total)} 章</span>
                </div>` : ''}
              ${resultBits.length ? `<div class="item-meta">${resultBits.join(' · ')}</div>` : ''}
              ${job.error?.message ? `<div class="item-error">${esc(job.error.message)}${job.error.code ? ' (' + esc(job.error.code) + ')' : ''}</div>` : ''}
            </div>
            <div class="item-side">
              <button type="button" class="mini-btn" data-job-id="${esc(job.job_id || '')}">查任务</button>
            </div>
          </div>`;
      }).join('');
    }

    const downloads = data.downloads || {};
    const downloadFiles = Array.isArray(downloads.files) ? downloads.files : [];
    $('downloads-summary').textContent = `${downloads.count || 0} 个 TXT` +
      (downloads.totalBytes ? ` · ${formatBytes(downloads.totalBytes)}` : '');
    if (!downloadFiles.length) {
      $('downloads-list').innerHTML = '<div class="empty">下载目录暂无 TXT 文件。</div>';
    } else {
      $('downloads-list').innerHTML = downloadFiles.map((file) => `
        <div class="file-row">
          <span class="file-name" title="${esc(file.filename)}">${esc(file.filename)}</span>
          <span class="muted">${formatBytes(file.bytes)} · ${esc(formatTime(file.mtime))}</span>
        </div>`).join('');
    }

    $('last-updated').textContent = `更新于 ${formatTime(data.generatedAt)}`;
  }

  async function loadStatus() {
    if (loading) return;
    loading = true;
    const refreshBtn = $('btn-refresh');
    if (refreshBtn) refreshBtn.disabled = true;
    try {
      const fetcher = sidecar && typeof sidecar.fetch === 'function'
        ? sidecar.fetch.bind(sidecar)
        : (url, opts) => fetch(url, opts);
      const res = await fetcher('/api/status', { method: 'GET' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      renderStatus(data);
    } catch (err) {
      toast(`刷新状态失败：${err && err.message ? err.message : err}`, 'error');
      $('last-updated').textContent = '刷新失败';
    } finally {
      loading = false;
      if (refreshBtn) refreshBtn.disabled = false;
    }
  }

  async function sendPrompt(text, title) {
    const clean = String(text || '').trim();
    if (!clean) return;
    if (!sidecar || !sidecar.agent) {
      toast('请在 Antigravity 面板中打开', 'error');
      return;
    }
    try {
      if (sidecar.conversationId) {
        await sidecar.agent.sendMessage(clean);
        toast('已发送到当前对话', 'ok');
      } else {
        await sidecar.agent.startConversation(clean, title || '番茄小说');
        toast('已在新对话发起', 'ok');
      }
    } catch (err) {
      toast(`发送失败：${err && err.message ? err.message : err}`, 'error');
    }
  }

  async function copyText(text) {
    if (!text) return false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch {
      // Fall through to execCommand fallback.
    }
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch {
      return false;
    }
  }

  function openWeb() {
    const url = 'http://127.0.0.1:8766/';
    if (sidecar && sidecar.ui && typeof sidecar.ui.openExternal === 'function') {
      sidecar.ui.openExternal(url);
      return;
    }
    window.open(url, '_blank', 'noopener,noreferrer');
  }

  function bindEvents() {
    $('btn-refresh').addEventListener('click', loadStatus);
    $('btn-open-web').addEventListener('click', openWeb);

    $('quick-grid').addEventListener('click', (event) => {
      const btn = event.target.closest('[data-quick-index]');
      if (!btn) return;
      const action = QUICK_ACTIONS[Number(btn.dataset.quickIndex)];
      if (action) sendPrompt(action.prompt, action.title);
    });

    $('prompt-form').addEventListener('submit', (event) => {
      event.preventDefault();
      const input = $('prompt-input');
      const text = input.value;
      if (!text.trim()) return;
      sendPrompt(text, '番茄小说');
      input.value = '';
    });

    $('path-list').addEventListener('click', async (event) => {
      const btn = event.target.closest('[data-copy]');
      if (!btn) return;
      const ok = await copyText(btn.dataset.copy);
      toast(ok ? '已复制完整路径' : '复制失败', ok ? 'ok' : 'error');
    });

    $('bookshelf-list').addEventListener('click', (event) => {
      const btn = event.target.closest('[data-book-detail]');
      if (!btn) return;
      const bookId = btn.dataset.bookDetail;
      if (!bookId) return;
      sendPrompt(
        `用 fanqie MCP 查书号 ${bookId} 的详情、点评人数和书评条数，并给出热门书评前 5 条。`,
        '查询番茄书籍详情'
      );
    });

    $('jobs-list').addEventListener('click', (event) => {
      const btn = event.target.closest('[data-job-id]');
      if (!btn) return;
      const jobId = btn.dataset.jobId;
      if (!jobId) return;
      sendPrompt(
        `用 fanqie MCP 的 download_job(action="get", job_id="${jobId}") 查看任务状态并汇报进度或错误。`,
        '查询后台下载任务'
      );
    });

    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) loadStatus();
    });
  }

  function init() {
    renderQuickActions();
    bindEvents();
    loadStatus();
    setInterval(() => {
      if (!document.hidden) loadStatus();
    }, 10000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
