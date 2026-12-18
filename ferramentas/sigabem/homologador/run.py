"""HOMOLOGADOR: local snapshots, isolated browser, append-only evidence."""
from __future__ import annotations
import argparse, hashlib, html, json, os, shutil, subprocess, sys, time, uuid, webbrowser
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
IGNORE = {'node_modules', '.git', '__pycache__', '.output', '.tanstack', '.wrangler', 'dist'}

def inventory(folder):
    result = {}
    for directory, dirs, files in os.walk(folder, followlinks=False):
        dirs[:] = [d for d in dirs if d not in IGNORE and not Path(directory, d).is_symlink()]
        for name in files:
            p = Path(directory, name)
            if name.startswith('.env') or p.is_symlink():
                continue
            result[p.relative_to(folder).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return result

def copy_source(source, target):
    shutil.copytree(source, target, ignore=lambda d, names: [n for n in names if n in IGNORE or n.startswith('.env')])
    deps = source / 'node_modules'
    if deps.is_dir():
        # Only dependencies inside HOMOLOGADOR are reused. No original app paths.
        if os.name == 'nt':
            command = "$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path '" + str(target/'node_modules').replace("'", "''") + "' -Target '" + str(deps).replace("'", "''") + "' | Out-Null"
            subprocess.run(['powershell', '-NoProfile', '-Command', command], check=True, capture_output=True)
        else:
            (target/'node_modules').symlink_to(deps, target_is_directory=True)

def environment(run):
    # Explicit environment allowlist: no cloud credentials inherited by tests.
    keep = {'PATH', 'PATHEXT', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'PROGRAMW6432', 'LOCALAPPDATA', 'APPDATA', 'USERPROFILE', 'HOME', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE'}
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env.update({'CI': '1', 'NO_COLOR': '1', 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONPATH': str(BASE/'guards'), 'NODE_OPTIONS': '--require="'+(BASE/'network-guard.cjs').as_posix()+'"', 'VITE_SUPABASE_URL': 'https://homologador.invalid', 'VITE_SUPABASE_PUBLISHABLE_KEY': 'sb_publishable_HOMOLOGADOR_FICTICIO', 'SUPABASE_URL': 'https://homologador.invalid', 'SUPABASE_PUBLISHABLE_KEY': 'sb_publishable_HOMOLOGADOR_FICTICIO', 'TEMP': str(run/'temp'), 'TMP': str(run/'temp')})
    (run/'temp').mkdir()
    return env

def terminate_tree(process):
    if os.name == 'nt':
        subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
    else:
        process.kill()
    process.wait()

def main():
    parser = argparse.ArgumentParser(description='Executa homologação local, sem corrigir os aplicativos.')
    parser.add_argument('--open', action='store_true', help='Abrir relatório HTML ao terminar')
    parser.add_argument('--unit-only', action='store_true')
    parser.add_argument('--runs', type=Path, help='Diretório de execuções e relatórios locais')
    args = parser.parse_args()
    runs = args.runs.resolve() if args.runs else BASE/'runs'
    run = runs/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6])
    run.mkdir(parents=True)
    sandbox = run/'sandbox'; sandbox.mkdir()
    report = {'name': 'HOMOLOGADOR', 'started_at': datetime.now(timezone.utc).isoformat(), 'run': str(run), 'cases': [], 'limitations': ['Autorização de repositório simulada; nenhuma conta real.', 'Áudio de ensaio artificial; não avalia escuta, GPS real ou acessibilidade física.', 'Perfis de navegador novos; não usa dados pessoais.', 'Barreiras de rede no navegador e processos de teste; não constituem sandbox de SO para código hostil.']}
    if (BASE/'sources/provenance.json').exists(): report['provenance'] = json.loads((BASE/'sources/provenance.json').read_text(encoding='utf-8'))
    env = environment(run)
    def record(name, state, **extra):
        row = {'name': name, 'status': state, **extra}; report['cases'].append(row)
        print(state, name, flush=True)
        return state == 'APROVADO'
    def execute(name, command, cwd, timeout=900):
        started = time.monotonic(); logfile = run/(name+'.log')
        try:
            with logfile.open('w', encoding='utf-8') as log:
                process = subprocess.Popen(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
                try: code = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    terminate_tree(process)
                    return record(name, 'BLOQUEADO', reason='Tempo limite excedido', log=logfile.name)
            return record(name, 'APROVADO' if code == 0 else 'FALHOU', exit_code=code, seconds=round(time.monotonic()-started, 2), log=logfile.name)
        except (OSError, ValueError) as error:
            return record(name, 'BLOQUEADO', reason=str(error), log=logfile.name)
    before = inventory(BASE/'sources')
    (run/'source-hashes.json').write_text(json.dumps(before, indent=2), encoding='utf-8')
    try:
        execute('autoteste-isolamento', [sys.executable, str(BASE/'test_homologador.py'), '-v'], BASE)
        sig = sandbox/'campus_app/frontend-validation'; campo = sandbox/'campo'; pack = sandbox/'campus_app/preparador'
        copy_source(BASE/'sources/sigabem', sig)
        copy_source(BASE/'sources/campo', campo)
        shutil.copytree(BASE/'sources/empacotador/preparador', pack, ignore=shutil.ignore_patterns('__pycache__','dist'))
        for f in (BASE/'sources/empacotador').glob('*.py'): shutil.copy2(f, sandbox/'campus_app'/f.name)
        record('copias-isoladas', 'APROVADO')
        execute('unitarios-empacotador', [sys.executable, '-m', 'unittest', 'discover', '-p', 'test_*.py', '-v'], pack)
        execute('unitarios-pipeline', [sys.executable, '-m', 'unittest', 'test_pipeline', '-v'], sandbox/'campus_app')
        unit_results = {}
        for name, app in [('sigabem',sig), ('campo',campo)]:
            vitest = app/'node_modules/vitest/vitest.mjs'
            if vitest.exists():
                unit_results[name] = execute('unitarios-'+name, ['node', str(vitest), 'run', '--maxWorkers=2', '--reporter=default', '--reporter=json', '--outputFile='+str(run/(name+'-vitest.json'))], app)
                detail_file=run/(name+'-vitest.json')
                if detail_file.exists():
                    detail=json.loads(detail_file.read_text(encoding='utf-8'))
                    report.setdefault('unit_counts', {})[name]={k:detail.get(k,0) for k in ['numTotalTests','numPassedTests','numFailedTests','numPendingTests']}
                    if detail.get('numPendingTests',0): record('unitarios-'+name+'-pendentes', 'NÃO EXECUTADO', reason=str(detail['numPendingTests'])+' teste(s) ignorado(s) pela suíte original; veja '+detail_file.name)
            else: record('unitarios-'+name, 'BLOQUEADO', reason='Dependências locais ausentes. Execute Preparar-HOMOLOGADOR.ps1.'); unit_results[name] = False
        if not args.unit_only:
            generated = execute('gerar-exportar-bundle', [sys.executable, str(BASE/'generate_bundle.py'), str(pack), str(run/'artifacts')], sandbox)
            builds = {}
            for name, app in [('sigabem',sig), ('campo',campo)]:
                vite = app/'node_modules/vite/bin/vite.js'
                builds[name] = execute('build-'+name, ['node', str(vite), 'build'], app) if vite.exists() else record('build-'+name, 'BLOQUEADO', reason='Vite ausente')
            execute('fluxos-navegador', ['node', str(BASE/'browser.mjs'), str(run), str(sig), str(campo)], sandbox, timeout=600)
            browser_report = run/'browser.json'
            if browser_report.exists():
                details = json.loads(browser_report.read_text(encoding='utf-8')); report['browser'] = details
                for case in details.get('cases', []): report['cases'].append(case)
        else:
            record('fluxos-completos', 'NÃO EXECUTADO', reason='Opção --unit-only')
    except Exception as error:
        record('infraestrutura', 'BLOQUEADO', reason=repr(error))
    finally:
        after = inventory(BASE/'sources')
        changed = sorted(k for k in set(before)|set(after) if before.get(k) != after.get(k))
        record('integridade-das-fontes', 'FALHOU' if changed else 'APROVADO', changed=changed)
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        states = [r['status'] for r in report['cases']]
        report['status'] = 'FALHOU' if 'FALHOU' in states else 'INCOMPLETO' if any(s in states for s in ['BLOQUEADO','NÃO EXECUTADO']) else 'APROVADO'
        (run/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        rows = ''.join('<tr><td>'+html.escape(c['name'])+'</td><td>'+html.escape(c['status'])+'</td><td>'+('<a href="'+html.escape(c['log'])+'">Log</a> ' if c.get('log') else '')+('<a href="'+html.escape(c['screenshot'])+'">Imagem</a> ' if c.get('screenshot') else '')+html.escape(c.get('reason',''))+'</td></tr>' for c in report['cases'])
        page = '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>HOMOLOGADOR</title><style>body{font:18px system-ui;max-width:1100px;margin:40px auto;padding:20px;color:#17253b}table{border-collapse:collapse;width:100%}td,th{padding:12px;text-align:left;border-bottom:1px solid #ccc}a{color:#174bb5}h1{font-size:36px}</style><h1>HOMOLOGADOR</h1><p>Resultado: <strong>'+report['status']+'</strong></p><p>Execução local e isolada. Os aplicativos não foram corrigidos.</p><p><a href="report.json">Relatório JSON</a> · <a href="source-hashes.json">Hashes das fontes testadas</a></p><table><tr><th>Cenário</th><th>Resultado</th><th>Evidência</th></tr>'+rows+'</table><h2>Limites do ensaio</h2><ul>'+''.join('<li>'+html.escape(x)+'</li>' for x in report['limitations'])+'</ul></html>'
        (run/'report.html').write_text(page, encoding='utf-8')
        latest = BASE/'latest.json' if runs == BASE/'runs' else runs/'latest.json'
        marker = latest.with_name('.latest-'+run.name+'.json')
        marker.write_text(json.dumps({'run': str(run), 'status': report['status']}, ensure_ascii=False, indent=2), encoding='utf-8')
        marker.replace(latest)
        print('Relatório:', run/'report.html', flush=True)
        if args.open: webbrowser.open((run/'report.html').as_uri())
    return 0 if report['status'] == 'APROVADO' else 1

if __name__ == '__main__':
    preferred=BASE/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if preferred.exists() and preferred.resolve()!=Path(sys.executable).resolve():
        sys.exit(subprocess.call([str(preferred), str(Path(__file__).resolve()), *sys.argv[1:]]))
    sys.exit(main())
