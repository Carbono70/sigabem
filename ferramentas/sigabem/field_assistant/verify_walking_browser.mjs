// Isolated Chromium + real Vite modules; synthetic media and a fresh profile only.
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, mkdir, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';

const folder = path.resolve('field_assistant');
const app = path.join(folder, 'app-20261106');
const output = path.resolve(process.argv[2] || path.join(folder, 'results-walking-local'));
assert(output.startsWith(folder + path.sep));
const { createServer } = await import(pathToFileURL(path.join(app, 'node_modules/vite/dist/node/index.js')).href);
const server = await createServer({ root: app, configFile: false, publicDir: false,
  resolve: { alias: { '@': path.join(app, 'src') } },
  optimizeDeps: { entries: ['tests/integration-walking/harness.html'] },
  server: { host: '127.0.0.1', port: 8896, strictPort: true } });
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const profile = await mkdtemp(path.join(tmpdir(), 'gragoata-walking-browser-'));
let browser, socket;
const pending = new Map();
let sequence = 0;
const errors = [];
async function command(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++sequence;
    const timer = setTimeout(() => { pending.delete(id); reject(Error('CDP timeout: ' + method)); }, 90000);
    pending.set(id, { resolve, reject, timer });
    socket.send(JSON.stringify({ id, method, params }));
  });
}
async function evaluate(expression) {
  const reply = await command('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (reply.exceptionDetails) throw Error(reply.exceptionDetails.exception?.description || reply.exceptionDetails.text);
  return reply.result.value;
}
try {
  await server.listen();
  const origin = 'http://127.0.0.1:8896';
  browser = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', [
    '--headless=new', '--disable-gpu', '--disable-extensions', '--disable-background-networking',
    '--no-first-run', '--no-default-browser-check', '--remote-debugging-port=0',
    `--user-data-dir=${profile}`, 'about:blank',
  ], { windowsHide: true, stdio: 'ignore' });
  let port;
  for (let i = 0; i < 100; i++) {
    try { port = Number((await readFile(path.join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]); break; }
    catch { await pause(100); }
  }
  assert(port, 'Isolated browser did not start');
  let pages;
  for (let i = 0; i < 30; i++) {
    try { pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); break; }
    catch { await pause(200); }
  }
  assert(pages, 'Isolated debugging endpoint did not become available');
  socket = new WebSocket(pages.find(page => page.type === 'page').webSocketDebuggerUrl);
  socket.addEventListener('close', () => {
    for (const task of pending.values()) { clearTimeout(task.timer); task.reject(Error('Isolated browser closed')); }
    pending.clear();
  });
  socket.addEventListener('message', event => {
    const reply = JSON.parse(event.data);
    if (reply.id) {
      const task = pending.get(reply.id); if (!task) return;
      pending.delete(reply.id); clearTimeout(task.timer);
      if (reply.error) task.reject(Error(reply.error.message)); else task.resolve(reply.result);
    } else if (reply.method === 'Runtime.exceptionThrown') {
      errors.push(reply.params.exceptionDetails.exception?.description || reply.params.exceptionDetails.text);
    }
  });
  await new Promise((resolve, reject) => { socket.addEventListener('open', resolve, { once: true }); socket.addEventListener('error', reject, { once: true }); });
  await command('Page.enable'); await command('Runtime.enable');
  await command('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await command('Browser.setPermission', { permission: { name: 'geolocation' }, setting: 'denied', origin });
  await command('Page.navigate', { url: origin + '/tests/integration-walking/harness.html' });
  let ready = false;
  for (let i = 0; i < 200; i++) { if (await evaluate('typeof window.runIntegration === "function"')) { ready = true; break; } await pause(100); }
  assert(ready, 'Integration harness did not load');
  const rows = await evaluate('window.runIntegration()');
  assert.deepEqual(errors, []);
  assert(rows.length >= 5, "Exercise all five source walking missions");
  assert.equal(new Set(rows.map(row => row.mode)).size, rows.length, "Output names must be unique");
  await mkdir(output, { recursive: true });
  for (const row of rows) {
    const bytes = Buffer.from(row.base64, 'base64'); delete row.base64;
    assert.equal(createHash('sha256').update(bytes).digest('hex'), row.hash);
    assert(typeof row.mode === 'string' && /^[a-z0-9-]+$/.test(row.mode), 'Safe scenario name required');
    await writeFile(path.join(output, 'result-' + row.mode + '.zip'), bytes);
  }
  await writeFile(path.join(output, 'browser-report.json'), JSON.stringify({ synthetic: true, controlledRecorder: true, actualAppCode: true, rows }, null, 2));
  console.log(JSON.stringify({ passed: true, outputs: rows.map(row => row.mode), output }));
} finally {
  if (socket?.readyState === 1) { try { await command('Browser.close'); } catch {} }
  socket?.close(); browser?.kill();
  for (const task of pending.values()) clearTimeout(task.timer);
  await server.close();
}
