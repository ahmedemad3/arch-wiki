"""Deep tests for v2.2.0: Full-Stack Frontend (Angular, React/Next.js, Vue/Nuxt),
Screen-to-API auto-linking, Broken API call detection in --check, OpenAPI schema
properties, and conditional Frontend & Realtime/RPC tabs in architecture.html.
"""
import json
import os
from html import unescape as html_unescape


def test_fullstack_express_and_angular_screen_to_api_and_broken_calls(build_html, tmp_path):
    # Backend Express
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'billing-fullstack',
        'version': '2.2.0',
        'dependencies': {'express': '^4.19.0'},
    }))
    be_routes = tmp_path / 'src' / 'routes'
    be_routes.mkdir(parents=True)
    (be_routes / 'invoices.routes.js').write_text(
        'const router = require("express").Router();\n'
        'router.get("/", auth("invoices:read"), listInvoices);\n'
        'router.post("/", auth("invoices:write"), createInvoice);\n'
        'module.exports = router;\n'
    )

    # Frontend Angular under frontend/
    fe = tmp_path / 'frontend'
    (fe / 'src' / 'app' / 'invoices').mkdir(parents=True)
    (fe / 'package.json').write_text(json.dumps({
        'name': '@billing/web',
        'dependencies': {
            '@angular/core': '^18.0.0',
            '@ngrx/store': '^18.0.0',
            '@angular/material': '^18.0.0',
        },
    }))
    (fe / 'src' / 'app' / 'app.routes.ts').write_text(
        'export const routes: Routes = [\n'
        '  { path: "invoices", component: InvoicesComponent, canActivate: [authGuard] },\n'
        '  { path: "invoices/:id", loadComponent: () => import("./invoices/detail").then(m => m.InvoiceDetailComponent), canActivate: [authGuard, financeGuard] },\n'
        '];\n'
    )
    (fe / 'src' / 'app' / 'invoices' / 'invoices.service.ts').write_text(
        'export class InvoicesService {\n'
        '  list() { return this.http.get<Invoice[]>("/api/v1/invoices"); }\n'
        '  create(dto: any) { return this.http.post("/api/v1/invoices", dto); }\n'
        '  legacyVoid(id: string) { return this.http.post(`/api/v1/invoices/${id}/legacy-void`, {}); }\n'
        '}\n'
    )

    data = build_html.init_architecture(str(tmp_path))
    fe_data = data['frontend']

    assert fe_data['frameworks'] == ['Angular']
    assert 'NgRx' in fe_data['stateManagement']
    assert 'Angular Material' in fe_data['uiLibraries']

    fe_routes = {r['path']: r for r in fe_data['routes']}
    assert '/invoices' in fe_routes
    assert fe_routes['/invoices']['guards'] == ['authGuard']
    assert '/invoices/:id' in fe_routes
    assert fe_routes['/invoices/:id']['lazy'] is True
    assert fe_routes['/invoices/:id']['guards'] == ['authGuard', 'financeGuard']

    # Screen-to-API auto-linking populates ep['pages'] and permissions.adminPages
    inv_mod = next(m for m in data['modules'] if m['id'] == 'invoices')
    get_ep = next(e for e in inv_mod['endpoints'] if e['method'] == 'GET')
    assert 'Invoices' in get_ep['pages']
    perm_read = next(d for d in data['permissions']['details'] if d['slug'] == 'invoices:read')
    assert 'Invoices' in perm_read['adminPages']

    # Broken Frontend -> Backend API call detected
    assert len(fe_data['brokenApiCalls']) == 1
    assert fe_data['brokenApiCalls'][0]['method'] == 'POST'
    assert 'legacy-void' in fe_data['brokenApiCalls'][0]['path']

    # --check flags the broken frontend API call
    ok, diffs = build_html.check_architecture(str(tmp_path))
    assert ok is False
    assert any('Broken Frontend API call' in d for d in diffs)

    # HTML includes the conditional Frontend & UI tab
    out_dir = os.path.join(str(tmp_path), 'docs', 'architecture')
    build_html.generate_html(data, out_dir)
    page = open(os.path.join(out_dir, 'architecture.html'), encoding='utf-8').read()
    assert 'id="sec-frontend"' in page
    assert 'Broken Frontend' in page


