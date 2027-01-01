"""Regression tests for v2.2.1 Real-World Hardening."""
from pathlib import Path
from conftest import endpoints


def _write(base: Path, rel: str, text: str) -> None:
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')


def test_go_grpc_gateway_proto_rest_rpc_schemas_and_sql(build_html, tmp_path):
    """Protobuf with nested google.api.http options -> REST modules + gRPC RPCs + messages + Go SQL."""
    _write(tmp_path, 'go.mod', 'module example.com/memos\ngo 1.22\n')
    _write(tmp_path, 'SECURITY.md', '# Security Policy\n')
    _write(tmp_path, 'proto/api/v1/memo_service.proto', '''
syntax = "proto3";
package memos.api.v1;

service MemoService {
  rpc ListMemos(ListMemosRequest) returns (ListMemosResponse) {
    option (google.api.http) = {
      get: "/api/v1/memos"
    };
  }
  rpc CreateMemo(CreateMemoRequest) returns (Memo) {
    option (google.api.http) = {
      post: "/api/v1/memos"
      body: "memo"
    };
  }
  rpc DeleteMemo(DeleteMemoRequest) returns (Empty) {
    option (google.api.http) = {
      delete: "/api/v1/memos/{id}"
    };
  }
}

message Memo {
  string name = 1;
  string content = 2;
  int64 create_time = 3;
}
''')
    # Generated pb.go should be ignored by Go scanners and coreLayer
    _write(tmp_path, 'proto/gen/api/v1/memo_service.pb.go', 'package v1\n// generated\nfunc AuthHelper() {}\n')
    _write(tmp_path, 'store/db/postgres/memo.go', '''
package postgres
func (d *DB) ListMemos() {
    query := `SELECT id, content FROM memo WHERE row_status = 'NORMAL' ORDER BY created_ts DESC`
    _ = query
}
''')
    _write(tmp_path, 'store/db/postgres/memo_test.go', '''
package postgres
func TestListMemos() {
    q := `DELETE FROM memo`
    _ = q
}
''')

    data = build_html.init_architecture(str(tmp_path), write_file=False)
    eps = set(endpoints(data))
    assert ('GET', '/api/v1/memos') in eps
    assert ('POST', '/api/v1/memos') in eps
    assert ('DELETE', '/api/v1/memos/{id}') in eps

    grpc_methods = {r['method'] for r in data['realtimeAndRpc']['grpc']}
    assert {'ListMemos', 'CreateMemo', 'DeleteMemo'}.issubset(grpc_methods)

    schema_names = {s['name'] for s in data['swaggerSchemas']['schemas']}
    assert 'Memo' in schema_names

    sql_fns = {q['function'] for q in data['sqlQueries']}
    assert 'ListMemos()' in sql_fns
    assert 'TestListMemos()' not in sql_fns

    core_files = [x.get('file', '') for grp in data['coreLayer'].values() for x in grp]
    assert not any(f.endswith('SECURITY.md') or f.endswith('.pb.go') for f in core_files)

    cmds = [s['command'] for s in data['prerequisites']['setupSteps']]
    assert 'go mod download' in cmds
    assert 'go run .' in cmds
    assert not any('alembic' in c or 'uvicorn' in c for c in cmds)


def test_laravel_multiline_groups_nested_resources_sql_and_schemas(build_html, tmp_path):
    """Laravel multi-line groups, nested apiResource, Eloquent SQL/schemas, and Artisan setupSteps."""
    _write(tmp_path, 'composer.json', '{"require": {"laravel/framework": "^11.0"}}')
    _write(tmp_path, 'artisan', '#!/usr/bin/env php\n')
    _write(tmp_path, 'routes/api.php', '''<?php
use Illuminate\\Support\\Facades\\Route;

Route::prefix('v1')
    ->middleware(['api', 'auth:sanctum'])
    ->group(function () {
        Route::apiResource('albums.songs', AlbumSongController::class)->only(['index', 'show']);
        Route::get('playlists/{id}', [PlaylistController::class, 'show']);
    });
''')
    _write(tmp_path, 'app/Models/Song.php', '''<?php
/**
 * @property string $id
 * @property string $title
 * @property int $length
 */
class Song extends Model {
    protected $fillable = ['title', 'album_id'];
}
''')
    _write(tmp_path, 'app/Services/SongService.php', '''<?php
class SongService {
    public function findByAlbum($albumId) {
        return Song::where('album_id', $albumId)->get();
    }
}
''')

    data = build_html.init_architecture(str(tmp_path), write_file=False)
    mod_ids = {m['id'] for m in data['modules']}
    assert 'albums' in mod_ids
    assert 'playlists' in mod_ids
    assert 'api_base' not in mod_ids

    eps = set(endpoints(data))
    assert ('GET', '/api/v1/albums/{album}/songs') in eps
    assert ('GET', '/api/v1/albums/{album}/songs/{id}') in eps
    assert ('GET', '/api/v1/playlists/{id}') in eps

    schema_names = {s['name'] for s in data['swaggerSchemas']['schemas']}
    assert 'Song' in schema_names

    sql_tables = {t for q in data['sqlQueries'] for t in q.get('tables', [])}
    assert 'songs' in sql_tables

    cmds = [s['command'] for s in data['prerequisites']['setupSteps']]
    assert any('composer install' in c for c in cmds)
    assert 'php artisan migrate --seed' in cmds
    assert 'php artisan serve' in cmds
    assert not any('alembic' in c or 'uvicorn' in c for c in cmds)


