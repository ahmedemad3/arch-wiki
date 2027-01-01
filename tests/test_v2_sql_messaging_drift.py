"""Deep tests for v2 enhancements:
- Real SQL / ORM extraction for Node.js (Prisma, Mongoose, TypeORM, raw SQL)
- Real SQL / ORM extraction for Python (SQLAlchemy, Django ORM, raw SQL)
- Multi-language Async Messaging (BullMQ, KafkaJS, RabbitMQ amqplib, Celery, FastStream)
- Framework-native Swagger/Port defaults (Django, Flask, Go, .NET, Laravel, Rust)
- CI Drift Gate (--check / check_architecture)
"""
import json
import os


def test_node_real_sql_orm_and_messaging_extraction(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'commerce-node',
        'version': '2.0.0',
        'dependencies': {'express': '^4.19.0', '@prisma/client': '^5.0.0', 'bullmq': '^5.0.0', 'kafkajs': '^2.2.4'},
    }))
    src = tmp_path / 'src'
    (src / 'routes').mkdir(parents=True)
    (src / 'services').mkdir(parents=True)
    (src / 'workers').mkdir(parents=True)

    (src / 'routes' / 'orders.routes.ts').write_text(
        'import { Router } from "express";\n'
        'const router = Router();\n'
        'router.get("/", listOrders);\n'
        'export default router;\n'
    )
    (src / 'services' / 'order.service.ts').write_text(
        'export async function listOrders() {\n'
        '  const rows = await prisma.order.findMany({ where: { active: true } });\n'
        '  const audit = await AuditLog.create({ action: "LIST" });\n'
        '  const qb = repo.createQueryBuilder("order_items");\n'
        '  const raw = await pool.query("SELECT id, total FROM orders JOIN customers ON customers.id = orders.customer_id");\n'
        '  return { rows, audit, qb, raw };\n'
        '}\n'
    )
    (src / 'workers' / 'events.worker.ts').write_text(
        'const emailQueue = new Queue("email-notifications");\n'
        'const worker = new Worker("email-notifications", async (job) => {});\n'
        'await consumer.subscribe({ topics: ["orders.created", "orders.paid"] });\n'
        'await producer.send({ topic: "inventory.reserve", messages: [] });\n'
        'await channel.consume("billing.invoices", handler);\n'
        'channel.sendToQueue("billing.receipts", buf);\n'
        'channel.publish("events.ex", "order.shipped", buf);\n'
    )

    data = build_html.init_architecture(str(tmp_path))

    # Real SQL/ORM extracted instead of placeholder SQL
    qtypes = {q['queryType'] for q in data['sqlQueries']}
    assert {'prisma', 'mongoose', 'typeorm', 'sql'} <= qtypes
    raw_q = next(q for q in data['sqlQueries'] if q['queryType'] == 'sql')
    assert raw_q['tables'] == ['orders', 'customers']

    # Multi-broker Node.js messaging extracted
    msg = data['messaging']
    listener_brokers = {(l['broker'], tuple(l['topics'])) for l in msg['listeners']}
    assert ('bullmq', ('email-notifications',)) in listener_brokers
    assert ('kafka', ('orders.created', 'orders.paid')) in listener_brokers
    assert ('rabbitmq', ('billing.invoices',)) in listener_brokers

    prod_pairs = {(p['broker'], p['topic']) for p in msg['producers']}
    assert ('bullmq', 'email-notifications') in prod_pairs
    assert ('kafka', 'inventory.reserve') in prod_pairs
    assert ('rabbitmq', 'billing.receipts') in prod_pairs
    assert ('rabbitmq', 'events.ex/order.shipped') in prod_pairs


