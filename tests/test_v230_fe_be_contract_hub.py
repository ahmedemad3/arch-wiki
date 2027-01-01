"""Regression tests for v2.3.0 Frontend <-> Backend Contract Hub."""
import json
import os
from pathlib import Path


def _write(base: Path, rel: str, text: str) -> None:
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')


def test_join_ep_full_eliminates_double_slashes(build_html):
    assert build_html._join_ep_full('/', '/login/access-token') == '/login/access-token'
    assert build_html._join_ep_full('/api/v1/', '/users') == '/api/v1/users'
    assert build_html._join_ep_full('/api/v1', 'items/{id}') == '/api/v1/items/{id}'
    assert build_html._join_ep_full('', '/health') == '/health'
    assert build_html._join_ep_full('/items', '/') == '/items'


def test_fastapi_page_to_sdk_contract_hub_and_html(build_html, tmp_path):
    """React TanStack Router -> @hey-api/openapi-ts SDK -> FastAPI endpoints with full contracts."""
    _write(tmp_path, 'backend/pyproject.toml', '[project]\nname = "shop"\ndependencies = ["fastapi", "sqlmodel"]\n')
    _write(tmp_path, 'backend/app/api/main.py', '''
from fastapi import APIRouter
api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(items.router)
''')
    _write(tmp_path, 'backend/app/api/routes/login.py', '''
from fastapi import APIRouter, HTTPException
router = APIRouter(tags=["login"])

@router.post("/login/access-token")
def login_access_token(form_data: OAuth2PasswordRequestForm) -> Token:
    if False:
        raise HTTPException(status_code=400, detail="Bad creds")
    return Token()
''')
    _write(tmp_path, 'backend/app/api/routes/items.py', '''
from fastapi import APIRouter, HTTPException
router = APIRouter(prefix="/items", tags=["items"])

@router.get("/", response_model=ItemsPublic)
def read_items(session: SessionDep, skip: int = 0, limit: int = 100):
    return ItemsPublic()

@router.post("/", response_model=ItemPublic, status_code=201)
def create_item(session: SessionDep, item_in: ItemCreate):
    return ItemPublic()

@router.delete("/{id}")
def delete_item(session: SessionDep, id: str):
    if False:
        raise HTTPException(status_code=404, detail="Not found")
    return None
''')
    _write(tmp_path, 'frontend/package.json', '{"name": "web", "dependencies": {"react": "^19.0.0", "@tanstack/react-router": "^1.0.0"}}')
    _write(tmp_path, 'frontend/src/routes/_layout/items.tsx', '''
import { createFileRoute } from '@tanstack/react-router'
import { ItemsService } from '@/client'
export const Route = createFileRoute('/_layout/items')({
  component: Items,
  beforeLoad: async () => {},
})
function Items() {
  ItemsService.readItems({ query: { skip: 0, limit: 100 } });
  ItemsService.createItem({ body: { title: 'book' } });
}
''')
    _write(tmp_path, 'frontend/src/routes/login.tsx', '''
import { createFileRoute } from '@tanstack/react-router'
import { LoginService } from '@/client'
export const Route = createFileRoute('/login')({
  component: Login,
})
function Login() {
  LoginService.loginAccessToken({ body: { username: 'a', password: 'b' } });
}
''')
    _write(tmp_path, 'frontend/src/client/sdk.gen.ts', '''
export class LoginService {
  public static loginAccessToken(options: any) {
    return (options.client ?? client).post<TokenResponse, LoginErrors, true>({
      url: '/api/v1/login/access-token',
      ...options,
    });
  }
}
export class ItemsService {
  public static readItems(options?: any) {
    return (options?.client ?? client).get<ItemsPublic, any, true>({
      url: '/api/v1/items/',
      ...options,
    });
  }
  public static createItem(options: any) {
    return (options.client ?? client).post<ItemPublic, any, true>({
      url: '/api/v1/items/',
      ...options,
    });
  }
  public static deleteItem(options: any) {
    return (options.client ?? client).delete<any, any, true>({
      url: '/api/v1/items/{id}',
      ...options,
    });
  }
}
''')

    data = build_html.init_architecture(str(tmp_path), write_file=False)
    fe = data['frontend']
    assert fe['brokenApiCalls'] == []

    by_page = {p['name']: p for p in fe['pageContracts']}
    assert 'Items' in by_page
    assert 'Login' in by_page

    # Items page links directly to GET /items and POST /items with real contracts
    items_eps = {(e['method'], e['backendUrl']): e for e in by_page['Items']['endpoints']}
    assert ('GET', '/items') in items_eps
    assert ('POST', '/items') in items_eps
    get_items = items_eps[('GET', '/items')]
    assert 'skip' in get_items['queryParams']['be']
    assert 'limit' in get_items['queryParams']['be']
    assert get_items['responseSchema']['be'] == 'ItemsPublic'
    assert 200 in get_items['statusCodes']['success']

    post_items = items_eps[('POST', '/items')]
    assert post_items['requestBody']['be'] == 'ItemCreate'
    assert post_items['responseSchema']['be'] == 'ItemPublic'
    assert 201 in post_items['statusCodes']['success']
    assert 422 in post_items['statusCodes']['errors']

    # Login page has no double slash '//login/access-token'
    login_eps = {(e['method'], e['backendUrl']): e for e in by_page['Login']['endpoints']}
    assert ('POST', '/login/access-token') in login_eps
    assert ('POST', '//login/access-token') not in login_eps
    assert 400 in login_eps[('POST', '/login/access-token')]['statusCodes']['errors']

    # Uncalled SDK method lands in unassignedCalls so zero endpoints are hidden
    un_urls = {(u['method'], u['backendUrl']) for u in fe['unassignedCalls']}
    assert ('DELETE', '/items/{id}') in un_urls

    # Backend ep['pages'] carries real page names
    login_mod = next(m for m in data['modules'] if m['id'] == 'login')
    assert 'Login' in login_mod['endpoints'][0]['pages']

    # HTML renders the redesigned Contract Hub with Page Cards & jump helper
    out_dir = os.path.join(str(tmp_path), 'docs', 'architecture')
    os.makedirs(out_dir, exist_ok=True)
    build_html.generate_html(data, out_dir)
    page_html = open(os.path.join(out_dir, 'architecture.html'), encoding='utf-8').read()
    assert 'Frontend ↔ Backend Contract Hub' in page_html
    assert 'id="feContractData"' in page_html
    assert 'id="feSearch"' in page_html
    assert 'feJumpToEndpoint' in page_html
    assert 'id="feSharedWrap"' in page_html

    # Embedded JSON contains both page cards and unassigned calls
    raw_json = page_html.split('id="feContractData">', 1)[1].split('</script>', 1)[0]
    hub = json.loads(raw_json)
    assert len(hub['pages']) == 2
    assert len(hub['unassigned']) == 1

    # Verify generated inline JavaScript parses cleanly (if Node.js is available)
    import re as _re, shutil, subprocess, tempfile
    node = shutil.which('node')
    if node:
        for m in _re.finditer(r'<script([^>]*)>([\s\S]*?)</script>', page_html):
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


