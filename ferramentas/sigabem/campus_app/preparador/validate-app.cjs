// Executes the pinned, exact-source homologation importer without app build or remote I/O.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const {createRequire} = require('node:module');
const app = path.resolve(__dirname, '../frontend-validation');
const appRequire = createRequire(path.join(app, 'package.json'));
const ts = appRequire('typescript');
const loadedHashes = {};
const digest = value => crypto.createHash('sha256').update(value).digest('hex');
function inside(root, relative) {
  const target = path.resolve(root, relative), rel = path.relative(root, target);
  if (!rel || rel.startsWith('..' + path.sep) || rel === '..' || path.isAbsolute(rel)) throw Error('Caminho inválido no snapshot do consumidor.');
  return target;
}
(async () => {
  const started = performance.now();
  const pinPath = path.join(app, 'validation-consumer', 'current.json');
  const pinBytes = fs.readFileSync(pinPath), pin = JSON.parse(pinBytes);
  if (pin.schema_version !== 1 || pin.app_version !== '0.17.1' || !/^[a-f0-9]{40}$/.test(pin.commit) || !pin.files || typeof pin.files !== 'object') throw Error('Identidade do snapshot do consumidor inválida.');
  const sourceRoot = inside(app, pin.source_root);
  const fflatePackage = path.resolve(path.dirname(appRequire.resolve('fflate')), '../package.json');
  const fflateVersion = JSON.parse(fs.readFileSync(fflatePackage, 'utf8')).version;
  if (pin.runtime_dependencies?.fflate !== fflateVersion) throw Error('Versão de fflate divergente do consumidor fixado.');
  for (const [relative, expected] of Object.entries(pin.files)) {
    if (typeof expected !== 'string' || !/^[a-f0-9]{64}$/.test(expected) || digest(fs.readFileSync(inside(sourceRoot, relative))) !== expected) throw Error('Snapshot do consumidor alterado: ' + relative);
  }
  require.extensions['.ts'] = (mod, filename) => {
    const relative = path.relative(sourceRoot, filename).replaceAll('\\', '/');
    if (!Object.hasOwn(pin.files, relative)) throw Error('Módulo fora do snapshot fixado: ' + relative);
    const source = fs.readFileSync(filename, 'utf8'), sha = digest(Buffer.from(source, 'utf8'));
    if (pin.files[relative] !== sha) throw Error('Módulo do consumidor divergente: ' + relative);
    loadedHashes[relative] = sha;
    const code = ts.transpileModule(source, {compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022}}).outputText;
    mod._compile(code, filename);
  };
  const {APP_VERSION, REQUIRED_FEATURES} = require(path.join(sourceRoot, 'src/lib/package/compatibility.ts'));
  const {LIMITS} = require(path.join(sourceRoot, 'src/lib/package/limits.ts'));
  if (APP_VERSION !== pin.app_version || !REQUIRED_FEATURES.includes('recorded-audio-playlists-v1')) throw Error('Capability do consumidor não corresponde ao snapshot.');
  if (LIMITS.maxCompressedBytes !== 256 * 1048576 || LIMITS.maxExpandedBytes !== 512 * 1048576 || LIMITS.maxEntries !== 5000) throw Error('Limites do consumidor divergentes do contrato.');
  const consumer = {app_version: APP_VERSION, project_id: pin.project_id, commit: pin.commit, source_root: pin.source_root, pin_sha256: digest(pinBytes), typescript: ts.version, runtime_dependencies: {fflate: fflateVersion}, limits: LIMITS};
  if (process.argv.includes('--consumer-info')) {
    process.stdout.write(JSON.stringify({ok: true, consumer, contract_files: loadedHashes}));
    return;
  }
  const file = process.argv.slice(2).find(arg => !arg.startsWith('--'));
  if (!file) throw Error('Uso: node validate-app.cjs MAPA.zip [--manifest] [--reverify]');
  const stat = fs.statSync(file);
  if (!stat.isFile() || !Number.isSafeInteger(stat.size)) throw Error('Arquivo de mapa inválido.');
  // Reject before reading the full file, matching the browser File.size preflight.
  if (stat.size > LIMITS.maxCompressedBytes) throw Error('Arquivo acima de 256 MiB.');
  const {parsePackageFile, verifyStoredPackage} = require(path.join(sourceRoot, 'src/lib/package/importer.ts'));
  const result = await parsePackageFile(path.basename(file), new Uint8Array(fs.readFileSync(file)));
  const reverified = process.argv.includes('--reverify');
  if (reverified) await verifyStoredPackage(result);
  if (result.manifest.review_resources && (!result.review || result.reviewError)) throw Error((result.reviewError || 'Recursos de revisão não foram carregados.') + (/(?:ramp|alert_surface) deve ser booleano/.test(result.reviewError || '') ? ' Incompatibilidade do app: alert_surface não é obrigatório em segmentos; piso_tatil descreve o caminho, não blocos pontuais de alerta. Não preencha o mapa por suposição.' : ''));
  process.stdout.write(JSON.stringify({ok: true, elapsed_seconds: (performance.now() - started) / 1000, memory: {rss_bytes: process.memoryUsage().rss, max_rss_kib: process.resourceUsage().maxRSS}, review_schemes: result.review?.index.schemes.length || 0, ...(process.argv.includes('--manifest') ? {manifest: result.manifest} : {}), verified_audio: result.audioVerifiedCount, verified_playlists: result.manifest.audio_playlists?.entries.length || 0, stored_reverified: reverified, consumer, contract_files: loadedHashes}));
})().catch(error => { process.stderr.write(error.stack || String(error)); process.exitCode = 1; });