def test_fastapi_sqlmodel_tanstack_router_and_openapi_ts_sdk(build_html, tmp_path):
    """FastAPI SQLModel inheritance + React TanStack Router + @hey-api/openapi-ts object-form calls."""
    _write(tmp_path, 'backend/pyproject.toml', '[project]\nname = "app"\ndependencies = ["fastapi", "sqlmodel"]\n')
    _write(tmp_path, 'backend/app/main.py', '''
from fastapi import FastAPI
from app.routes import items
app = FastAPI()
app.include_router(items.router, prefix="/api/v1")
''')
    _write(tmp_path, 'backend/app/routes/items.py', '''
from fastapi import APIRouter
router = APIRouter(prefix="/items")

@router.get("/")
def list_items():
    return []

@router.post("/")
def create_item():
    return {}
''')
    _write(tmp_path, 'backend/app/models.py', '''
from sqlmodel import SQLModel

class ItemBase(SQLModel):
    title: str
    description: str | None = None

class ItemCreate(ItemBase):
    owner_id: str

class ItemPublic(ItemBase):
    id: str
''')
    _write(tmp_path, 'frontend/package.json', '{"name": "fe", "dependencies": {"react": "^19.0.0", "@tanstack/react-router": "^1.0.0"}}')
    _write(tmp_path, 'frontend/src/routes/_layout/items.tsx', '''
import { createFileRoute } from '@tanstack/react-router'
export const Route = createFileRoute('/_layout/items')({
  component: ItemsPage,
  beforeLoad: async () => {},
})
''')
    _write(tmp_path, 'frontend/src/client/sdk.gen.ts', '''
export class ItemsService {
  public static readItems() {
    return __client.get({
      url: '/api/v1/items',
    });
  }
  public static createItem() {
    return __client.post({
      url: '/api/v1/items',
    });
  }
}
''')

    data = build_html.init_architecture(str(tmp_path), write_file=False)
    schema_names = {s['name'] for s in data['swaggerSchemas']['schemas']}
    assert {'ItemBase', 'ItemCreate', 'ItemPublic'}.issubset(schema_names)

    fe = data['frontend']
    fe_routes = {r['path']: r for r in fe['routes']}
    assert '/items' in fe_routes
    assert fe_routes['/items']['component'] == 'ItemsPage'
    assert 'beforeLoad' in fe_routes['/items']['guards']

    fe_calls = {(c['method'], c['normalizedPath']) for c in fe['apiCalls']}
    assert ('GET', '/api/v1/items') in fe_calls
    assert ('POST', '/api/v1/items') in fe_calls
    assert fe['brokenApiCalls'] == []


def test_nestjs_global_prefix_versioning_enum_roles_and_dedup_modules(build_html, tmp_path):
    """NestJS setGlobalPrefix + enableVersioning + @Controller({path,version}) + @Roles(RoleEnum.admin) + dedup."""
    _write(tmp_path, 'package.json', '{"name": "nest-app", "dependencies": {"@nestjs/core": "^10.0.0"}}')
    _write(tmp_path, 'src/main.ts', '''
async function bootstrap() {
  const app = await NestFactory.create(AppModule);
  app.setGlobalPrefix('api');
  app.enableVersioning({ type: VersioningType.URI });
}
''')
    _write(tmp_path, 'src/files/local/files.controller.ts', '''
@Controller({ path: 'files', version: '1' })
export class FilesLocalController {
  @Roles(RoleEnum.admin)
  @Post('upload')
  uploadFile() {}
}
''')
    _write(tmp_path, 'src/files/s3/files.controller.ts', '''
@Controller({ path: 'files', version: '1' })
export class FilesS3Controller {
  @Roles(RoleEnum.admin)
  @Post('upload-s3')
  uploadS3() {}
}
''')

    data = build_html.init_architecture(str(tmp_path), write_file=False)
    mod_ids = [m['id'] for m in data['modules']]
    assert len(mod_ids) == len(set(mod_ids)) == 2

    eps = set(endpoints(data))
    assert ('POST', '/api/v1/files/upload') in eps
    assert ('POST', '/api/v1/files/upload-s3') in eps
    assert 'admin' in data['permissions']['catalog']

    api_nodes = data['systemArchitectureDiagram']['subgraphs'][1]['nodes']
    node_ids = [n['id'] for n in api_nodes]
    assert len(node_ids) == len(set(node_ids))