def test_vue_screen_two_hop_store_service_linking_and_mismatch(build_html, tmp_path):
    """Vue routes.ts -> SongsScreen.vue -> songStore.ts -> songService.ts -> Laravel API + query mismatch."""
    _write(tmp_path, 'composer.json', '{"require": {"laravel/framework": "^11.0"}}')
    _write(tmp_path, 'routes/api.php', '''<?php
Route::middleware('auth:sanctum')->group(function () {
    Route::get('songs', [SongController::class, 'index']);
});
''')
    _write(tmp_path, 'app/Http/Controllers/SongController.php', '''<?php
class SongController {
    public function index(Request $request) {
        $sort = $request->query('sort');
        return response()->json([], 200);
    }
}
''')
    _write(tmp_path, 'package.json', '{"name": "music-app", "dependencies": {"vue": "^3.4.0"}}')
    _write(tmp_path, 'resources/assets/js/config/routes.ts', '''
export const routes = [
  { name: 'songs.index', path: '/songs', screen: 'Songs' },
];
''')
    _write(tmp_path, 'resources/assets/js/components/screens/SongsScreen.vue', '''
<script setup lang="ts">
import { songStore } from '@/stores/songStore'
songStore.fetchAll()
</script>
''')
    _write(tmp_path, 'resources/assets/js/stores/songStore.ts', '''
import { songService } from '@/services/songService'
export const songStore = { fetchAll: () => songService.list() }
''')
    _write(tmp_path, 'resources/assets/js/services/songService.ts', '''
export const songService = {
  list: () => http.get<Song[]>('songs?sort=asc&extraParam=1')
}
''')

    data = build_html.init_architecture(str(tmp_path), write_file=False)
    songs_card = next(p for p in data['frontend']['pageContracts'] if p['name'] == 'Songs')
    assert songs_card['status'] == 'mismatch'
    ep = songs_card['endpoints'][0]
    assert ep['backendUrl'] == '/api/songs'
    assert 'extraParam' in ep['queryParams']['fe']
    assert 'sort' in ep['queryParams']['be']
    assert ep['responseSchema']['fe'] == 'Song[]'
    assert any('extraParam' in m for m in ep['mismatches'])
    assert 200 in ep['statusCodes']['success']
    assert 401 in ep['statusCodes']['errors']
