#!/usr/bin/env python3
"""Real-World Multi-Language Stress Test & Pre-Dashboard Verification Script for arch-wiki.

Usage:
    python tests/run_realworld_bench.py <repo_dir_1> [<repo_dir_2> ...]

For each cloned real-world repository, runs a 6-gate verification BEFORE opening the dashboard:
  1. Framework & Language detection + init_architecture() timing
  2. Structural assertions (valid JSON, modules/endpoints/schemas/SQL/messaging/realtime/frontend counts)
  3. Non-destructive sync_architecture() round-trip check
  4. check_architecture() drift check (separating expected broken-frontend warnings from scanner drift)
  5. generate_html() + embedded OpenAPI JSON parse verification + zero broken double-slash links
  6. Prints summary table and exact architecture.html paths to open in the browser
"""
import importlib.util
import json
import os
import re
import sys
import time
from html import unescape as html_unescape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'templates', 'build_html.py')

spec = importlib.util.spec_from_file_location('build_html', SCRIPT)
bh = importlib.util.module_from_spec(spec)
sys.modules['build_html'] = bh
spec.loader.exec_module(bh)


def verify_repo(repo_path):
    repo_path = os.path.abspath(repo_path)
    name = os.path.basename(repo_path)
    result = {'repo': name, 'path': repo_path, 'status': 'PASS', 'errors': [], 'warnings': []}

    if not os.path.isdir(repo_path):
        result['status'] = 'FAIL'
        result['errors'].append(f'Directory not found: {repo_path}')
        return result

    t0 = time.perf_counter()
    try:
        fw = bh._detect_fw(repo_path)
        data = bh.init_architecture(repo_path)
    except Exception as ex:
        result['status'] = 'FAIL'
        result['errors'].append(f'init_architecture crashed: {type(ex).__name__}: {ex}')
        return result
    elapsed = time.perf_counter() - t0

    # Gate 1: Core metrics
    mods = data.get('modules', [])
    eps = [e for m in mods for e in m.get('endpoints', [])]
    sql_qs = data.get('sqlQueries', [])
    real_sql = [q for q in sql_qs if q.get('queryType')]
    schemas = (data.get('swaggerSchemas') or {}).get('schemas', [])
    msg = data.get('messaging') or {}
    msg_total = len(msg.get('listeners', [])) + len(msg.get('producers', []))
    rt = data.get('realtimeAndRpc') or {}
    rt_total = len(rt.get('websockets', [])) + len(rt.get('graphql', [])) + len(rt.get('grpc', []))
    fe = data.get('frontend') or {}
    fe_routes = fe.get('routes', [])
    fe_calls = fe.get('apiCalls', [])
    fe_broken = fe.get('brokenApiCalls', [])
    infra = data.get('infrastructure', [])

    result.update({
        'fw': fw,
        'language': data['meta']['techStack'].get('language'),
        'framework': data['meta']['techStack'].get('framework'),
        'modules': len(mods),
        'endpoints': len(eps),
        'docker': len(infra),
        'sql_real': len(real_sql),
        'sql_total': len(sql_qs),
        'schemas': len(schemas),
        'messaging': msg_total,
        'realtime_rpc': rt_total,
        'fe_fws': fe.get('frameworks', []),
        'fe_routes': len(fe_routes),
        'fe_calls': len(fe_calls),
        'fe_broken': len(fe_broken),
        'seconds': round(elapsed, 2),
    })

    if len(eps) == 0 and len(fe_routes) == 0 and rt_total == 0:
        result['warnings'].append('0 REST endpoints, 0 frontend routes, and 0 realtime/RPC items detected')

    # Gate 2: Non-destructive --sync round-trip
    try:
        synced = bh.sync_architecture(repo_path)
        assert len(synced.get('modules', [])) == len(mods), 'sync changed module count unexpectedly'
    except Exception as ex:
        result['status'] = 'FAIL'
        result['errors'].append(f'sync_architecture failed: {ex}')

    # Gate 3: --check idempotency (ignoring broken frontend API call warnings which are real findings)
    try:
        ok, diffs = bh.check_architecture(repo_path)
        non_broken_diffs = [d for d in diffs if not d.startswith('! Broken Frontend API call')]
        if non_broken_diffs:
            result['status'] = 'FAIL'
            result['errors'].append(f'check_architecture reported unexpected drift after fresh init: {non_broken_diffs[:3]}')
    except Exception as ex:
        result['status'] = 'FAIL'
        result['errors'].append(f'check_architecture failed: {ex}')

    # Gate 4: Generate HTML & verify embedded OpenAPI JSON + zero broken links
    out_dir = os.path.join(repo_path, 'docs', 'architecture')
    html_path = os.path.join(out_dir, 'architecture.html')
    try:
        bh.generate_html(data, out_dir)
        assert os.path.isfile(html_path) and os.path.getsize(html_path) > 10_000, 'architecture.html too small or missing'
        page = open(html_path, encoding='utf-8').read()
        raw_spec = page.split('id="swaggerOpenApiJsonSrc">', 1)[1].split('</code>', 1)[0]
        spec_obj = json.loads(html_unescape(raw_spec))
        assert 'openapi' in spec_obj and 'paths' in spec_obj, 'Invalid embedded OpenAPI JSON'
        if re.search(r'[">]//[a-z{]', page):
            result['warnings'].append('Detected double-slash path in rendered HTML')
        result['html_path'] = html_path
    except Exception as ex:
        result['status'] = 'FAIL'
        result['errors'].append(f'HTML/OpenAPI verification failed: {ex}')

    return result


def main():
    if len(sys.argv) < 2:
        print('Usage: python tests/run_realworld_bench.py <repo_dir_1> [<repo_dir_2> ...]')
        sys.exit(2)

    results = [verify_repo(p) for p in sys.argv[1:]]
    print('\n' + '=' * 95)
    print(f"{'REPO':<28} {'FW':<10} {'EPS':>5} {'SQL':>5} {'SCH':>4} {'MSG':>4} {'RT':>4} {'FE_RT':>5} {'TIME':>6}  STATUS")
    print('-' * 95)
    failed = 0
    for r in results:
        if r['status'] != 'PASS':
            failed += 1
        print(
            f"{r['repo'][:27]:<28} {str(r.get('fw', '-')):<10} "
            f"{r.get('endpoints', 0):>5} {r.get('sql_real', 0):>5} "
            f"{r.get('schemas', 0):>4} {r.get('messaging', 0):>4} "
            f"{r.get('realtime_rpc', 0):>4} {r.get('fe_routes', 0):>5} "
            f"{str(r.get('seconds', 0)) + 's':>6}  {r['status']}"
        )
        if r.get('fe_fws'):
            print(f"    Frontend: {', '.join(r['fe_fws'])} | API Calls: {r.get('fe_calls', 0)} | Broken Calls: {r.get('fe_broken', 0)}")
        if r.get('html_path'):
            print(f"    Dashboard: {r['html_path']}")
        for w in r['warnings']:
            print(f"    WARN: {w}")
        for e in r['errors']:
            print(f"    ERROR: {e}")
    print('=' * 95)
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