def test_standalone_nextjs_and_react_router_discovery(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'storefront-web',
        'version': '1.0.0',
        'dependencies': {
            'next': '^15.0.0',
            'react': '^19.0.0',
            'zustand': '^5.0.0',
            'tailwindcss': '^4.0.0',
        },
    }))
    (tmp_path / 'app' / '(dashboard)' / 'orders' / '[id]').mkdir(parents=True)
    (tmp_path / 'app' / '(dashboard)' / 'orders' / '[id]' / 'page.tsx').write_text(
        'export default function OrderDetailPage() {\n'
        '  fetch("/api/v1/orders/123");\n'
        '  return null;\n'
        '}\n'
    )
    (tmp_path / 'src').mkdir()
    (tmp_path / 'src' / 'App.tsx').write_text(
        'export function App() {\n'
        '  return <Route path="/settings" element={<SettingsPage />} />;\n'
        '}\n'
    )

    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'nextjs'
    assert data['meta']['techStack']['framework'] == 'Next.js'
    fe = data['frontend']
    assert 'Next.js' in fe['frameworks']
    assert 'Zustand' in fe['stateManagement']
    assert 'Tailwind CSS' in fe['uiLibraries']
    paths = {r['path'] for r in fe['routes']}
    assert {'/orders/:id', '/settings'} <= paths


def test_vue_and_nuxt_routes_guards_and_state(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'portal-nuxt',
        'version': '1.0.0',
        'dependencies': {'nuxt': '^3.12.0', 'vue': '^3.4.0', 'pinia': '^2.1.0', 'vuetify': '^3.6.0'},
    }))
    (tmp_path / 'pages' / 'products').mkdir(parents=True)
    (tmp_path / 'pages' / 'products' / '[slug].vue').write_text(
        '<script setup>\nconst { data } = await useFetch("/api/v1/products");\n</script>\n'
    )
    (tmp_path / 'router').mkdir()
    (tmp_path / 'router' / 'index.ts').write_text(
        'export const router = createRouter({\n'
        '  routes: [\n'
        '    { path: "/admin/audit", component: AuditView, meta: { requiresAuth: true, roles: ["admin"] } }\n'
        '  ]\n'
        '});\n'
    )

    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'nuxt'
    fe = data['frontend']
    assert 'Nuxt' in fe['frameworks']
    assert 'Pinia' in fe['stateManagement']
    assert 'Vuetify' in fe['uiLibraries']
    by_p = {r['path']: r for r in fe['routes']}
    assert '/products/:slug' in by_p
    assert '/admin/audit' in by_p
    assert set(by_p['/admin/audit']['guards']) == {'requiresAuth', 'admin'}


def test_openapi_schema_properties_and_realtime_html_tab(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'rt-openapi',
        'version': '1.0.0',
        'dependencies': {'express': '^4.19.0'},
    }))
    (tmp_path / 'prisma').mkdir()
    (tmp_path / 'prisma' / 'schema.prisma').write_text(
        'model Wallet {\n'
        '  id String @id\n'
        '  balanceCents Int\n'
        '  active Boolean\n'
        '}\n'
    )
    (tmp_path / 'proto').mkdir()
    (tmp_path / 'proto' / 'wallet.proto').write_text(
        'service WalletService {\n'
        '  rpc GetBalance (BalanceReq) returns (BalanceRes);\n'
        '}\n'
    )

    data = build_html.init_architecture(str(tmp_path))
    out_dir = os.path.join(str(tmp_path), 'docs', 'architecture')
    build_html.generate_html(data, out_dir)
    page = open(os.path.join(out_dir, 'architecture.html'), encoding='utf-8').read()

    # OpenAPI spec embeds schema properties with mapped types
    spec = json.loads(html_unescape(page.split('id="swaggerOpenApiJsonSrc">', 1)[1].split('</code>', 1)[0]))
    wallet_props = spec['components']['schemas']['Wallet']['properties']
    assert wallet_props['id']['type'] == 'string'
    assert wallet_props['balanceCents']['type'] == 'integer'
    assert wallet_props['active']['type'] == 'boolean'

    # Realtime & RPC tab is rendered in architecture.html
    assert 'id="sec-realtime"' in page
    assert 'WalletService.GetBalance' in page
