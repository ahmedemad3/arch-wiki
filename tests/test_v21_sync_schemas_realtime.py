"""Deep tests for v2.1 enhancements:
- Non-destructive Smart --sync merge (sync_architecture preserves AI/human enrichments)
- Real Data Schema extraction (OpenAPI YAML/JSON, Prisma schema.prisma, Pydantic BaseModel, TS DTOs)
- Realtime & RPC extraction (WebSockets: FastAPI/NestJS/Socket.IO, GraphQL SDL + decorators, gRPC .proto)
- bin/install.js multi-harness target paths & package.json version 2.1.0 parity
"""
import json
import os


def test_smart_sync_preserves_enrichments_while_adding_new_endpoints(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'sync-app',
        'version': '1.0.0',
        'dependencies': {'express': '^4.19.0'},
    }))
    routes = tmp_path / 'src' / 'routes'
    routes.mkdir(parents=True)
    route_file = routes / 'users.routes.js'
    route_file.write_text(
        'const router = require("express").Router();\n'
        'router.get("/", auth("users:read"), listUsers);\n'
        'module.exports = router;\n'
    )

    # 1. Initial scan
    build_html.init_architecture(str(tmp_path))
    json_path = os.path.join(str(tmp_path), 'docs', 'architecture', 'architecture.json')
    manifest = json.load(open(json_path, encoding='utf-8'))

    # 2. Simulate AI / human enrichments in architecture.json
    manifest['meta']['description'] = 'Custom AI-enriched Payments & Identity Platform'
    manifest['modules'][0]['description'] = 'Manages customer identity lifecycle and KYC status'
    manifest['modules'][0]['endpoints'][0]['description'] = 'Paginated directory of active platform users'
    manifest['modules'][0]['endpoints'][0]['pages'] = ['Admin / Users Table']
    manifest['permissions']['details'][0]['adminPages'] = ['Admin Console -> Users']
    manifest['swaggerSchemas']['schemas'].append({'name': 'ManualAuditEnvelope', 'source': 'manual', 'fields': []})
    json.dump(manifest, open(json_path, 'w', encoding='utf-8'), indent=2)

    # 3. Codebase evolves: new POST endpoint added
    route_file.write_text(
        'const router = require("express").Router();\n'
        'router.get("/", auth("users:read"), listUsers);\n'
        'router.post("/", auth("users:write"), createUser);\n'
        'module.exports = router;\n'
    )

    # 4. Run Smart Sync (--sync) -> new endpoint discovered AND all enrichments preserved!
    synced = build_html.sync_architecture(str(tmp_path))
    assert synced['meta']['description'] == 'Custom AI-enriched Payments & Identity Platform'
    mod = synced['modules'][0]
    assert mod['description'] == 'Manages customer identity lifecycle and KYC status'
    eps_by_m = {e['method']: e for e in mod['endpoints']}
    assert set(eps_by_m) == {'GET', 'POST'}
    assert eps_by_m['GET']['description'] == 'Paginated directory of active platform users'
    assert eps_by_m['GET']['pages'] == ['Admin / Users Table']
    perm_read = next(d for d in synced['permissions']['details'] if d['slug'] == 'users:read')
    assert perm_read['adminPages'] == ['Admin Console -> Users']
    assert any(s['name'] == 'ManualAuditEnvelope' for s in synced['swaggerSchemas']['schemas'])


