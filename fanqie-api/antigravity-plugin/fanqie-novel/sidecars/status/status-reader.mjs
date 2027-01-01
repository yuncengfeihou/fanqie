/**
 * Read-only status reader for the fanqie-novel Antigravity sidecar.
 *
 * The sidecar never mutates bookshelf or job files. It resolves the same
 * runtime directories as mcp_config.json (expanding ${PLUGIN_ROOT} and
 * ${PLUGIN_DATA}), reads public metadata only, and probes the optional local
 * Web UI on 127.0.0.1:8766.
 */
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import http from 'node:http';
import { homedir } from 'node:os';
import { basename, dirname, isAbsolute, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
export const DEFAULT_PLUGIN_ROOT = resolve(HERE, '..', '..');
export const PLUGIN_NAME = 'fanqie-novel';
export const WEB_PORT_DEFAULT = 8766;

export const TOOLS = [
  { name: 'catalog', label: '榜单目录' },
  { name: 'app_rank', label: 'App 榜单' },
  { name: 'web_rank', label: 'Web 榜单' },
  { name: 'categories', label: '分类树' },
  { name: 'app_category_books', label: 'App 分类书目' },
  { name: 'web_category_books', label: 'Web 分类书库' },
  { name: 'recommend', label: '推荐流' },
  { name: 'search', label: '搜索' },
  { name: 'book_detail', label: '单书详情' },
  { name: 'batch_book_detail', label: '批量详情' },
  { name: 'book_comments', label: '书评与点评人数' },
  { name: 'local_bookshelf', label: '本地书架' },
  { name: 'download_book', label: '下载 TXT' },
  { name: 'export_books', label: '导出快照' },
  { name: 'download_job', label: '后台下载任务' },
  { name: 'complete_rank', label: '完整榜单' },
  { name: 'author_works', label: '作者作品' },
  { name: 'book_topics', label: '书荒话题' },
  { name: 'community_square', label: '广场四 tab' },
  { name: 'book_circle', label: '书圈' },
];

function readJsonSafe(path) {
  try {
    return JSON.parse(readFileSync(path, 'utf-8'));
  } catch {
    return null;
  }
}

export function expandHome(value, env = process.env) {
  const raw = String(value || '');
  if (!raw) return raw;
  const home = env.USERPROFILE || env.HOME || homedir();
  if (raw === '~') return home;
  if (raw.startsWith('~/') || raw.startsWith('~\\')) {
    return join(home, raw.slice(2));
  }
  return raw;
}

export function displayPath(value, env = process.env) {
  const raw = String(value || '');
  if (!raw) return '';
  const home = String(env.USERPROFILE || env.HOME || homedir()).replace(/[\\/]+$/, '');
  const normalized = raw.replace(/\\/g, '/');
  const normalizedHome = home.replace(/\\/g, '/');
  if (normalized === normalizedHome) return '~';
  if (normalized.startsWith(normalizedHome + '/')) {
    return '~/' + normalized.slice(normalizedHome.length + 1);
  }
  return raw;
}

export function resolveAppDataRoot(env = process.env) {
  const execData = env.ANTIGRAVITY_EXECUTABLE_DATA_DIR;
  if (execData) {
    let current = resolve(execData);
    while (current && current !== dirname(current)) {
      if (basename(current) === 'sidecar_data') {
        return dirname(current);
      }
      current = dirname(current);
    }
  }
  return join(homedir(), '.gemini', 'antigravity');
}

export function resolvePluginDataDir(pluginRoot, env = process.env) {
  const explicit = env.FANQIE_PLUGIN_DATA_DIR || env.ANTIGRAVITY_PLUGIN_DATA_DIR;
  if (explicit && !String(explicit).includes('${')) {
    return resolve(expandHome(String(explicit), env));
  }
  return join(resolveAppDataRoot(env), 'plugin_data', PLUGIN_NAME);
}

export function readPluginInfo(pluginRoot = DEFAULT_PLUGIN_ROOT) {
  const plugin = readJsonSafe(join(pluginRoot, 'plugin.json')) || {};
  let mcpVersion = null;
  try {
    const text = readFileSync(join(pluginRoot, 'fanqie_mcp.py'), 'utf-8');
    const match = text.match(/^SERVER_VERSION\s*=\s*"([^"]+)"/m);
    if (match) mcpVersion = match[1];
  } catch {
    // Missing runtime copy is reported via mcpVersion=null.
  }
  const skillPath = join(pluginRoot, 'skills', 'fanqie-novel', 'SKILL.md');
  return {
    pluginName: plugin.name || PLUGIN_NAME,
    displayName: plugin.displayName || '番茄小说',
    pluginVersion: plugin.version || null,
    mcpVersion,
    toolCount: TOOLS.length,
    tools: TOOLS,
    skillPresent: existsSync(skillPath),
  };
}