def test_vue_koel_style_routes_config(build_html, tmp_path):
    """Vue config/routes.ts with { name, path, screen } entries is discovered."""
    _write(tmp_path, 'package.json', '{"name": "vue-app", "dependencies": {"vue": "^3.4.0"}}')
    _write(tmp_path, 'resources/assets/js/config/routes.ts', '''
export const routes = [
  { name: 'songs.index', path: '/songs', screen: 'Songs' },
  { name: 'albums.index', path: '/albums', screen: 'Albums' },
];
''')
    data = build_html.init_architecture(str(tmp_path), write_file=False)
    fe_routes = {r['path']: r['component'] for r in data['frontend']['routes']}
    assert fe_routes.get('/songs') == 'Songs'
    assert fe_routes.get('/albums') == 'Albums'


def test_review_fixes_node_sql_fastapi_include_router_and_core_hygiene(build_html, tmp_path):
    """Verify v2.2.1 review fixes:
    - NestFactory.create() is NOT treated as a Mongoose query
    - this.fileRepository.findById() / this.fileModel.find() ARE extracted
    - FastAPI include_router(login.router) without prefix mounts at '/' (not '/api/login')
    - @hey-api/openapi-ts (options.client ?? client).post<...>({ url: ... }) links cleanly
    - alembic/ migrations and *.spec.ts files are excluded from SQL & coreLayer
    """
    # 1. Node SQL & coreLayer hygiene
    n = tmp_path / 'nest'
    _write(n, 'package.json', '{"name": "n", "dependencies": {"@nestjs/core": "^10.0.0"}}')
    _write(n, 'src/main.ts', 'const app = await NestFactory.create(AppModule);')
    _write(n, 'src/files/file.repository.ts', '''
export class FileRepo {
  find(id: string) { return this.fileRepository.findById(id); }
  list() { return this.fileModel.find({}); }
}
''')
    _write(n, '.install-scripts/remove-mongodb.ts', 'export class X { run() { return this.dbModel.find(); } }')
    nd = build_html.init_architecture(str(n), write_file=False)
    fns = {q['function'] for q in nd['sqlQueries']}
    assert 'NestFactory.create()' not in fns
    assert 'this.fileRepository.findById()' in fns
    assert 'this.fileModel.find()' in fns
    assert 'this.dbModel.find()' not in fns
    assert not any('.install-scripts' in (x.get('file') or '') for g in nd['coreLayer'].values() for x in g)

    # 2. FastAPI include_router(login.router) + OpenAPI-TS (options.client ?? client) + alembic skip
    p = tmp_path / 'fa'
    _write(p, 'backend/pyproject.toml', '[project]\nname = "fa"\ndependencies = ["fastapi"]\n')
    _write(p, 'backend/app/api/main.py', 'from fastapi import APIRouter\napi_router = APIRouter()\napi_router.include_router(login.router)\n')
    _write(p, 'backend/app/api/routes/login.py', 'from fastapi import APIRouter\nrouter = APIRouter(tags=["login"])\n@router.post("/login/access-token")\ndef tok(): pass\n')
    _write(p, 'backend/app/alembic/versions/001_init.py', 'def upgrade():\n    op.execute("SELECT * FROM user")\n')
    _write(p, 'backend/app/crud.py', 'def get_u(): return select(User)\n')
    _write(p, 'frontend/package.json', '{"name": "fe", "dependencies": {"react": "^19.0.0"}}')
    _write(p, 'frontend/src/client/sdk.gen.ts', '''
export class LoginService {
  static tok(options: any) {
    return (options.client ?? client).post<A, B, C>({
      responseType: 'json',
      url: '/api/v1/login/access-token',
      ...options,
    });
  }
}
''')
    pd = build_html.init_architecture(str(p), write_file=False)
    assert ('POST', '/login/access-token') in set(endpoints(pd))
    assert ('POST', '/api/login/login/access-token') not in set(endpoints(pd))
    assert pd['frontend']['apiCalls'], 'OpenAPI-TS call not extracted'
    assert pd['frontend']['brokenApiCalls'] == []
    assert not any('alembic' in (q.get('file') or '') for q in pd['sqlQueries'])