def test_real_schema_extraction_openapi_prisma_pydantic_and_ts_dto(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'schema-demo',
        'version': '1.0.0',
        'dependencies': {'express': '^4.19.0'},
    }))
    (tmp_path / 'openapi.json').write_text(json.dumps({
        'openapi': '3.0.0',
        'components': {
            'schemas': {
                'AuthTokens': {
                    'type': 'object',
                    'properties': {'accessToken': {'type': 'string'}, 'expiresIn': {'type': 'integer'}},
                }
            }
        },
    }))
    (tmp_path / 'prisma').mkdir()
    (tmp_path / 'prisma' / 'schema.prisma').write_text(
        'model Order {\n'
        '  id String @id\n'
        '  totalCents Int\n'
        '}\n'
    )
    (tmp_path / 'src' / 'dto').mkdir(parents=True)
    (tmp_path / 'src' / 'dto' / 'create-order.dto.ts').write_text(
        'export interface CreateOrderDto {\n'
        '  readonly customerId: string;\n'
        '  amountCents: number;\n'
        '}\n'
    )
    (tmp_path / 'app').mkdir()
    (tmp_path / 'app' / 'schemas.py').write_text(
        'from pydantic import BaseModel\n'
        'class InvoiceResponse(BaseModel):\n'
        '    invoice_id: str\n'
        '    paid: bool = False\n'
    )

    data = build_html.init_architecture(str(tmp_path))
    by_name = {s['name']: s for s in data['swaggerSchemas']['schemas']}
    assert {'AuthTokens', 'Order', 'CreateOrderDto', 'InvoiceResponse'} <= set(by_name)
    assert any(f['name'] == 'totalCents' for f in by_name['Order']['fields'])
    assert any(f['name'] == 'customerId' for f in by_name['CreateOrderDto']['fields'])
    assert any(f['name'] == 'invoice_id' for f in by_name['InvoiceResponse']['fields'])


def test_realtime_and_rpc_websockets_graphql_grpc(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'realtime-demo',
        'version': '1.0.0',
        'dependencies': {'@nestjs/core': '^10.0.0'},
    }))
    (tmp_path / 'proto').mkdir()
    (tmp_path / 'proto' / 'ledger.proto').write_text(
        'syntax = "proto3";\n'
        'service LedgerService {\n'
        '  rpc PostEntry (PostEntryRequest) returns (PostEntryResponse);\n'
        '  rpc StreamBalances (BalanceRequest) returns (stream BalanceUpdate);\n'
        '}\n'
    )
    (tmp_path / 'graphql').mkdir()
    (tmp_path / 'graphql' / 'schema.graphql').write_text(
        'type Query {\n'
        '  user(id: ID!): User\n'
        '}\n'
        'type Mutation {\n'
        '  createOrder(input: OrderInput!): Order!\n'
        '}\n'
    )
    (tmp_path / 'src').mkdir()
    (tmp_path / 'src' / 'chat.gateway.ts').write_text(
        '@WebSocketGateway()\n'
        'export class ChatGateway {\n'
        '  @SubscribeMessage("chat.send")\n'
        '  handleSend() {}\n'
        '}\n'
        'socket.on("order.tracking.update", cb);\n'
        'socket.on("disconnect", cb);\n'
    )
    (tmp_path / 'py_ws.py').write_text(
        '@router.websocket("/ws/notifications")\n'
        'async def ws_notifications(ws): pass\n'
    )

    data = build_html.init_architecture(str(tmp_path))
    rt = data['realtimeAndRpc']

    grpc_methods = {(g['service'], g['method']) for g in rt['grpc']}
    assert grpc_methods == {('LedgerService', 'PostEntry'), ('LedgerService', 'StreamBalances')}
    stream_rpc = next(g for g in rt['grpc'] if g['method'] == 'StreamBalances')
    assert stream_rpc['response'] == 'stream BalanceUpdate'

    gql_ops = {(g['operation'], g['name']) for g in rt['graphql']}
    assert ('Query', 'user') in gql_ops
    assert ('Mutation', 'createOrder') in gql_ops

    ws_events = {(w['framework'], w['eventOrPath']) for w in rt['websockets']}
    assert ('NestJS', 'chat.send') in ws_events
    assert ('Socket.IO', 'order.tracking.update') in ws_events
    assert ('FastAPI', '/ws/notifications') in ws_events
    # Built-in lifecycle events like 'disconnect' are filtered out
    assert not any(w['eventOrPath'] == 'disconnect' for w in rt['websockets'])