export function readMcpConfig(pluginRoot = DEFAULT_PLUGIN_ROOT,
                              pluginDataDir = resolvePluginDataDir(pluginRoot),
                              env = process.env) {
  const configPath = join(pluginRoot, 'mcp_config.json');
  const cfg = readJsonSafe(configPath) || {};
  const servers = cfg && typeof cfg.mcpServers === 'object' ? cfg.mcpServers : {};
  const srv = servers && typeof servers.fanqie === 'object' ? servers.fanqie : {};
  const rawEnv = srv.env && typeof srv.env === 'object' ? srv.env : {};

  const substitute = (value) => String(value ?? '')
    .replace(/\$\{PLUGIN_ROOT\}/g, pluginRoot)
    .replace(/\$\{PLUGIN_DATA\}/g, pluginDataDir);

  const resolvePathValue = (key, fallback) => {
    let value = rawEnv[key] ? substitute(rawEnv[key]) : fallback;
    value = expandHome(value, env);
    if (!isAbsolute(value)) value = resolve(pluginRoot, value);
    return value;
  };

  const resolvedEnv = {};
  for (const [key, value] of Object.entries(rawEnv)) {
    resolvedEnv[key] = substitute(value);
  }

  return {
    configPath,
    serverName: 'fanqie',
    configured: Boolean(srv.command),
    command: srv.command || null,
    args: Array.isArray(srv.args) ? srv.args.map(substitute) : [],
    env: resolvedEnv,
    dirs: {
      bookshelf: resolvePathValue('FANQIE_BOOKSHELF_DIR', join(pluginRoot, 'bookshelf')),
      downloads: resolvePathValue('FANQIE_DOWNLOAD_DIR', join(pluginRoot, 'downloads')),
      exports: resolvePathValue('FANQIE_EXPORT_DIR', join(pluginRoot, 'exports')),
      jobs: resolvePathValue('FANQIE_JOB_DIR', join(pluginRoot, 'jobs')),
      deviceCache: resolvePathValue('FANQIE_DEVICE_CACHE',
                                    join(pluginRoot, '.cache', 'device.json')),
    },
  };
}

function errorText(value) {
  if (!value) return null;
  if (typeof value === 'string') return value;
  if (typeof value === 'object') {
    return value.message || value.code || null;
  }
  return String(value);
}

export function readBookshelf(bookshelfDir) {
  const indexPath = join(bookshelfDir, 'shelf.json');
  const data = readJsonSafe(indexPath);
  const booksObj = data && typeof data.books === 'object' && data.books ? data.books : {};
  const entries = Object.values(booksObj).filter((entry) => entry && typeof entry === 'object');
  entries.sort((a, b) => (Number(b.added_at) || 0) - (Number(a.added_at) || 0));

  let offlineReady = 0;
  const books = entries.slice(0, 20).map((entry) => {
    const offline = entry.offline && typeof entry.offline === 'object' ? entry.offline : {};
    const success = offline.last_success && typeof offline.last_success === 'object'
      ? offline.last_success : null;
    const status = String(offline.status || 'none');
    if (status === 'ready') offlineReady += 1;
    return {
      book_id: String(entry.book_id || ''),
      title: entry.title || entry.book_short_name || `书号 ${entry.book_id || ''}`,
      author: entry.author || '',
      category: entry.category || '',
      status: entry.status || entry.creation_status || '',
      score: entry.score ?? null,
      word_count_text: entry.word_count_text || '',
      added_at: entry.added_at || null,
      offline_status: status,
      offline_file: success?.file || offline.file || null,
      offline_bytes: success?.bytes ?? offline.bytes ?? null,
      offline_chapters: success?.chapters ?? offline.chapters ?? null,
      offline_error: errorText(offline.attempt?.error) || errorText(offline.error),
    };
  });

  return {
    dir: bookshelfDir,
    indexPath,
    exists: existsSync(indexPath),
    count: entries.length,
    offlineReady,
    updatedAt: data?.updated_at || null,
    books,
  };
}

export function readJobs(jobsDir) {
  let names = [];
  try {
    names = readdirSync(jobsDir).filter((name) => /^job-[A-Za-z0-9_-]+\.json$/.test(name));
  } catch {
    names = [];
  }

  const jobs = [];
  for (const name of names) {
    const rec = readJsonSafe(join(jobsDir, name));
    if (!rec || typeof rec !== 'object') continue;
    const progress = rec.progress && typeof rec.progress === 'object' ? rec.progress : null;
    const result = rec.result && typeof rec.result === 'object' ? rec.result : null;
    const error = rec.error && typeof rec.error === 'object' ? rec.error : null;
    jobs.push({
      job_id: rec.job_id || name.replace(/^job-/, '').replace(/\.json$/, ''),
      book_id: String(rec.book_id || ''),
      status: String(rec.status || 'unknown'),
      created_at: rec.created_at || null,
      started_at: rec.started_at || null,
      finished_at: rec.finished_at || null,
      progress: progress ? {
        processed: progress.processed ?? null,
        total: progress.total ?? null,
      } : null,
      result: result ? {
        filename: result.filename || null,
        chapters: result.chapters ?? null,
        missing: result.missing ?? null,
        bytes: result.bytes ?? null,
      } : null,
      error: error ? {
        code: error.code || null,
        message: error.message || null,
      } : null,
    });
  }
  jobs.sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));

  const counts = {
    total: jobs.length,
    queued: 0,
    running: 0,
    cancelling: 0,
    succeeded: 0,
    partial: 0,
    cancelled: 0,
    failed: 0,
    interrupted: 0,
    other: 0,
  };
  for (const job of jobs) {
    if (Object.prototype.hasOwnProperty.call(counts, job.status)) counts[job.status] += 1;
    else counts.other += 1;
  }
  return {
    dir: jobsDir,
    exists: existsSync(jobsDir),
    counts,
    jobs: jobs.slice(0, 20),
  };
}

