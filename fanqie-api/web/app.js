(() => {
  'use strict';

  // -------------------------------------------------------------------------
  // 基础状态与常量
  // -------------------------------------------------------------------------
  const FALLBACK_META = {
    app_ranks: [],
    tab_types: [
      { label: '推荐', value:2 }, { label: '小说', value:25 }, { label: '经典', value:11 },
      { label: '知识', value:12 }, { label: '听书', value:5 }, { label: '看剧', value:8 },
      { label: '视频', value:16 }, { label: '短篇', value:103 }, { label: '漫画', value:9 },
      { label: '新书', value:31 }, { label: '商城', value:15 },
    ],
    app_sorts: [
      { label: '综合', value:0 }, { label: '热门', value:24 },
      { label: '最新', value:76 }, { label: '评分', value:12 },
    ],
    app_statuses: [
      { label: '全部', value:'' }, { label: '已完结', value:0 },
      { label: '连载中', value:1 }, { label: '今日更新', value:3 },
    ],
    app_words: [
      { label: '全部字数', value:'' }, { label: '100 万字以下', value:1 },
      { label: '100 万–300 万', value:2 }, { label: '300 万以上', value:3 },
    ],
    web_sorts: [
      { label: '最热', value:0 }, { label: '最新', value:1 }, { label: '字数', value:2 },
    ],
  };
  const CAT_LABELS = ['主分类', '主题', '角色', '情节', '全部'];
  const GROUP_META = {
    male: { title: '男频榜单', desc: '推荐、完本、追更、黑马、巅峰、阅读、口碑等' },
    female: { title: '女频榜单', desc: '推荐、完本、追更、黑马、巅峰、阅读、口碑等' },
    pub: { title: '出版物榜单', desc: '出版物推荐、阅读、名著、收藏、新书、典藏、影视、高分、飙升' },
    gift: { title: '礼物榜', desc: '男频 / 女频礼物榜与礼物·书籍榜' },
    audio_male: { title: '听书榜（男频）', desc: '同一 cell 的音频算法：推荐、热播、高分、完本、听书' },
    audio_female: { title: '听书榜（女频）', desc: '同一 cell 的音频算法：推荐、热播、高分、完本、听书' },
    knowledge: { title: '知识榜', desc: '知识类：推荐、高分、阅读、飙升、收藏、热搜、新书' },
    classic: { title: '经典榜', desc: '经典类：推荐、阅读、名著、影视、高分、新书' },
    special: { title: '特色榜', desc: '抖音榜等其它已验证的 cell 榜单' },
    category: { title: '分类子榜', desc: '新书(108)/完本(116)/推荐(135)：需配合主分类，默认取穿越(37)' },
  };
  const SQUARE_TABS = [
    { tab_type: 40, title: '综合' },
    { tab_type: 41, title: '书荒' },
    { tab_type: 42, title: '讨论' },
    { tab_type: 43, title: '创作' },
  ];
  const FORUM_SQUARE_TABS = [
    { tab_type: 1, name: '全部圈子' },
    { tab_type: 3, name: '最近浏览' },
    { tab_type: 2, name: '我订阅的' },
  ];
  const FORUM_FEED_TABS = [
    { tab: 'recommend', label: '推荐', tab_type: 54 },
    { tab: 'creation', label: '创作', tab_type: 50 },
    { tab: 'author', label: '作者下场', tab_type: 51 },
  ];
  const FORUM_FEED_SORTS = [
    { sort: 'common', label: '综合', selected_items: 'recommend_common' },
    { sort: 'hot', label: '最热', selected_items: 'recommend_hot' },
    { sort: 'new', label: '最新', selected_items: 'recommend_create_time' },
  ];

  const ICONS = {
    download: '<path d="M12 3v12m0 0 4-4m-4 4-4-4M5 19h14"/>',
    refresh: '<path d="M20 11a8 8 0 1 0 2 5.3M20 4v7h-7"/>',
    arrowLeft: '<path d="M19 12H5m0 0 6-6m-6 6 6 6"/>',
    arrowDown: '<path d="M12 5v14m0 0 6-6m-6 6-6-6"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21.5v-16ZM4 19a2 2 0 0 1 2-2h14"/>',
    sparkles: '<path d="m12 3 1.7 4.8L18.5 9.5l-4.8 1.7L12 16l-1.7-4.8L5.5 9.5l4.8-1.7L12 3Zm6 10 .9 2.6 2.6.9-2.6.9L18 20l-.9-2.6-2.6-.9 2.6-.9L18 13ZM5 15l.7 2.3L8 18l-2.3.7L5 21l-.7-2.3L2 18l2.3-.7L5 15Z"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8.3v.2"/>',
    alert: '<path d="M12 3 2.8 20h18.4L12 3Z"/><path d="M12 9v5m0 3v.2"/>',
    folder: '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4.2-4.2"/>',
    chevron: '<path d="m6 9 6 6 6-6"/>',
    bookmark: '<path d="M6.5 4h11a1 1 0 0 1 1 1v15.2l-6.5-4.2-6.5 4.2V5a1 1 0 0 1 1-1Z"/>',
  };

  function createModalState() {
    return {
      book: null,
      seq: 0,
      detail: null,
      detailLoading: false,
      detailError: null,
      comments: [],
      commentsSort: 'smart',
      commentsStats: null,
      commentsLoading: false,
      commentsLoadingMore: false,
      commentsError: null,
      commentsHasMore: false,
      commentsCursor: '',
      commentsLoaded: false,
      fromShelf: false,
      shelfEntry: null,
      initialSection: '',
    };
  }

  const state = {
    view: 'app-ranks',
    meta: null,
    metaPromise: null,
    metaLoading: false,
    metaError: null,
    books: new Map(),
    app: {
      source: 'complete', key: 'complete_recommend', section: 'novel',
      subCell: '月榜', categoryId: null, extFilter: '', result: null, loading: false, error: null,
      loadingMore: false, seq: 0, zeroStreak: 0,
    },
    web: {
      gender: 'male', rankType: 'reading', categories: [],
      category: '', catsLoading: false, catsError: null, catsSeq: 0,
      result: null, loading: false, error: null, loadingMore: false, seq: 0,
    },
    cats: {
      gender: 'male', label: '主分类', rows: [], selectedId: null,
      selectedName: '', search: '', source: 'app', sort: '0',
      status: '', wordNumber: '', webSort: 'hot',
      result: null, books: [], loadingCats: false, loadingBooks: false,
      loadingMore: false, errorCats: null, error: null, seqCats: 0, seq: 0,
      hasMore: false, nextOffset: null, pageIndex: 0,
    },
    appcat: {
      tabs: [], tab: null, selectedTab: null, dimensions: [],
      loadingTabs: false, errorTabs: null, selected: null,
      result: null, books: [], loadingBooks: false, loadingMore: false,
      hasMore: false, nextOffset: null, errorBooks: null, seqTabs: 0, seq: 0,
    },
    rec: {
      source: 'home', tabType: '2', bookId: '7297316760233970688', result: null,
      loading: false, loadingMore: false, error: null, seq: 0,
    },
    search: {
      query: '', tabType: '3', mode: 'books', result: null,
      selectedItems: '', searchSourceId: '', clickedContent: '',
      loading: false, error: null, seq: 0,
    },
    author: { id: '', name: '', result: null, loading: false, error: null, seq: 0 },
    topics: {
      action: 'rank', topicId: null, rank: null, detail: null, posts: null,
      postsLoading: false, loading: false, error: null, seq: 0,
    },
    square: {
      tabType: 40, tabTitle: '综合', tabs: [], result: null,
      posts: [], topics: [], groups: [], modules: [],
      loading: false, error: null, seq: 0, loaded: false,
      hasMore: false, nextOffset: null,
    },
    forum: {
      action: 'square', squareTab: 1, squareData: null, squareLoading: false,
      squareError: null, squareSeq: 0, cell: null, cellForums: [],
      cellLoading: false, cellError: null, cellSeq: 0,
      bookId: '', forumId: '', desc: null, detail: null, descLoading: false,
      descError: null, feedTab: 'recommend', feedSort: 'common',
      feed: null, feedPosts: [], feedLoading: false, feedLoadingMore: false,
      feedError: null, feedHasMore: false, feedNextOffset: null, seq: 0,
      descSeq: 0,
    },
    downloads: {
      jobs: [], signature: '', pollTimer: null,
    },
    shelf: {
      books: [], ids: new Set(), jobs: [], loading: false, error: null,
      query: '', loaded: false, seq: 0, pollTimer: null, busy: new Set(),
    },
    modal: createModalState(),
  };

  const contentEl = document.getElementById('content');
  const modalRoot = document.getElementById('modal-root');
  const toastRoot = document.getElementById('toast-root');
  const downloadBadge = document.getElementById('nav-download-badge');
  const shelfBadge = document.getElementById('nav-shelf-badge');
  const siteHeader = document.getElementById('site-header');
  const commandPalette = document.getElementById('command-palette');
  const commandInput = document.getElementById('command-input');
  const commandResults = document.getElementById('command-results');
  const commandTrigger = document.getElementById('command-trigger');
  const backToTop = document.getElementById('back-to-top');
  const themeToggle = document.getElementById('theme-toggle');
  const navMore = document.getElementById('nav-more');
  const navMoreTrigger = document.getElementById('nav-more-trigger');
  const navMoreMenu = document.getElementById('nav-more-menu');
  const headerSearchForm = document.getElementById('header-search-form');
  const headerSearchInput = document.getElementById('header-search-input');
  const connectionStatus = document.getElementById('connection-status');
  const navConnectionStatus = document.getElementById('nav-connection-status');
  const navScrim = document.getElementById('nav-scrim');
  const MORE_VIEWS = ['web-ranks', 'categories', 'author', 'search'];
  const VIEW_LINKS = [
    { view: 'app-ranks', label: '完整榜单', hint: '7.5.1.32 小说 11 榜（权威基线）' },
    { view: 'app-cats', label: '分类', hint: '7.5.1.32 新分类页（默认）' },
    { view: 'square', label: '广场', hint: '综合 / 书荒 / 讨论 / 创作' },
    { view: 'forum', label: '书圈', hint: '单本书书圈与书圈广场' },
    { view: 'recommend', label: '推荐流', hint: '首页、Tab、新书首秀与按书推荐' },
    { view: 'search', label: '搜索', hint: '搜索书名、作者与书评' },
    { view: 'author', label: '作者作品', hint: '按作者 ID 查看作品' },
    { view: 'topics', label: '书荒话题', hint: '旧书荒榜、话题与帖子' },
    { view: 'web-ranks', label: 'Web 榜单', hint: 'Web 阅读榜与新书榜（扩展）' },
    { view: 'categories', label: 'Web 分类', hint: 'Web 分类树（扩展）' },
    { view: 'bookshelf', label: '我的书架', hint: '本地快照与离线保存' },
    { view: 'downloads', label: '下载任务', hint: '离线 TXT 任务队列' },
  ];
  const VALID_VIEWS = VIEW_LINKS.map(item => item.view);
  let commandReturnFocus = null;
  let commandActiveIndex = 0;
  let modalSeqCounter = 0;
  let modalReturnFocus = null;
  let navReturnFocus = null;
  let connectionState = '';

  // -------------------------------------------------------------------------
  // 小工具
  // -------------------------------------------------------------------------
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch]));
  }

  function icon(name, extraClass = '') {
    return `<svg class="icon ${extraClass}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ''}</svg>`;
  }

  function safeCover(url) {
    if (!url) return '';
    try {
      const parsed = new URL(String(url), window.location.origin);
      if (parsed.protocol === 'http:' || parsed.protocol === 'https:') return parsed.href;
    } catch (err) {
      return '';
    }
    return '';
  }

  function displayScore(book) {
    const score = book && book.score != null ? String(book.score).trim() : '';
    return score && score !== '0' ? score : '';
  }

  function formatWord(book) {
    const text = book && book.word_count_text != null ? String(book.word_count_text).trim() : '';
    if (text && /[万字]/.test(text)) return text;
    const count = Number(book && book.word_count);
    if (Number.isFinite(count) && count > 0) {
      if (count >= 10000) {
        return (count / 10000).toFixed(1).replace(/\.0$/, '') + '万字';
      }
      return String(count) + '字';
    }
    return text || (count > 0 ? String(count) + '字' : '');
  }

  function formatRead(book) {
    const text = book && book.read_count_text != null ? String(book.read_count_text).trim() : '';
    if (text) return text;
    const count = Number(book && book.read_count);
    if (Number.isFinite(count) && count > 0) {
      if (count >= 10000) {
        return (count / 10000).toFixed(1).replace(/\.0$/, '') + '万人在读';
      }
      return String(count) + '人在读';
    }
    return '';
  }

  function formatReadStat(book) {
    return formatRead(book).replace(/(?:人在读|人读过)$/, '');
  }

  function formatTime(ts) {
    if (!ts) return '—';
    try {
      return new Date(ts * 1000).toLocaleString('zh-CN', {
        month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
      });
    } catch (err) {
      return '—';
    }
  }

  function formatCount(value) {
    if (value === null || value === undefined || value === '') return '';
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    return number.toLocaleString('zh-CN');
  }

  function formatDateTime(value) {
    if (!value) return '—';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    const pad = n => String(n).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function metaData() {
    return state.meta || FALLBACK_META;
  }

  function selectOptions(options, selected) {
    return (options || []).map(opt => {
      const selectedAttr = String(opt.value) === String(selected) ? ' selected' : '';
      return `<option value="${esc(opt.value)}"${selectedAttr}>${esc(opt.label)}</option>`;
    }).join('');
  }

  let customSelectSeq = 0;
  let pendingSelectFocusId = '';
  let pendingAppcatFocusKey = '';

  function closeCustomSelect(wrapper, focusTrigger = false) {
    if (!wrapper) return;
    wrapper.classList.remove('open', 'open-up');
    const trigger = wrapper.querySelector('.select-trigger');
    const menu = wrapper.querySelector('.select-menu');
    if (trigger) trigger.setAttribute('aria-expanded', 'false');
    if (menu) menu.hidden = true;
    if (focusTrigger && trigger && !trigger.disabled) trigger.focus();
  }

  function closeAllCustomSelects(except = null) {
    document.querySelectorAll('.custom-select.open').forEach(wrapper => {
      if (wrapper !== except) closeCustomSelect(wrapper);
    });
  }

  function buildCustomSelectMenu(wrapper) {
    const select = wrapper.querySelector('select');
    const menu = wrapper.querySelector('.select-menu');
    if (!select || !menu) return;
    menu.innerHTML = '';
    const options = Array.from(select.options);
    if (!options.length) {
      const empty = document.createElement('div');
      empty.className = 'select-empty';
      empty.textContent = '暂无可选项';
      menu.appendChild(empty);
      return;
    }
    const current = select.value;
    options.forEach(opt => {
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'select-option';
      item.setAttribute('role', 'option');
      item.dataset.value = opt.value;
      item.disabled = opt.disabled;
      const selected = opt.value === current;
      item.setAttribute('aria-selected', selected ? 'true' : 'false');
      const label = document.createElement('span');
      label.className = 'select-option-label';
      label.textContent = (opt.label || opt.textContent || '').trim() || '未命名选项';
      item.appendChild(label);
      if (selected) {
        const check = document.createElement('span');
        check.className = 'select-option-check';
        check.setAttribute('aria-hidden', 'true');
        check.innerHTML = icon('check');
        item.appendChild(check);
      }
      item.addEventListener('click', event => {
        event.preventDefault();
        event.stopPropagation();
        chooseCustomSelect(wrapper, opt.value);
      });
      menu.appendChild(item);
    });
  }

  function syncCustomSelectLabel(wrapper) {
    const select = wrapper.querySelector('select');
    const value = wrapper.querySelector('.select-value');
    if (!select || !value) return;
    const selected = select.options[select.selectedIndex];
    value.textContent = selected ? ((selected.label || selected.textContent || '').trim() || '—') : '—';
  }

  function chooseCustomSelect(wrapper, value) {
    const select = wrapper.querySelector('select');
    if (!select || select.disabled) return;
    select.value = value;
    syncCustomSelectLabel(wrapper);
    closeCustomSelect(wrapper, true);
    buildCustomSelectMenu(wrapper);
    select.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function openCustomSelect(wrapper, focusMode = 'selected') {
    const select = wrapper.querySelector('select');
    const trigger = wrapper.querySelector('.select-trigger');
    const menu = wrapper.querySelector('.select-menu');
    if (!select || !trigger || !menu || trigger.disabled) return;
    closeAllCustomSelects(wrapper);
    buildCustomSelectMenu(wrapper);
    menu.hidden = false;
    wrapper.classList.add('open');
    trigger.setAttribute('aria-expanded', 'true');
    const triggerRect = trigger.getBoundingClientRect();
    const menuHeight = menu.offsetHeight;
    const openUp = triggerRect.bottom + menuHeight + 12 > window.innerHeight
      && triggerRect.top - menuHeight - 12 > 0;
    wrapper.classList.toggle('open-up', openUp);
    const items = Array.from(menu.querySelectorAll('.select-option:not(:disabled)'));
    if (!items.length) return;
    let target = items.find(item => item.getAttribute('aria-selected') === 'true') || items[0];
    if (focusMode === 'first') target = items[0];
    if (focusMode === 'last') target = items[items.length - 1];
    target.focus({ preventScroll: true });
  }

  function enhanceSelects(root) {
    if (!root) return;
    root.querySelectorAll('select').forEach(select => {
      if (select.dataset.customSelect === 'true') return;
      if (select.closest('.custom-select')) return;
      const wrapper = document.createElement('div');
      wrapper.className = 'custom-select';
      wrapper.dataset.selectId = select.id || '';
      select.parentNode.insertBefore(wrapper, select);
      wrapper.appendChild(select);
      select.classList.add('custom-select-native');
      select.tabIndex = -1;
      select.setAttribute('aria-hidden', 'true');
      select.hidden = true;
      select.dataset.customSelect = 'true';

      const trigger = document.createElement('button');
      trigger.type = 'button';
      trigger.className = 'select-trigger';
      trigger.id = select.id ? `${select.id}-trigger` : `select-trigger-${++customSelectSeq}`;
      trigger.setAttribute('role', 'combobox');
      trigger.setAttribute('aria-haspopup', 'listbox');
      trigger.setAttribute('aria-expanded', 'false');

      const menu = document.createElement('div');
      menu.className = 'select-menu';
      menu.id = `${trigger.id}-menu`;
      menu.setAttribute('role', 'listbox');
      menu.hidden = true;
      trigger.setAttribute('aria-controls', menu.id);

      const label = select.closest('label');
      const labelSpan = label ? label.querySelector(':scope > span') : null;
      if (labelSpan) {
        if (!labelSpan.id) labelSpan.id = `${trigger.id}-label`;
        trigger.setAttribute('aria-labelledby', labelSpan.id);
      } else if (select.getAttribute('aria-label')) {
        trigger.setAttribute('aria-label', select.getAttribute('aria-label'));
      } else {
        trigger.setAttribute('aria-label', '选择');
      }
      if (label && !label.htmlFor) label.htmlFor = trigger.id;

      const value = document.createElement('span');
      value.className = 'select-value';
      trigger.appendChild(value);
      const chevron = document.createElement('span');
      chevron.className = 'select-chevron';
      chevron.setAttribute('aria-hidden', 'true');
      chevron.innerHTML = icon('chevron');
      trigger.appendChild(chevron);
      trigger.disabled = select.disabled;

      wrapper.appendChild(trigger);
      wrapper.appendChild(menu);
      syncCustomSelectLabel(wrapper);
      buildCustomSelectMenu(wrapper);

      trigger.addEventListener('click', event => {
        event.preventDefault();
        if (wrapper.classList.contains('open')) closeCustomSelect(wrapper);
        else openCustomSelect(wrapper);
      });

      wrapper.addEventListener('keydown', event => {
        const open = wrapper.classList.contains('open');
        const key = event.key;
        if (key === 'Escape' && open) {
          event.preventDefault();
          event.stopPropagation();
          closeCustomSelect(wrapper, true);
          return;
        }
        if (key === 'Tab' && open) {
          closeCustomSelect(wrapper);
          return;
        }
        if (!open) {
          if (event.target === trigger && (key === 'ArrowDown' || key === 'ArrowUp' || key === 'Enter' || key === ' ')) {
            event.preventDefault();
            openCustomSelect(wrapper, key === 'ArrowUp' ? 'last' : 'selected');
          }
          return;
        }
        if (event.target.classList.contains('select-option')) {
          const items = Array.from(menu.querySelectorAll('.select-option:not(:disabled)'));
          const index = items.indexOf(event.target);
          if (key === 'ArrowDown') {
            event.preventDefault();
            items[(index + 1) % items.length]?.focus();
          } else if (key === 'ArrowUp') {
            event.preventDefault();
            items[(index - 1 + items.length) % items.length]?.focus();
          } else if (key === 'Home') {
            event.preventDefault();
            items[0]?.focus();
          } else if (key === 'End') {
            event.preventDefault();
            items[items.length - 1]?.focus();
          } else if (key === 'Enter' || key === ' ') {
            event.preventDefault();
            event.target.click();
          }
        }
      });
    });
  }

  function errorNotice(message, action, label = '重试') {
    const retry = action
      ? `<button type="button" class="btn btn-sm" data-action="${esc(action)}">${icon('refresh')} ${esc(label)}</button>`
      : '';
    return `<div class="notice error"><span class="notice-icon">${icon('alert')}</span><span class="notice-text"><strong>请求失败</strong>${esc(message || '未知错误')}</span>${retry}</div>`;
  }

  function infoNotice(message, action = '', label = '重新加载') {
    const button = action
      ? `<button type="button" class="btn btn-sm ghost" data-action="${esc(action)}">${icon('refresh')} ${esc(label)}</button>`
      : '';
    return `<div class="notice info"><span class="notice-icon">${icon('info')}</span><span class="notice-text">${esc(message)}</span>${button}</div>`;
  }

  function skeletonGrid(count = 10) {
    return `<div class="book-grid skeleton-grid" aria-label="加载中">${Array.from({ length: count }).map(() => `
      <div class="skeleton-card">
        <div class="skeleton-cover"></div>
        <div class="skeleton-lines">
          <div class="skeleton-line wide"></div>
          <div class="skeleton-line"></div>
          <div class="skeleton-line short"></div>
          <div class="skeleton-line"></div>
        </div>
      </div>`).join('')}</div>`;
  }

  function emptyState(title, desc, action = '', label = '') {
    return `<div class="empty-state"><span class="empty-icon">${icon('book')}</span><strong>${esc(title)}</strong>${desc ? `<p>${esc(desc)}</p>` : ''}${action ? `<button type="button" class="btn primary" data-action="${esc(action)}">${esc(label)}</button>` : ''}</div>`;
  }

  function uniqueBooks(a, b) {
    const seen = new Set();
    const merged = [];
    [...(a || []), ...(b || [])].forEach(book => {
      const id = book && book.book_id != null ? String(book.book_id) : '';
      if (!id || seen.has(id)) return;
      seen.add(id);
      merged.push(book);
    });
    return merged;
  }

  function cacheBooksDeep(node, seen) {
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node)) {
      node.forEach(item => cacheBooksDeep(item, seen));
      return;
    }
    if (node.book_id && (node.title || node.book_name || node.bookName)) {
      state.books.set(String(node.book_id), node);
      return;
    }
    if (seen && seen.has(node)) return;
    if (seen) seen.add(node);
    Object.values(node).forEach(value => {
      if (value && typeof value === 'object') cacheBooksDeep(value, seen);
    });
  }

  function cachePayload(payload) {
    cacheBooksDeep(payload, new Set());
  }

  function getBook(bookId) {
    return state.books.get(String(bookId)) || null;
  }

  // -------------------------------------------------------------------------
  // 本地书架状态
  // -------------------------------------------------------------------------
  function shelfEntryFor(bookId) {
    const id = String(bookId || '');
    return state.shelf.books.find(item => String(item.book_id) === id) || null;
  }

  function isOnShelf(bookId) {
    return state.shelf.ids.has(String(bookId || ''));
  }

  function updateShelfBadges() {
    const count = state.shelf.ids.size;
    if (shelfBadge) {
      shelfBadge.textContent = count > 99 ? '99+' : String(count);
      shelfBadge.classList.toggle('show', count > 0);
    }
  }

  function syncBookmarkButtons() {
    document.querySelectorAll('[data-action="toggle-shelf"][data-book-id]').forEach(btn => {
      const saved = isOnShelf(btn.dataset.bookId);
      btn.classList.toggle('active', saved);
      btn.setAttribute('aria-pressed', saved ? 'true' : 'false');
      const label = btn.querySelector('.shelf-toggle-text');
      if (label) label.textContent = saved ? '已在书架' : '加入书架';
      const title = saved ? '已在书架 · 点击移出' : '加入书架并保存本地快照';
      btn.setAttribute('title', title);
      btn.setAttribute('aria-label', title);
    });
  }

  function mergeShelfEntry(entry) {
    if (!entry || !entry.book_id) return;
    const id = String(entry.book_id);
    const index = state.shelf.books.findIndex(item => String(item.book_id) === id);
    if (index >= 0) state.shelf.books.splice(index, 1, entry);
    else state.shelf.books.unshift(entry);
    state.shelf.ids.add(id);
    state.shelf.loaded = true;
    updateShelfBadges();
    syncBookmarkButtons();
  }

  async function loadShelf(force = false) {
    const shelf = state.shelf;
    if (shelf.loading) return;
    if (shelf.loaded && !force) return;
    shelf.loading = true;
    const showInitialLoading = state.view === 'bookshelf' && !shelf.loaded;
    if (showInitialLoading) render();
    try {
      const data = await apiGet('/api/bookshelf');
      shelf.books = Array.isArray(data.books) ? data.books : [];
      shelf.ids = new Set(shelf.books.map(item => String(item.book_id)));
      shelf.loaded = true;
      shelf.error = null;
      const pending = shelf.books.some(item => ['queued', 'saving'].includes((item.offline || {}).status));
      if (pending) {
        try {
          const downloads = await apiGet('/api/downloads');
          shelf.jobs = Array.isArray(downloads.jobs) ? downloads.jobs : [];
        } catch (err) {
          shelf.jobs = [];
        }
      } else {
        shelf.jobs = [];
      }
    } catch (err) {
      shelf.error = err.message || String(err);
    } finally {
      shelf.loading = false;
      updateShelfBadges();
      syncBookmarkButtons();
      if (state.view === 'bookshelf') render();
      if (state.modal.book && modalRoot.classList.contains('open')) {
        const current = shelfEntryFor(state.modal.book.book_id);
        if (current) state.modal.shelfEntry = current;
        renderModal();
      }
    }
    clearTimeout(shelf.pollTimer);
    const stillPending = shelf.books.some(item => ['queued', 'saving'].includes((item.offline || {}).status));
    if (stillPending) {
      shelf.pollTimer = setTimeout(() => {
        if (state.view === 'bookshelf') loadShelf(true);
      }, 1400);
    }
  }

  function offlinePercent(entry) {
    const offline = (entry && entry.offline) || {};
    if (offline.status === 'ready') return 100;
    const job = state.shelf.jobs.find(item => String(item.id) === String(offline.job_id));
    if (!job) return 0;
    const item = (job.items || []).find(x => String(x.book_id) === String(entry.book_id));
    if (item && Number.isFinite(Number(item.fraction))) return Math.round(Number(item.fraction) * 100);
    return Number(job.progress) || 0;
  }

  function previousOfflineSuccess(entry) {
    const offline = (entry && entry.offline) || {};
    return offline.last_success && offline.last_success.file ? offline.last_success : null;
  }

  function offlineFileAvailable(entry) {
    const offline = (entry && entry.offline) || { status: 'none' };
    if (offline.status === 'stale') return false;
    return offline.status === 'ready' || !!previousOfflineSuccess(entry);
  }

  function offlineLabel(entry) {
    const offline = (entry && entry.offline) || { status: 'none' };
    const previous = previousOfflineSuccess(entry);
    if (offline.status === 'ready') return '离线全文已保存';
    if (offline.status === 'failed') return previous ? '本次重存失败 · 旧 TXT 可用' : '离线保存失败';
    if (offline.status === 'stale') return '离线文件已丢失';
    if (offline.status === 'queued' || offline.status === 'saving') {
      const pct = offlinePercent(entry);
      const prefix = pct > 0 ? `正在保存全文 ${pct}%` : '正在排队保存全文…';
      return previous ? `${prefix} · 旧 TXT 可用` : prefix;
    }
    return '仅元数据快照';
  }

  function syncHeaderSearchPlaceholder() {
    if (!headerSearchInput) return;
    headerSearchInput.placeholder = window.innerWidth <= 400
      ? '搜索'
      : window.innerWidth <= 960
        ? '搜索书名、作者'
        : '搜索书名、作者或关键词';
  }

  function setConnectionState(ok) {
    const next = ok ? 'online' : 'offline';
    if (connectionState === next) return;
    connectionState = next;
    const statuses = [connectionStatus, navConnectionStatus].filter(Boolean);
    if (!statuses.length) return;
    statuses.forEach(status => {
      status.classList.toggle('offline', !ok);
      const text = status.querySelector('span:last-child');
      if (text) text.textContent = ok ? '本地服务已连接' : '本地服务未连接';
      status.title = ok
        ? `本地后端服务 ${location.host} 已连接`
        : `无法连接本地后端服务 ${location.host}`;
    });
  }

  async function apiGet(path, params) {
    const url = new URL(path, window.location.origin);
    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value === undefined || value === null || value === '') return;
        url.searchParams.set(key, String(value));
      });
    }
    let response;
    try {
      response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      setConnectionState(true);
    } catch (err) {
      setConnectionState(false);
      throw new Error('本地服务连接失败：' + err.message);
    }
    let data = null;
    try {
      data = await response.json();
    } catch (err) {
      data = null;
    }
    if (!response.ok) {
      throw new Error((data && data.error) || `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  async function apiPost(path, body) {
    return apiSend(path, 'POST', body);
  }

  async function apiDelete(path) {
    return apiSend(path, 'DELETE', null);
  }

  async function apiSend(path, method, body) {
    let response;
    try {
      response = await fetch(path, {
        method,
        headers: body ? { 'Content-Type': 'application/json', Accept: 'application/json' }
          : { Accept: 'application/json' },
        body: body ? JSON.stringify(body || {}) : undefined,
      });
      setConnectionState(true);
    } catch (err) {
      setConnectionState(false);
      throw new Error('本地服务连接失败：' + err.message);
    }
    let data = null;
    try {
      data = await response.json();
    } catch (err) {
      data = null;
    }
    if (!response.ok) {
      throw new Error((data && data.error) || `请求失败（HTTP ${response.status}）`);
    }
    return data;
  }

  function toast(message, kind = 'info') {
    const el = document.createElement('div');
    el.className = `toast ${kind}`;
    el.textContent = message;
    toastRoot.appendChild(el);
    setTimeout(() => {
      el.classList.add('out');
      setTimeout(() => el.remove(), 250);
    }, 3600);
  }

  // -------------------------------------------------------------------------
  // 路由与命令面板
  // -------------------------------------------------------------------------
  function getViewFromHash() {
    const raw = String(location.hash || '').replace(/^#\/?/, '').split(/[?&]/)[0];
    return VALID_VIEWS.includes(raw) ? raw : '';
  }

  function syncViewHash(view, replace = false) {
    const target = `#/${view}`;
    if (location.hash === target) return;
    if (replace) history.replaceState(null, '', target);
    else history.pushState(null, '', target);
  }

  function handleRouteChange() {
    const view = getViewFromHash() || 'app-ranks';
    if (view === state.view) return;
    enterView(view, { fromHistory: true, focus: false }).catch(err => {
      console.error(err);
      toast(err.message || '切换页面失败', 'error');
    });
  }

  function commandItems(query) {
    const q = String(query || '').trim();
    const needle = q.toLowerCase();
    const viewMatches = [];
    VIEW_LINKS.forEach(item => {
      if (!needle || item.label.toLowerCase().includes(needle) || item.hint.toLowerCase().includes(needle) || item.view.includes(needle)) {
        viewMatches.push({ kind: 'view', ...item });
      }
    });
    if (!q) return viewMatches;
    const searchItem = {
      kind: 'search',
      label: `搜索“${q}”`,
      hint: '直接查找书名、作者或相关书评',
      query: q,
    };
    const exactView = viewMatches.some(item => item.label.toLowerCase() === needle || item.label.toLowerCase().startsWith(needle));
    return exactView ? [...viewMatches, searchItem] : [searchItem, ...viewMatches];
  }

  function commandResultHtml(item, index) {
    const active = index === commandActiveIndex;
    const copy = `<span class="command-result-copy"><strong>${esc(item.label)}</strong><small>${esc(item.hint)}</small></span>`;
    const kind = `<span class="command-result-kind">${item.kind === 'search' ? '搜索' : '页面'}</span>`;
    const attrs = item.kind === 'search'
      ? `data-action="command-search" data-query="${esc(item.query)}"`
      : `data-action="command-view" data-command-view="${esc(item.view)}"`;
    return `<button type="button" id="command-result-${index}" class="command-result${active ? ' active' : ''}" role="option" aria-selected="${active}" ${attrs}>${copy}${kind}</button>`;
  }

  function syncCommandActiveDescendant() {
    if (!commandInput) return;
    const active = commandResults ? commandResults.querySelector('.command-result.active') : null;
    if (active) commandInput.setAttribute('aria-activedescendant', active.id);
    else commandInput.removeAttribute('aria-activedescendant');
  }

  function renderCommandResults(query) {
    if (!commandResults) return;
    const items = commandItems(query);
    if (!items.length) {
      commandResults.innerHTML = '<div class="command-empty">没有匹配的页面。</div>';
      syncCommandActiveDescendant();
      return;
    }
    commandActiveIndex = Math.min(commandActiveIndex, items.length - 1);
    commandResults.innerHTML = items.map(commandResultHtml).join('');
    syncCommandActiveDescendant();
  }

  function moveCommandActive(delta) {
    if (!commandResults) return;
    const items = [...commandResults.querySelectorAll('.command-result')];
    if (!items.length) return;
    commandActiveIndex = (commandActiveIndex + delta + items.length) % items.length;
    items.forEach((el, index) => {
      const active = index === commandActiveIndex;
      el.classList.toggle('active', active);
      el.setAttribute('aria-selected', String(active));
    });
    syncCommandActiveDescendant();
    items[commandActiveIndex].scrollIntoView({ block: 'nearest' });
  }

  function submitCommand() {
    if (!commandResults) return;
    const items = [...commandResults.querySelectorAll('.command-result')];
    if (!items.length) return;
    const active = items[commandActiveIndex] || items[0];
    active.click();
  }

  function openCommandPalette() {
    if (!commandPalette) return;
    if (modalRoot && modalRoot.classList.contains('open')) return;
    closeMobileNav();
    closeAllCustomSelects();
    commandReturnFocus = document.activeElement;
    commandActiveIndex = 0;
    if (commandInput) commandInput.value = '';
    renderCommandResults('');
    commandPalette.classList.add('open');
    commandPalette.setAttribute('aria-hidden', 'false');
    if (commandTrigger) commandTrigger.setAttribute('aria-expanded', 'true');
    if (commandInput) commandInput.setAttribute('aria-expanded', 'true');
    document.body.classList.add('command-open');
    if (commandInput) commandInput.focus({ preventScroll: true });
    requestAnimationFrame(() => {
      if (commandInput) commandInput.focus({ preventScroll: true });
    });
  }

  function closeCommandPalette(restoreFocus = true) {
    if (!commandPalette || !commandPalette.classList.contains('open')) return;
    commandPalette.classList.remove('open');
    commandPalette.setAttribute('aria-hidden', 'true');
    if (commandTrigger) commandTrigger.setAttribute('aria-expanded', 'false');
    if (commandInput) {
      commandInput.setAttribute('aria-expanded', 'false');
      commandInput.removeAttribute('aria-activedescendant');
    }
    document.body.classList.remove('command-open');
    if (restoreFocus && commandReturnFocus && document.contains(commandReturnFocus)) {
      commandReturnFocus.focus({ preventScroll: true });
    }
    commandReturnFocus = null;
  }

  function handleCommandKeydown(event) {
    if (!commandPalette || !commandPalette.classList.contains('open')) return;
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      moveCommandActive(1);
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      moveCommandActive(-1);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      submitCommand();
    } else if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      closeCommandPalette();
    } else if (event.key === 'Tab') {
      const focusables = [...commandPalette.querySelectorAll('input, button')]
        .filter(el => !el.disabled && el.offsetParent !== null);
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  }

  async function commandSearch(query) {
    const q = String(query || '').trim();
    if (!q) {
      if (commandInput) commandInput.focus();
      return;
    }
    closeCommandPalette(false);
    state.search.query = q;
    await enterView('search');
    await runSearch('books');
  }

  // -------------------------------------------------------------------------
  // 卡片 / 通用渲染
  // -------------------------------------------------------------------------
  function coverHue(title) {
    const palette = [16, 30, 44, 68, 96, 142, 178, 208, 224, 350];
    let hash = 0;
    const text = String(title || '书');
    for (let i = 0; i < text.length; i++) hash = (hash * 31 + text.charCodeAt(i)) >>> 0;
    return palette[hash % palette.length];
  }

  function firstChar(value, fallback = '书') {
    return Array.from(String(value || '').trim())[0] || fallback;
  }

  function coverPlaceholderHtml(book) {
    const title = String(book.title || '书').trim();
    const initial = firstChar(title, '书');
    return `<span class="cover-ph"><span class="cover-initial">${esc(initial)}</span></span>`;
  }

  function coverHtml(book, showRank = true) {
    const cover = safeCover(book.cover);
    const rankNum = Number(book.rank);
    const rankTier = rankNum >= 1 && rankNum <= 3 ? ` rank-${rankNum}` : '';
    const hasRank = showRank && book.rank != null && book.rank !== '';
    const rank = hasRank
      ? `<span class="rank-badge${rankTier}">#${esc(book.rank)}</span>` : '';
    const media = cover
      ? `<img class="cover-img" src="${esc(cover)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-cover-title="${esc(book.title || '书')}" data-cover-author="${esc(book.author || '')}">`
      : coverPlaceholderHtml(book);
    return `<div class="cover-wrap${hasRank ? ' has-rank' : ''}" style="--cover-hue:${coverHue(book.title)}">
      ${media}
      ${rank}
    </div>`;
  }

  function bookCard(book) {
    const id = esc(String(book.book_id || ''));
    const title = esc(book.title || '未命名');
    const author = esc(book.author || '未知作者');
    const category = esc(book.category || '');
    const status = esc(book.status || '');
    const score = displayScore(book);
    const word = formatWord(book);
    const read = esc(formatRead(book));
    const desc = String(book.abstract || book.sub_abstract || '').replace(/\s+/g, ' ').trim();
    const saved = isOnShelf(id);
    const shelfTitle = saved ? '已在书架 · 点击移出' : '加入书架并保存本地快照';
    return `<article class="book-card has-actions" data-book-id="${id}">
      <button type="button" class="book-main" data-action="open-book" data-book-id="${id}" aria-label="查看《${title}》详情与下载">
        ${coverHtml(book)}
        <div class="book-body">
          <div class="book-title">${title}</div>
          <div class="book-author">作者：${author}</div>
          <div class="book-tags">
            ${category ? `<span class="tag">${category}</span>` : ''}
            ${status ? `<span class="tag tag-status">${status}</span>` : ''}
          </div>
          <div class="book-meta">
            ${score ? `<span class="meta-score">★ ${esc(score)}</span>` : ''}
            ${word ? `<span>${esc(word)}</span>` : ''}
            ${read ? `<span class="meta-read">${read}</span>` : ''}
          </div>
          ${desc ? `<p class="book-desc">${esc(desc)}</p>` : ''}
        </div>
      </button>
      <div class="card-actions">
        <button type="button" class="card-fav${saved ? ' active' : ''}" data-action="toggle-shelf" data-book-id="${id}" aria-pressed="${saved}" title="${shelfTitle}" aria-label="${shelfTitle}">${icon('bookmark')}</button>
        <button type="button" class="card-dl" data-action="download-book" data-book-id="${id}" title="下载" aria-label="下载">${icon('download')}</button>
      </div>
    </article>`;
  }

  function bookGrid(books) {
    if (!books || !books.length) {
      return `<div class="empty-inline">暂无可展示的书籍</div>`;
    }
    return `<div class="book-grid">${books.map(bookCard).join('')}</div>`;
  }

  function pageHead(kicker, title, subtitle, actions = '', note = '') {
    const longTitle = String(title || '').length > 14;
    const side = actions
      ? `<div class="page-head-side">
          <div class="head-actions">${actions}</div>
        </div>`
      : '';
    return `<header class="page-head">
      <div class="page-head-copy">
        <h1${longTitle ? ' class="long"' : ''}>${esc(title)}</h1>
        ${subtitle ? `<p class="subtitle">${esc(subtitle)}</p>` : ''}
        ${note ? `<details class="page-note"><summary>数据说明</summary><div class="page-note-body">${esc(note).replace(/\n/g, '<br>')}</div></details>` : ''}
      </div>
      ${side}
    </header>`;
  }

  function setPageTitle(section) {
    document.title = `${section} · 番茄书库`;
  }

  // -------------------------------------------------------------------------
  // App 榜单
  // -------------------------------------------------------------------------
  async function ensureMeta() {
    if (state.meta) return state.meta;
    if (!state.metaPromise) {
      state.metaError = null;
      state.metaPromise = apiGet('/api/meta').then(data => {
        state.meta = data;
        return data;
      }).catch(err => {
        state.metaError = err.message;
        state.metaPromise = null;
        throw err;
      });
    }
    return state.metaPromise;
  }

  function authorGrid(authors) {
    if (!authors || !authors.length) return '<div class="empty-inline">暂无可展示的作者</div>';
    return `<div class="book-grid">${authors.map(a => {
      const rawName = String(a.author_name || '未命名作者');
      const name = esc(rawName);
      const avatar = safeCover(a.avatar_url);
      const media = avatar
        ? `<img class="cover-img" src="${esc(avatar)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-cover-title="${esc(rawName)}" data-cover-author="">`
        : `<span class="cover-ph">${esc(firstChar(rawName, '作'))}</span>`;
      return `<article class="book-card author-card" title="AuthorId ${esc(a.author_id || '')}">
        <button type="button" class="book-main" data-action="open-author" data-author-id="${esc(a.author_id || '')}" data-author-name="${name}" aria-label="查看作者 ${name} 的作品">
          <div class="cover-wrap">${media}${a.rank != null ? `<span class="rank-badge">#${esc(a.rank)}</span>` : ''}</div>
          <div class="book-body">
            <div class="book-title">${name}</div>
            <div class="book-tags">${(a.tags || []).map(t => `<span class="tag">${esc(t)}</span>`).join('')}</div>
            <div class="book-meta">${a.representative_book ? `<span>代表作：${esc(a.representative_book)}</span>` : ''}</div>
          </div>
        </button>
      </article>`;
    }).join('')}</div>`;
  }

  function topicGrid(topics) {
    if (!topics || !topics.length) return '<div class="empty-inline">暂无可展示的话题</div>';
    return `<div class="book-grid">${topics.map(t => `<article class="book-card topic-card" title="话题 ${esc(t.topic_id || '')}">
      <button type="button" class="book-main" data-action="open-topic" data-topic-id="${esc(t.topic_id || '')}" aria-label="查看话题 ${esc(t.title || '')}">
        <div class="cover-wrap"><span class="cover-ph">${esc(firstChar(t.title, '话'))}</span>${t.rank != null ? `<span class="rank-badge">#${esc(t.rank)}</span>` : ''}</div>
        <div class="book-body">
          <div class="book-title">${esc(t.title || '')}</div>
          <div class="book-tags"><span class="tag">评论 ${esc(t.comment_count == null ? '—' : t.comment_count)}</span><span class="tag">带书 ${esc(t.with_book_count == null ? '—' : t.with_book_count)}</span></div>
          <div class="book-meta"><span>访问 ${esc(t.visit_count == null ? '—' : t.visit_count)}</span></div>
        </div>
      </button>
    </article>`).join('')}</div>`;
  }

  function isProvenanceNotice(text) {
    return /^这是 App 7\.5\.1\.32「完整榜单」/.test(String(text || '').trim());
  }

  function completeRankNoteText() {
    const meta = state.meta || {};
    const sections = meta.complete_rank_sections || meta.app_complete_sections || [];
    const section = state.app.section || 'novel';
    const currentSection = sections.find(item => item.section === section) || sections[0];
    const tabs = (currentSection && currentSection.tabs && currentSection.tabs.length)
      ? currentSection.tabs
      : (meta.complete_ranks || []).filter(item => item.section === section);
    const sectionText = sections.map(item => `${item.label} ${item.count} 项`).join('、');
    const params = tabs.map(item => {
      const tag = item.kind === 'authors' ? '作者' : item.kind === 'topics' ? '话题' : (item.nested ? '多子榜' : `algo_type=${item.algo_type}`);
      return `${item.label}（${tag}）`;
    }).join('、');
    return `App 7.5.1.32「完整榜单」App 对齐层：${sectionText}（cell 7098235271900037133）；当前网络小说基线是小说 11 项（唯一权威小说榜），出版 7 项仅保留为兼容/扩展；作者榜/书荒榜按原类型展示作者与话题。旧 65 榜保留为“扩展研究榜”，两层互不混淆。当前频道「${currentSection ? currentSection.label : ''}」榜单：${params}。`;
  }

  function completePickerHtml() {
    const meta = state.meta || {};
    const sections = meta.complete_rank_sections || meta.app_complete_sections || [];
    const allComplete = meta.complete_ranks || [];
    const extCount = (meta.app_ranks && meta.app_ranks.length) || 65;
    const section = state.app.section || 'novel';
    const currentSection = sections.find(item => item.section === section) || sections[0];
    const tabs = (currentSection && currentSection.tabs && currentSection.tabs.length)
      ? currentSection.tabs
      : allComplete.filter(item => item.section === section);
    const activeRank = tabs.find(item => item.key === state.app.key) || tabs[0];
    const subCells = activeRank && activeRank.nested
      ? (activeRank.sub_cells || meta.complete_peak_sub_cells || [])
      : [];
    const subRow = subCells.length
      ? `<div class="filter-row"><span class="filter-row-label">巅峰子榜</span><div class="filter-row-body"><div class="rank-chips">${subCells.map(name => `<button type="button" class="rank-chip${state.app.subCell === name ? ' active' : ''}" data-action="pick-peak-subcell" data-sub-cell="${esc(name)}"><span>${esc(name)}</span></button>`).join('')}</div></div></div>`
      : '';
    return `<section class="rank-bar" aria-label="榜单筛选">
      <div class="rank-layer-bar">
        <div class="rank-layer-switch" role="group" aria-label="榜单数据源切换">
          <button type="button" class="rank-layer-btn${state.app.source === 'complete' ? ' active' : ''}" data-action="switch-rank-layer" data-source="complete" title="App 完整榜单（小说 11 + 出版 7）">完整榜单</button>
          <button type="button" class="rank-layer-btn${state.app.source === 'app' ? ' active' : ''}" data-action="switch-rank-layer" data-source="app" title="扩展研究榜（旧 ${extCount} 榜）">扩展研究榜</button>
        </div>
      </div>
      <div class="filter-row">
        <span class="filter-row-label">频道</span>
        <div class="filter-row-body">
          <div class="rank-chips">${sections.map(item => `<button type="button" class="rank-chip${section === item.section ? ' active' : ''}" data-action="pick-complete-section" data-section="${esc(item.section)}" aria-pressed="${section === item.section}" title="${esc(item.label)} · ${esc(item.count)} 项"><span>${esc(item.label)}</span></button>`).join('')}</div>
        </div>
      </div>
      <div class="filter-row">
        <span class="filter-row-label">${esc(section === 'novel' ? '小说榜' : '出版榜')}</span>
        <div class="filter-row-body">
          <div class="rank-chips">${tabs.map(item => {
            const metaTag = item.kind === 'authors' ? '作者' : item.kind === 'topics' ? '话题' : (item.nested ? '多子榜' : `algo ${item.algo_type}`);
            return `<button type="button" class="rank-chip${item.key === state.app.key ? ' active' : ''}" data-action="pick-app-rank" data-key="${esc(item.key)}" aria-pressed="${item.key === state.app.key}" title="${esc(item.label)} · ${esc(metaTag)}"><span>${esc(item.label)}</span></button>`;
          }).join('')}</div>
        </div>
      </div>
      ${subRow}
    </section>`;
  }

  function extRankGroupsHtml(filterText = '') {
    const ranks = state.meta && state.meta.app_ranks ? state.meta.app_ranks : [];
    const q = String(filterText || '').trim().toLowerCase();
    const groups = ['male', 'female', 'pub', 'gift', 'audio_male', 'audio_female',
      'knowledge', 'classic', 'special', 'category'].map(group => {
      const meta = GROUP_META[group] || { title: group, desc: '' };
      const items = ranks.filter(item => {
        if (item.group !== group) return false;
        if (!q) return true;
        return String(item.label || '').toLowerCase().includes(q)
          || String(item.key || '').toLowerCase().includes(q)
          || String(meta.title || '').toLowerCase().includes(q)
          || String(meta.desc || '').toLowerCase().includes(q);
      });
      if (!items.length) return '';
      return `<div class="rank-group">
        <div class="rank-group-head" title="${esc(meta.desc)}"><strong>${esc(meta.title)}</strong></div>
        <div class="rank-chips">${items.map(item => {
          const active = item.key === state.app.key ? ' active' : '';
          const hint = group === 'gift' ? 'gift' : `algo ${item.algo_type}`;
          return `<button type="button" class="rank-chip${active}" data-action="pick-app-rank" data-key="${esc(item.key)}" title="${esc(item.label)} · ${esc(hint)}"><span>${esc(item.label)}</span></button>`;
        }).join('')}</div>
      </div>`;
    }).filter(Boolean).join('');
    return groups || `<div class="empty-inline">没有匹配“${esc(filterText)}”的榜单</div>`;
  }

  function rankPickerHtml() {
    const ranks = state.meta && state.meta.app_ranks ? state.meta.app_ranks : [];
    return `<section class="rank-bar" aria-label="扩展研究榜筛选">
      <div class="rank-layer-bar">
        <div class="rank-layer-switch" role="group" aria-label="榜单数据源切换">
          <button type="button" class="rank-layer-btn" data-action="switch-rank-layer" data-source="complete" title="App 完整榜单（小说 11 + 出版 7）">完整榜单</button>
          <button type="button" class="rank-layer-btn active" data-action="switch-rank-layer" data-source="app" title="扩展研究榜（旧 ${ranks.length} 榜）">扩展研究榜</button>
        </div>
        <div class="rank-ext-search">
          <input id="rank-ext-filter" type="search" value="${esc(state.app.extFilter || '')}" placeholder="筛选榜单" autocomplete="off" aria-label="筛选扩展榜单">
        </div>
      </div>
      <div class="rank-ext-groups" id="rank-ext-groups">${extRankGroupsHtml(state.app.extFilter)}</div>
    </section>`;
  }

  function appResultHtml() {
    if (state.app.loading && !state.app.result) return skeletonGrid(9);
    if (state.app.error && !state.app.result) {
      return errorNotice(state.app.error, 'retry-app');
    }
    const result = state.app.result;
    if (!result) return skeletonGrid(9);
    const rank = result.rank || {};
    if (result.source === 'app_complete_rank') {
      const kind = result.kind || 'books';
      const books = result.books || [];
      const authors = result.authors || [];
      const topics = result.topics || [];
      const total = kind === 'authors' ? authors.length : kind === 'topics' ? topics.length : books.length;
      const unit = kind === 'authors' ? '位' : kind === 'topics' ? '条' : '本';
      const canLoad = kind === 'books' && !!result.has_more && result.next_offset != null;
      const moreButton = canLoad
        ? `<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-app-more" ${state.app.loadingMore ? 'disabled' : ''}>${state.app.loadingMore ? '加载中…' : '加载更多（下一页）'}</button></div>`
        : '';
      const subCells = kind === 'books' ? (result.sub_cells || []) : [];
      const subControl = subCells.length
        ? `<div class="rank-subrow"><span class="muted small">巅峰子榜</span><div class="rank-chips">${subCells.map(cell => `<button type="button" class="rank-chip${cell.name === result.sub_cell ? ' active' : ''}" data-action="pick-peak-subcell" data-sub-cell="${esc(cell.name)}"><span>${esc(cell.name)}</span><small>${cell.count == null ? '—' : esc(cell.count) + ' 本'}</small></button>`).join('')}</div></div>`
        : '';
      const body = kind === 'authors' ? authorGrid(authors)
        : kind === 'topics' ? topicGrid(topics) : bookGrid(books);
      return `<div class="result-heading">
          <div>
            <h2>${esc(rank.label || '榜单')}</h2>
          </div>
          <div class="result-tools">
            <div class="result-count"><strong>${total}</strong><span>${unit}</span></div>
            <button type="button" class="btn btn-sm ghost" data-action="refresh-app">${icon('refresh')} 刷新</button>
          </div>
        </div>
      ${result.warning && !isProvenanceNotice(result.warning) ? infoNotice(result.warning) : ''}
        ${state.app.error ? errorNotice(state.app.error, 'load-app-more', '重试加载更多') : ''}
        ${subControl}
        ${body}
        ${moreButton}`;
    }
    const books = result.books || [];
    const canLoad = result.source === 'app_gift_rank'
      ? !!result.has_more
      : (!!result.has_more && result.next_offset != null);
    const moreButton = canLoad
      ? `<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-app-more" ${state.app.loadingMore ? 'disabled' : ''}>${state.app.loadingMore ? '加载中…' : '加载更多（下一页）'}</button></div>`
      : '';
    const isCatRank = rank.group === 'category';
    const catSelect = isCatRank && state.meta && state.meta.app_rank_categories
      ? `<label class="inline-select"><span>子分类</span><select id="app-cat-select">${
          state.meta.app_rank_categories.map(c => `<option value="${esc(c.category_id)}" ${String(c.category_id) === String(state.app.categoryId || (result.category && result.category.category_id) || '') ? 'selected' : ''}>${esc(c.name)}</option>`).join('')
        }</select></label>`
      : '';
    const categoryNote = result.category ? ` · ${result.category.name}` : '';
    return `<div class="result-heading">
        <div>
          <h2>${esc(rank.label || '榜单')}${esc(categoryNote)}</h2>
          ${rank.description ? `<p class="muted">${esc(rank.description)}</p>` : ''}
        </div>
        <div class="result-tools">${catSelect}<div class="result-count"><strong>${books.length}</strong><span>本</span></div><button type="button" class="btn btn-sm ghost" data-action="refresh-app">${icon('refresh')} 刷新</button></div>
      </div>
      ${result.warning ? infoNotice(result.warning) : ''}
      ${state.app.error ? errorNotice(state.app.error, 'load-app-more', '重试加载更多') : ''}
      ${bookGrid(books)}
      ${moreButton}`;
  }

  function renderAppView() {
    setPageTitle(state.app.source === 'complete' ? '完整榜单' : '扩展研究榜');
    let body = '';
    if (state.metaError && !state.meta) {
      body = errorNotice(state.metaError, 'retry-app');
    } else if (!state.meta) {
      body = `<div class="panel"><div class="muted block-pad">正在读取榜单目录…</div></div>${skeletonGrid(9)}`;
    } else {
      const picker = state.app.source === 'complete' ? completePickerHtml() : rankPickerHtml();
      body = `${picker}<section class="result-section">${appResultHtml()}</section>`;
    }
    const completeLayer = state.app.source === 'complete';
    const title = completeLayer ? '完整榜单（小说 11）' : '扩展研究榜';
    const extCount = (state.meta && state.meta.app_ranks && state.meta.app_ranks.length) || 65;
    const subtitle = completeLayer ? '7.5.1.32 小说 11 榜（唯一权威小说榜）；出版 7 项为扩展。' : '旧版扩展榜单，可按分组筛选。';
    const provenanceWarning = state.app.result && isProvenanceNotice(state.app.result.warning)
      ? state.app.result.warning : '';
    const note = completeLayer
      ? `${completeRankNoteText()}${provenanceWarning ? `\n${provenanceWarning}` : ''}`
      : `旧 ${extCount} 榜（另一套 cell 与算法）作为扩展/对比研究层保留；默认回到 App 完整榜单（小说 11）。分类树在「分类」（7.5.1.32 新分类页），分类标签书单在「搜索」；广场四 tab 在「广场」，书圈在「书圈」。不同榜单按男频 / 女频 / 出版物 / 听书 / 出版 / 漫画 / 专题 / 分类子榜分组，key 保持原样不改名。`;
    return `${pageHead('', title, subtitle, '', note)}
      ${body}`;
  }

  async function activateAppView() {
    if (!state.meta) {
      if (state.metaLoading) { render(); return; }
      state.metaLoading = true;
      state.metaError = null;
      render();
      try {
        await ensureMeta();
      } catch (err) {
        state.metaLoading = false;
        render();
        return;
      }
      state.metaLoading = false;
    }
    if (!state.app.result && !state.app.loading) {
      await loadAppRank(state.app.key);
    } else {
      render();
    }
  }

  async function loadAppRank(key, categoryId, bypassCache = false) {
    const seq = ++state.app.seq;
    state.app.key = key;
    state.app.categoryId = categoryId === undefined ? null : Number(categoryId);
    state.app.loading = true;
    state.app.loadingMore = false;
    state.app.zeroStreak = 0;
    state.app.error = null;
    state.app.result = null;
    if (state.app.source === 'complete') {
      const spec = ((state.meta && state.meta.complete_ranks) || []).find(item => item.key === key);
      if (spec) state.app.section = spec.section;
      if (!spec || !spec.nested) state.app.subCell = '月榜';
    }
    render();
    try {
      let data;
      if (state.app.source === 'complete') {
        const params = { rank: key, limit: 30 };
        if (state.app.key === 'complete_peak') params.subCell = state.app.subCell || '月榜';
        if (bypassCache) params.refresh = 1;
        data = await apiGet('/api/ranks/complete', params);
      } else {
        const params = { rank: key, limit: 30, pageIndex: 0 };
        if (bypassCache) params.refresh = 1;
        if (state.app.categoryId !== null) params.categoryId = state.app.categoryId;
        data = await apiGet('/api/ranks/app', params);
      }
      if (seq !== state.app.seq) return;
      cachePayload(data);
      if (state.app.source === 'app') {
        state.app.categoryId = data.category_id === undefined ? 0 : Number(data.category_id);
      }
      state.app.result = data;
      state.app.loading = false;
    } catch (err) {
      if (seq !== state.app.seq) return;
      state.app.loading = false;
      state.app.error = err.message;
    }
    render();
  }

  async function loadMoreApp() {
    const result = state.app.result;
    if (!result || !result.has_more || state.app.loadingMore) return;
    if (result.source === 'app_complete_rank') {
      if ((result.kind || 'books') !== 'books') return;
      const oldBooks = result.books || [];
      const oldIds = new Set(oldBooks.map(book => String(book.book_id)));
      const offset = Number(result.next_offset);
      if (!Number.isFinite(offset) || offset <= 0) {
        state.app.result = { ...result, has_more: false };
        render();
        return;
      }
      const params = { rank: state.app.key, offset, limit: 30 };
      if (result.session_id) params.sessionId = result.session_id;
      if (state.app.key === 'complete_peak') params.subCell = state.app.subCell || '月榜';
      const seq = ++state.app.seq;
      state.app.loadingMore = true;
      state.app.error = null;
      render();
      try {
        const data = await apiGet('/api/ranks/complete', params);
        if (seq !== state.app.seq) return;
        cachePayload(data);
        const incoming = data.books || [];
        const newBooks = incoming.filter(book => !oldIds.has(String(book.book_id)));
        const advanced = data.next_offset != null && Number(data.next_offset) > offset;
        state.app.result = {
          ...data,
          books: uniqueBooks(oldBooks, incoming),
          has_more: !!data.has_more && advanced,
          next_offset: data.next_offset != null ? data.next_offset : result.next_offset,
          session_id: data.session_id || result.session_id,
        };
        state.app.loadingMore = false;
      } catch (err) {
        if (seq !== state.app.seq) return;
        state.app.loadingMore = false;
        state.app.error = err.message;
      }
      render();
      return;
    }
    const isGift = result.source === 'app_gift_rank';
    const oldBooks = result.books || [];
    const oldIds = new Set(oldBooks.map(book => String(book.book_id)));
    const params = { rank: state.app.key, limit: 30 };
    let offset = 0;
    if (isGift) {
      params.pageIndex = (result.page_index != null ? Number(result.page_index) : 0) + 1;
    } else {
      offset = Number(result.next_offset);
      if (!Number.isFinite(offset) || offset <= 0) {
        state.app.result = { ...result, has_more: false };
        render();
        return;
      }
      params.offset = offset;
      params.clientReqType = 2;
      if (state.app.categoryId !== null && result.source !== 'app_gift_rank') {
        params.categoryId = state.app.categoryId;
      }
      if (result.session_id) params.sessionId = result.session_id;
    }
    const seq = ++state.app.seq;
    state.app.loadingMore = true;
    state.app.error = null;
    render();
    try {
      const data = await apiGet('/api/ranks/app', params);
      if (seq !== state.app.seq) return;
      cachePayload(data);
      const incoming = data.books || [];
      const newBooks = incoming.filter(book => !oldIds.has(String(book.book_id)));
      let hasMore;
      if (isGift) {
        hasMore = !!data.has_more && newBooks.length > 0;
      } else {
        if (newBooks.length === 0) state.app.zeroStreak += 1;
        else state.app.zeroStreak = 0;
        const advanced = data.next_offset != null && Number(data.next_offset) > offset;
        hasMore = advanced && (newBooks.length > 0 || state.app.zeroStreak < 2);
      }
      state.app.result = {
        ...data,
        books: uniqueBooks(oldBooks, incoming),
        has_more: hasMore,
        next_offset: data.next_offset != null ? data.next_offset : result.next_offset,
        session_id: data.session_id || result.session_id,
      };
      state.app.loadingMore = false;
    } catch (err) {
      if (seq !== state.app.seq) return;
      state.app.loadingMore = false;
      state.app.error = err.message;
    }
    render();
  }

  // -------------------------------------------------------------------------
  // Web 榜单
  // -------------------------------------------------------------------------
  async function loadWebCategories() {
    const seq = ++state.web.catsSeq;
    const gender = state.web.gender;
    state.web.catsLoading = true;
    state.web.catsError = null;
    render();
    try {
      const data = await apiGet('/api/categories', { source: 'web', gender, label: '主分类' });
      if (seq !== state.web.catsSeq || gender !== state.web.gender) return;
      state.web.categories = data.categories || [];
      state.web.catsLoading = false;
      if (!state.web.categories.some(item => String(item.category_id) === String(state.web.category))) {
        state.web.category = state.web.categories.length
          ? String(state.web.categories[0].category_id) : '';
      }
      if (state.web.category) {
        await loadWebRank(true);
      } else {
        render();
      }
    } catch (err) {
      if (seq !== state.web.catsSeq || gender !== state.web.gender) return;
      state.web.catsLoading = false;
      state.web.catsError = err.message;
      render();
    }
  }

  async function loadWebRank(reset, bypassCache = false) {
    if (!state.web.category) { render(); return; }
    const seq = ++state.web.seq;
    if (reset) {
      state.web.loading = true;
      state.web.loadingMore = false;
      state.web.error = null;
      state.web.result = null;
    } else {
      if (state.web.loadingMore || !state.web.result || !state.web.result.has_more) return;
      state.web.loadingMore = true;
      state.web.error = null;
    }
    render();
    const params = {
      gender: state.web.gender,
      rankType: state.web.rankType,
      category: state.web.category,
      offset: reset ? 0 : (state.web.result && state.web.result.next_offset != null
        ? state.web.result.next_offset : 0),
      limit: 20,
    };
    if (bypassCache) params.refresh = 1;
    if (!reset && state.web.result && state.web.result.rank_version) {
      params.rankVersion = state.web.result.rank_version;
    }
    try {
      const data = await apiGet('/api/ranks/web', params);
      if (seq !== state.web.seq) return;
      cachePayload(data);
      if (!reset && state.web.result) {
        state.web.result = {
          ...state.web.result,
          ...data,
          books: uniqueBooks(state.web.result.books || [], data.books || []),
        };
      } else {
        state.web.result = data;
      }
      state.web.loading = false;
      state.web.loadingMore = false;
    } catch (err) {
      if (seq !== state.web.seq) return;
      state.web.loading = false;
      state.web.loadingMore = false;
      state.web.error = err.message;
    }
    render();
  }

  async function changeWebGender(gender) {
    if (gender === state.web.gender) return;
    state.web.catsSeq++;
    state.web.seq++;
    state.web.gender = gender;
    state.web.categories = [];
    state.web.category = '';
    state.web.result = null;
    state.web.error = null;
    state.web.errorCats = null;
    state.web.catsLoading = false;
    state.web.loading = false;
    state.web.loadingMore = false;
    render();
    await loadWebCategories();
  }

  async function changeWebType(rankType) {
    if (rankType === state.web.rankType) return;
    state.web.rankType = rankType;
    await loadWebRank(true);
  }

  function renderWebView() {
    setPageTitle('Web 榜单');
    const web = state.web;
    const genderLabel = web.gender === 'male' ? '男频' : '女频';
    const typeLabel = web.rankType === 'reading' ? '阅读榜' : '新书榜';
    const categoryOptions = web.categories.length
      ? web.categories.map(item => {
          const sel = String(item.category_id) === String(web.category) ? ' selected' : '';
          return `<option value="${esc(item.category_id)}"${sel}>${esc(item.name)}</option>`;
        }).join('')
      : '<option value="">加载中…</option>';
    const controls = `<section class="panel filter-panel">
      <div class="filter-group">
        <span class="filter-label">频道</span>
        <div class="segmented">
          <button type="button" class="${web.gender === 'male' ? 'active' : ''}" data-action="set-web-gender" data-gender="male">男频</button>
          <button type="button" class="${web.gender === 'female' ? 'active' : ''}" data-action="set-web-gender" data-gender="female">女频</button>
        </div>
      </div>
      <div class="filter-group">
        <span class="filter-label">榜单类型</span>
        <div class="segmented">
          <button type="button" class="${web.rankType === 'reading' ? 'active' : ''}" data-action="set-web-ranktype" data-type="reading">阅读榜</button>
          <button type="button" class="${web.rankType === 'new' ? 'active' : ''}" data-action="set-web-ranktype" data-type="new">新书榜</button>
        </div>
      </div>
      <label class="filter-group grow">
        <span class="filter-label">主分类</span>
        <select id="web-category" ${web.categories.length ? '' : 'disabled'}>${categoryOptions}</select>
      </label>
      <button type="button" class="btn ghost align-end" data-action="refresh-web">${icon('refresh')} 刷新</button>
    </section>`;

    let resultHtml = '';
    if (web.catsLoading && !web.categories.length) {
      resultHtml += `<div class="panel"><div class="muted block-pad">正在读取男/女频主分类…</div></div>`;
    }
    if (web.catsError) {
      resultHtml += errorNotice('加载分类失败：' + web.catsError, 'retry-web-cats');
    }
    if (web.loading && !web.result) {
      resultHtml += skeletonGrid(10);
    } else if (web.error && !web.result) {
      resultHtml += errorNotice(web.error, 'retry-web');
    } else if (web.result) {
      const r = web.result;
      const cat = web.categories.find(item => String(item.category_id) === String(web.category));
      const books = r.books || [];
      const more = r.has_more
        ? `<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-web-more" ${web.loadingMore ? 'disabled' : ''}>${web.loadingMore ? '加载中…' : '加载更多（已加载 ' + books.length + ' / ' + (r.total != null ? r.total : '?') + '）'}</button></div>`
        : (books.length && r.total != null && books.length >= r.total
          ? `<div class="load-end">已加载全部 ${books.length} 本</div>` : '');
      resultHtml += `<div class="result-heading">
          <div>
            <h2>${esc(typeLabel)} · ${esc(cat ? cat.name : (r.resolved_category && r.resolved_category.name) || '分类')}</h2>
            <p class="muted">${esc(genderLabel)}${r.rank_name ? ' · ' + esc(r.rank_name) : ''}</p>
          </div>
          <div class="result-count"><strong>${r.total != null ? esc(r.total) : '—'}</strong><span>本总数</span></div>
        </div>
        ${web.error ? errorNotice(web.error, 'load-web-more', '重试加载更多') : ''}
        ${bookGrid(books)}
        ${more}`;
    } else if (!web.catsLoading && !web.catsError && !web.category) {
      resultHtml += `<div class="panel">${emptyState('还没有分类数据', '请先检查网络后刷新。')}</div>`;
    }

    const currentCat = web.categories.find(item => String(item.category_id) === String(web.category));
    const note = `男频 / 女频 × 阅读榜 / 新书榜，覆盖全部分类，支持继续翻页。${currentCat ? `\n当前主分类：${currentCat.name}（ID ${currentCat.category_id}）。` : ''}`;
    return `${pageHead('', 'Web 榜单', 'Web 男频 / 女频阅读榜与新书榜。', '', note)}
      ${controls}
      <div class="stage">${resultHtml}</div>`;
  }

  async function activateWebView() {
    if (!state.web.categories.length && !state.web.catsLoading) {
      await loadWebCategories();
    } else if (state.web.category && !state.web.result && !state.web.loading) {
      await loadWebRank(true);
    } else {
      render();
    }
  }

  // -------------------------------------------------------------------------
  // 分类书库
  // -------------------------------------------------------------------------
  function filteredCats() {
    const query = state.cats.search.trim().toLowerCase();
    if (!query) return state.cats.rows;
    return state.cats.rows.filter(cat =>
      String(cat.name || '').toLowerCase().includes(query) ||
      String(cat.category_id || '').includes(query) ||
      String(cat.label || '').toLowerCase().includes(query));
  }

  function categoryListHtml() {
    if (state.cats.loadingCats) {
      return `<div class="cat-list-loading"><div class="skeleton-line wide"></div><div class="skeleton-line"></div><div class="skeleton-line wide"></div><div class="skeleton-line"></div><div class="skeleton-line short"></div></div>`;
    }
    if (state.cats.errorCats) {
      return `<div class="inline-error">${esc(state.cats.errorCats)}<button type="button" class="btn btn-sm" data-action="retry-cat-tree">重试</button></div>`;
    }
    const rows = filteredCats();
    if (!rows.length) {
      return `<div class="muted block-pad">没有匹配的分类</div>`;
    }
    return rows.map(cat => {
      const id = String(cat.category_id);
      const active = id === String(state.cats.selectedId);
      return `<button type="button" class="category-item${active ? ' active' : ''}" data-action="select-category" data-id="${esc(id)}" data-name="${esc(cat.name || '')}" title="${esc(cat.label || '')} · ${esc(id)}">
        <span class="cat-name-wrap"><span class="cat-name">${esc(cat.name || '未命名')}</span></span>
        ${active ? icon('check') : ''}
      </button>`;
    }).join('');
  }

  function updateCatListOnly() {
    const list = document.getElementById('cat-list');
    if (list) list.innerHTML = categoryListHtml();
    const count = document.getElementById('cat-list-count');
    if (count) count.textContent = `${filteredCats().length} / ${state.cats.rows.length} 个分类`;
  }

  async function loadCatTree() {
    const seq = ++state.cats.seqCats;
    const gender = state.cats.gender;
    const label = state.cats.label === '全部' ? 'all' : state.cats.label;
    state.cats.loadingCats = true;
    state.cats.errorCats = null;
    render();
    try {
      const data = await apiGet('/api/categories', { source: 'web', gender, label });
      if (seq !== state.cats.seqCats || gender !== state.cats.gender) return;
      state.cats.rows = data.categories || [];
      state.cats.loadingCats = false;
      if (!state.cats.rows.some(cat => String(cat.category_id) === String(state.cats.selectedId))) {
        const first = state.cats.rows[0];
        state.cats.selectedId = first ? String(first.category_id) : null;
        state.cats.selectedName = first ? String(first.name || '') : '';
      }
      state.cats.result = null;
      state.cats.books = [];
      state.cats.hasMore = false;
      state.cats.nextOffset = null;
      state.cats.pageIndex = 0;
      state.cats.error = null;
      if (state.cats.selectedId) {
        await loadCatBooks(true);
      } else {
        render();
      }
    } catch (err) {
      if (seq !== state.cats.seqCats || gender !== state.cats.gender) return;
      state.cats.loadingCats = false;
      state.cats.errorCats = err.message;
      state.cats.rows = [];
      state.cats.selectedId = null;
      state.cats.selectedName = '';
      render();
    }
  }

  async function loadCatBooks(reset) {
    if (!state.cats.selectedId) return;
    if (!reset && (state.cats.loadingMore || !state.cats.result || !state.cats.hasMore)) return;
    const seq = ++state.cats.seq;
    const selectedId = String(state.cats.selectedId);
    const source = state.cats.source;
    if (reset) {
      state.cats.loadingBooks = true;
      state.cats.loadingMore = false;
      state.cats.error = null;
      state.cats.result = null;
      state.cats.books = [];
      state.cats.hasMore = false;
      state.cats.nextOffset = null;
      state.cats.pageIndex = 0;
    } else {
      state.cats.loadingMore = true;
      state.cats.error = null;
    }
    render();
    let params;
    if (source === 'app') {
      params = {
        source: 'app', category: selectedId, gender: state.cats.gender,
        offset: reset ? 0 : (state.cats.nextOffset != null ? state.cats.nextOffset : 0),
        limit: 20, sort: state.cats.sort, genreType: 0,
      };
      if (state.cats.status) params.status = state.cats.status;
      if (state.cats.wordNumber) params.wordNumber = state.cats.wordNumber;
    } else {
      params = {
        source: 'web', category: selectedId, gender: state.cats.gender,
        pageIndex: reset ? 0 : (Number(state.cats.pageIndex || 0) + 1),
        pageSize: 18, sort: state.cats.webSort,
      };
    }
    try {
      const data = await apiGet('/api/category/books', params);
      if (seq !== state.cats.seq || selectedId !== String(state.cats.selectedId) || source !== state.cats.source) return;
      cachePayload(data);
      state.cats.loadingBooks = false;
      state.cats.loadingMore = false;
      if (reset) {
        state.cats.result = data;
        state.cats.books = data.books || [];
      } else {
        state.cats.books = uniqueBooks(state.cats.books, data.books || []);
        state.cats.result = { ...state.cats.result, ...data, books: state.cats.books };
      }
      if (source === 'web') {
        state.cats.pageIndex = data.page_index != null ? Number(data.page_index) : (reset ? 0 : state.cats.pageIndex + 1);
      }
      state.cats.hasMore = !!data.has_more;
      state.cats.nextOffset = data.next_offset != null ? data.next_offset : null;
    } catch (err) {
      if (seq !== state.cats.seq || selectedId !== String(state.cats.selectedId) || source !== state.cats.source) return;
      state.cats.loadingBooks = false;
      state.cats.loadingMore = false;
      state.cats.error = err.message;
    }
    render();
  }

  function catResultHtml() {
    const cats = state.cats;
    if (cats.loadingBooks && !cats.result) return skeletonGrid(10);
    if (cats.error && !cats.result) return errorNotice(cats.error, 'retry-cat-books');
    const result = cats.result;
    if (!result) {
      if (cats.loadingCats) return skeletonGrid(10);
      return `<section class="panel">${emptyState('选择左侧分类', '左侧选一个分类后，这里会显示可下载的书目。')}</section>`;
    }
    const books = cats.books || [];
    const isApp = cats.source === 'app';
    const category = result.category || {};
    const categoryName = cats.selectedName || category.name || '分类';
    const description = category.description || (result.category_desc && result.category_desc.desc) || '';
    let controls;
    if (isApp) {
      const meta = metaData();
      controls = `<div class="result-filters">
        <label class="field"><span>排序</span><select id="cat-sort">${selectOptions(meta.app_sorts, cats.sort)}</select></label>
        <label class="field"><span>状态</span><select id="cat-status">${selectOptions(meta.app_statuses, cats.status)}</select></label>
        <label class="field"><span>字数</span><select id="cat-word">${selectOptions(meta.app_words, cats.wordNumber)}</select></label>
      </div>`;
    } else {
      const meta = metaData();
      const total = result.total_count != null ? result.total_count : '—';
      controls = `<div class="result-filters">
        <label class="field"><span>排序</span><select id="cat-web-sort">${selectOptions(
          (meta.web_sorts || []).map(opt => ({ ...opt, value: ['hot', 'new', 'word'][Number(opt.value)] || opt.value })), cats.webSort)}</select></label>
        <span class="muted small">Web 书库总数：${esc(total)}</span>
      </div>`;
    }
    const metaLine = isApp
      ? `共加载 ${books.length} 本${cats.hasMore ? '，还有更多' : ''}`
      : `第 ${Number(cats.pageIndex || 0) + 1} 页 · 已加载 ${books.length} 本${cats.hasMore ? '，还有更多' : ''}`;
    const filtersActive = isApp
      ? (String(cats.sort) !== '0' || String(cats.status) !== '' || String(cats.wordNumber) !== '')
      : String(cats.webSort) !== 'hot';
    const more = cats.hasMore
      ? `<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-cat-more" ${cats.loadingMore ? 'disabled' : ''}>${cats.loadingMore ? '加载中…' : '加载更多'}</button></div>`
      : (books.length ? `<div class="load-end">已加载全部 ${books.length} 本</div>` : '');
    return `<section class="result-heading category-result-heading">
        <div>
          <h2>${esc(categoryName)}</h2>
          <p class="muted">${esc(description || metaLine)}</p>
        </div>
        <div class="result-count"><strong>${books.length}</strong><span>已加载</span></div>
      </section>
      <div class="result-toolbar">
        <div class="segmented compact">
          <button type="button" class="${isApp ? 'active' : ''}" data-action="set-cat-source" data-source="app">App 分类落地页</button>
          <button type="button" class="${!isApp ? 'active' : ''}" data-action="set-cat-source" data-source="web">Web 书库</button>
        </div>
        ${controls}
        ${filtersActive ? '<button type="button" class="btn ghost btn-sm" data-action="reset-cat-filters">重置筛选</button>' : ''}
      </div>
      ${cats.error ? errorNotice(cats.error, cats.hasMore ? 'load-cat-more' : 'retry-cat-books', cats.hasMore ? '重试加载更多' : '重试') : ''}
      ${bookGrid(books)}
      ${more}`;
  }

  function renderCatsView() {
    setPageTitle('Web 分类');
    const cats = state.cats;
    const meta = metaData();
    const labelButtons = CAT_LABELS.map(label => {
      const active = cats.label === label ? ' active' : '';
      return `<button type="button" class="segmented-btn${active}" data-action="set-cat-label" data-label="${esc(label)}">${esc(label)}</button>`;
    }).join('');
    const sidebar = `<aside class="category-sidebar">
      <section class="panel category-panel">
        <div class="cat-panel-head">
          <div><h2>选择分类</h2></div>
          <button type="button" class="icon-btn" data-action="refresh-cat-tree" title="刷新分类树" aria-label="刷新分类树">${icon('refresh')}</button>
        </div>
        <div class="cat-controls">
          <div class="segmented compact cat-gender">
            <button type="button" class="${cats.gender === 'male' ? 'active' : ''}" data-action="set-cat-gender" data-gender="male">男频</button>
            <button type="button" class="${cats.gender === 'female' ? 'active' : ''}" data-action="set-cat-gender" data-gender="female">女频</button>
          </div>
          <div class="segmented compact wrap cat-labels">${labelButtons}</div>
          <div class="search-box">
            ${icon('search')}
            <input id="cat-search" type="search" placeholder="搜索分类名或 ID" value="${esc(cats.search)}" autocomplete="off">
          </div>
          <div class="cat-list-meta"><span id="cat-list-count">${filteredCats().length} / ${cats.rows.length} 个分类</span></div>
        </div>
        <div id="cat-list" class="category-list">${categoryListHtml()}</div>
      </section>
    </aside>`;
    return `${pageHead('', 'Web 分类（扩展）', '按男频 / 女频分类树找书。', '', 'Web 分类树（扩展/兼容层）；7.5.1.32 当前 App 分类请用「分类」。结果读取 App 分类落地页，也可切换为 Web 书库。')}
      <div class="category-layout">
        ${sidebar}
        <div id="cat-result" class="category-result">${catResultHtml()}</div>
      </div>`;
  }

  async function activateCatsView() {
    try { await ensureMeta(); } catch (err) { /* 仍可继续使用分类树 */ }
    if (!state.cats.rows.length && !state.cats.loadingCats) {
      await loadCatTree();
    } else if (state.cats.selectedId && !state.cats.result && !state.cats.loadingBooks) {
      await loadCatBooks(true);
    } else {
      render();
    }
  }

  async function changeCatGender(gender) {
    if (gender === state.cats.gender) return;
    state.cats.seqCats++;
    state.cats.seq++;
    state.cats.gender = gender;
    state.cats.rows = [];
    state.cats.selectedId = null;
    state.cats.selectedName = '';
    state.cats.result = null;
    state.cats.books = [];
    state.cats.error = null;
    state.cats.errorCats = null;
    state.cats.loadingCats = false;
    state.cats.loadingBooks = false;
    state.cats.loadingMore = false;
    state.cats.hasMore = false;
    state.cats.nextOffset = null;
    state.cats.pageIndex = 0;
    render();
    await loadCatTree();
  }

  async function changeCatLabel(label) {
    if (label === state.cats.label) return;
    state.cats.seqCats++;
    state.cats.seq++;
    state.cats.label = label;
    state.cats.rows = [];
    state.cats.selectedId = null;
    state.cats.selectedName = '';
    state.cats.result = null;
    state.cats.books = [];
    state.cats.error = null;
    state.cats.errorCats = null;
    state.cats.loadingCats = false;
    state.cats.loadingBooks = false;
    state.cats.loadingMore = false;
    state.cats.hasMore = false;
    state.cats.nextOffset = null;
    state.cats.pageIndex = 0;
    render();
    await loadCatTree();
  }

  async function selectCategory(id, name) {
    const row = state.cats.rows.find(cat => String(cat.category_id) === String(id));
    state.cats.seq++;
    state.cats.selectedId = String(id);
    state.cats.selectedName = row ? String(row.name || '') : String(name || '');
    state.cats.result = null;
    state.cats.books = [];
    state.cats.error = null;
    state.cats.hasMore = false;
    state.cats.nextOffset = null;
    state.cats.pageIndex = 0;
    await loadCatBooks(true);
  }

  // -------------------------------------------------------------------------
  // App 7.1.5+ 新分类页
  // -------------------------------------------------------------------------
  function findFirstAppCatAtom() {
    const dims = state.appcat.dimensions || [];
    for (let di = 0; di < dims.length; di++) {
      const atoms = dims[di].atoms || [];
      for (let ai = 0; ai < atoms.length; ai++) {
        if (atoms[ai].category_id != null) {
          return { ...atoms[ai], dimIndex: di, atomIndex: ai };
        }
      }
    }
    return null;
  }

  function appCatTabsHtml() {
    const s = state.appcat;
    if (!s.tabs.length) {
      if (s.loadingTabs) return '<span class="muted small">正在读取频道 Tab…</span>';
      if (s.errorTabs) return `<span class="inline-error">${esc(s.errorTabs)}</span>`;
      return '';
    }
    return `<div class="segmented compact wrap">${s.tabs.map(tab => {
      const active = String(tab.category_tab) === String(s.tab) ? ' active' : '';
      return `<button type="button" class="${active.trim()}" data-action="set-appcat-tab" data-tab="${esc(tab.category_tab)}">${esc(tab.tab_name || tab.category_tab)}</button>`;
    }).join('')}</div>`;
  }

  function appCatDimensionsHtml() {
    const s = state.appcat;
    if (s.loadingTabs && !s.dimensions.length) {
      return `<div class="cat-list-loading"><div class="skeleton-line wide"></div><div class="skeleton-line"></div><div class="skeleton-line wide"></div></div>`;
    }
    if (s.errorTabs && !s.dimensions.length) {
      return errorNotice(s.errorTabs, 'retry-appcat-tabs');
    }
    if (!s.dimensions.length) {
      return `<div class="muted block-pad">没有拿到筛选维度。</div>`;
    }
    return s.dimensions.map((dim, di) => {
      const atoms = dim.atoms || [];
      return `<div class="appcat-dim">
        <div class="appcat-dim-head"><strong>${esc(dim.name || '维度')}</strong><span>${atoms.length} 项</span></div>
        <div class="rank-chips">${atoms.map((atom, ai) => {
          const selected = s.selected && s.selected.dimIndex === di && s.selected.atomIndex === ai;
          const title = atom.selected_items || atom.category_id || '';
          return `<button type="button" class="rank-chip${selected ? ' active' : ''}" data-action="pick-appcat-atom" data-dim="${di}" data-atom="${ai}" title="${esc(title)}">
            <span>${esc(atom.name || atom.selected_items || '未命名')}</span>
          </button>`;
        }).join('')}</div>
      </div>`;
    }).join('');
  }

  function appCatResultHtml() {
    const s = state.appcat;
    if (s.loadingBooks && !s.result) return skeletonGrid(8);
    if (s.errorBooks && !s.result) return errorNotice(s.errorBooks, 'retry-appcat-books');
    if (!s.selected) {
      return `<section class="panel">${emptyState('选择任意筛选条件', '点击上方任意维度的标签即可拉取 App 7.1.5+ 分类书单。')}</section>`;
    }
    const result = s.result;
    if (!result) return skeletonGrid(8);
    const books = s.books || [];
    const more = s.hasMore && s.nextOffset != null
      ? `<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-appcat-more" ${s.loadingMore ? 'disabled' : ''}>${s.loadingMore ? '加载中…' : '加载更多'}</button></div>`
      : '';
    return `<section class="result-heading category-result-heading">
        <div>
          <h2>${esc(s.selected.name || '未命名分类')}</h2>
        </div>
        <div class="result-count"><strong>${books.length}</strong><span>本书</span></div>
      </section>
      ${s.errorBooks ? errorNotice(s.errorBooks, 'retry-appcat-books') : ''}
      ${books.length ? bookGrid(books) : emptyState('该条件下没有书籍', '换一个筛选标签试试。')}
      ${more}`;
  }

  function renderAppCatView() {
    setPageTitle('分类');
    const s = state.appcat;
    const tabMeta = s.selectedTab
      ? `当前频道：${s.selectedTab.tab_name || ''}${s.selectedTab.new_category_type != null ? ` · new_category_type ${s.selectedTab.new_category_type}` : ''}`
      : '';
    const selectionMeta = s.selected
      ? `当前条件：${s.selected.name || '未命名分类'} · category_type ${s.selected.category_type ?? '—'} · selected_items ${s.selected.selected_items || s.selected.category_id || '—'}`
      : '';
    const note = `7.5.1.32 当前新分类页：6 个频道 Tab（男生/女生/听书/出版/短剧/漫画），男生 4 个筛选维度（热门标签/主题/角色/情节）。对应 category_new_page_715=0，分类 ID 与旧版/Web ID 不同。${tabMeta ? `\n${tabMeta}` : ''}${selectionMeta ? `\n${selectionMeta}` : ''}`;
    return `${pageHead('', '分类（7.5.1.32 新分类页）', '当前 App 新分类的频道与筛选维度。', `<button type="button" class="btn ghost" data-action="refresh-appcat">${icon('refresh')} 刷新分类树</button>`, note)}
      <div class="appcat-layout">
        <aside class="appcat-sidebar" id="appcat-scroll" aria-label="App 新分类筛选">
          <section>
            <div class="appcat-tab-head">
              <span class="filter-label">频道</span>
            </div>
            ${appCatTabsHtml()}
            <button type="button" class="btn ghost appcat-jump" data-action="jump-appcat-result">${icon('arrowDown')} 跳到结果</button>
          </section>
          <section>
            <div class="panel-heading"><div><h2>筛选</h2></div></div>
            ${appCatDimensionsHtml()}
          </section>
        </aside>
        <div class="appcat-result stage">${appCatResultHtml()}</div>
      </div>`;
  }

  async function loadAppCatTabs(tab) {
    const s = state.appcat;
    if (tab !== undefined && tab !== null) s.tab = Number(tab);
    const seq = ++s.seqTabs;
    s.loadingTabs = true;
    s.errorTabs = null;
    if (tab !== undefined && tab !== null) {
      s.seq++;
      s.selected = null;
      s.result = null;
      s.books = [];
      s.hasMore = false;
      s.nextOffset = null;
      s.errorBooks = null;
      s.loadingBooks = false;
      s.loadingMore = false;
    }
    render();
    try {
      const params = { source: 'app', mode: 'new' };
      if (s.tab !== null && s.tab !== undefined) params.tab = s.tab;
      const data = await apiGet('/api/categories', params);
      if (seq !== s.seqTabs) return;
      s.tabs = data.tabs || [];
      s.selectedTab = data.selected_tab || null;
      s.dimensions = data.dimensions || [];
      s.tab = s.selectedTab && s.selectedTab.category_tab != null
        ? Number(s.selectedTab.category_tab) : s.tab;
      s.loadingTabs = false;
      if (!s.selected) {
        const first = findFirstAppCatAtom();
        if (first) {
          s.selected = first;
          await loadAppCatBooks(true);
          return;
        }
      }
      render();
    } catch (err) {
      if (seq !== s.seqTabs) return;
      s.loadingTabs = false;
      s.errorTabs = err.message;
      render();
    }
  }

  async function loadAppCatBooks(reset) {
    const s = state.appcat;
    const selected = s.selected;
    if (!selected) return;
    if (!reset && (s.loadingMore || s.loadingBooks || !s.hasMore || !s.result)) return;
    const offset = reset ? 0 : Number(s.nextOffset || 0);
    if (!reset && !(offset > 0)) return;
    const seq = ++s.seq;
    if (reset) {
      s.loadingBooks = true;
      s.loadingMore = false;
      s.errorBooks = null;
      s.result = null;
      s.books = [];
      s.hasMore = false;
      s.nextOffset = null;
    } else {
      s.loadingMore = true;
      s.errorBooks = null;
    }
    render();
    try {
      const items = selected.selected_items || String(selected.category_id != null ? selected.category_id : 0);
      const params = {
        source: 'app', category: String(selected.category_id != null ? selected.category_id : 0),
        gender: 'neutral', categoryNewPage: 1,
        selectedItems: items,
        selectedItemFromFrontPage: selected.selected_item_from_front_page || items,
        frontSource: selected.source || 'front_category',
        genreType: selected.genre_type != null ? selected.genre_type : 0,
        offset, limit: 20,
      };
      if (selected.category_type != null) params.categoryType = selected.category_type;
      const data = await apiGet('/api/category/books', params);
      if (seq !== s.seq) return;
      cachePayload(data);
      if (reset) {
        s.result = data;
        s.books = data.books || [];
      } else {
        s.books = uniqueBooks(s.books, data.books || []);
        s.result = { ...(s.result || {}), ...data, books: s.books };
      }
      s.hasMore = !!data.has_more && data.next_offset != null;
      s.nextOffset = data.next_offset != null ? data.next_offset : null;
      s.loadingBooks = false;
      s.loadingMore = false;
    } catch (err) {
      if (seq !== s.seq) return;
      s.loadingBooks = false;
      s.loadingMore = false;
      s.errorBooks = err.message;
    }
    render();
  }

  async function activateAppCatView() {
    if (!state.appcat.tabs.length && !state.appcat.loadingTabs) {
      await loadAppCatTabs();
    } else if (state.appcat.selected && !state.appcat.result && !state.appcat.loadingBooks) {
      await loadAppCatBooks(true);
    } else {
      render();
    }
  }

  // -------------------------------------------------------------------------
  // 广场（7.5.1.32）与书圈
  // -------------------------------------------------------------------------
  function uniqueByKey(list, incoming, key) {
    const out = (list || []).slice();
    const seen = new Set(out.map(item => String(item && item[key] != null ? item[key] : '')));
    (incoming || []).forEach(item => {
      const value = item && item[key] != null ? String(item[key]) : '';
      if (!seen.has(value)) {
        seen.add(value);
        out.push(item);
      }
    });
    return out;
  }

  function ugcMetaHtml(post) {
    const parts = [];
    if (post.author && post.author.name) parts.push(esc(post.author.name));
    if (post.created_at) parts.push(esc(post.created_at));
    if (post.digg_count != null) parts.push(`赞 ${esc(post.digg_count)}`);
    if (post.reply_count != null) parts.push(`评 ${esc(post.reply_count)}`);
    if (post.favorite_count != null) parts.push(`藏 ${esc(post.favorite_count)}`);
    if (post.share_count != null) parts.push(`转 ${esc(post.share_count)}`);
    if (post.show_pv != null) parts.push(`阅 ${esc(post.show_pv)}`);
    if (post.post_id != null) parts.push(`#${esc(post.post_id)}`);
    return `<div class="ugc-meta">${parts.map(p => `<span>${p}</span>`).join('')}</div>`;
  }

  function ugcPostCard(post) {
    const title = post.title ? `<h3 class="ugc-title">${esc(post.title)}</h3>` : '';
    const text = post.text ? `<div class="ugc-text">${esc(post.text)}</div>` : '';
    const images = (post.images || []).filter(Boolean);
    const imageHtml = images.length
      ? `<div class="ugc-images">${images.map(url => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer"><img src="${esc(url)}" alt="" loading="lazy"></a>`).join('')}</div>`
      : '';
    const books = (post.related_books || []).filter(book => book && (book.book_id || book.title));
    const bookHtml = books.length
      ? `<div class="ugc-books">${books.map(book => `<button type="button" class="ugc-book-chip" data-action="open-book" data-book-id="${esc(book.book_id || '')}">${esc(book.title || (book.book_id ? `书籍 ${book.book_id}` : '未命名书籍'))}</button>`).join('')}</div>`
      : '';
    const groups = (post.book_groups || []).filter(Boolean);
    const groupHtml = groups.length
      ? `<div class="ugc-group-chips">${groups.map(group => `<span>${esc(group.title || group.booklist_id || '书单')}</span>`).join('')}</div>`
      : '';
    const cover = post.cover && !images.length
      ? `<div class="ugc-cover"><img src="${esc(post.cover)}" alt="" loading="lazy"></div>`
      : '';
    return `<article class="ugc-card">
      ${title}${cover}${text}${imageHtml}${bookHtml}${groupHtml}
      ${ugcMetaHtml(post)}
    </article>`;
  }

  function ugcTopicCard(topic) {
    const picture = topic.picture ? `<img class="ugc-topic-cover" src="${esc(topic.picture)}" alt="" loading="lazy">` : '';
    const meta = [];
    if (topic.comment_count != null) meta.push(`评论 ${topic.comment_count}`);
    if (topic.visit_count != null) meta.push(`浏览 ${topic.visit_count}`);
    if (topic.with_book_count != null) meta.push(`书籍 ${topic.with_book_count}`);
    if (topic.topic_id) meta.push(`#${topic.topic_id}`);
    return `<article class="ugc-topic-card">
      ${picture}
      <div class="ugc-topic-body">
        <h3>${esc(topic.title || topic.topic_id || '话题')}</h3>
        ${topic.text ? `<p>${esc(topic.text)}</p>` : ''}
        <div class="ugc-meta">${meta.map(item => `<span>${esc(item)}</span>`).join('')}</div>
        ${topic.url ? `<details class="ugc-schema"><summary>话题链接</summary><code>${esc(topic.url)}</code></details>` : ''}
      </div>
    </article>`;
  }

  function ugcGroupCard(group) {
    const books = group.books || [];
    return `<article class="ugc-group-card">
      <div class="ugc-group-head">
        <h3>${esc(group.title || '书单')}</h3>
        <span class="ugc-group-meta">${esc(group.booklist_id || '')}${group.booklist_type != null ? ` · 类型 ${esc(group.booklist_type)}` : ''}</span>
      </div>
      ${group.desc ? `<p class="ugc-group-desc">${esc(group.desc)}</p>` : ''}
      ${books.length ? bookGrid(books) : '<p class="muted">这个书单没有可展示的书籍。</p>'}
      ${group.schema ? `<details class="ugc-schema"><summary>书单链接</summary><code>${esc(group.schema)}</code></details>` : ''}
    </article>`;
  }

  function ugcModulesHtml(modules) {
    if (!modules || !modules.length) return '';
    const rows = modules.map(item => `<div class="ugc-module-row">
      <strong>${esc(item.cell_name || '未命名模块')}</strong>
      <span>cell_id ${esc(item.cell_id != null ? item.cell_id : '—')}</span>
      <span>children ${esc(item.children != null ? item.children : 0)}</span>
      <span>posts ${esc(item.post_count || 0)}</span>
      <span>topics ${esc(item.topic_count || 0)}</span>
      <span>groups ${esc(item.book_group_count || 0)}</span>
      ${item.show_type != null ? `<span>show_type ${esc(item.show_type)}</span>` : ''}
      ${item.cell_type != null ? `<span>cell_type ${esc(item.cell_type)}</span>` : ''}
    </div>`).join('');
    return `<details class="ugc-modules"><summary>模块结构（${modules.length}）</summary><div class="ugc-module-list">${rows}</div></details>`;
  }

  function requestParamsHtml(params) {
    if (!params) return '';
    return `<details class="request-params"><summary>请求参数</summary><pre>${esc(JSON.stringify(params, null, 2))}</pre></details>`;
  }

  function squareTabsHtml(s) {
    const tabs = s.tabs && s.tabs.length ? s.tabs : SQUARE_TABS;
    return tabs.map(tab => {
      const active = String(tab.tab_type) === String(s.tabType);
      return `<button type="button" class="ugc-tab${active ? ' active' : ''}" data-action="set-square-tab" data-tab="${esc(tab.tab_type)}">${esc(tab.title || tab.tab_type)}</button>`;
    }).join('');
  }

  function renderSquareView() {
    setPageTitle('广场');
    const s = state.square;
    const note = '7.5.1.32 广场四 tab（综合/书荒/讨论/创作）；取数 bookmall/tab?from=community_square，tab_type 40-43。广场是服务端编排页，不是书圈 forum/square。';
    const head = pageHead('', '广场（7.5.1.32）', '社区广场四 tab：综合 / 书荒 / 讨论 / 创作。',
      `<button type="button" class="btn ghost" data-action="refresh-square">${icon('refresh')} 刷新广场</button>`, note);
    let body = '';
    if (s.loading && !s.result) {
      body = '<div class="loading-row">正在加载广场…</div>';
    } else if (s.error && !s.result) {
      body = errorNotice(s.error, 'retry-square');
    } else {
      const parts = [];
      if (s.topics.length) {
        parts.push(`<section class="ugc-section"><h2>话题 <span class="count">${s.topics.length}</span></h2><div class="ugc-topic-grid">${s.topics.map(ugcTopicCard).join('')}</div></section>`);
      }
      if (s.posts.length) {
        parts.push(`<section class="ugc-section"><h2>帖子 <span class="count">${s.posts.length}</span></h2><div class="ugc-grid">${s.posts.map(ugcPostCard).join('')}</div></section>`);
      }
      if (s.groups.length) {
        parts.push(`<section class="ugc-section"><h2>书单 <span class="count">${s.groups.length}</span></h2>${s.groups.map(ugcGroupCard).join('')}</section>`);
      }
      parts.push(ugcModulesHtml(s.modules));
      parts.push(requestParamsHtml(s.result && s.result.query));
      if (!s.posts.length && !s.topics.length && !s.groups.length && !s.loading) {
        parts.push(emptyState('这个 tab 暂无内容', '广场内容由服务端编排下发；可切换其它 tab 或稍后刷新。'));
      }
      if (s.error && s.result) parts.push(errorNotice(s.error, 'retry-square'));
      if (s.hasMore && s.nextOffset != null) {
        parts.push(`<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-square-more" ${s.loading ? 'disabled' : ''}>${s.loading ? '加载中…' : '加载更多'}</button></div>`);
      }
      body = parts.join('');
    }
    return `${head}<div class="ugc-tabs">${squareTabsHtml(s)}</div>${body}`;
  }

  async function loadSquare(tabType, append) {
    const s = state.square;
    const seq = ++s.seq;
    if (!append) {
      if (tabType != null) s.tabType = Number(tabType);
      s.loading = true;
      s.error = null;
      s.result = null;
      s.posts = [];
      s.topics = [];
      s.groups = [];
      s.modules = [];
      s.hasMore = false;
      s.nextOffset = null;
      s.loaded = false;
    } else {
      s.loading = true;
      s.error = null;
    }
    render();
    try {
      const data = await apiGet('/api/square', {
        tab: s.tabType,
        offset: append ? (s.nextOffset || 0) : 0,
        limit: 20,
      });
      if (seq !== s.seq) return;
      s.tabs = data.tabs || s.tabs;
      s.tabTitle = data.tab_title || s.tabTitle;
      if (append) {
        s.posts = uniqueByKey(s.posts, data.posts || [], 'post_id');
        s.topics = uniqueByKey(s.topics, data.topics || [], 'topic_id');
        s.groups = uniqueByKey(s.groups, data.book_groups || [], 'booklist_id');
        s.modules = s.modules.concat(data.modules || []);
        s.result = { ...(s.result || {}), ...data, posts: s.posts, topics: s.topics, book_groups: s.groups, modules: s.modules };
      } else {
        s.posts = data.posts || [];
        s.topics = data.topics || [];
        s.groups = data.book_groups || [];
        s.modules = data.modules || [];
        s.result = data;
      }
      s.hasMore = !!data.has_more;
      s.nextOffset = data.next_offset != null ? data.next_offset : null;
      s.loading = false;
      s.loaded = true;
    } catch (err) {
      if (seq !== s.seq) return;
      s.loading = false;
      s.error = err.message;
    }
    render();
  }

  async function activateSquareView() {
    if (!state.square.loaded && !state.square.loading) {
      await loadSquare(state.square.tabType || 40);
    } else {
      render();
    }
  }

  function forumSquareTabsHtml(f) {
    const tabs = f.squareData && f.squareData.tabs && f.squareData.tabs.length
      ? f.squareData.tabs : FORUM_SQUARE_TABS;
    return tabs.map(tab => {
      const active = String(tab.tab_type) === String(f.squareTab);
      return `<button type="button" class="ugc-tab${active ? ' active' : ''}" data-action="set-forum-square-tab" data-tab="${esc(tab.tab_type)}">${esc(tab.name || tab.title || tab.tab_type)}</button>`;
    }).join('');
  }

  function forumCircleCard(forum) {
    if (!forum) return '';
    const id = forum.forum_id || '';
    const bookId = forum.relative_id || '';
    const title = forum.title || `书圈 ${id}`;
    const cover = forum.cover ? `<img class="forum-circle-cover" src="${esc(forum.cover)}" alt="" loading="lazy">` : '';
    const meta = [];
    if (forum.join_count != null) meta.push(`加入 ${forum.join_count}`);
    if (forum.post_count != null) meta.push(`帖子 ${forum.post_count}`);
    if (forum.total_count != null) meta.push(`总计 ${forum.total_count}`);
    if (forum.topic_count != null) meta.push(`话题 ${forum.topic_count}`);
    return `<article class="forum-circle-card">
      <button type="button" class="forum-circle-main" data-action="open-forum" data-forum-id="${esc(id)}" data-book-id="${esc(bookId)}">
        ${cover}
        <span class="forum-circle-info">
          <strong>${esc(title)}</strong>
          <small>${meta.map(item => esc(item)).join(' · ')}</small>
          <small>forum_id ${esc(id)} · relative_id ${esc(bookId)}${forum.relative_type != null ? ` · type ${esc(forum.relative_type)}` : ''}</small>
        </span>
      </button>
    </article>`;
  }

  function forumSquareBodyHtml(f) {
    if (f.squareLoading && !f.squareData) return '<div class="loading-row">正在加载书圈广场…</div>';
    if (f.squareError && !f.squareData) return errorNotice(f.squareError, 'retry-forum-square');
    if (!f.squareData) return '';
    const selected = String(f.squareTab);
    const cells = (f.squareData.cells || []).filter(cell => String(cell.tab_type) === selected);
    const parts = [];
    if (!cells.length) {
      parts.push(emptyState('这个书圈 tab 暂无数据', '匿名状态下「最近浏览」「我订阅的」可能为空；不会绕过登录。'));
    }
    cells.forEach(cell => {
      const categories = cell.categories || [];
      categories.forEach(category => {
        const forums = category.forums || [];
        const name = category.name || `圈子 ${category.cell_id}`;
        const count = forums.length;
        const head = `<div class="forum-category-head"><h3>${esc(name)}</h3><span class="ugc-group-meta">cell_id ${esc(category.cell_id != null ? category.cell_id : '—')} · ${count ? `${count} 个圈子` : '未加载'}</span></div>`;
        let body = '';
        if (forums.length) {
          body = `<div class="forum-circle-grid">${forums.map(forumCircleCard).join('')}</div>`;
          if (category.has_more && category.next_offset != null) {
            body += `<div class="load-more-row"><button type="button" class="btn ghost" data-action="load-forum-cell-more" data-tab-type="${esc(cell.tab_type)}" data-cell-id="${esc(category.cell_id)}" data-cell-name="${esc(name)}" data-offset="${esc(category.next_offset)}" ${f.cellLoading ? 'disabled' : ''}>加载更多「${esc(name)}」</button></div>`;
          }
        } else if (category.has_more) {
          body = `<div class="load-more-row"><button type="button" class="btn ghost" data-action="load-forum-cell" data-tab-type="${esc(cell.tab_type)}" data-cell-id="${esc(category.cell_id)}" data-cell-name="${esc(name)}" ${f.cellLoading ? 'disabled' : ''}>加载「${esc(name)}」圈子</button></div>`;
        } else {
          body = '<p class="muted">该圈子暂无匿名可见条目。</p>';
        }
        parts.push(`<section class="forum-category">${head}${body}</section>`);
      });
    });
    if (f.squareError) parts.push(errorNotice(f.squareError, 'retry-forum-square'));
    parts.push(`<details class="request-params"><summary>书圈广场接口</summary><pre>${esc(JSON.stringify({ source: f.squareData.source, tab_type: f.squareTab }, null, 2))}</pre></details>`);
    return parts.join('');
  }

  function forumFeedTabsHtml(f) {
    return FORUM_FEED_TABS.map(tab => {
      const active = tab.tab === f.feedTab;
      return `<button type="button" class="ugc-tab${active ? ' active' : ''}" data-action="set-forum-feed-tab" data-tab="${esc(tab.tab)}">${esc(tab.label)} <span class="ugc-tab-sub">tab_type ${esc(tab.tab_type)}</span></button>`;
    }).join('');
  }

  function forumFeedSortHtml(f) {
    if (f.feedTab !== 'recommend') {
      return '<span class="muted">创作 / 作者下场不使用推荐排序；请求中没有独立 sort 字段。</span>';
    }
    return FORUM_FEED_SORTS.map(sort => {
      const active = sort.sort === f.feedSort;
      return `<button type="button" class="ugc-tab${active ? ' active' : ''}" data-action="set-forum-feed-sort" data-sort="${esc(sort.sort)}">${esc(sort.label)} <span class="ugc-tab-sub">${esc(sort.selected_items)}</span></button>`;
    }).join('');
  }

  function forumFeedBodyHtml(f) {
    if (f.feedLoading && !f.feed) return '<div class="loading-row">正在加载书圈帖子流…</div>';
    if (f.feedError && !f.feed) return errorNotice(f.feedError, 'retry-forum-feed');
    if (!f.feed) return '<p class="muted">选择书圈后加载帖子流。</p>';
    const parts = [];
    const meta = [];
    if (f.feed.cell_name) meta.push(`cell ${f.feed.cell_name}`);
    if (f.feed.tab) meta.push(`tab ${f.feed.tab}`);
    if (f.feed.sort) meta.push(`sort ${f.feed.sort}`);
    if (f.feed.selected_items) meta.push(`selected_items ${f.feed.selected_items}`);
    parts.push(`<div class="forum-feed-meta">${meta.map(item => `<span>${esc(item)}</span>`).join('')}</div>`);
    if (f.feedPosts.length) {
      parts.push(`<div class="ugc-grid">${f.feedPosts.map(ugcPostCard).join('')}</div>`);
    } else if (!f.feedLoading) {
      parts.push(emptyState('这个书圈 tab 暂无帖子', '可切换 推荐 / 创作 / 作者下场，或稍后刷新。'));
    }
    if (f.feedError && f.feed) parts.push(errorNotice(f.feedError, 'retry-forum-feed'));
    if (f.feedHasMore && f.feedNextOffset != null) {
      parts.push(`<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-forum-feed-more" ${f.feedLoadingMore ? 'disabled' : ''}>${f.feedLoadingMore ? '加载中…' : '加载更多'}</button></div>`);
    }
    parts.push(requestParamsHtml(f.feed.query));
    return parts.join('');
  }

  function forumBookBodyHtml(f) {
    const parts = [];
    parts.push(`<div class="forum-book-search">
      <label for="forum-book-input">按书 ID 进入书圈</label>
      <div class="forum-book-input-row">
        <input id="forum-book-input" type="text" inputmode="numeric" value="${esc(f.bookId || '')}" placeholder="例如 7623686597409508376" autocomplete="off">
        <button type="button" class="btn" data-action="forum-book-submit">进入书圈</button>
      </div>
    </div>`);
    if (f.descLoading) {
      parts.push('<div class="loading-row">正在定位书圈…</div>');
      return parts.join('');
    }
    if (f.descError) {
      parts.push(errorNotice(f.descError, 'retry-forum-book'));
      return parts.join('');
    }
    const forum = (f.detail && f.detail.forum) || (f.desc && f.desc.forum) || null;
    if (!forum) {
      if (f.desc && !f.desc.has_forum) parts.push('<p class="muted">这本书暂无匿名可见书圈。</p>');
      else if (f.desc) parts.push('<p class="muted">未找到书圈。</p>');
      else parts.push('<p class="muted">输入书 ID，或从上方书圈广场点击一个圈子。</p>');
      return parts.join('');
    }
    const cover = forum.cover ? `<img class="forum-header-cover" src="${esc(forum.cover)}" alt="" loading="lazy">` : '';
    const meta = [];
    if (forum.join_count != null) meta.push(`加入 ${forum.join_count}`);
    if (forum.post_count != null) meta.push(`帖子 ${forum.post_count}`);
    if (forum.total_count != null) meta.push(`总计 ${forum.total_count}`);
    if (forum.topic_count != null) meta.push(`话题 ${forum.topic_count}`);
    if (forum.relative_type != null) meta.push(`relative_type ${forum.relative_type}`);
    parts.push(`<section class="forum-header">
      ${cover}
      <div class="forum-header-info">
        <h3>${esc(forum.title || '书圈')}</h3>
        <div class="forum-header-meta">${meta.map(item => `<span>${esc(item)}</span>`).join('')}</div>
        <div class="forum-header-ids">forum_id ${esc(forum.forum_id || '')} · relative_id ${esc(forum.relative_id || '')}</div>
        ${forum.schema ? `<details class="ugc-schema"><summary>书圈链接</summary><code>${esc(forum.schema)}</code></details>` : ''}
      </div>
    </section>`);
    if (f.detail && f.detail.book) {
      parts.push(`<div class="forum-book-card">${bookCard(f.detail.book)}</div>`);
    }
    if (f.detail && f.detail.author && f.detail.author.name) {
      parts.push(`<p class="forum-author">作者：${esc(f.detail.author.name)}</p>`);
    }
    if (f.detail && f.detail.other_forums && f.detail.other_forums.length) {
      parts.push(`<details class="forum-other"><summary>其它相关书圈（${f.detail.other_forums.length}）</summary><div class="forum-circle-grid">${f.detail.other_forums.map(forumCircleCard).join('')}</div></details>`);
    }
    parts.push(`<div class="forum-feed-head"><div class="ugc-tabs">${forumFeedTabsHtml(f)}</div><div class="ugc-tabs">${forumFeedSortHtml(f)}</div></div>`);
    parts.push(forumFeedBodyHtml(f));
    if (f.desc && f.desc.posts && f.desc.posts.length) {
      parts.push(`<details class="forum-desc-posts"><summary>书圈入口返回的帖子（${f.desc.posts.length}）</summary><div class="ugc-grid">${f.desc.posts.map(ugcPostCard).join('')}</div></details>`);
    }
    return parts.join('');
  }

  function renderForumView() {
    setPageTitle('书圈');
    const f = state.forum;
    const note = '7.5.1.32 书圈：书圈广场 forum/square；单本书 forum/desc；帖子流实际走 bookmall/cell/change?from=forum_double_col（tab_type 54/50/51；推荐下 综合/最热/最新 用 selected_items recommend_common/hot/create_time，不是独立 sort 字段）。';
    const head = pageHead('', '书圈（7.5.1.32）', '书圈广场 + 单本书书圈。',
      `<button type="button" class="btn ghost" data-action="refresh-forum">${icon('refresh')} 刷新书圈</button>`, note);
    return `${head}
      <section class="forum-section">
        <h2>书圈广场</h2>
        <div class="ugc-tabs">${forumSquareTabsHtml(f)}</div>
        ${forumSquareBodyHtml(f)}
      </section>
      <section class="forum-section" id="forum-book-section">
        <h2>单本书书圈</h2>
        ${forumBookBodyHtml(f)}
      </section>`;
  }

  async function loadForumSquare(tabType) {
    const f = state.forum;
    const seq = ++f.squareSeq;
    f.squareTab = tabType != null ? Number(tabType) : (f.squareTab || 1);
    f.squareLoading = true;
    f.squareError = null;
    render();
    try {
      const data = await apiGet('/api/forum', { action: 'square', tab: f.squareTab });
      if (seq !== f.squareSeq) return;
      f.squareData = data;
      f.squareLoading = false;
    } catch (err) {
      if (seq !== f.squareSeq) return;
      f.squareLoading = false;
      f.squareError = err.message;
    }
    render();
  }

  async function loadForumCell(tabType, cellId, cellName, offset, append) {
    const f = state.forum;
    const seq = ++f.cellSeq;
    f.cellLoading = true;
    f.cellError = null;
    render();
    try {
      const data = await apiGet('/api/forum', {
        action: 'square_cell',
        tab_type: tabType,
        cell_id: cellId,
        cell_name: cellName,
        offset: offset || 0,
        limit: 20,
      });
      if (seq !== f.cellSeq) return;
      f.cell = data;
      f.cellForums = append
        ? uniqueByKey(f.cellForums, data.forums || [], 'forum_id')
        : (data.forums || []);
      if (f.squareData) {
        const tabCell = (f.squareData.cells || []).find(cell => String(cell.tab_type) === String(tabType));
        const category = tabCell && (tabCell.categories || []).find(item => String(item.cell_id) === String(cellId));
        if (category) {
          category.forums = append
            ? uniqueByKey(category.forums || [], data.forums || [], 'forum_id')
            : (data.forums || []);
          category.has_more = !!data.has_more;
          category.next_offset = data.next_offset != null ? data.next_offset : null;
          category.loaded = true;
        }
      }
      f.cellLoading = false;
    } catch (err) {
      if (seq !== f.cellSeq) return;
      f.cellLoading = false;
      f.cellError = err.message;
    }
    render();
  }

  async function loadForumDetailAndFeed() {
    const f = state.forum;
    const seq = ++f.descSeq;
    f.descLoading = true;
    f.descError = null;
    f.detail = null;
    f.desc = null;
    render();
    try {
      const detail = await apiGet('/api/forum', { action: 'detail', forum_id: f.forumId });
      if (seq !== f.descSeq) return;
      f.detail = detail;
      f.descLoading = false;
      if (!f.bookId && detail.forum) f.bookId = detail.forum.relative_id || '';
      await loadForumFeed(true);
    } catch (err) {
      if (seq !== f.descSeq) return;
      f.descLoading = false;
      f.descError = err.message;
      render();
    }
  }

  async function loadForumBook(bookId) {
    const f = state.forum;
    const seq = ++f.descSeq;
    f.bookId = String(bookId || '').trim();
    f.forumId = '';
    f.desc = null;
    f.detail = null;
    f.feed = null;
    f.feedPosts = [];
    f.feedHasMore = false;
    f.feedNextOffset = null;
    f.feedError = null;
    f.descLoading = true;
    f.descError = null;
    render();
    try {
      const desc = await apiGet('/api/forum', { action: 'desc', book_id: f.bookId });
      if (seq !== f.descSeq) return;
      f.desc = desc;
      f.descLoading = false;
      if (desc && desc.has_forum && desc.forum) {
        f.forumId = desc.forum.forum_id || '';
        await loadForumDetailAndFeed();
      } else {
        render();
      }
    } catch (err) {
      if (seq !== f.descSeq) return;
      f.descLoading = false;
      f.descError = err.message;
      render();
    }
  }

  async function openForum(forumId, bookId) {
    const f = state.forum;
    f.forumId = String(forumId || '').trim();
    f.bookId = String(bookId || '').trim();
    f.desc = null;
    f.detail = null;
    f.feed = null;
    f.feedPosts = [];
    f.feedHasMore = false;
    f.feedNextOffset = null;
    f.feedError = null;
    f.feedTab = 'recommend';
    f.feedSort = 'common';
    if (!f.forumId) return;
    await loadForumDetailAndFeed();
  }

  async function loadForumFeed(reset) {
    const f = state.forum;
    if (!reset && (f.feedLoadingMore || !f.feedHasMore)) return;
    const seq = ++f.seq;
    if (reset) {
      f.feedLoading = true;
      f.feedLoadingMore = false;
      f.feedError = null;
      f.feed = null;
      f.feedPosts = [];
      f.feedHasMore = false;
      f.feedNextOffset = null;
    } else {
      f.feedLoadingMore = true;
      f.feedError = null;
    }
    render();
    try {
      const data = await apiGet('/api/forum', {
        action: 'feed',
        book_id: f.bookId || undefined,
        forum_id: f.forumId || undefined,
        tab: f.feedTab,
        sort: f.feedSort,
        offset: reset ? 0 : (f.feedNextOffset || 0),
        limit: 10,
      });
      if (seq !== f.seq) return;
      if (reset) {
        f.feed = data;
        f.feedPosts = data.posts || [];
      } else {
        f.feedPosts = uniqueByKey(f.feedPosts, data.posts || [], 'post_id');
        f.feed = { ...(f.feed || {}), ...data, posts: f.feedPosts };
      }
      f.feedHasMore = !!data.has_more;
      f.feedNextOffset = data.next_offset != null ? data.next_offset : null;
      f.feedLoading = false;
      f.feedLoadingMore = false;
    } catch (err) {
      if (seq !== f.seq) return;
      f.feedLoading = false;
      f.feedLoadingMore = false;
      f.feedError = err.message;
    }
    render();
  }

  async function activateForumView() {
    const f = state.forum;
    if (!f.squareData && !f.squareLoading) {
      await loadForumSquare(f.squareTab || 1);
    } else {
      render();
    }
  }

  // -------------------------------------------------------------------------
  // 推荐流
  // -------------------------------------------------------------------------
  function moduleBookIds(module) {
    const ids = new Set();
    const walk = mod => {
      if (!mod) return;
      (mod.books || []).forEach(book => ids.add(String(book.book_id)));
      (mod.submodules || []).forEach(walk);
    };
    walk(module);
    return ids;
  }

  function renderRecModule(module, depth = 0) {
    const name = esc(module.name || '未命名模块');
    const books = module.books || [];
    const subs = (module.submodules || []).filter(sub =>
      (sub.books && sub.books.length) || (sub.submodules && sub.submodules.some(x => (x.books || []).length)));
    const level = Math.min(depth + 2, 6);
    if (subs.length) {
      const covered = new Set();
      subs.forEach(sub => {
        moduleBookIds(sub).forEach(id => covered.add(id));
      });
      const leftovers = books.filter(book => !covered.has(String(book.book_id)));
      return `<section class="rec-section rec-depth-${depth}">
        <div class="section-heading">
          <div><h${level}>${name}</h${level}></div>
          <span class="section-count">${books.length} 本</span>
        </div>
        ${subs.map(sub => `<div class="rec-subsection">${renderRecModule(sub, depth + 1)}</div>`).join('')}
        ${leftovers.length ? `<div class="rec-subsection"><div class="sub-heading"><h${Math.min(level + 1, 6)}>更多推荐</h${Math.min(level + 1, 6)}></div>${bookGrid(leftovers)}</div>` : ''}
      </section>`;
    }
    return `<section class="rec-section rec-depth-${depth}">
      <div class="section-heading">
        <div><h${level}>${name}</h${level}></div>
        <span class="section-count">${books.length} 本</span>
      </div>
      ${bookGrid(books)}
    </section>`;
  }

  function renderRecResult() {
    if (state.rec.loading) return skeletonGrid(10);
    if (state.rec.error) return errorNotice(state.rec.error, 'retry-rec');
    const result = state.rec.result;
    if (!result) return skeletonGrid(10);
    if (result.source === 'app_bookmall_home' || result.source === 'app_plan') {
      const modules = result.modules || [];
      if (!modules.length) return `<div class="panel">${emptyState('推荐为空', '可以稍后刷新或切换其他推荐来源。')}</div>`;
      return modules.map(module => renderRecModule(module, 0)).join('');
    }
    if (result.source === 'app_book_recommend') {
      const books = result.books || [];
      const title = result.book_id ? `按书推荐 · 基准书号 ${esc(result.book_id)}` : '按书推荐';
      const more = result.has_more && result.next_offset != null
        ? `<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-rec-more" ${state.rec.loadingMore ? 'disabled' : ''}>${state.rec.loadingMore ? '加载中…' : '加载更多推荐'}</button></div>`
        : '';
      return `<section class="rec-section">
        <div class="section-heading"><div><h2>${title}</h2></div><span class="section-count">${books.length} 本</span></div>
        ${books.length ? bookGrid(books) : emptyState('没有找到相似作品', '更换基准书号后重试。')}
        ${more}
      </section>`;
    }
    const tabs = (result.tabs || []).filter(tab => tab.modules && tab.modules.length);
    if (!tabs.length) {
      return `<div class="panel">${emptyState('该推荐流暂未返回书籍', '部分底部 Tab（如福利/听书/短剧）可能不含标准书籍模块，可切换其他 Tab 类型。')}</div>`;
    }
    return tabs.map(tab => `<section class="rec-tab-group">
      <div class="rec-tab-heading" title="tab_type ${esc(tab.tab_type)}"><h2>${esc(tab.title || '')}</h2></div>
      ${(tab.modules || []).map(module => renderRecModule(module, 0)).join('')}
    </section>`).join('');
  }

  function renderRecView() {
    setPageTitle('推荐流');
    const meta = metaData();
    const rec = state.rec;
    const controls = `<section class="panel filter-panel">
      <div class="filter-group">
        <span class="filter-label">推荐来源</span>
        <div class="segmented">
          <button type="button" class="${rec.source === 'home' ? 'active' : ''}" data-action="set-rec-source" data-source="home">书城首页</button>
          <button type="button" class="${rec.source === 'tab' ? 'active' : ''}" data-action="set-rec-source" data-source="tab">底部 Tab</button>
          <button type="button" class="${rec.source === 'plan' ? 'active' : ''}" data-action="set-rec-source" data-source="plan">新书首秀</button>
          <button type="button" class="${rec.source === 'book' ? 'active' : ''}" data-action="set-rec-source" data-source="book">按书推荐</button>
        </div>
      </div>
      ${rec.source === 'tab' ? `<label class="filter-group grow">
        <span class="filter-label">Tab 类型</span>
        <select id="rec-tab-type">${selectOptions(meta.tab_types, rec.tabType)}</select>
      </label>` : ''}
      ${rec.source === 'book' ? `<label class="filter-group grow">
        <span class="filter-label">基准书号</span>
        <input id="rec-book-id" type="text" value="${esc(rec.bookId || '')}" placeholder="输入书号，如 7297316760233970688" inputmode="numeric">
      </label>
      <button type="button" class="btn primary align-end" data-action="load-rec-book">查看推荐</button>` : ''}
      <button type="button" class="btn ghost align-end" data-action="refresh-rec">${icon('refresh')} 刷新</button>
    </section>`;
    return `${pageHead('', '推荐流', '书城推荐、频道推荐、新书首秀与相似作品。')}
      ${controls}
      <div class="stage">${renderRecResult()}</div>`;
  }

  async function activateRecView() {
    try { await ensureMeta(); } catch (err) { /* 首页不依赖 meta，仍尝试加载 */ }
    if (!state.rec.result && !state.rec.loading) {
      await loadRec();
    } else {
      render();
    }
  }

  async function loadRec(bypassCache = false) {
    const seq = ++state.rec.seq;
    state.rec.loading = true;
    state.rec.error = null;
    state.rec.result = null;
    render();
    const params = { source: state.rec.source };
    if (bypassCache) params.refresh = 1;
    if (state.rec.source === 'tab') params.tabType = state.rec.tabType;
    if (state.rec.source === 'book') {
      params.bookId = state.rec.bookId || '';
      params.offset = 0;
      params.limit = 10;
    }
    try {
      const data = await apiGet('/api/recommend', params);
      if (seq !== state.rec.seq) return;
      cachePayload(data);
      state.rec.result = data;
      state.rec.loading = false;
    } catch (err) {
      if (seq !== state.rec.seq) return;
      state.rec.loading = false;
      state.rec.error = err.message;
    }
    render();
  }

  async function changeRecSource(source) {
    if (source === state.rec.source) return;
    state.rec.source = source;
    state.rec.loadingMore = false;
    await loadRec();
  }

  async function loadRecMore() {
    const result = state.rec.result;
    if (!result || result.source !== 'app_book_recommend' ||
        !result.has_more || result.next_offset == null || state.rec.loadingMore) return;
    const offset = Number(result.next_offset);
    if (!Number.isFinite(offset) || offset <= 0) return;
    const oldBooks = result.books || [];
    state.rec.loadingMore = true;
    render();
    try {
      const params = {
        source: 'book', bookId: result.book_id || state.rec.bookId,
        offset, limit: 10,
      };
      if (result.session_id) params.sessionId = result.session_id;
      const data = await apiGet('/api/recommend', params);
      cachePayload(data);
      state.rec.result = {
        ...data,
        source: 'app_book_recommend',
        book_id: result.book_id,
        books: uniqueBooks(oldBooks, data.books || []),
        session_id: data.session_id || result.session_id,
      };
      state.rec.loadingMore = false;
      render();
    } catch (err) {
      state.rec.loadingMore = false;
      state.rec.error = err.message;
      render();
    }
  }

  // -------------------------------------------------------------------------
  // 作者作品 + 书荒（话题/热读榜/帖子）
  // -------------------------------------------------------------------------
  function renderAuthorView() {
    setPageTitle('作者作品');
    const a = state.author;
    const controls = `<section class="panel filter-panel">
      <label class="filter-group grow">
        <span class="filter-label">作者 ID</span>
        <input id="author-id" type="text" inputmode="numeric" value="${esc(a.id || '')}" placeholder="从作者榜点进，或输入作者 ID">
      </label>
      <button type="button" class="btn primary align-end" data-action="author-search">${icon('search')} 查看作者作品</button>
    </section>`;
    let body;
    if (a.loading && !a.result) body = skeletonGrid(6);
    else if (a.error && !a.result) body = errorNotice(a.error, 'retry-author');
    else if (a.result) {
      const books = a.result.books || [];
      const author = a.result.author || {};
      const display = a.name || (books[0] && books[0].author) || author.author_id || a.id;
      const total = a.result.total == null ? books.length : a.result.total;
      const resultNoteParts = [
        `AuthorId ${author.author_id || a.id || ''}`,
        `请求 user_id=${author.user_id || ''}`,
        `共 ${total} 本`,
      ];
      if (a.result.has_more) resultNoteParts.push(`还有更多作品：next_offset=${a.result.next_offset}（API 可用 offset 续拉）。`);
      body = `<section class="rec-section">
        <div class="section-heading"><div><h2>${esc(display)}</h2><details class="page-note"><summary>数据说明</summary><div class="page-note-body">${resultNoteParts.map(esc).join('<br>')}</div></details></div><span class="section-count">${books.length} 本</span></div>
        ${a.result.warning ? infoNotice(a.result.warning) : ''}
        ${books.length ? bookGrid(books) : emptyState('该作者暂无可展示作品', '可回到完整榜单作者榜换一位作者。')}
      </section>`;
    } else {
      body = `<div class="panel">${emptyState('选择或输入一位作者', '可在「完整榜单 → 作者榜」点任意作者卡片进入，或直接粘贴作者 ID。')}</div>`;
    }
    return `${pageHead('', '作者作品', '按作者查看作品。', `<button type="button" class="btn ghost" data-action="open-author-rank">查看作者榜</button>`, 'App 作者页的 author_book/get：user_id 格式是 2_<AuthorId>；从完整榜单作者榜点击作者会自动填入。')}
      ${controls}
      <div class="stage">${body}</div>`;
  }

  async function loadAuthorWorks(authorId, name = '') {
    const id = String(authorId || '').replace(/^2_/, '').trim();
    if (!/^\d{6,25}$/.test(id)) {
      toast('作者 ID 应为数字（作者榜返回的 ID）', 'error');
      return;
    }
    const seq = ++state.author.seq;
    state.author.id = id;
    if (name) state.author.name = name;
    state.author.loading = true;
    state.author.error = null;
    state.author.result = null;
    render();
    try {
      const data = await apiGet('/api/author/works', { authorId: id, offset: 0, limit: 50 });
      if (seq !== state.author.seq) return;
      cachePayload(data);
      state.author.loading = false;
      state.author.result = data;
    } catch (err) {
      if (seq !== state.author.seq) return;
      state.author.loading = false;
      state.author.error = err.message;
    }
    render();
  }

  function topicPostsHtml(posts) {
    if (!posts || !posts.length) return '<div class="empty-inline">暂无帖子</div>';
    return `<div class="post-list">${posts.map(p => {
      const related = (p.related_books || []).map(b => b.title).filter(Boolean);
      return `<article class="post-card">
        <div class="post-head"><strong>${esc(p.user_name || '匿名书友')}</strong><span class="muted small">赞 ${esc(p.digg_count == null ? '—' : p.digg_count)} · 回复 ${esc(p.reply_count == null ? '—' : p.reply_count)} · ${esc(p.created_at || '')}</span></div>
        <p class="post-text">${esc(p.text || '')}</p>
        ${related.length ? `<p class="muted small">相关书：${related.map(esc).join('、')}</p>` : ''}
      </article>`;
    }).join('')}</div>`;
  }

  function renderTopicsView() {
    setPageTitle('书荒话题');
    const t = state.topics;
    const detail = t.detail;
    if (t.loading && !detail && !t.rank) return `${pageHead('', '书荒话题（旧）', '旧书荒榜话题、书友热推榜与帖子。')}${skeletonGrid(8)}`;
    if (t.error && !detail) return `${pageHead('', '书荒话题（旧）', '旧书荒榜话题、书友热推榜与帖子。')}${errorNotice(t.error, t.action === 'detail' ? 'retry-topic' : 'retry-topics')}`;
    if (t.action === 'detail' && detail) {
      const topic = detail.topic || {};
      const hotBooks = detail.hot_books || [];
      const posts = (t.posts && t.posts.posts) || [];
      const postMore = t.posts && t.posts.has_more && t.posts.next_offset != null
        ? `<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-topic-posts-more" ${t.postsLoading ? 'disabled' : ''}>${t.postsLoading ? '加载中…' : '加载更多帖子'}</button></div>`
        : '';
      return `${pageHead('', topic.title || '话题详情', '话题简介、书友热推榜与帖子。', `<button type="button" class="btn ghost" data-action="topics-back">${icon('arrowLeft')} 返回书荒话题</button>`, '旧书荒话题：简介、书友热推榜与帖子；帖子分页使用 next_offset + session_id。7.5.1.32 广场四 tab 请用「广场」。')}
        ${detail.warning ? infoNotice(detail.warning) : ''}
        <section class="panel topic-detail" title="话题 ${esc(topic.topic_id || '')}">
          <div class="section-heading"><div><h2>${esc(topic.title || '')}</h2></div><span class="section-count">讨论 ${esc(topic.comment_count == null ? '—' : topic.comment_count)}</span></div>
          <p class="topic-content">${esc(topic.content || '')}</p>
          <p class="muted small">${esc(topic.created_at || '')} · 转发 ${esc(topic.forwarded_count == null ? '—' : topic.forwarded_count)}</p>
        </section>
        <section class="rec-section">
          <div class="section-heading"><div><h2>热推书单</h2></div><span class="section-count">${hotBooks.length} 本</span></div>
          ${hotBooks.length ? bookGrid(hotBooks) : emptyState('暂无热推书籍', '')}
        </section>
        <section class="rec-section">
          <div class="section-heading" title="讨论总数 ${esc((t.posts && t.posts.comment_count) == null ? '—' : t.posts.comment_count)}"><div><h2>书荒讨论</h2></div><span class="section-count">${posts.length} 条</span></div>
          ${topicPostsHtml(posts)}
          ${postMore}
        </section>`;
    }
    const topics = (t.rank && t.rank.topics) || [];
    return `${pageHead('', '书荒话题（旧）', '旧书荒榜话题、书友热推榜与帖子。', `<button type="button" class="btn ghost" data-action="refresh-topics">${icon('refresh')} 刷新书荒榜</button>`, `书荒榜 ${topics.length} 个话题；点话题查看简介、书友热推榜与帖子。7.5.1.32 广场四 tab 请用「广场」；本页是旧书荒榜/话题模块。`)}
      ${infoNotice(`书荒榜是 ${topics.length} 个话题的名称榜，不是书籍榜；话题下提供 10 本热推书单。`)}
      ${topics.length ? topicGrid(topics) : emptyState('暂无书荒话题', '')}`;
  }

  async function loadTopicsRank(bypassCache = false) {
    const seq = ++state.topics.seq;
    state.topics.action = 'rank';
    state.topics.topicId = null;
    state.topics.detail = null;
    state.topics.posts = null;
    state.topics.loading = true;
    state.topics.error = null;
    render();
    try {
      const params = { action: 'rank' };
      if (bypassCache) params.refresh = 1;
      const data = await apiGet('/api/topics', params);
      if (seq !== state.topics.seq) return;
      state.topics.loading = false;
      state.topics.rank = data;
    } catch (err) {
      if (seq !== state.topics.seq) return;
      state.topics.loading = false;
      state.topics.error = err.message;
    }
    render();
  }

  async function loadTopicDetail(topicId, postsOffset = 0, append = false) {
    const seq = append ? state.topics.seq : ++state.topics.seq;
    if (append) {
      state.topics.postsLoading = true;
    } else {
      state.topics.action = 'detail';
      state.topics.topicId = String(topicId);
      state.topics.detail = null;
      state.topics.posts = null;
      state.topics.loading = true;
    }
    state.topics.error = null;
    render();
    try {
      let detail, posts;
      if (append) {
        posts = await apiGet('/api/topics', {
          action: 'posts', topicId: String(topicId), offset: postsOffset, count: 20,
          sort: 'smart_hot', sessionId: state.topics.posts.session_id || '',
        });
      } else {
        [detail, posts] = await Promise.all([
          apiGet('/api/topics', { action: 'detail', topicId: String(topicId) }),
          apiGet('/api/topics', { action: 'posts', topicId: String(topicId), offset: 0, count: 20, sort: 'smart_hot' }),
        ]);
      }
      if (seq !== state.topics.seq) return;
      cachePayload(detail || {});
      cachePayload(posts || {});
      if (append) {
        const oldPosts = (state.topics.posts && state.topics.posts.posts) || [];
        const incoming = (posts && posts.posts) || [];
        const seen = new Set(oldPosts.map(p => String(p.comment_id)));
        state.topics.posts = {
          ...state.topics.posts, ...posts,
          posts: oldPosts.concat(incoming.filter(p => !seen.has(String(p.comment_id)))),
        };
        state.topics.postsLoading = false;
      } else {
        state.topics.detail = detail;
        state.topics.posts = posts;
        state.topics.loading = false;
      }
    } catch (err) {
      if (seq !== state.topics.seq) return;
      state.topics.loading = false;
      state.topics.postsLoading = false;
      state.topics.error = err.message;
    }
    render();
  }

  async function loadTopicPostsMore() {
    const posts = state.topics.posts;
    if (!posts || !posts.has_more || posts.next_offset == null || state.topics.postsLoading) return;
    await loadTopicDetail(state.topics.topicId, Number(posts.next_offset), true);
  }

  async function activateAuthorView() {
    if (state.author.id && !state.author.result && !state.author.loading) {
      await loadAuthorWorks(state.author.id, state.author.name);
    } else {
      render();
    }
  }

  async function activateTopicsView() {
    if (state.topics.topicId && state.topics.action === 'detail') {
      if (!state.topics.detail && !state.topics.loading) {
        await loadTopicDetail(state.topics.topicId);
      } else {
        render();
      }
    } else if (!state.topics.rank && !state.topics.loading) {
      await loadTopicsRank();
    } else {
      render();
    }
  }

  // -------------------------------------------------------------------------
  // App 搜索
  // -------------------------------------------------------------------------
  const SEARCH_TABS = [
    { label: '综合', value: '1' }, { label: '听书', value: '2' },
    { label: '书籍', value: '3' }, { label: '社区', value: '4' },
    { label: '全文', value: '5' }, { label: '用户', value: '6' },
    { label: '漫画', value: '8' }, { label: '短剧', value: '11' },
    { label: '买书', value: '13' }, { label: '漫剧', value: '19' },
  ];

  function renderSearchResult() {
    const s = state.search;
    if (s.loading && !s.result) return skeletonGrid(10);
    if (s.error) return errorNotice(s.error, 'retry-search');
    const result = s.result;
    if (!result) {
      return `<div class="panel">${emptyState('输入关键词开始搜索', '支持 App 搜索联想与书籍搜索，搜索结果可直接打开详情和加入下载队列。')}</div>`;
    }
    if (result.source === 'app_search_suggest') {
      const suggestions = result.suggestions || [];
      const categories = result.category_suggestions || [];
      const normal = suggestions.filter(item => !(item.tag || []).includes('分类'));
      return `<section class="rec-section">
        <div class="section-heading"><div><span class="section-kicker">搜索联想</span><h2>${esc(result.query || '')}</h2></div><span class="section-count">${suggestions.length} 条</span></div>
        ${categories.length ? `<div class="search-category-box" title="分类书单（App 搜索联想分类标签）：点击后走 search/tab + search_source_id。"><div class="suggest-list">${categories.map(item => `<button type="button" class="suggest-chip category-chip" data-action="search-category" data-query="${esc(item.name || '')}" data-source-id="${esc(item.search_source_id || '')}"><strong>${esc(item.name || '')} <small>[分类]</small></strong></button>`).join('')}</div></div>` : ''}
        <div class="suggest-list">${normal.length
          ? normal.map(item => `<button type="button" class="suggest-chip" data-action="search-suggestion" data-query="${esc(item.name || item.keyword || '')}"><strong>${esc(item.name || item.keyword || '')}</strong><small>${esc(item.word_type_str || '')}</small></button>`).join('')
          : '<span class="muted">没有更多普通联想词。</span>'}</div>
      </section>`;
    }
    const books = result.books || [];
    const more = result.has_more && result.next_offset != null
      ? `<div class="load-more-row"><button type="button" class="btn load-more" data-action="load-search-more" ${s.loading ? 'disabled' : ''}>${s.loading ? '加载中…' : '加载更多搜索结果'}</button></div>`
      : '';
    const rows = result.selector_rows || [];
    const selected = String(s.selectedItems || '').split(',').filter(Boolean);
    const filterNames = new Map();
    rows.forEach(row => (row.items || []).forEach(item => {
      filterNames.set(String(item.selector_item_id), item.name || String(item.selector_item_id));
    }));
    const selectedNames = selected.map(id => filterNames.get(id) || id);
    const filters = rows.length ? `<section class="panel search-filters">
      <div class="search-filter-head"><div><strong>筛选条件</strong><details class="page-note"><summary>说明</summary><div class="page-note-body">点击切换（selected_items 逗号拼接），同维度覆盖或叠加由服务端处理，来源：当前搜索返回的 selector_rows。</div></details></div>${selected.length ? `<button type="button" class="btn ghost" data-action="clear-search-filters">清空筛选</button>` : ''}</div>
      ${rows.map(row => `<div class="search-filter-row"><span class="search-filter-label">${esc(row.row_name || '')}</span><div class="rank-chips">${(row.items || []).map(it => `<button type="button" class="rank-chip${selected.includes(String(it.selector_item_id)) ? ' active' : ''}" data-action="toggle-search-filter" data-id="${esc(it.selector_item_id)}" title="${esc(it.name || '')} · selected_items ${esc(it.selector_item_id)}"><span>${esc(it.name || '')}</span></button>`).join('')}</div></div>`).join('')}
    </section>` : '';
    const resultNoteParts = [];
    if (result.tab_title || result.tab_type != null) {
      resultNoteParts.push(`搜索 Tab：${result.tab_title || ''}${result.tab_type != null ? ` · tab_type ${result.tab_type}` : ''}`);
    }
    if (result.search_source_id) {
      const categoryName = (result.category && result.category.name) || result.query || '';
      resultNoteParts.push(`分类书单：${categoryName} · search_source_id ${result.search_source_id}（算法推荐，非严格名次榜）`);
    }
    const resultNote = resultNoteParts.length
      ? `<details class="page-note"><summary>数据说明</summary><div class="page-note-body">${resultNoteParts.map(esc).join('<br>')}</div></details>`
      : '';
    return `<section class="rec-section">
      <div class="section-heading"><div>${result.search_source_id ? '<span class="section-kicker">分类书单</span>' : ''}<h2>${esc(result.query || '')}</h2>${resultNote}</div><span class="section-count">${books.length} 本</span></div>
      ${filters}
      ${selected.length ? `<p class="selected-filters">当前筛选：${selectedNames.map(esc).join(' · ')}</p>` : ''}
      ${books.length ? bookGrid(books) : emptyState('没有找到书籍', '换一个关键词、筛选条件或搜索 Tab 试试。')}
      ${more}
    </section>`;
  }

  function renderSearchView() {
    setPageTitle('搜索');
    const s = state.search;
    const controls = `<section class="panel filter-panel">
      <label class="filter-group grow">
        <span class="filter-label">关键词</span>
        <input id="search-query" type="search" value="${esc(s.query || '')}" placeholder="输入书名、作者或关键词">
      </label>
      <label class="filter-group">
        <span class="filter-label">搜索 Tab</span>
        <select id="search-tab">${selectOptions(SEARCH_TABS, s.tabType)}</select>
      </label>
      <button type="button" class="btn primary align-end" data-action="do-search">${icon('search')} 搜索书籍</button>
      <button type="button" class="btn ghost align-end" data-action="do-search-suggest">搜索联想</button>
    </section>`;
    return `${pageHead('', '搜索', '搜索书名、作者与分类标签。', '', '匿名 App 搜索：联想与书籍搜索（默认 tab_type=3）；搜索结果可查看详情并加入下载队列。')}
      ${controls}
      <div class="stage">${renderSearchResult()}</div>`;
  }

  async function runSearch(mode, append = false) {
    const input = document.getElementById('search-query');
    const tabEl = document.getElementById('search-tab');
    const query = (input ? input.value : state.search.query || '').trim();
    if (!query) {
      toast('请输入搜索关键词', 'error');
      return;
    }
    const oldQuery = state.search.query || '';
    if (mode === 'books' && !append && query !== oldQuery) {
      state.search.selectedItems = '';
      state.search.searchSourceId = '';
      state.search.clickedContent = '';
    }
    state.search.query = query;
    if (tabEl) state.search.tabType = tabEl.value;
    if (mode === 'suggest') {
      state.search.mode = 'suggest';
      append = false;
    } else if (state.search.mode !== 'suggest') {
      state.search.mode = 'books';
    } else if (!append) {
      state.search.mode = 'books';
    }
    state.search.mode = mode;
    const seq = ++state.search.seq;
    const oldResult = append ? state.search.result : null;
    const offset = append && oldResult ? Number(oldResult.next_offset || 0) : 0;
    state.search.loading = true;
    state.search.error = null;
    if (!append) state.search.result = null;
    render();
    try {
      const params = { q: query };
      if (mode === 'suggest') {
        params.suggest = '1';
      } else {
        params.tabType = state.search.tabType;
        params.offset = offset;
        if (state.search.selectedItems) params.selectedItems = state.search.selectedItems;
        if (state.search.searchSourceId) params.searchSourceId = state.search.searchSourceId;
        if (state.search.clickedContent) params.clickedContent = state.search.clickedContent;
        if (append && oldResult) {
          if (oldResult.search_id) params.searchId = oldResult.search_id;
          if (oldResult.passback != null) params.passback = oldResult.passback;
        }
      }
      const data = await apiGet('/api/search', params);
      if (seq !== state.search.seq) return;
      cachePayload(data);
      if (append && oldResult) {
        state.search.result = {
          ...data,
          books: uniqueBooks(oldResult.books || [], data.books || []),
        };
      } else {
        state.search.result = data;
      }
      state.search.loading = false;
    } catch (err) {
      if (seq !== state.search.seq) return;
      state.search.loading = false;
      state.search.error = err.message;
    }
    render();
  }

  async function loadSearchMore() {
    const result = state.search.result;
    if (!result || result.source !== 'app_search' || !result.has_more || state.search.loading) return;
    await runSearch('books', true);
  }

  // -------------------------------------------------------------------------
  // 下载队列
  // -------------------------------------------------------------------------
  function isActiveJob(job) {
    return job && (job.status === 'queued' || job.status === 'running');
  }

  function updateDownloadBadge() {
    const active = (state.downloads.jobs || []).filter(isActiveJob).length;
    if (!downloadBadge) return;
    downloadBadge.textContent = active ? String(active) : '';
    downloadBadge.classList.toggle('show', active > 0);
  }

  function jobStatusLabel(status) {
    return ({
      queued: '等待中', running: '下载中', done: '已完成',
      partial: '部分完成', failed: '失败',
    }[status] || status || '未知');
  }

  function jobTitle(job) {
    const items = job.items || [];
    const first = items.find(item => item.title);
    if (first) {
      return items.length > 1 ? `${first.title} 等 ${items.length} 本` : first.title;
    }
    return job.current_book_id ? `书号 ${job.current_book_id}` : `书号 ${(items[0] && items[0].book_id) || '—'}`;
  }

  function jobCardHtml(job) {
    const options = job.options || {};
    const items = job.items || [];
    const rangeText = (options.start != null || options.end != null)
      ? `章节 ${options.start != null ? options.start : 1}–${options.end != null ? options.end : '末章'}`
      : '整本下载';
    const optionBits = [];
    if (options.overwrite === true) optionBits.push('覆盖同名文件');
    else if (options.overwrite === false) optionBits.push('保留同名文件');
    if (options.indent === false) optionBits.push('不缩进');
    else if (options.indent === true) optionBits.push('段落缩进');
    const progress = Math.max(0, Math.min(100, Number(job.progress) || 0));
    const itemHtml = items.map((item, index) => {
      const title = item.title || `书号 ${item.book_id}`;
      let detail = '';
      if (item.status === 'done') {
        detail = `${item.chapters != null ? item.chapters : '?'} 章${item.missing && item.missing.length ? ` · 缺失 ${item.missing.length} 章` : ''}`;
      } else if (item.status === 'failed') {
        detail = '下载失败';
      } else if (item.status === 'running') {
        detail = '正在下载…';
      } else {
        detail = '等待中';
      }
      let side;
      if (item.status === 'done' && item.file) {
        const href = `/api/downloads/${encodeURIComponent(job.id)}/file/${index}`;
        side = `<a class="btn btn-sm primary" href="${href}" download>${icon('download')} 保存 TXT</a>`;
      } else if (item.status === 'failed') {
        side = `<span class="item-error" title="${esc(item.error || '')}">${esc(item.error || '失败')}</span>`;
      } else if (item.status === 'running') {
        side = `<span class="item-running"><span class="tiny-spinner"></span>下载中</span>`;
      } else {
        side = `<span class="muted small">排队中</span>`;
      }
      return `<div class="job-item ${esc(item.status || '')}">
        <div class="job-item-main">
          <div class="job-item-title">${esc(title)}</div>
          <div class="job-item-sub">${esc(detail)}</div>
        </div>
        <div class="job-item-side">${side}</div>
      </div>`;
    }).join('');
    return `<article class="job-card" data-status="${esc(job.status || '')}" title="任务 ID：${esc(job.id || '')}">
      <div class="job-head">
        <div>
          <div class="job-title-row"><h3>${esc(jobTitle(job))}</h3></div>
          <div class="job-sub">${formatTime(job.created_at)} 创建 · ${esc(rangeText)}${optionBits.length ? ` · ${esc(optionBits.join(' · '))}` : ''}</div>
        </div>
        <span class="status-badge ${esc(job.status || '')}">${esc(jobStatusLabel(job.status))}</span>
      </div>
      <div class="progress-track"><span style="width:${progress}%"></span></div>
      <div class="job-progress-line"><span>${progress}%</span><span>完成 ${job.done_books || 0} / ${job.total_books || 0}${job.failed_books ? ` · 失败 ${job.failed_books}` : ''}</span></div>
      <div class="job-items">${itemHtml}</div>
    </article>`;
  }

  // -------------------------------------------------------------------------
  // 本地书架
  // -------------------------------------------------------------------------
  function shelfFilteredBooks() {
    const q = state.shelf.query.trim().toLowerCase();
    if (!q) return state.shelf.books;
    return state.shelf.books.filter(entry => {
      const hay = [entry.title, entry.book_short_name, entry.author, entry.category, entry.abstract]
        .map(x => String(x || '')).join(' ').toLowerCase();
      return hay.includes(q);
    });
  }

  function shelfCardHtml(entry) {
    const id = esc(String(entry.book_id || ''));
    const title = esc(entry.title || '未命名');
    const author = esc(entry.author || '未知作者');
    const offline = entry.offline || { status: 'none' };
    const statusClass = ['ready', 'failed', 'stale', 'queued', 'saving'].includes(offline.status) ? offline.status : 'none';
    const statusText = offlineLabel(entry);
    const score = displayScore(entry);
    const word = formatWord(entry);
    const read = formatRead(entry);
    const busy = state.shelf.busy && state.shelf.busy.has('offline:' + String(entry.book_id));
    const previous = previousOfflineSuccess(entry);
    const hasSavedFile = offlineFileAvailable(entry);
    let offlineButton = '';
    if (hasSavedFile) {
      const label = offline.status === 'ready' ? '下载离线 TXT' : '下载已保存 TXT';
      offlineButton = `<a class="btn btn-sm primary shelf-txt-btn" href="/api/bookshelf/${encodeURIComponent(id)}/file" download>${icon('download')} ${label}</a>`;
    }
    if (offline.status === 'queued' || offline.status === 'saving') {
      offlineButton += `<button type="button" class="btn btn-sm shelf-saving-btn" disabled><span class="tiny-spinner"></span> ${esc(statusText)}</button>`;
    } else if (offline.status !== 'ready') {
      const label = offline.status === 'failed' || offline.status === 'stale' ? '重新离线保存' : '离线保存全文';
      offlineButton += `<button type="button" class="btn btn-sm ${hasSavedFile ? 'ghost' : 'primary'}" data-action="save-offline" data-book-id="${id}" ${busy ? 'disabled' : ''}>${icon('download')} ${esc(label)}</button>`;
    }
    let detail = '';
    if (offline.status === 'ready') {
      detail = `${offline.chapters != null ? esc(String(offline.chapters)) + ' 章 · ' : ''}${offline.bytes != null ? esc((Number(offline.bytes) / 1024).toFixed(1)) + ' KB' : ''}${offline.saved_at ? ' · ' + esc(formatTime(offline.saved_at)) : ''}`;
    } else if (offline.status === 'failed' && offline.error) {
      detail = esc(offline.error);
    }
    const savedInfo = previous || offline;
    if (hasSavedFile && offline.status !== 'ready') {
      const savedBits = [];
      if (savedInfo.chapters != null) savedBits.push(`${esc(String(savedInfo.chapters))} 章`);
      if (savedInfo.bytes != null) savedBits.push(`${esc((Number(savedInfo.bytes) / 1024).toFixed(1))} KB`);
      if (savedInfo.saved_at) savedBits.push(esc(formatTime(savedInfo.saved_at)));
      detail += `${detail ? ' · ' : ''}上次成功：${savedBits.join(' · ')}`;
    }
    return `<article class="shelf-card" data-book-id="${id}" title="书号 ${id}">
      <button type="button" class="shelf-cover cover-wrap" data-action="open-shelf-book" data-book-id="${id}" aria-label="查看《${title}》本地快照" style="--cover-hue:${coverHue(entry.title)}">
        ${safeCover(entry.cover)
          ? `<img class="cover-img" src="${esc(safeCover(entry.cover))}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-cover-title="${esc(entry.title || '书')}" data-cover-author="${esc(entry.author || '')}">`
          : coverPlaceholderHtml(entry)}
        <span class="shelf-cover-tag">本地快照</span>
      </button>
      <div class="shelf-card-body">
        <div class="shelf-card-top">
          <div class="shelf-title-wrap">
            <h3>${title}</h3>
            <p class="shelf-author">${author}${entry.category ? ` · ${esc(entry.category)}` : ''}${entry.status ? ` · ${esc(entry.status)}` : ''}</p>
          </div>
          <span class="shelf-state ${statusClass}" title="${esc(detail || statusText)}">${esc(statusText)}</span>
        </div>
        <div class="shelf-meta">
          ${score ? `<span class="meta-score">★ ${esc(score)}</span>` : ''}
          ${word ? `<span>${esc(word)}</span>` : ''}
          ${read ? `<span>${esc(read)}</span>` : ''}
          <span>收藏于 ${esc(formatTime(entry.added_at))}</span>
        </div>
        <p class="shelf-abstract">${esc(entry.abstract || '已保存元数据快照；点击“查看详情”可看本地详情与书评。')}</p>
        <div class="shelf-card-foot">
          <div class="shelf-actions">
            <button type="button" class="btn btn-sm" data-action="open-shelf-book" data-book-id="${id}">${icon('book')} 查看详情</button>
            ${offlineButton}
            <button type="button" class="btn btn-sm ghost" data-action="refresh-shelf-snapshot" data-book-id="${id}" title="从 App 详情接口重新获取并覆盖本地快照">${icon('refresh')} 更新快照</button>
            <button type="button" class="btn btn-sm ghost shelf-remove" data-action="remove-shelf" data-book-id="${id}" title="移出书架；已下载的 TXT 仍保留在原位置">移出</button>
          </div>
          ${detail ? `<span class="shelf-offline-detail">${detail}</span>` : ''}
        </div>
      </div>
    </article>`;
  }

  function renderShelfView() {
    setPageTitle('我的书架');
    const all = state.shelf.books || [];
    const filtered = shelfFilteredBooks();
    const readyCount = all.filter(entry => offlineFileAvailable(entry)).length;
    const pendingCount = all.filter(entry => ['queued', 'saving'].includes((entry.offline || {}).status)).length;
    let body;
    if (state.shelf.loading && !state.shelf.loaded) {
      body = `<div class="shelf-grid">${Array.from({ length: 3 }).map(() => `<div class="shelf-card shelf-skeleton"><div class="skeleton-cover"></div><div class="shelf-card-body"><div class="skeleton-line wide"></div><div class="skeleton-line"></div><div class="skeleton-line short"></div></div></div>`).join('')}</div>`;
    } else if (!all.length) {
      body = `<div class="panel shelf-empty-panel">${emptyState('书架还是空的', '点书籍右上角的书签图标即可收藏，之后可离线保存整本 TXT。', 'goto-app', '去逛逛榜单')}</div>`;
    } else if (!filtered.length) {
      body = `<div class="panel">${emptyState('没有匹配的书', `书架里没有标题/作者/简介包含“${state.shelf.query}”的书。`, 'clear-shelf-search', '清除筛选')}</div>`;
    } else {
      body = `<div class="shelf-grid">${filtered.map(shelfCardHtml).join('')}</div>`;
    }
    return `${pageHead('', '我的书架', '本地保存的书籍与离线下载。', `<button type="button" class="btn ghost" data-action="refresh-shelf">${icon('refresh')} 刷新书架</button>`, '收藏保存在本地书架：先保存元数据快照，再按需离线保存整本 TXT。上游下架或详情失效后，本地快照仍可查看。本地索引 shelf.json · snapshots/（位置由启动配置决定）。')}
      <div class="shelf-toolbar panel">
        <div class="shelf-summary">
          <span class="shelf-pill"><strong>${all.length}</strong> 本收藏</span>
          <span class="shelf-pill ready"><strong>${readyCount}</strong> 本已离线全文</span>
          ${pendingCount ? `<span class="shelf-pill saving"><span class="tiny-spinner"></span> ${pendingCount} 本保存中</span>` : ''}
        </div>
        <label class="search-box shelf-search">${icon('search')}<input id="shelf-search" type="search" value="${esc(state.shelf.query)}" placeholder="搜索书架：书名 / 作者 / 分类" autocomplete="off" aria-label="搜索本地书架"></label>
      </div>
      ${state.shelf.error ? errorNotice(state.shelf.error, 'refresh-shelf') : ''}
      <div id="shelf-results">${body}</div>`;
  }

  function renderDownloadsView() {
    setPageTitle('下载任务');
    const jobs = state.downloads.jobs || [];
    const content = jobs.length
      ? `<div class="jobs-list">${jobs.map(jobCardHtml).join('')}</div>`
      : `<div class="panel">${emptyState('还没有下载任务', '打开任意书籍的下载区，再点「加入下载队列」。', 'goto-app', '去看看榜单')}</div>`;
    return `${pageHead('', '下载任务', '后台下载任务与 TXT 文件。', `<button type="button" class="btn ghost" data-action="refresh-downloads">${icon('refresh')} 刷新</button>`, '后台按顺序执行整本下载，完成后可保存 TXT。')}
      ${state.downloads.error ? errorNotice(state.downloads.error, 'refresh-downloads') : ''}
      ${content}`;
  }

  async function refreshJobs() {
    try {
      const data = await apiGet('/api/downloads');
      const jobs = data.jobs || [];
      const signature = JSON.stringify(jobs.map(job => [
        job.id, job.status, job.progress, job.done_books, job.failed_books,
        (job.items || []).map(item => [item.status, item.title || '', item.file || '', item.error || '', item.chapters || 0]),
      ]));
      const changed = signature !== state.downloads.signature;
      const hadError = !!state.downloads.error;
      state.downloads.jobs = jobs;
      state.downloads.signature = signature;
      state.downloads.error = null;
      updateDownloadBadge();
      if (state.view === 'downloads' && (changed || hadError)) {
        render();
      }
    } catch (err) {
      state.downloads.error = err.message;
      if (state.view === 'downloads') render();
    }
    clearTimeout(state.downloads.pollTimer);
    const active = (state.downloads.jobs || []).some(isActiveJob);
    state.downloads.pollTimer = setTimeout(refreshJobs, active ? 1200 : 5000);
  }

  // -------------------------------------------------------------------------
  // 书籍详情 / 下载表单
  // -------------------------------------------------------------------------
  function tagList(book) {
    const values = [];
    const add = value => {
      String(value || '').split(/[,，|]/).map(x => x.trim()).filter(Boolean).forEach(x => {
        if (!values.includes(x)) values.push(x);
      });
    };
    if (book.category) add(book.category);
    if (book.tags) add(book.tags);
    return values.slice(0, 10);
  }

  function formatStat(label, value, title = '') {
    const titleAttr = title ? ` title="${esc(title)}"` : '';
    const valueText = value || '—';
    return `<div class="stat"${titleAttr}><span>${esc(label)}</span><strong title="${esc(title || valueText)}">${esc(valueText)}</strong></div>`;
  }

  function detailTimesHtml(modal) {
    const detail = modal.detail;
    if (!detail) {
      if (modal.detailLoading) {
        return '<div class="detail-times-loading"><span class="tiny-spinner"></span> 正在加载作品时间与更多信息…</div>';
      }
      if (modal.detailError) {
        return `<div class="detail-inline-error">时间与详情加载失败：${esc(modal.detailError)} <button type="button" class="link-btn" data-action="retry-book-detail">重试</button></div>`;
      }
      return '';
    }
    const items = [
      ['创建时间', formatDateTime(detail.created_at)],
      ['最近更新', formatDateTime(detail.updated_at)],
      ['末章更新', formatDateTime(detail.last_chapter_update_at)],
      ['最早上线', formatDateTime(detail.first_online_at)],
      ['完结时间', formatDateTime(detail.finished_at)],
    ].filter(([, value]) => value && value !== '—');
    if (!items.length) return '';
    const source = detail.updated_at_source ? ` title="最近更新取自 ${esc(detail.updated_at_source)}"` : '';
    return `<dl class="detail-times"${source}>${items.map(([label, value]) => `<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>`;
  }

  function detailExtraHtml(detail) {
    if (!detail) return '';
    const items = [];
    if (detail.read_count_all != null) items.push(['累计阅读', formatCount(detail.read_count_all)]);
    if (detail.all_bookshelf_count != null) items.push(['书架收藏', formatCount(detail.all_bookshelf_count)]);
    if (detail.listen_count != null) items.push(['听书人数', formatCount(detail.listen_count)]);
    if (!items.length) return '';
    return `<div class="detail-extra">${items.map(([k, v]) => `<span class="extra-pill"><span>${esc(k)}</span><strong>${esc(v)}</strong></span>`).join('')}</div>`;
  }

  function reviewCardHtml(item) {
    const avatar = safeCover(item.user_avatar);
    const name = item.user_name || '匿名读者';
    const score = item.score != null && String(item.score).trim() !== '' ? `${item.score} 分` : '—';
    const meta = [formatDateTime(item.created_at)];
    if (item.score_suffix_text) meta.push(item.score_suffix_text);
    const statBits = [
      `赞 ${formatCount(item.digg_count != null ? item.digg_count : 0)}`,
      `回复 ${formatCount(item.reply_count != null ? item.reply_count : 0)}`,
    ];
    return `<article class="review-card">
      <div class="review-head">
        <span class="review-avatar"><i>${esc(Array.from(name)[0] || '读')}</i>${avatar ? `<img src="${esc(avatar)}" alt="" referrerpolicy="no-referrer" onerror="this.style.display='none'">` : ''}</span>
        <div class="review-author">
          <strong>${esc(name)}</strong>
          <span>${esc(meta.join(' · '))}</span>
        </div>
        <span class="review-score">${esc(score)}</span>
      </div>
      <p class="review-text">${esc(item.text || '（无正文）')}</p>
      <div class="review-foot">
        <span>${esc(statBits.join(' · '))}</span>
        ${item.is_author_stick ? '<span class="review-pin">置顶</span>' : ''}
      </div>
    </article>`;
  }

  function reviewsSectionHtml() {
    const modal = state.modal;
    const stats = modal.commentsStats;
    let summary = '';
    if (stats) {
      const bits = [];
      if (stats.score_count != null) {
        const countText = `${formatCount(stats.score_count)} 人点评`;
        const normalizedCount = countText.replace(/[\s,]/g, '');
        const scoreText = String(stats.score_text || '').trim();
        const extra = scoreText && scoreText.replace(/[\s,]/g, '') !== normalizedCount
          ? `（${scoreText}）` : '';
        bits.push(countText + extra);
      } else if (stats.score_text) {
        bits.push(stats.score_text);
      }
      if (stats.comment_count != null) bits.push(`${formatCount(stats.comment_count)} 条书评`);
      summary = bits.join(' · ');
    }
    if (modal.commentsSort !== 'smart') {
      summary = summary ? `${summary} · 当前按最新发布排序` : '当前按最新发布排序（暂无统计）';
    } else if (!summary && modal.commentsLoading) {
      summary = '正在加载点评人数与书评…';
    }
    const sortButtons = `
      <div class="segmented review-sort" role="group" aria-label="书评排序">
        <button type="button" class="segmented-btn${modal.commentsSort === 'smart' ? ' active' : ''}" data-action="set-comment-sort" data-sort="smart" aria-pressed="${modal.commentsSort === 'smart'}">智能热门</button>
        <button type="button" class="segmented-btn${modal.commentsSort === 'latest' ? ' active' : ''}" data-action="set-comment-sort" data-sort="latest" aria-pressed="${modal.commentsSort === 'latest'}">最新书评</button>
      </div>`;
    let body = '';
    if (modal.commentsLoading && !modal.comments.length) {
      body = '<div class="review-loading"><span class="tiny-spinner"></span> 正在加载书评…</div>';
    } else if (modal.comments.length) {
      body = modal.comments.map(reviewCardHtml).join('');
    } else if (modal.commentsLoaded && !modal.commentsError) {
      body = '<div class="review-empty">这本书暂时没有可展示的书评。</div>';
    }
    const error = modal.commentsError
      ? `<div class="review-error">书评加载失败：${esc(modal.commentsError)} <button type="button" class="link-btn" data-action="retry-comments">重试</button></div>`
      : '';
    let footer = '';
    if (modal.comments.length && modal.commentsHasMore) {
      footer = `<div class="review-more-wrap"><button type="button" class="btn ghost review-more" data-action="load-more-comments" ${modal.commentsLoadingMore ? 'disabled' : ''}>${modal.commentsLoadingMore ? '<span class="tiny-spinner"></span> 加载中…' : '加载更多书评'}</button></div>`;
    } else if (modal.comments.length && modal.commentsLoaded && !modal.commentsHasMore) {
      footer = '<p class="review-end">已显示全部书评</p>';
    }
    return `<section class="reviews-section" aria-label="读者书评">
      <div class="reviews-head">
        <div class="reviews-title">
          <h3>读者书评</h3>
          <p>${esc(summary || '暂无点评统计')}</p>
        </div>
        ${sortButtons}
      </div>
      <div class="reviews-list">${body}${error}</div>
      ${footer}
    </section>`;
  }

  function detailActionsHtml(modal) {
    const book = modal.book || {};
    const id = String(book.book_id || '');
    const saved = isOnShelf(id);
    const shelfTitle = saved ? '已在书架 · 点击移出' : '加入书架并保存本地快照';
    return `<button type="button" class="detail-icon-btn shelf-toggle${saved ? ' active' : ''}" data-action="toggle-shelf" data-book-id="${esc(id)}" aria-pressed="${saved}" title="${esc(shelfTitle)}" aria-label="${esc(shelfTitle)}">${icon('bookmark')}</button>
      <button type="button" class="detail-icon-btn" data-action="modal-jump" data-target="modal-download" title="下载" aria-label="下载">${icon('download')}</button>`;
  }

  function shelfModalBarHtml(modal) {
    const book = modal.book || {};
    const id = String(book.book_id || '');
    if (!isOnShelf(id)) return '';
    const entry = shelfEntryFor(id) || modal.shelfEntry || null;
    const offline = (entry && entry.offline) || { status: 'none' };
    const statusText = offlineLabel(entry);
    const hasSavedFile = offlineFileAvailable(entry);
    let actions = '';
    if (hasSavedFile) {
      actions += `<a class="shelf-offline-link" href="/api/bookshelf/${encodeURIComponent(id)}/file" download>${icon('download')} ${offline.status === 'ready' ? '下载离线 TXT' : '下载已保存 TXT'}</a>`;
    }
    if (offline.status === 'queued' || offline.status === 'saving') {
      actions += `<span class="shelf-offline-saving"><span class="tiny-spinner"></span> ${esc(statusText)}</span>`;
    } else if (offline.status !== 'ready') {
      const label = offline.status === 'failed' || offline.status === 'stale' ? '重新离线保存' : '离线保存全文';
      actions += `<button type="button" class="shelf-offline-link" data-action="save-offline" data-book-id="${esc(id)}">${icon('download')} ${esc(label)}</button>`;
    }
    actions += `<button type="button" class="shelf-offline-link" data-action="refresh-shelf-snapshot" data-book-id="${esc(id)}">${icon('refresh')} 更新快照</button>`;
    actions += `<button type="button" class="shelf-offline-link shelf-remove" data-action="remove-shelf" data-book-id="${esc(id)}">移出书架</button>`;
    let hint = '';
    if (offline.status === 'ready') {
      const details = [];
      if (offline.chapters != null) details.push(`${offline.chapters} 章`);
      if (offline.bytes != null) details.push(`${(Number(offline.bytes) / 1024).toFixed(1)} KB`);
      hint = `已保存到本地${details.length ? `（${details.join(' · ')}）` : ''}。`;
    } else if (offline.status === 'failed') {
      hint = offline.error
        ? `本次离线保存失败：${offline.error}。${hasSavedFile ? '上次成功保存的 TXT 仍可下载。' : '本地元数据快照仍在。'}`
        : '离线保存失败。';
    } else if (offline.status === 'stale') {
      hint = '先前的离线 TXT 文件已不存在；可重新离线保存。';
    } else if (offline.status === 'queued' || offline.status === 'saving') {
      hint = hasSavedFile ? '正在后台更新离线全文；上次成功保存的 TXT 仍可下载。' : '正在后台保存离线全文；可关闭弹窗，任务不会中断。';
    } else if (hasSavedFile) {
      hint = '上次成功保存的 TXT 仍可下载；可再次更新离线全文。';
    } else {
      hint = '尚未离线保存全文。';
    }
    return `<div class="shelf-offline-head"><span class="shelf-offline-state ${esc(offline.status || 'none')}">${esc(statusText)}</span><p>${esc(hint)}</p></div>
      <div class="shelf-offline-actions">${actions}</div>`;
  }

  // The modal shell is mounted once per open. Async responses only patch the
  // regions that changed; the cover <img>, the card and the download inputs are
  // never recreated. This avoids re-triggering `modal-in` and image decode flashes.
  let modalMountedSeq = 0;

  function modalShellHtml() {
    return `<div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      <div class="modal-sticky-head">
        <div class="modal-topbar">
          <span class="modal-topbar-meta meta-mono" id="modal-eyebrow"></span>
          <button type="button" class="modal-close" data-action="close-modal" aria-label="关闭">${icon('close')}</button>
        </div>
        <nav class="modal-section-nav" aria-label="书籍详情分区">
          <button type="button" class="modal-section-link active" data-action="modal-jump" data-target="modal-identity" aria-current="location">概览</button>
          <button type="button" class="modal-section-link" data-action="modal-jump" data-target="modal-synopsis">简介</button>
          <button type="button" class="modal-section-link" data-action="modal-jump" data-target="modal-metrics">数据</button>
          <button type="button" class="modal-section-link" data-action="modal-jump" data-target="modal-download">下载</button>
          <button type="button" class="modal-section-link" data-action="modal-jump" data-target="modal-reviews">书评</button>
        </nav>
      </div>
      <div class="book-detail" id="modal-identity">
        <div class="detail-cover cover-wrap" id="modal-cover"></div>
        <div class="detail-info">
          <div class="detail-actions" id="modal-actions"></div>
          <h2 id="modal-title"></h2>
          <p class="detail-author" id="modal-author"></p>
          <div id="modal-short-name"></div>
          <div class="detail-tags" id="modal-tags"></div>
        </div>
      </div>
      <div class="detail-synopsis-wrap" id="modal-synopsis">
        <h3 class="detail-section-title">作品简介</h3>
        <div class="abstract" id="modal-abstract"></div>
      </div>
      <div class="detail-metrics-panel" id="modal-metrics">
        <div class="detail-stats" id="modal-stats"></div>
        <div id="modal-extra"></div>
        <div id="modal-times"></div>
        <details class="modal-data-note">
          <summary>数据说明</summary>
          <div class="modal-data-note-body" id="modal-data-note"></div>
        </details>
      </div>
      <div class="download-form" id="modal-download">
        <div class="form-heading">
          <h3>下载为 TXT</h3>
          <p>章节留空为整本；任务可在「下载任务」查看。</p>
        </div>
        <div class="form-fields">
          <label class="field compact-field"><span>起始章（可选）</span><input id="dl-start" type="number" min="1" step="1" placeholder="1"></label>
          <label class="field compact-field"><span>结束章（可选）</span><input id="dl-end" type="number" min="1" step="1" placeholder="全部"></label>
          <label class="check-label"><input id="dl-overwrite" type="checkbox" checked> 覆盖同名文件</label>
          <label class="check-label"><input id="dl-indent" type="checkbox" checked> 段落缩进</label>
          <button type="button" class="btn primary form-submit" id="dl-submit" data-action="submit-download">${icon('download')} 加入下载队列</button>
        </div>
        <p id="dl-error" class="form-error" hidden></p>
        <div id="modal-shelf" class="shelf-offline"></div>
      </div>
      <div id="modal-reviews"></div>
    </div>`;
  }

  function syncModalCover(modal) {
    const holder = document.getElementById('modal-cover');
    if (!holder) return;
    const book = modal.book || {};
    const src = safeCover(book.cover);
    if (holder.dataset.src === src && holder.firstChild) return;
    holder.dataset.src = src;
    holder.innerHTML = src
      ? `<img class="cover-img" src="${esc(src)}" alt="" decoding="async" referrerpolicy="no-referrer" data-cover-title="${esc(book.title || '书')}" data-cover-author="${esc(book.author || '')}">`
      : coverPlaceholderHtml(book);
  }

  function updateModalRegions() {
    const modal = state.modal;
    const book = modal.book;
    if (!book) return;
    const detail = modal.detail || {};
    const stats = modal.commentsStats || {};
    const score = displayScore(book) || '—';
    const words = formatWord(book) || '—';
    const readFull = formatRead(book);
    const read = formatReadStat(book) || '—';
    const chapters = detail.chapter_count != null ? `${formatCount(detail.chapter_count)} 章` : '—';
    const statsPending = modal.commentsLoading && !modal.commentsStats;
    const scoreCount = stats.score_count != null ? formatCount(stats.score_count) : (statsPending ? '…' : '—');
    const commentCount = stats.comment_count != null ? formatCount(stats.comment_count) : (statsPending ? '…' : '—');
    const setHtml = (id, html) => { const el = document.getElementById(id); if (el) el.innerHTML = html; };
    const setText = (id, text) => { const el = document.getElementById(id); if (el) el.textContent = text; };
    setText('modal-eyebrow', modal.fromShelf ? '本地书架快照' : '书籍详情');
    setText('modal-title', book.title || '未命名');
    setText('modal-author', `${book.author || '未知作者'}${book.status ? ` · ${book.status}` : ''}`);
    const shortName = detail.book_short_name && String(detail.book_short_name).trim() && String(detail.book_short_name).trim() !== String(book.title || '').trim()
      ? `<p class="detail-short">别名：${esc(detail.book_short_name)}</p>` : '';
    setHtml('modal-short-name', shortName);
    setHtml('modal-tags', tagList(book).map(tag => `<span class="tag">${esc(tag)}</span>`).join(''));
    setHtml('modal-stats', `${formatStat('评分', score)}${formatStat('点评人数', scoreCount, stats.score_text || '')}${formatStat('书评条数', commentCount)}${formatStat('字数', words)}${formatStat('在读', read, readFull)}${formatStat('章节数', chapters)}`);
    setHtml('modal-times', detailTimesHtml(modal));
    setHtml('modal-extra', detailExtraHtml(detail));
    setHtml('modal-data-note', `<p>书籍 ID：${esc(book.book_id || '—')}</p><p>本地数据目录由启动配置决定。</p>`);
    setHtml('modal-actions', detailActionsHtml(modal));
    setHtml('modal-shelf', shelfModalBarHtml(modal));
    setHtml('modal-reviews', reviewsSectionHtml());
    setText('modal-abstract', book.abstract || '暂无简介');
    syncModalCover(modal);
  }

  function modalScrollContainer() {
    return modalRoot ? modalRoot.querySelector('.modal-card') : null;
  }

  function syncModalSectionNav() {
    const card = modalScrollContainer();
    if (!card || !modalRoot.classList.contains('open')) return;
    const links = Array.from(modalRoot.querySelectorAll('.modal-section-link'));
    const targets = links.map(link => document.getElementById(link.dataset.target)).filter(Boolean);
    if (!targets.length) return;
    const head = modalRoot.querySelector('.modal-sticky-head');
    const offset = (head ? head.offsetHeight : 0) + 18;
    const cardTop = card.getBoundingClientRect().top;
    let active = targets[0];
    targets.forEach(target => {
      if (target.getBoundingClientRect().top - cardTop <= offset) active = target;
    });
    if (card.scrollTop + card.clientHeight >= card.scrollHeight - 2) {
      active = targets[targets.length - 1];
    }
    links.forEach(link => {
      const on = link.dataset.target === active.id;
      link.classList.toggle('active', on);
      if (on) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
  }

  function jumpModalTo(targetId) {
    const card = modalScrollContainer();
    const target = document.getElementById(targetId);
    if (!card || !target) return;
    const head = modalRoot.querySelector('.modal-sticky-head');
    const offset = (head ? head.offsetHeight : 0) + 14;
    const cardTop = card.getBoundingClientRect().top;
    const top = card.scrollTop + target.getBoundingClientRect().top - cardTop - offset;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    card.scrollTo({ top: Math.max(0, top), behavior: reduce ? 'auto' : 'smooth' });
    modalRoot.querySelectorAll('.modal-section-link').forEach(link => {
      const on = link.dataset.target === targetId;
      link.classList.toggle('active', on);
      if (on) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
  }

  function applyInitialModalSection() {
    const target = state.modal && state.modal.initialSection;
    if (!target) return;
    state.modal.initialSection = '';
    window.requestAnimationFrame(() => jumpModalTo(target));
  }

  function renderModal() {
    const modal = state.modal;
    const book = modal.book;
    if (!book) {
      modalRoot.innerHTML = '';
      modalMountedSeq = 0;
      return;
    }
    const card = modalRoot.querySelector('.modal-card');
    if (!card || modalMountedSeq !== modal.seq) {
      modalRoot.innerHTML = modalShellHtml();
      modalMountedSeq = modal.seq;
    }
    updateModalRegions();
    window.requestAnimationFrame(syncModalSectionNav);
  }

  function applyModalDetail(data) {
    if (!data) return;
    state.modal.detail = data;
    const { raw, ...summary } = data || {};
    state.modal.book = { ...state.modal.book, ...summary };
    const cached = state.books.get(String(data.book_id));
    if (cached) state.books.set(String(data.book_id), { ...cached, ...summary });
  }

  function applyModalComments(data, append) {
    const incoming = Array.isArray(data.comments) ? data.comments : [];
    if (append) {
      const seen = new Set(state.modal.comments.map(item => item.comment_id));
      incoming.forEach(item => {
        if (item && !seen.has(item.comment_id)) {
          seen.add(item.comment_id);
          state.modal.comments.push(item);
        }
      });
    } else {
      state.modal.comments = incoming.slice();
      if (data.sort) state.modal.commentsSort = data.sort;
    }
    if (data.stats_available) {
      state.modal.commentsStats = {
        score_count: data.score_count,
        comment_count: data.comment_count,
        score_text: data.score_text || '',
        score: data.score || '',
        fetched_at: data.fetched_at || 0,
      };
    }
    state.modal.commentsCursor = data.next_cursor || '';
    state.modal.commentsHasMore = !!(data.has_more && data.next_cursor);
    state.modal.commentsLoaded = true;
  }

  // One request: /api/book/overview returns detail + first page of reviews +
  // local shelf entry (the server loads detail and reviews concurrently).
  async function loadModalOverview(seq, bypassCache = false) {
    const modal = state.modal;
    if (!modal.book || modal.seq !== seq) return;
    modal.detailLoading = true;
    modal.detailError = null;
    modal.commentsLoading = true;
    modal.commentsError = null;
    renderModal();
    try {
      const data = await apiGet('/api/book/overview', {
        bookId: modal.book.book_id,
        sort: modal.commentsSort,
        count: 10,
        cursor: '0',
        refresh: bypassCache ? 1 : undefined,
      });
      if (state.modal.seq !== seq || !state.modal.book) return;
      if (data.detail) applyModalDetail(data.detail);
      else state.modal.detailError = data.detail_error || '详情接口未返回数据';
      if (data.comments) applyModalComments(data.comments, false);
      else {
        state.modal.commentsError = data.comments_error || '书评接口未返回数据';
        state.modal.commentsLoaded = true;
      }
      if (data.shelf_entry) {
        state.modal.shelfEntry = data.shelf_entry;
        mergeShelfEntry(data.shelf_entry);
      }
    } catch (err) {
      if (state.modal.seq === seq) {
        state.modal.detailError = err.message || String(err);
        state.modal.commentsError = err.message || String(err);
        state.modal.commentsLoaded = true;
      }
    } finally {
      if (state.modal.seq === seq) {
        state.modal.detailLoading = false;
        state.modal.commentsLoading = false;
        renderModal();
        applyInitialModalSection();
      }
    }
  }

  async function loadModalComments(seq, sort, append) {
    const modal = state.modal;
    if (!modal.book || modal.seq !== seq) return;
    if (append && (modal.commentsLoadingMore || !modal.commentsHasMore)) return;
    const cursor = append ? modal.commentsCursor : '0';
    if (append) {
      modal.commentsLoadingMore = true;
      modal.commentsError = null;
    } else {
      modal.commentsSort = sort || 'smart';
      modal.comments = [];
      modal.commentsLoaded = false;
      modal.commentsLoading = true;
      modal.commentsLoadingMore = false;
      modal.commentsError = null;
      modal.commentsHasMore = false;
      modal.commentsCursor = '';
    }
    renderModal();
    try {
      const data = await apiGet('/api/book/comments', {
        bookId: modal.book.book_id,
        sort: modal.commentsSort,
        count: 10,
        cursor: cursor || '0',
      });
      if (state.modal.seq !== seq || !state.modal.book) return;
      applyModalComments(data, append);
    } catch (err) {
      if (state.modal.seq === seq) {
        state.modal.commentsError = err.message || String(err);
        state.modal.commentsLoaded = true;
      }
    } finally {
      if (state.modal.seq === seq) {
        state.modal.commentsLoading = false;
        state.modal.commentsLoadingMore = false;
        renderModal();
      }
    }
  }

  function openBookModal(book, options = {}) {
    if (!book) {
      toast('没有找到这本书的数据，请刷新后重试', 'error');
      return;
    }
    const shelfDetail = options.shelfDetail || null;
    pendingSelectFocusId = '';
    pendingAppcatFocusKey = '';
    modalReturnFocus = document.activeElement;
    const seq = ++modalSeqCounter;
    state.modal = createModalState();
    state.modal.seq = seq;
    state.modal.book = { ...book };
    state.modal.initialSection = options.section || '';
    modalMountedSeq = 0;
    if (shelfDetail) {
      state.modal.fromShelf = true;
      state.modal.shelfEntry = shelfDetail.entry || null;
      state.modal.detail = shelfDetail.book || { ...book };
      state.modal.detailLoading = false;
    } else {
      state.modal.detailLoading = true;
    }
    state.modal.commentsLoading = true;
    renderModal();
    modalRoot.classList.add('open');
    modalRoot.setAttribute('aria-hidden', 'false');
    document.body.classList.add('modal-open');
    window.requestAnimationFrame(() => {
      syncModalSectionNav();
      if (shelfDetail) applyInitialModalSection();
    });
    const closeBtn = modalRoot.querySelector('.modal-close');
    if (closeBtn) closeBtn.focus({ preventScroll: true });
    if (!shelfDetail) {
      loadModalOverview(seq);
    } else {
      loadModalComments(seq, 'smart', false);
    }
  }

  async function openShelfBook(bookId) {
    try {
      const detail = await apiGet(`/api/bookshelf/${encodeURIComponent(bookId)}`);
      const book = detail.book || {};
      if (detail.entry) mergeShelfEntry(detail.entry);
      const { raw, ...summary } = book;
      state.books.set(String(bookId), { ...(getBook(bookId) || {}), ...summary });
      openBookModal(book, { shelfDetail: detail });
    } catch (err) {
      toast('打开本地快照失败：' + (err.message || err), 'error');
    }
  }

  async function toggleShelfBook(bookId) {
    const id = String(bookId || '');
    if (!id) return;
    if (isOnShelf(id)) {
      await removeShelfBook(id);
      return;
    }
    const source = getBook(id) || (state.modal.book && String(state.modal.book.book_id) === id
      ? state.modal.book : null) || {};
    const { raw, ...fallback } = source;
    try {
      const data = await apiPost('/api/bookshelf', { book_id: id, book: fallback });
      mergeShelfEntry(data.entry);
      if (state.modal.book && String(state.modal.book.book_id) === id) {
        state.modal.shelfEntry = data.entry;
        renderModal();
      }
      if (state.view === 'bookshelf') render();
      if (data.warning) toast(data.warning, 'info');
      else toast('已加入书架 · 本地快照已保存', 'success');
    } catch (err) {
      toast('加入书架失败：' + (err.message || err), 'error');
    }
  }

  async function removeShelfBook(bookId) {
    const id = String(bookId || '');
    try {
      await apiDelete(`/api/bookshelf/${encodeURIComponent(id)}`);
      state.shelf.books = state.shelf.books.filter(item => String(item.book_id) !== id);
      state.shelf.ids.delete(id);
      updateShelfBadges();
      syncBookmarkButtons();
      if (state.modal.book && String(state.modal.book.book_id) === id) {
        state.modal.fromShelf = false;
        state.modal.shelfEntry = null;
        renderModal();
      }
      if (state.view === 'bookshelf') render();
      toast('已移出书架；已下载的离线 TXT 仍保留在原位置。', 'info');
    } catch (err) {
      toast('移出书架失败：' + (err.message || err), 'error');
    }
  }

  async function saveOfflineBook(bookId) {
    const id = String(bookId || '');
    try {
      const data = await apiPost(`/api/bookshelf/${encodeURIComponent(id)}/offline`, { force: false });
      if (data.entry) mergeShelfEntry(data.entry);
      if (state.modal.book && String(state.modal.book.book_id) === id) {
        state.modal.shelfEntry = data.entry || state.modal.shelfEntry;
        renderModal();
      }
      if (state.view === 'bookshelf') render();
      toast(data.already ? '离线 TXT 已存在，可在书架中取回' : '已开始后台离线保存全文，可继续浏览或关闭弹窗', 'success');
      loadShelf(true);
    } catch (err) {
      if (String(err.message || '').includes('正在后台')) {
        toast('该书正在后台离线保存，请稍候', 'info');
        loadShelf(true);
      } else {
        toast('离线保存失败：' + (err.message || err), 'error');
      }
    }
  }

  async function refreshShelfSnapshot(bookId) {
    const id = String(bookId || '');
    try {
      const detail = await apiGet(`/api/bookshelf/${encodeURIComponent(id)}`, { refresh: 1 });
      if (detail.entry) mergeShelfEntry(detail.entry);
      if (state.modal.book && String(state.modal.book.book_id) === id) {
        state.modal.detail = detail.book || state.modal.detail;
        state.modal.book = { ...state.modal.book, ...(detail.book || {}) };
        state.modal.fromShelf = true;
        state.modal.shelfEntry = detail.entry || state.modal.shelfEntry;
        state.modal.detailError = null;
        state.modal.detailLoading = false;
        renderModal();
      }
      if (state.view === 'bookshelf') render();
      if (detail.refresh_error) toast('上游暂不可用，保留本地快照：' + detail.refresh_error, 'info');
      else toast('本地快照已更新', 'success');
    } catch (err) {
      toast('更新快照失败：' + (err.message || err), 'error');
    }
  }

  function closeModal() {
    state.modal = createModalState();
    modalMountedSeq = 0;
    modalRoot.classList.remove('open');
    modalRoot.setAttribute('aria-hidden', 'true');
    modalRoot.innerHTML = '';
    document.body.classList.remove('modal-open');
    if (modalReturnFocus && document.contains(modalReturnFocus)) {
      modalReturnFocus.focus({ preventScroll: true });
    }
    modalReturnFocus = null;
  }

  async function submitDownload() {
    const book = state.modal.book;
    if (!book) return;
    const startEl = document.getElementById('dl-start');
    const endEl = document.getElementById('dl-end');
    const overwriteEl = document.getElementById('dl-overwrite');
    const indentEl = document.getElementById('dl-indent');
    const errorEl = document.getElementById('dl-error');
    const button = document.getElementById('dl-submit');
    const showFormError = message => {
      if (!errorEl) return;
      errorEl.hidden = false;
      errorEl.textContent = message;
    };
    if (errorEl) errorEl.hidden = true;
    let start = startEl && startEl.value.trim() !== '' ? Number(startEl.value.trim()) : null;
    let end = endEl && endEl.value.trim() !== '' ? Number(endEl.value.trim()) : null;
    if (start !== null && (!Number.isInteger(start) || start < 1)) {
      showFormError('起始章必须是大于等于 1 的整数。');
      return;
    }
    if (end !== null && (!Number.isInteger(end) || end < 1)) {
      showFormError('结束章必须是大于等于 1 的整数。');
      return;
    }
    if (start !== null && end !== null && end < start) {
      showFormError('结束章不能小于起始章。');
      return;
    }
    if (button) {
      button.disabled = true;
      button.innerHTML = `${icon('download')} 正在加入…`;
    }
    try {
      await apiPost('/api/downloads', {
        bookIds: [String(book.book_id)],
        start: start,
        end: end,
        overwrite: overwriteEl ? overwriteEl.checked : true,
        indent: indentEl ? indentEl.checked : true,
      });
      closeModal();
      toast(`已加入下载队列：${book.title || book.book_id}`, 'success');
      await refreshJobs();
    } catch (err) {
      if (button) {
        button.disabled = false;
        button.innerHTML = `${icon('download')} 加入下载队列`;
      }
      showFormError(err.message);
    }
  }

  // -------------------------------------------------------------------------
  // 视图切换与渲染
  // -------------------------------------------------------------------------
  function setMobileNavInert(open) {
    document.querySelectorAll('.main, .site-footer, .skip-link, #back-to-top, .header-top').forEach(el => {
      el.toggleAttribute('inert', open);
    });
  }

  function syncNavToggle(open) {
    const toggle = document.getElementById('nav-toggle');
    if (!toggle) return;
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    toggle.setAttribute('aria-label', open ? '关闭导航菜单' : '打开导航菜单');
  }

  function closeMobileNav(options = {}) {
    const header = document.querySelector('.site-header');
    if (!header) return;
    const wasOpen = header.classList.contains('nav-open');
    document.body.classList.remove('nav-open');
    setMobileNavInert(false);
    header.classList.remove('nav-open');
    syncNavToggle(false);
    if (wasOpen && options.restoreFocus !== false && navReturnFocus && document.contains(navReturnFocus)) {
      navReturnFocus.focus({ preventScroll: true });
    }
    navReturnFocus = null;
  }

  function toggleMobileNav() {
    const header = document.querySelector('.site-header');
    if (!header) return;
    const open = !header.classList.contains('nav-open');
    if (!open) {
      closeMobileNav();
      return;
    }
    navReturnFocus = document.activeElement;
    header.classList.add('nav-open');
    document.body.classList.add('nav-open');
    setMobileNavInert(true);
    syncNavToggle(true);
    closeAllCustomSelects();
    const closeButton = document.getElementById('nav-close');
    if (closeButton) closeButton.focus({ preventScroll: true });
  }

  function closeNavMore() {
    if (!navMore || !navMoreMenu) return;
    navMore.classList.remove('open');
    navMoreMenu.hidden = true;
    if (navMoreTrigger) navMoreTrigger.setAttribute('aria-expanded', 'false');
  }

  function toggleNavMore() {
    if (!navMore || !navMoreMenu) return;
    const willOpen = navMoreMenu.hidden;
    navMore.classList.toggle('open', willOpen);
    navMoreMenu.hidden = !willOpen;
    if (navMoreTrigger) navMoreTrigger.setAttribute('aria-expanded', String(willOpen));
  }

  function setActiveNav(view) {
    document.querySelectorAll('[data-view]').forEach(item => {
      const active = item.dataset.view === view;
      item.classList.toggle('active', active);
      if (active) item.setAttribute('aria-current', 'page');
      else item.removeAttribute('aria-current');
    });
    if (navMoreTrigger) {
      navMoreTrigger.classList.toggle('has-active', MORE_VIEWS.includes(view));
    }
    closeNavMore();
  }

  function render() {
    const oldCatList = document.getElementById('cat-list');
    const savedScroll = oldCatList ? oldCatList.scrollTop : 0;
    const oldAppcatScroll = document.getElementById('appcat-scroll');
    const savedAppcatScroll = oldAppcatScroll ? oldAppcatScroll.scrollTop : 0;
    const activeSelect = document.activeElement && contentEl.contains(document.activeElement)
      ? document.activeElement.closest('.custom-select')
      : null;
    const activeSelectId = activeSelect ? activeSelect.dataset.selectId : '';
    if (activeSelectId) pendingSelectFocusId = activeSelectId;
    const activeAppcatChip = document.activeElement && contentEl.contains(document.activeElement)
      ? document.activeElement.closest('[data-action="pick-appcat-atom"]')
      : null;
    if (activeAppcatChip) {
      pendingAppcatFocusKey = `${activeAppcatChip.dataset.dim}:${activeAppcatChip.dataset.atom}`;
    }
    switch (state.view) {
      case 'app-ranks':
        contentEl.innerHTML = renderAppView();
        break;
      case 'search':
        contentEl.innerHTML = renderSearchView();
        break;
      case 'author':
        contentEl.innerHTML = renderAuthorView();
        break;
      case 'topics':
        contentEl.innerHTML = renderTopicsView();
        break;
      case 'web-ranks':
        contentEl.innerHTML = renderWebView();
        break;
      case 'categories':
        contentEl.innerHTML = renderCatsView();
        break;
      case 'app-cats':
        contentEl.innerHTML = renderAppCatView();
        break;
      case 'square':
        contentEl.innerHTML = renderSquareView();
        break;
      case 'forum':
        contentEl.innerHTML = renderForumView();
        break;
      case 'recommend':
        contentEl.innerHTML = renderRecView();
        break;
      case 'downloads':
        contentEl.innerHTML = renderDownloadsView();
        break;
      case 'bookshelf':
        contentEl.innerHTML = renderShelfView();
        break;
      default:
        contentEl.innerHTML = '';
    }
    const newCatList = document.getElementById('cat-list');
    if (newCatList && savedScroll) newCatList.scrollTop = savedScroll;
    const newAppcatScroll = document.getElementById('appcat-scroll');
    if (newAppcatScroll && savedAppcatScroll) newAppcatScroll.scrollTop = savedAppcatScroll;
    if (pendingAppcatFocusKey && state.view === 'app-cats') {
      const [dim, atom] = pendingAppcatFocusKey.split(':');
      const chip = Array.from(contentEl.querySelectorAll('[data-action="pick-appcat-atom"]'))
        .find(el => el.dataset.dim === dim && el.dataset.atom === atom);
      if (chip) {
        chip.focus({ preventScroll: true });
        pendingAppcatFocusKey = '';
      }
    } else if (state.view !== 'app-cats') {
      pendingAppcatFocusKey = '';
    }
    enhanceSelects(contentEl);
    if (pendingSelectFocusId) {
      const wrapper = Array.from(contentEl.querySelectorAll('.custom-select'))
        .find(item => item.dataset.selectId === pendingSelectFocusId);
      const trigger = wrapper ? wrapper.querySelector('.select-trigger') : null;
      if (trigger && !trigger.disabled) {
        trigger.focus({ preventScroll: true });
        pendingSelectFocusId = '';
      }
    }
    updateDownloadBadge();
    updateShelfBadges();
  }

  async function enterView(view, options = {}) {
    if (!VALID_VIEWS.includes(view)) return;
    const fromHistory = options.fromHistory === true;
    if (!fromHistory) syncViewHash(view);
    closeCommandPalette(false);
    pendingSelectFocusId = '';
    pendingAppcatFocusKey = '';
    state.view = view;
    setActiveNav(view);
    closeMobileNav();
    if (modalRoot.classList.contains('open')) closeModal();
    contentEl.classList.remove('view-enter');
    render();
    contentEl.classList.add('view-enter');
    setTimeout(() => contentEl.classList.remove('view-enter'), 360);
    if (options.scroll !== false) window.scrollTo({ top: 0, behavior: 'auto' });
    if (options.focus !== false) contentEl.focus({ preventScroll: true });
    if (view === 'app-ranks') {
      await activateAppView();
    } else if (view === 'web-ranks') {
      await activateWebView();
    } else if (view === 'categories') {
      await activateCatsView();
    } else if (view === 'app-cats') {
      await activateAppCatView();
    } else if (view === 'square') {
      await activateSquareView();
    } else if (view === 'forum') {
      await activateForumView();
    } else if (view === 'recommend') {
      await activateRecView();
    } else if (view === 'author') {
      await activateAuthorView();
    } else if (view === 'topics') {
      await activateTopicsView();
    } else if (view === 'downloads') {
      await refreshJobs();
    } else if (view === 'bookshelf') {
      await loadShelf(true);
    }
  }

  // -------------------------------------------------------------------------
  // 事件处理
  // -------------------------------------------------------------------------
  async function handleActionClick(event) {
    const target = event.target.closest('[data-action]');
    if (!target) return;
    const action = target.dataset.action;
    switch (action) {
      case 'command-view':
        event.preventDefault();
        closeCommandPalette(false);
        await enterView(target.dataset.commandView);
        break;
      case 'command-search':
        event.preventDefault();
        await commandSearch(target.dataset.query || '');
        break;
      case 'open-command':
        event.preventDefault();
        openCommandPalette();
        break;
      case 'set-square-tab':
        await loadSquare(Number(target.dataset.tab));
        break;
      case 'refresh-square':
      case 'retry-square':
        await loadSquare(state.square.tabType || 40);
        break;
      case 'load-square-more':
        await loadSquare(state.square.tabType || 40, true);
        break;
      case 'set-forum-square-tab':
        await loadForumSquare(Number(target.dataset.tab));
        break;
      case 'refresh-forum':
        await loadForumSquare(state.forum.squareTab || 1);
        if (state.forum.forumId) await loadForumDetailAndFeed();
        else if (state.forum.bookId && state.forum.desc) await loadForumBook(state.forum.bookId);
        break;
      case 'retry-forum-square':
        await loadForumSquare(state.forum.squareTab || 1);
        break;
      case 'load-forum-cell':
        await loadForumCell(target.dataset.tabType, target.dataset.cellId, target.dataset.cellName, 0, false);
        break;
      case 'load-forum-cell-more':
        await loadForumCell(target.dataset.tabType, target.dataset.cellId, target.dataset.cellName, Number(target.dataset.offset || 0), true);
        break;
      case 'open-forum': {
        await openForum(target.dataset.forumId, target.dataset.bookId);
        const section = document.getElementById('forum-book-section');
        if (section) section.scrollIntoView({ behavior: 'smooth', block: 'start' });
        break;
      }
      case 'forum-book-submit': {
        const input = document.getElementById('forum-book-input');
        const bookId = (input ? input.value : '').trim();
        if (!/^\d{6,}$/.test(bookId)) {
          toast('请输入至少 6 位数字书 ID', 'error');
          break;
        }
        await loadForumBook(bookId);
        break;
      }
      case 'retry-forum-book':
        if (state.forum.bookId) await loadForumBook(state.forum.bookId);
        break;
      case 'set-forum-feed-tab':
        state.forum.feedTab = target.dataset.tab || 'recommend';
        state.forum.feedSort = 'common';
        await loadForumFeed(true);
        break;
      case 'set-forum-feed-sort':
        state.forum.feedSort = target.dataset.sort || 'common';
        await loadForumFeed(true);
        break;
      case 'retry-forum-feed':
        await loadForumFeed(true);
        break;
      case 'load-forum-feed-more':
        await loadForumFeed(false);
        break;
      case 'open-book': {
        event.preventDefault();
        openBookModal(getBook(target.dataset.bookId));
        break;
      }
      case 'download-book': {
        event.preventDefault();
        openBookModal(getBook(target.dataset.bookId), { section: 'modal-download' });
        break;
      }
      case 'toggle-shelf':
        event.preventDefault();
        await toggleShelfBook(target.dataset.bookId);
        break;
      case 'open-shelf-book':
        event.preventDefault();
        await openShelfBook(target.dataset.bookId);
        break;
      case 'remove-shelf':
        await removeShelfBook(target.dataset.bookId);
        break;
      case 'save-offline':
        await saveOfflineBook(target.dataset.bookId);
        break;
      case 'refresh-shelf-snapshot':
        await refreshShelfSnapshot(target.dataset.bookId);
        break;
      case 'refresh-shelf':
        await loadShelf(true);
        if (state.view === 'bookshelf') toast('书架已刷新', 'info');
        break;
      case 'clear-shelf-search':
        state.shelf.query = '';
        render();
        break;
      case 'close-modal':
        closeModal();
        break;
      case 'modal-jump':
        jumpModalTo(target.dataset.target || '');
        break;
      case 'retry-book-detail':
        await loadModalOverview(state.modal.seq, true);
        break;
      case 'set-comment-sort': {
        const sort = target.dataset.sort === 'latest' ? 'latest' : 'smart';
        if (!state.modal.book) break;
        if (sort === state.modal.commentsSort && !state.modal.commentsError && state.modal.comments.length) break;
        await loadModalComments(state.modal.seq, sort, false);
        break;
      }
      case 'retry-comments': {
        if (!state.modal.book) break;
        const append = state.modal.comments.length > 0;
        await loadModalComments(state.modal.seq, state.modal.commentsSort, append);
        break;
      }
      case 'load-more-comments':
        await loadModalComments(state.modal.seq, state.modal.commentsSort, true);
        break;
      case 'submit-download':
        await submitDownload();
        break;
      case 'switch-rank-layer': {
        event.preventDefault();
        const source = target.dataset.source === 'app' ? 'app' : 'complete';
        if (source === state.app.source) break;
        state.app.source = source;
        state.app.key = source === 'complete' ? 'complete_recommend' : 'app_peak';
        state.app.section = 'novel';
        state.app.subCell = '月榜';
        state.app.result = null;
        state.app.error = null;
        await loadAppRank(state.app.key);
        break;
      }
      case 'pick-complete-section': {
        event.preventDefault();
        const section = target.dataset.section === 'pub' ? 'pub' : 'novel';
        const ranks = (state.meta && state.meta.complete_ranks) || [];
        const first = ranks.find(item => item.section === section);
        state.app.section = section;
        if (first) await loadAppRank(first.key);
        else render();
        break;
      }
      case 'pick-peak-subcell': {
        event.preventDefault();
        state.app.subCell = target.dataset.subCell || '月榜';
        await loadAppRank('complete_peak');
        break;
      }
      case 'pick-app-rank': {
        event.preventDefault();
        const key = target.dataset.key;
        if (key && (key !== state.app.key || !state.app.result)) {
          await loadAppRank(key);
        }
        break;
      }
      case 'open-author': {
        event.preventDefault();
        const id = target.dataset.authorId || '';
        const name = target.dataset.authorName || '';
        state.author.id = String(id).replace(/^2_/, '');
        state.author.name = name;
        state.author.result = null;
        state.author.error = null;
        await enterView('author');
        break;
      }
      case 'open-author-rank': {
        event.preventDefault();
        state.app.source = 'complete';
        state.app.key = 'complete_author';
        state.app.section = 'novel';
        state.app.result = null;
        await enterView('app-ranks');
        break;
      }
      case 'author-search': {
        const input = document.getElementById('author-id');
        const id = input ? input.value.trim() : state.author.id;
        await loadAuthorWorks(id, '');
        break;
      }
      case 'retry-author':
        await loadAuthorWorks(state.author.id, state.author.name);
        break;
      case 'open-topic': {
        event.preventDefault();
        const id = target.dataset.topicId || '';
        state.topics.topicId = String(id);
        state.topics.action = 'detail';
        state.topics.detail = null;
        state.topics.posts = null;
        state.topics.error = null;
        await enterView('topics');
        break;
      }
      case 'topics-back':
        await loadTopicsRank();
        break;
      case 'refresh-topics':
      case 'retry-topics':
        await loadTopicsRank(true);
        break;
      case 'retry-topic':
        await loadTopicDetail(state.topics.topicId);
        break;
      case 'load-topic-posts-more':
        await loadTopicPostsMore();
        break;
      case 'load-app-more':
        await loadMoreApp();
        break;
      case 'refresh-app':
      case 'retry-app': {
        try {
          if (!state.meta) {
            state.metaError = null;
            await ensureMeta();
          }
          await loadAppRank(state.app.key,
            state.app.categoryId === null ? undefined : state.app.categoryId, true);
        } catch (err) {
          state.metaError = err.message;
          state.metaLoading = false;
          render();
        }
        break;
      }
      case 'set-web-gender':
        await changeWebGender(target.dataset.gender);
        break;
      case 'set-web-ranktype':
        await changeWebType(target.dataset.type);
        break;
      case 'load-web-more':
        await loadWebRank(false);
        break;
      case 'refresh-web':
      case 'retry-web':
        if (!state.web.categories.length) await loadWebCategories();
        else await loadWebRank(true, true);
        break;
      case 'retry-web-cats':
        await loadWebCategories();
        break;
      case 'set-cat-label':
        await changeCatLabel(target.dataset.label);
        break;
      case 'set-cat-gender':
        await changeCatGender(target.dataset.gender);
        break;
      case 'select-category':
        await selectCategory(target.dataset.id, target.dataset.name);
        break;
      case 'set-cat-source': {
        const source = target.dataset.source;
        if (source && source !== state.cats.source) {
          state.cats.source = source;
          state.cats.result = null;
          state.cats.books = [];
          state.cats.error = null;
          state.cats.hasMore = false;
          state.cats.nextOffset = null;
          state.cats.pageIndex = 0;
          await loadCatBooks(true);
        }
        break;
      }
      case 'load-cat-more':
        await loadCatBooks(false);
        break;
      case 'reset-cat-filters':
        if (state.cats.source === 'app') {
          state.cats.sort = '0';
          state.cats.status = '';
          state.cats.wordNumber = '';
        } else {
          state.cats.webSort = 'hot';
        }
        pendingSelectFocusId = state.cats.source === 'app' ? 'cat-sort' : 'cat-web-sort';
        await loadCatBooks(true);
        break;
      case 'refresh-cat-tree':
      case 'retry-cat-tree': {
        state.cats.seqCats++;
        state.cats.rows = [];
        state.cats.selectedId = null;
        state.cats.selectedName = '';
        state.cats.result = null;
        state.cats.books = [];
        state.cats.error = null;
        state.cats.errorCats = null;
        state.cats.loadingCats = false;
        state.cats.loadingBooks = false;
        render();
        await loadCatTree();
        break;
      }
      case 'retry-cat-books':
        await loadCatBooks(true);
        break;
      case 'set-rec-source':
        await changeRecSource(target.dataset.source);
        break;
      case 'load-rec-book': {
        const input = document.getElementById('rec-book-id');
        const bookId = (input ? input.value : state.rec.bookId || '').trim();
        if (!/^\d{6,}$/.test(bookId)) {
          toast('请输入合法的数字书号', 'error');
          break;
        }
        state.rec.bookId = bookId;
        await loadRec();
        break;
      }
      case 'load-rec-more':
        await loadRecMore();
        break;
      case 'refresh-rec':
      case 'retry-rec':
        await loadRec(true);
        break;
      case 'set-appcat-tab':
        await loadAppCatTabs(Number(target.dataset.tab));
        break;
      case 'jump-appcat-result': {
        const result = document.querySelector('.appcat-result');
        if (result) {
          const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
          result.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
        }
        break;
      }
      case 'pick-appcat-atom': {
        const di = Number(target.dataset.dim);
        const ai = Number(target.dataset.atom);
        const dim = (state.appcat.dimensions || [])[di];
        const atom = dim && (dim.atoms || [])[ai];
        if (!atom) break;
        state.appcat.selected = { ...atom, dimIndex: di, atomIndex: ai };
        await loadAppCatBooks(true);
        break;
      }
      case 'refresh-appcat':
        await loadAppCatTabs(state.appcat.tab === null ? undefined : state.appcat.tab);
        break;
      case 'retry-appcat-tabs':
        await loadAppCatTabs(state.appcat.tab === null ? undefined : state.appcat.tab);
        break;
      case 'retry-appcat-books':
        await loadAppCatBooks(true);
        break;
      case 'load-appcat-more':
        await loadAppCatBooks(false);
        break;
      case 'do-search':
        await runSearch('books', false);
        break;
      case 'do-search-suggest':
        await runSearch('suggest', false);
        break;
      case 'retry-search':
        await runSearch(state.search.mode === 'suggest' ? 'suggest' : 'books', false);
        break;
      case 'load-search-more':
        await loadSearchMore();
        break;
      case 'search-suggestion': {
        const query = target.dataset.query || '';
        const input = document.getElementById('search-query');
        if (input) input.value = query;
        state.search.query = query;
        state.search.tabType = '3';
        state.search.mode = 'books';
        state.search.selectedItems = '';
        state.search.searchSourceId = '';
        state.search.clickedContent = '';
        await runSearch('books', false);
        break;
      }
      case 'search-category': {
        const query = target.dataset.query || '';
        const sourceId = target.dataset.sourceId || '';
        const input = document.getElementById('search-query');
        if (input) input.value = query;
        state.search.query = query;
        state.search.tabType = '3';
        state.search.mode = 'books';
        state.search.selectedItems = '';
        state.search.searchSourceId = sourceId;
        state.search.clickedContent = 'auto';
        await runSearch('books', false);
        break;
      }
      case 'toggle-search-filter': {
        const id = target.dataset.id || '';
        if (!id) break;
        const selected = String(state.search.selectedItems || '').split(',').filter(Boolean);
        const next = selected.includes(id)
          ? selected.filter(x => x !== id) : selected.concat(id);
        state.search.selectedItems = next.join(',');
        await runSearch('books', false);
        break;
      }
      case 'clear-search-filters':
        state.search.selectedItems = '';
        await runSearch('books', false);
        break;
      case 'refresh-downloads':
        await refreshJobs();
        break;
      case 'goto-app':
        await enterView('app-ranks');
        break;
      default:
        break;
    }
  }

  async function handleChange(event) {
    const el = event.target;
    if (!el || !el.id) return;
    if (el.id === 'app-category' || el.id === 'app-cat-select') {
      await loadAppRank(state.app.key, Number(el.value));
      return;
    }
    if (el.id === 'web-category') {
      state.web.category = el.value;
      await loadWebRank(true);
    } else if (el.id === 'cat-sort') {
      state.cats.sort = el.value;
      await loadCatBooks(true);
    } else if (el.id === 'cat-status') {
      state.cats.status = el.value;
      await loadCatBooks(true);
    } else if (el.id === 'cat-word') {
      state.cats.wordNumber = el.value;
      await loadCatBooks(true);
    } else if (el.id === 'cat-web-sort') {
      state.cats.webSort = el.value;
      await loadCatBooks(true);
    } else if (el.id === 'rec-tab-type') {
      state.rec.tabType = el.value;
      await loadRec();
    } else if (el.id === 'rec-book-id') {
      state.rec.bookId = el.value.trim();
    }
  }

  function handleInput(event) {
    const el = event.target;
    if (el && el.id === 'rank-ext-filter') {
      state.app.extFilter = el.value;
      const groupsEl = document.getElementById('rank-ext-groups');
      if (groupsEl) groupsEl.innerHTML = extRankGroupsHtml(state.app.extFilter);
      return;
    }
    if (el && el.id === 'search-query') {
      state.search.query = el.value;
      return;
    }
    if (el && el.id === 'cat-search') {
      state.cats.search = el.value;
      updateCatListOnly();
      return;
    }
    if (el && el.id === 'shelf-search') {
      state.shelf.query = el.value;
      const grid = document.querySelector('.shelf-grid, .shelf-empty-panel, .shelf-no-match-panel');
      const parent = document.getElementById('shelf-results');
      if (parent) {
        const filtered = shelfFilteredBooks();
        parent.innerHTML = filtered.length
          ? `<div class="shelf-grid">${filtered.map(shelfCardHtml).join('')}</div>`
          : `<div class="panel shelf-no-match-panel">${emptyState('没有匹配的书', `书架里没有包含“${esc(state.shelf.query)}”的书。`, 'clear-shelf-search', '清除筛选')}</div>`;
      }
    }
  }

  function bindEvents() {
    if (siteHeader) {
      siteHeader.addEventListener('click', event => {
        const trigger = event.target.closest('[data-view]');
        if (!trigger) return;
        event.preventDefault();
        enterView(trigger.dataset.view).catch(err => {
          console.error(err);
          toast(err.message || '切换页面失败', 'error');
        });
      });
    }

    document.addEventListener('click', event => {
      handleActionClick(event).catch(err => {
        console.error(err);
        toast(err.message || '操作失败', 'error');
      });
    });

    if (headerSearchForm && headerSearchInput) {
      headerSearchForm.addEventListener('submit', event => {
        event.preventDefault();
        const q = headerSearchInput.value.trim();
        if (!q) {
          enterView('search').catch(err => console.error(err));
          return;
        }
        commandSearch(q).catch(err => {
          console.error(err);
          toast(err.message || '搜索失败', 'error');
        });
      });
    }

    if (themeToggle) {
      const syncThemeLabel = () => {
        const dark = document.documentElement.dataset.theme === 'dark';
        const label = dark ? '切换到浅色主题' : '切换到深色主题';
        themeToggle.setAttribute('aria-label', label);
        themeToggle.setAttribute('title', label);
      };
      syncThemeLabel();
      themeToggle.addEventListener('click', () => {
        const isDark = document.documentElement.dataset.theme === 'dark';
        const next = isDark ? 'light' : 'dark';
        if (next === 'dark') document.documentElement.dataset.theme = 'dark';
        else delete document.documentElement.dataset.theme;
        const meta = document.querySelector('meta[name="theme-color"]');
        if (meta) meta.content = next === 'dark' ? '#0E1015' : '#F3EFE9';
        syncThemeLabel();
        try { localStorage.setItem('fanqie-theme', next); } catch (e) {}
      });
    }

    if (navMoreTrigger) {
      navMoreTrigger.addEventListener('click', event => {
        event.preventDefault();
        event.stopPropagation();
        toggleNavMore();
      });
    }

    const navToggle = document.getElementById('nav-toggle');
    if (navToggle) {
      navToggle.addEventListener('click', event => {
        event.preventDefault();
        event.stopPropagation();
        toggleMobileNav();
      });
    }
    const navClose = document.getElementById('nav-close');
    if (navClose) navClose.addEventListener('click', closeMobileNav);
    if (navScrim) navScrim.addEventListener('click', () => closeMobileNav());

    document.addEventListener('click', event => {
      if (siteHeader && siteHeader.classList.contains('nav-open') && !siteHeader.contains(event.target)) closeMobileNav();
      if (navMore && navMore.classList.contains('open') && !navMore.contains(event.target)) closeNavMore();
      if (!event.target.closest('.custom-select')) {
        closeAllCustomSelects();
        if (!event.target.closest('[data-action="reset-cat-filters"]')) pendingSelectFocusId = '';
      }
    });

    document.addEventListener('keydown', event => {
      if (event.key === 'Tab' || event.key === 'Escape') pendingSelectFocusId = '';
    });

    document.addEventListener('keydown', event => {
      if (event.key === 'Enter' && event.target && event.target.id === 'forum-book-input') {
        event.preventDefault();
        const button = contentEl.querySelector('[data-action="forum-book-submit"]');
        if (button) button.click();
      }
    });

    window.addEventListener('resize', () => {
      if (window.innerWidth > 960) closeMobileNav();
      closeAllCustomSelects();
      syncHeaderSearchPlaceholder();
    });

    document.addEventListener('error', event => {
      const img = event.target;
      if (!img || img.tagName !== 'IMG' || !img.classList.contains('cover-img')) return;
      const holder = img.parentElement;
      if (!holder || holder.querySelector('.cover-ph')) return;
      const ph = document.createElement('span');
      ph.className = 'cover-ph';
      const initial = document.createElement('span');
      initial.className = 'cover-initial';
      initial.textContent = firstChar(img.dataset.coverTitle, '书');
      ph.appendChild(initial);
      holder.insertBefore(ph, img);
      img.remove();
    }, true);

    if (modalRoot) {
      modalRoot.addEventListener('click', event => {
        if (event.target === modalRoot) closeModal();
      });
      modalRoot.addEventListener('scroll', () => {
        if (modalRoot.classList.contains('open')) syncModalSectionNav();
      }, true);
    }

    if (contentEl) {
      contentEl.addEventListener('change', event => {
        handleChange(event).catch(err => {
          console.error(err);
          toast(err.message || '筛选失败', 'error');
        });
      });
      contentEl.addEventListener('input', handleInput);
    }

    if (commandTrigger) {
      commandTrigger.addEventListener('click', event => {
        event.preventDefault();
        openCommandPalette();
      });
    }
    if (commandPalette) {
      commandPalette.addEventListener('click', event => {
        if (event.target === commandPalette) closeCommandPalette();
      });
      commandPalette.addEventListener('keydown', handleCommandKeydown);
    }
    if (commandInput) {
      commandInput.addEventListener('input', () => {
        commandActiveIndex = 0;
        renderCommandResults(commandInput.value);
      });
    }

    document.addEventListener('keydown', event => {
      const key = String(event.key || '').toLowerCase();
      if ((event.ctrlKey || event.metaKey) && key === 'k') {
        event.preventDefault();
        if (commandPalette && commandPalette.classList.contains('open')) closeCommandPalette();
        else openCommandPalette();
        return;
      }
      if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey) {
        const target = event.target;
        if (target && target.closest && target.closest('input, textarea, select, [contenteditable="true"]')) return;
        if (modalRoot && modalRoot.classList.contains('open')) return;
        event.preventDefault();
        openCommandPalette();
      }
    });

    document.addEventListener('keydown', event => {
      if (event.key !== 'Enter') return;
      const id = event.target && event.target.id;
      const action = { 'search-query': 'do-search', 'author-id': 'author-search', 'rec-book-id': 'load-rec-book' }[id];
      if (!action) return;
      event.preventDefault();
      const button = document.querySelector(`[data-action="${action}"]`);
      if (button) button.click();
    });

    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') {
        if (commandPalette && commandPalette.classList.contains('open')) {
          closeCommandPalette();
          return;
        }
        if (navMore && navMore.classList.contains('open')) {
          closeNavMore();
          return;
        }
        const openSelect = document.querySelector('.custom-select.open');
        if (openSelect) {
          closeCustomSelect(openSelect, true);
          return;
        }
        if (modalRoot && modalRoot.classList.contains('open')) closeModal();
        else closeMobileNav();
        return;
      }
      if (event.key === 'Tab' && siteHeader && siteHeader.classList.contains('nav-open')) {
        const nav = document.getElementById('primary-nav');
        if (nav) {
          const focusable = Array.from(nav.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'))
            .filter(el => !el.disabled && el.offsetParent !== null);
          if (focusable.length) {
            const first = focusable[0];
            const last = focusable[focusable.length - 1];
            if (!nav.contains(document.activeElement)) {
              event.preventDefault();
              first.focus();
            } else if (event.shiftKey && document.activeElement === first) {
              event.preventDefault();
              last.focus();
            } else if (!event.shiftKey && document.activeElement === last) {
              event.preventDefault();
              first.focus();
            }
          }
        }
        return;
      }
      if (event.key !== 'Tab' || !modalRoot || !modalRoot.classList.contains('open')) return;
      const focusable = Array.from(modalRoot.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'))
        .filter(el => !el.disabled && el.offsetParent !== null);
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (!modalRoot.contains(document.activeElement)) {
        event.preventDefault();
        first.focus();
      } else if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });

    const skipLink = document.querySelector('.skip-link');
    if (skipLink) {
      skipLink.addEventListener('click', event => {
        event.preventDefault();
        window.scrollTo({ top: 0, behavior: 'auto' });
        if (contentEl) contentEl.focus({ preventScroll: true });
      });
    }

    window.addEventListener('popstate', handleRouteChange);
    window.addEventListener('hashchange', handleRouteChange);

    const updateBackToTop = () => {
      if (backToTop) backToTop.classList.toggle('show', window.scrollY > 600);
    };
    window.addEventListener('scroll', updateBackToTop, { passive: true });
    updateBackToTop();
    if (backToTop) {
      backToTop.addEventListener('click', () => {
        const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' });
      });
    }
  }

  async function init() {
    bindEvents();
    setConnectionState(true);
    syncHeaderSearchPlaceholder();
    const initial = getViewFromHash() || 'app-ranks';
    syncViewHash(initial, true);
    refreshJobs();
    loadShelf(true);
    await enterView(initial, { fromHistory: true, focus: false });
  }

  init().catch(err => {
    console.error(err);
    render();
  });
})();