def test_python_real_sql_orm_and_messaging_extraction(build_html, tmp_path):
    (tmp_path / 'requirements.txt').write_text('fastapi==0.111.0\nsqlalchemy==2.0\ncelery==5.4\n')
    app = tmp_path / 'app'
    app.mkdir()
    (app / 'routers.py').write_text(
        'from fastapi import APIRouter\n'
        'router = APIRouter(prefix="/api/v1/reports")\n'
        '@router.post("/export")\n'
        'def trigger_export():\n'
        '    generate_pdf.delay(report_id=1)\n'
        '    return {"queued": True}\n'
    )
    (app / 'repo.py').write_text(
        'def fetch_data(session):\n'
        '    stmt = select(Invoice)\n'
        '    active = User.objects.filter(is_active=True)\n'
        '    raw = session.execute("SELECT id, amount FROM billing_ledger WHERE status = \'OPEN\'")\n'
        '    return stmt, active, raw\n'
    )
    (app / 'tasks.py').write_text(
        '@shared_task(name="reports.generate_pdf")\n'
        'def generate_pdf(report_id: int):\n'
        '    pass\n'
        '@broker.subscriber("payments.settled")\n'
        'async def on_settled(msg):\n'
        '    await broker.publish(msg, topic="notifications.email")\n'
    )

    data = build_html.init_architecture(str(tmp_path))

    qtypes = {q['queryType'] for q in data['sqlQueries']}
    assert {'sqlalchemy', 'django-orm', 'sql'} <= qtypes
    raw_q = next(q for q in data['sqlQueries'] if q['queryType'] == 'sql')
    assert raw_q['tables'] == ['billing_ledger']

    msg = data['messaging']
    assert any(l['broker'] == 'celery' and l['topics'] == ['reports.generate_pdf'] for l in msg['listeners'])
    assert any(l['broker'] == 'faststream' and l['topics'] == ['payments.settled'] for l in msg['listeners'])
    assert any(p['broker'] == 'celery' and p['topic'] == 'generate_pdf' for p in msg['producers'])
    assert any(p['broker'] == 'faststream' and p['topic'] == 'notifications.email' for p in msg['producers'])


def test_framework_native_swagger_and_port_defaults(build_html, tmp_path):
    # Django -> port 8000, /api/schema/
    dj = tmp_path / 'dj'; dj.mkdir()
    (dj / 'requirements.txt').write_text('django==5.0\n')
    (dj / 'urls.py').write_text('from django.urls import path\nurlpatterns = [path("api/items/", v)]\n')
    d_dj = build_html.init_architecture(str(dj))
    assert d_dj['swaggerSchemas']['servers'][0]['url'] == 'http://localhost:8000'
    assert d_dj['swaggerSchemas']['servedAt'] == '/api/schema/'

    # .NET -> port 5000, /swagger/v1/swagger.json
    dn = tmp_path / 'dn'; dn.mkdir()
    (dn / 'App.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk.Web"></Project>\n')
    (dn / 'PingController.cs').write_text('[Route("api/ping")] public class PingController { [HttpGet] public void Ping() {} }\n')
    d_dn = build_html.init_architecture(str(dn))
    assert d_dn['swaggerSchemas']['servers'][0]['url'] == 'http://localhost:5000'
    assert d_dn['swaggerSchemas']['servedAt'] == '/swagger/v1/swagger.json'

    # Go -> port 8080, /swagger/doc.json
    go = tmp_path / 'go'; go.mkdir()
    (go / 'go.mod').write_text('module example.com/app\ngo 1.22\n')
    (go / 'main.go').write_text('package main\nfunc main() { r.GET("/ping", ping) }\n')
    d_go = build_html.init_architecture(str(go))
    assert d_go['swaggerSchemas']['servers'][0]['url'] == 'http://localhost:8080'
    assert d_go['swaggerSchemas']['servedAt'] == '/swagger/doc.json'


def test_check_architecture_ci_drift_gate(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'drift-demo',
        'version': '1.0.0',
        'dependencies': {'express': '^4.19.0'},
    }))
    routes = tmp_path / 'src' / 'routes'
    routes.mkdir(parents=True)
    route_file = routes / 'users.routes.js'
    route_file.write_text('const router = require("express").Router();\nrouter.get("/", list);\nmodule.exports = router;\n')

    # 1. Fails cleanly when architecture.json does not exist yet
    ok, diffs = build_html.check_architecture(str(tmp_path))
    assert ok is False and any('Missing' in d for d in diffs)

    # 2. Initialize -> check passes with zero diffs
    build_html.init_architecture(str(tmp_path))
    json_path = os.path.join(str(tmp_path), 'docs', 'architecture', 'architecture.json')
    before_text = open(json_path, encoding='utf-8').read()

    ok, diffs = build_html.check_architecture(str(tmp_path))
    assert ok is True and diffs == []

    # 3. Developer adds an endpoint + docker service without running --sync -> check fails & does NOT overwrite file
    route_file.write_text(
        'const router = require("express").Router();\n'
        'router.get("/", list);\n'
        'router.delete("/:id", auth("users:delete"), remove);\n'
        'module.exports = router;\n'
    )
    (tmp_path / 'docker-compose.yml').write_text('services:\n  redis:\n    image: redis:7-alpine\n    ports: ["6379:6379"]\n')

    ok, diffs = build_html.check_architecture(str(tmp_path))
    assert ok is False
    assert any('DELETE /api/v1/users/:id' in d for d in diffs)
    assert any('redis' in d for d in diffs)
    assert any('users:delete' in d for d in diffs)
    # Verify --check is strictly read-only
    assert open(json_path, encoding='utf-8').read() == before_text