export function readDownloads(downloadsDir) {
  const files = [];
  try {
    for (const entry of readdirSync(downloadsDir, { withFileTypes: true })) {
      if (!entry.isFile() || !/\.txt$/i.test(entry.name)) continue;
      const full = join(downloadsDir, entry.name);
      const stat = statSync(full);
      files.push({ filename: entry.name, bytes: stat.size, mtime: stat.mtimeMs });
    }
  } catch {
    // Missing directory is expected before the first download.
  }
  files.sort((a, b) => b.mtime - a.mtime);
  return {
    dir: downloadsDir,
    exists: existsSync(downloadsDir),
    count: files.length,
    totalBytes: files.reduce((sum, file) => sum + file.bytes, 0),
    files: files.slice(0, 20),
  };
}

export function readExports(exportsDir) {
  const files = [];
  try {
    for (const entry of readdirSync(exportsDir, { withFileTypes: true })) {
      if (!entry.isFile()) continue;
      const full = join(exportsDir, entry.name);
      const stat = statSync(full);
      files.push({ filename: entry.name, bytes: stat.size, mtime: stat.mtimeMs });
    }
  } catch {
    // Missing directory is expected before the first export.
  }
  files.sort((a, b) => b.mtime - a.mtime);
  return {
    dir: exportsDir,
    exists: existsSync(exportsDir),
    count: files.length,
    files: files.slice(0, 10),
  };
}

export function probeWeb(port = WEB_PORT_DEFAULT, timeoutMs = 800) {
  const url = `http://127.0.0.1:${port}/`;
  const healthUrl = `http://127.0.0.1:${port}/api/health`;
  return new Promise((resolvePromise) => {
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      resolvePromise(value);
    };
    let req;
    try {
      req = http.get({
        host: '127.0.0.1',
        port,
        path: '/api/health',
        timeout: timeoutMs,
      }, (res) => {
        let body = '';
        res.setEncoding('utf-8');
        res.on('data', (chunk) => { body += chunk; });
        res.on('end', () => {
          if (res.statusCode !== 200) {
            finish({ running: false, url, healthUrl, status: res.statusCode });
            return;
          }
          let data = {};
          try { data = JSON.parse(body); } catch { data = {}; }
          const service = data.service || null;
          const isFanqie = service === null || service === 'fanqie-web';
          finish({
            running: Boolean(data.ok) && isFanqie,
            url,
            healthUrl,
            ok: Boolean(data.ok),
            service,
            version: data.version || null,
          });
        });
      });
    } catch {
      finish({ running: false, url, healthUrl });
      return;
    }
    req.on('timeout', () => {
      req.destroy();
      finish({ running: false, url, healthUrl });
    });
    req.on('error', () => finish({ running: false, url, healthUrl }));
  });
}

function pathInfo(path, env) {
  return {
    path,
    display: displayPath(path, env),
    exists: existsSync(path),
  };
}

export async function buildStatusSnapshot(options = {}) {
  const env = options.env || process.env;
  const pluginRoot = options.pluginRoot || DEFAULT_PLUGIN_ROOT;
  const pluginDataDir = options.pluginDataDir || resolvePluginDataDir(pluginRoot, env);
  const config = readMcpConfig(pluginRoot, pluginDataDir, env);
  const plugin = readPluginInfo(pluginRoot);
  const webPort = options.webPort ?? Number(env.FANQIE_WEB_PORT || WEB_PORT_DEFAULT);
  const webTimeoutMs = options.webTimeoutMs ?? 800;
  const web = await probeWeb(webPort, webTimeoutMs);
  const bookshelf = readBookshelf(config.dirs.bookshelf);
  const jobs = readJobs(config.dirs.jobs);
  const downloads = readDownloads(config.dirs.downloads);
  const exportsInfo = readExports(config.dirs.exports);

  return {
    ok: true,
    generatedAt: new Date().toISOString(),
    plugin,
    mcp: {
      serverName: config.serverName,
      configured: config.configured,
      command: config.command,
      args: config.args,
    },
    paths: {
      pluginRoot: pathInfo(pluginRoot, env),
      pluginData: pathInfo(pluginDataDir, env),
      bookshelf: pathInfo(config.dirs.bookshelf, env),
      downloads: pathInfo(config.dirs.downloads, env),
      exports: pathInfo(config.dirs.exports, env),
      jobs: pathInfo(config.dirs.jobs, env),
      deviceCache: pathInfo(config.dirs.deviceCache, env),
    },
    dataInitialized: existsSync(pluginDataDir),
    web,
    bookshelf,
    jobs,
    downloads,
    exports: exportsInfo,
  };
}
