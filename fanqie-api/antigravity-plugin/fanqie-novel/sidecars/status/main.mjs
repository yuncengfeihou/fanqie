// Antigravity sidecar backend for the fanqie-novel status & quick-entry panel.
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { buildStatusSnapshot } from './status-reader.mjs';

const { SidecarApp, Response } = await import('sidecar_sdk').catch(() =>
  import(
    pathToFileURL(
      join(homedir(), '.gemini', 'antigravity', 'lib', 'node_modules', 'sidecar_sdk', 'index.mjs')
    ).href
  )
);

const HERE = dirname(fileURLToPath(import.meta.url));
const readLocal = (name) => readFileSync(join(HERE, name), 'utf-8');

const app = new SidecarApp();

app.page('/', () => readLocal('index.html'));
app.page('/app.js', () => readLocal('app.js'));
app.api('/styles.css', () => new Response(readLocal('styles.css'), {
  contentType: 'text/css; charset=utf-8',
}), 'GET');
app.api('/api/status', () => buildStatusSnapshot(), 'GET');

app.run();
