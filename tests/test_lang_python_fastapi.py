"""Deep stress tests for Python / FastAPI.

Exercises:
- Framework detection via pyproject.toml & requirements.txt
- Project version extraction from pyproject.toml
- Multiple APIRouter modules (inline prefix= and app.include_router(..., prefix=...))
- Core layer scanning: security, middleware, services/crud/models, excluding tests/ & __pycache__/
- Docker Compose integration (FastAPI + Postgres + Redis)
- HTML + OpenAPI JSON generation
- Documented xfail specs for known FastAPI scanner gaps (per-route auth, commented routes, summary=)
"""
import json
import os
from html import unescape as html_unescape

import pytest

from conftest import endpoint_index, endpoints


def test_fastapi_deep_multi_router_and_core_layer(build_html, tmp_path):
    (tmp_path / 'pyproject.toml').write_text(
        '[project]\n'
        'name = "payments-fastapi"\n'
        'version = "1.9.3"\n'
        'dependencies = ["fastapi>=0.111.0", "uvicorn", "sqlalchemy"]\n'
    )
    (tmp_path / 'docker-compose.yml').write_text(
        'services:\n'
        '  api:\n'
        '    build: .\n'
        '    ports: ["8000:8000"]\n'
        '    depends_on: [postgres, redis]\n'
        '  postgres:\n'
        '    image: postgres:16-alpine\n'
        '    ports: ["5432:5432"]\n'
        '  redis:\n'
        '    image: redis:7-alpine\n'
        '    ports: ["6379:6379"]\n'
    )

    app = tmp_path / 'app'
    for sub in ['routers', 'services', 'middleware', 'core']:
        (app / sub).mkdir(parents=True)
    (tmp_path / 'tests').mkdir()

    (app / '__init__.py').write_text('')
    (app / 'main.py').write_text(
        'from fastapi import FastAPI\n'
        'from app.routers import payments_router, webhooks_router\n'
        'app = FastAPI(title="Payments API")\n'
        'app.include_router(payments_router, prefix="/api/v1/payments")\n'
        'app.include_router(webhooks_router, prefix="/api/v1/webhooks")\n'
    )
    (app / 'routers' / 'payments.py').write_text(
        'from fastapi import APIRouter, Depends\n'
        'from app.core.security import get_current_user\n'
        'router = APIRouter()\n'
        '@router.get("/")\n'
        'async def list_payments(user=Depends(get_current_user)): return []\n'
        '@router.post("/")\n'
        'async def create_payment(user=Depends(get_current_user)): return {}\n'
        '@router.get("/{payment_id}")\n'
        'async def get_payment(payment_id: str, user=Depends(get_current_user)): return {}\n'
        '@router.patch("/{payment_id}/capture")\n'
        'async def capture_payment(payment_id: str, user=Depends(get_current_user)): return {}\n'
    )
    (app / 'routers' / 'webhooks.py').write_text(
        'from fastapi import APIRouter\n'
        'router = APIRouter()\n'
        '@router.post("/stripe")\n'
        'async def stripe_hook(): return {"ok": True}\n'
        '@router.post("/paymob")\n'
        'async def paymob_hook(): return {"ok": True}\n'
    )
    (app / 'routers' / 'catalog.py').write_text(
        'from fastapi import APIRouter\n'
        'router = APIRouter(prefix="/api/v1/catalog")\n'
        '@router.get("/items")\n'
        'async def list_items(): return []\n'
        '@router.delete("/items/{item_id}")\n'
        'async def delete_item(item_id: int): return None\n'
    )
    (app / 'core' / 'security.py').write_text('from fastapi.security import OAuth2PasswordBearer\ndef get_current_user(): pass\n')
    (app / 'middleware' / 'request_id.py').write_text('class RequestIdMiddleware(BaseHTTPMiddleware): pass\n')
    (app / 'services' / 'ledger_service.py').write_text('def post_entry(): pass\n')
    # Noise under tests/ must be excluded
    (tmp_path / 'tests' / 'test_payments.py').write_text('@router.get("/fake-test-route")\ndef t(): pass\n')

    data = build_html.init_architecture(str(tmp_path))

    assert build_html._detect_fw(str(tmp_path)) == 'fastapi'
    assert data['meta']['version'] == '1.9.3'
    assert data['meta']['techStack']['language'] == 'Python'
    assert data['meta']['techStack']['framework'] == 'FastAPI'
    assert data['meta']['techStack']['database'] == 'Postgres'

    expected = [
        ('GET', '/api/v1/payments'),
        ('POST', '/api/v1/payments'),
        ('GET', '/api/v1/payments/{payment_id}'),
        ('PATCH', '/api/v1/payments/{payment_id}/capture'),
        ('POST', '/api/v1/webhooks/stripe'),
        ('POST', '/api/v1/webhooks/paymob'),
        ('GET', '/api/v1/catalog/items'),
        ('DELETE', '/api/v1/catalog/items/{item_id}'),
    ]
    assert sorted(endpoints(data)) == sorted(expected)

    idx = endpoint_index(data)
    assert idx[('POST', '/api/v1/payments')]['auth'] is True
    assert idx[('POST', '/api/v1/webhooks/stripe')]['auth'] is False
    assert idx[('GET', '/api/v1/catalog/items')]['auth'] is False

    # Core layer picked up security, middleware, service
    assert any(s['name'] == 'security' for s in data['coreLayer']['security'])
    assert any(m['name'] == 'request_id' for m in data['coreLayer']['middleware'])
    assert any(s['name'] == 'ledger_service' for s in data['coreLayer']['services'])

    # HTML generation succeeds and embeds valid OpenAPI JSON
    out_dir = os.path.join(str(tmp_path), 'docs', 'architecture')
    build_html.generate_html(data, out_dir)
    html = open(os.path.join(out_dir, 'architecture.html'), encoding='utf-8').read()
    spec = json.loads(html_unescape(html.split('id="swaggerOpenApiJsonSrc">', 1)[1].split('</code>', 1)[0]))
    assert spec['openapi'] == '3.0.0'


def test_fastapi_per_route_auth_and_comment_stripping(build_html, tmp_path):
    (tmp_path / 'requirements.txt').write_text('fastapi==0.111.0\n')
    (tmp_path / 'auth.py').write_text(
        'from fastapi import APIRouter, Depends\n'
        'router = APIRouter(prefix="/api/v1/auth")\n'
        '@router.post("/login", summary="Public login")\n'
        'async def login(): return {}\n'
        '@router.get("/me", summary="Current user profile")\n'
        'async def me(user=Depends(get_current_user)): return user\n'
        '# @router.get("/deprecated")\n'
        '# async def old(): return {}\n'
    )
    data = build_html.init_architecture(str(tmp_path))
    idx = endpoint_index(data)
    assert ('GET', '/api/v1/auth/deprecated') not in idx
    assert idx[('POST', '/api/v1/auth/login')]['auth'] is False
    assert idx[('GET', '/api/v1/auth/me')]['auth'] is True
    assert idx[('POST', '/api/v1/auth/login')]['description'] == 'Public login'
