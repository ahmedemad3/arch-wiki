"""Regression tests for v2.3.1 Standalone Frontend external cards & Cross-Repo Linking."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def _write(base: Path, rel: str, text: str) -> None:
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')


def _assert_js_valid(page_html: str) -> None:
    node = shutil.which('node')
    if not node:
        return
    for m in re.finditer(r'<script([^>]*)>([\s\S]*?)</script>', page_html):
        attrs, body = m.group(1), m.group(2)
        if 'src=' in attrs or 'application/json' in attrs or 'text/plain' in attrs or 'mermaid' in attrs.lower():
            continue
        if not body.strip():
            continue
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as tf:
            tf.write(body)
            js_path = tf.name
        try:
            res = subprocess.run([node, '--check', js_path], capture_output=True, text=True)
            assert res.returncode == 0, f'Generated JS SyntaxError:\n{res.stderr}'
        finally:
            os.unlink(js_path)


def test_standalone_frontend_shows_external_api_calls_on_page_cards(build_html, tmp_path):
    """Standalone Frontend repo (no local backend) shows outgoing calls as 'external' without failing --check."""
    _write(tmp_path, 'package.json', json.dumps({
        'name': 'standalone-spa',
        'version': '1.0.0',
        'dependencies': {'react': '^19.0.0', '@tanstack/react-router': '^1.0.0'},
    }))
    _write(tmp_path, 'src/routes/orders.tsx', '''
import { createFileRoute } from '@tanstack/react-router'
import { OrdersService } from '@/client'
export const Route = createFileRoute('/orders')({ component: OrdersPage })
function OrdersPage() {
  OrdersService.listOrders({ query: { status: 'open' } });
}
''')
    _write(tmp_path, 'src/client/sdk.gen.ts', '''
export class OrdersService {
  public static listOrders(options?: any) {
    return (options?.client ?? client).get<Order[], any, true>({
      url: '/api/v1/orders',
      ...options,
    });
  }
  public static healthCheck(options?: any) {
    return (options?.client ?? client).get({ url: '/api/v1/health', ...options });
  }
}
''')

    data = build_html.init_architecture(str(tmp_path), write_file=True)
    fe = data['frontend']
    assert fe['brokenApiCalls'] == []

    orders_card = next(p for p in fe['pageContracts'] if p['name'] == 'OrdersPage')
    assert orders_card['status'] == 'external'
    assert len(orders_card['endpoints']) == 1
    assert orders_card['endpoints'][0]['fePath'] == '/api/v1/orders'
    assert orders_card['endpoints'][0]['linkStatus'] == 'external'
    assert len(fe['unassignedCalls']) == 1
    assert fe['unassignedCalls'][0]['fePath'] == '/api/v1/health'

    # --check passes with zero drift on standalone frontend
    ok, diffs = build_html.check_architecture(str(tmp_path))
    assert ok is True
    assert diffs == []

    out_dir = os.path.join(str(tmp_path), 'docs', 'architecture')
    build_html.generate_html(data, out_dir)
    page_html = open(os.path.join(out_dir, 'architecture.html'), encoding='utf-8').read()
    assert 'External API' in page_html
    _assert_js_valid(page_html)


def test_cross_repo_linking_via_backend_spec_and_backend_root(build_html, tmp_path):
    """Separate Backend & Frontend repos link cleanly via --backend-spec and --backend-root."""
    be_dir = tmp_path / 'backend-repo'
    fe_dir = tmp_path / 'frontend-repo'

    # Separate Backend repo (FastAPI)
    _write(be_dir, 'pyproject.toml', '[project]\nname = "orders-api"\ndependencies = ["fastapi"]\n')
    _write(be_dir, 'app/api/main.py', 'from fastapi import APIRouter\napi_router = APIRouter()\napi_router.include_router(orders.router)\n')
    _write(be_dir, 'app/api/routes/orders.py', '''
from fastapi import APIRouter
router = APIRouter(prefix="/orders", tags=["orders"])

@router.get("/", response_model=OrdersList)
def list_orders(status: str | None = None):
    return OrdersList()
''')

    # Separate Frontend repo (React + TanStack Router + OpenAPI-TS)
    _write(fe_dir, 'package.json', json.dumps({
        'name': 'orders-web',
        'version': '1.0.0',
        'dependencies': {'react': '^19.0.0', '@tanstack/react-router': '^1.0.0'},
    }))
    _write(fe_dir, 'src/routes/orders.tsx', '''
import { createFileRoute } from '@tanstack/react-router'
import { OrdersService } from '@/client'
export const Route = createFileRoute('/orders')({ component: OrdersPage })
function OrdersPage() {
  OrdersService.listOrders();
  OrdersService.legacyCancel();
}
''')
    _write(fe_dir, 'src/client/sdk.gen.ts', '''
export class OrdersService {
  public static listOrders(options?: any) {
    return (options?.client ?? client).get<OrdersList, any, true>({
      url: '/api/v1/orders/',
      ...options,
    });
  }
  public static legacyCancel(options?: any) {
    return (options?.client ?? client).post({
      url: '/api/v1/orders/legacy-cancel',
      ...options,
    });
  }
}
''')

    # Mode 1: --backend-root (in-memory live scan, does NOT write files to backend repo)
    data_root = build_html.init_architecture(str(fe_dir), write_file=False, backend_root=str(be_dir))
    assert not (be_dir / 'docs' / 'architecture' / 'architecture.json').exists()
    assert data_root['meta']['linkedBackend']['mode'] == 'backend-root'
    orders_card = next(p for p in data_root['frontend']['pageContracts'] if p['name'] == 'OrdersPage')
    assert orders_card['status'] == 'broken'
    eps_by_path = {e['fePath']: e for e in orders_card['endpoints']}
    assert eps_by_path['/api/v1/orders/']['linkStatus'] == 'linked'
    assert eps_by_path['/api/v1/orders/']['backendUrl'] == '/orders'
    assert eps_by_path['/api/v1/orders/']['responseSchema']['be'] == 'OrdersList'
    assert 'status' in eps_by_path['/api/v1/orders/']['queryParams']['be']
    assert eps_by_path['/api/v1/orders/legacy-cancel']['linkStatus'] == 'broken'
    assert len(data_root['frontend']['brokenApiCalls']) == 1

    # Mode 2: --backend-spec via CLI (reads backend's docs/architecture/architecture.json)
    build_html.init_architecture(str(be_dir), write_file=True)
    be_spec = be_dir / 'docs' / 'architecture' / 'architecture.json'
    script = Path(build_html.__file__).resolve()
    res = subprocess.run(
        [sys.executable, str(script), str(fe_dir), '--init', '--backend-spec', str(be_spec)],
        capture_output=True, text=True,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    fe_json = json.loads((fe_dir / 'docs' / 'architecture' / 'architecture.json').read_text(encoding='utf-8'))
    assert fe_json['meta']['linkedBackend']['mode'] == 'backend-spec'
    assert len(fe_json['modules']) == 1
    assert len(fe_json['frontend']['brokenApiCalls']) == 1
    fe_html = (fe_dir / 'docs' / 'architecture' / 'architecture.html').read_text(encoding='utf-8')
    assert 'Frontend ↔ Backend Contract Hub' in fe_html
    assert 'Broken Frontend' in fe_html
    _assert_js_valid(fe_html)
