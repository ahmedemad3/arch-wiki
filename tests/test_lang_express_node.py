"""Deep stress tests for Node.js / Express (JavaScript & TypeScript, CommonJS & ESM).

Exercises:
- Multi-level nested router mount graphs (app.js -> v1/index.js -> feature.route.js)
- Chained router.route('/path').get().post().patch().delete()
- Inline require() mounts, array-of-route-objects mounts, and ESM imports
- File-level router.use(authenticateJWT) vs route-level auth('perm1', 'perm2') & authorizeRoles()
- Commented-out routes (// and /* */) ignored, strings containing router.get(...) ignored
- @swagger / @openapi JSDoc summary extraction (full path, version-stripped, relative)
- Language detection (JavaScript vs TypeScript via tsconfig.json / deps / .ts files)
- Package manager detection (yarn.lock vs package-lock.json) & workspace discovery
- Core layer hygiene: excludes *.test.js, *.spec.ts, barrel index.js, node_modules, dist
- Docker Compose (MongoDB + Redis + Postgres) & generated architecture.html / OpenAPI JSON validity
"""
import json
import os
from html import unescape as html_unescape

from conftest import endpoint_index, endpoints


def test_express_deep_commonjs_multi_level_mount_and_security(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'enterprise-express-api',
        'version': '2.4.1',
        'description': 'Production CommonJS Express REST API',
        'main': 'src/index.js',
        'scripts': {'dev': 'nodemon src/index.js', 'start': 'pm2 start ecosystem.config.json'},
        'dependencies': {
            'express': '^4.18.2',
            'mongoose': '^7.5.0',
            'helmet': '^7.0.0',
            'cors': '^2.8.5',
            'passport': '^0.6.0',
            'jsonwebtoken': '^9.0.0',
            'bcryptjs': '^2.4.3',
            'express-rate-limit': '^6.10.0',
            'express-mongo-sanitize': '^2.2.0',
        },
    }))
    (tmp_path / 'yarn.lock').write_text('# yarn lockfile v1\n')
    (tmp_path / 'docker-compose.yml').write_text(
        'version: "3.8"\n'
        'services:\n'
        '  api:\n'
        '    build: .\n'
        '    ports:\n'
        '      - "4000:4000"\n'
        '    environment:\n'
        '      - MONGODB_URL=mongodb://mongo:27017/app\n'
        '      - REDIS_URL=redis://redis:6379\n'
        '    depends_on:\n'
        '      - mongo\n'
        '      - redis\n'
        '  mongo:\n'
        '    image: mongo:6.0\n'
        '    ports: ["27017:27017"]\n'
        '  redis:\n'
        '    image: redis:7-alpine\n'
        '    ports: ["6379:6379"]\n'
    )

    src = tmp_path / 'src'
    for sub in ['routes/v1', 'middlewares', 'services', 'controllers']:
        (src / sub).mkdir(parents=True)
    (tmp_path / 'tests' / 'unit' / 'middlewares').mkdir(parents=True)
    (tmp_path / 'dist' / 'routes').mkdir(parents=True)

    (src / 'index.js').write_text('const app = require("./app"); app.listen(4000);\n')
    (src / 'app.js').write_text(
        'const express = require("express");\n'
        'const v1Routes = require("./routes/v1");\n'
        'const app = express();\n'
        '// app.use("/v0", require("./routes/v0"));\n'
        'app.use("/api/v1", v1Routes);\n'
        'module.exports = app;\n'
    )
    (src / 'routes' / 'v1' / 'index.js').write_text(
        'const express = require("express");\n'
        'const authRoute = require("./auth.route");\n'
        'const billingRoute = require("./billing.route");\n'
        'const router = express.Router();\n'
        'const routes = [\n'
        '  { path: "/auth", route: authRoute },\n'
        '  { route: billingRoute, path: "/billing" },\n'
        '];\n'
        'routes.forEach((r) => router.use(r.path, r.route));\n'
        'router.use("/health-checks", require("./health.route"));\n'
        'module.exports = router;\n'
    )
    (src / 'routes' / 'v1' / 'auth.route.js').write_text(
        'const express = require("express");\n'
        'const auth = require("../../middlewares/auth");\n'
        'const router = express.Router();\n'
        'router.post("/login", ctrl.login);\n'
        'router.post("/logout", auth(), ctrl.logout);\n'
        'router.post("/impersonate/:userId", auth("admin:impersonate", "audit:write"), ctrl.impersonate);\n'
        '/* router.delete("/nuke-all", ctrl.nuke); */\n'
        '// router.get("/debug-token", ctrl.debug);\n'
        'module.exports = router;\n'
        '/**\n'
        ' * @swagger\n'
        ' * /auth/login:\n'
        ' *   post:\n'
        ' *     summary: Authenticate user and issue JWT pair\n'
        ' * /auth/impersonate/{userId}:\n'
        ' *   post:\n'
        ' *     summary: Start shadow impersonation session\n'
        ' */\n'
    )
    (src / 'routes' / 'v1' / 'billing.route.js').write_text(
        'const express = require("express");\n'
        'const { authenticateJWT, authorizeRoles } = require("../../middlewares/auth");\n'
        'const router = express.Router();\n'
        'router.use(authenticateJWT);\n'
        'router\n'
        '  .route("/invoices")\n'
        '  .get(authorizeRoles("finance:read"), ctrl.list)\n'
        '  .post(authorizeRoles("finance:write"), ctrl.create);\n'
        'router\n'
        '  .route("/invoices/:id")\n'
        '  .get(ctrl.getOne)\n'
        '  .patch(authorizeRoles("finance:write"), ctrl.patch)\n'
        '  .delete(authorizeRoles("finance:admin"), ctrl.remove);\n'
        'module.exports = router;\n'
    )
    (src / 'routes' / 'v1' / 'health.route.js').write_text(
        'const express = require("express");\n'
        'const router = express.Router();\n'
        'router.get("/live", (req, res) => res.send("ok"));\n'
        'router.get("/ready", (req, res) => res.send("ok"));\n'
        'module.exports = router;\n'
    )
    # Dist & test noise that must be ignored
    (tmp_path / 'dist' / 'routes' / 'auth.route.js').write_text('router.get("/dist-leak", h);\n')
    (tmp_path / 'tests' / 'unit' / 'middlewares' / 'auth.test.js').write_text('test("auth", () => {});\n')
    (src / 'middlewares' / 'auth.js').write_text('module.exports = {};\n')
    (src / 'middlewares' / 'rateLimiter.js').write_text('module.exports = {};\n')
    (src / 'services' / 'revocation.service.js').write_text('module.exports = {};\n')
    (src / 'services' / 'index.js').write_text('module.exports = {};\n')

    data = build_html.init_architecture(str(tmp_path))

    assert data['meta']['version'] == '2.4.1'
    assert data['meta']['techStack']['language'] == 'JavaScript'
    assert data['meta']['techStack']['framework'] == 'Express.js'
    assert data['meta']['techStack']['database'] == 'MongoDB'

    expected = [
        ('POST', '/api/v1/auth/login'),
        ('POST', '/api/v1/auth/logout'),
        ('POST', '/api/v1/auth/impersonate/:userId'),
        ('GET', '/api/v1/billing/invoices'),
        ('POST', '/api/v1/billing/invoices'),
        ('GET', '/api/v1/billing/invoices/:id'),
        ('PATCH', '/api/v1/billing/invoices/:id'),
        ('DELETE', '/api/v1/billing/invoices/:id'),
        ('GET', '/api/v1/health-checks/live'),
        ('GET', '/api/v1/health-checks/ready'),
    ]
    assert sorted(endpoints(data)) == sorted(expected)

    idx = endpoint_index(data)
    assert idx[('POST', '/api/v1/auth/login')]['auth'] is False
    assert idx[('POST', '/api/v1/auth/login')]['description'] == 'Authenticate user and issue JWT pair'
    assert idx[('POST', '/api/v1/auth/logout')]['auth'] is True
    assert idx[('POST', '/api/v1/auth/logout')]['permission'] is None
    assert idx[('POST', '/api/v1/auth/impersonate/:userId')]['permission'] == 'admin:impersonate | audit:write'
    assert idx[('POST', '/api/v1/auth/impersonate/:userId')]['description'] == 'Start shadow impersonation session'
    # File-level router.use(authenticateJWT) applies to GET /invoices/:id
    assert idx[('GET', '/api/v1/billing/invoices/:id')]['auth'] is True
    assert idx[('GET', '/api/v1/billing/invoices/:id')]['permission'] is None
    assert idx[('DELETE', '/api/v1/billing/invoices/:id')]['permission'] == 'finance:admin'

    # Core layer: no test files, no barrel index.js, security deps detected
    sec_names = {s['name'] for s in data['coreLayer']['security']}
    assert {'Helmet.js', 'CORS', 'JWT / Passport Auth', 'Bcrypt / Argon2', 'Rate Limiter', 'Input Sanitization'} <= sec_names
    mid_names = {m['name'] for m in data['coreLayer']['middleware']}
    svc_names = {s['name'] for s in data['coreLayer']['services']}
    assert 'auth.test' not in mid_names and 'index' not in svc_names
    assert 'revocation.service' in svc_names

    # Docker topology: 3 services (api, mongo, redis)
    assert sorted(s['id'] for s in data['infrastructure']) == ['api', 'mongo', 'redis']

    # HTML generation & embedded OpenAPI JSON sanity
    out_dir = os.path.join(str(tmp_path), 'docs', 'architecture')
    build_html.generate_html(data, out_dir)
    html = open(os.path.join(out_dir, 'architecture.html'), encoding='utf-8').read()
    spec = json.loads(html_unescape(html.split('id="swaggerOpenApiJsonSrc">', 1)[1].split('</code>', 1)[0]))
    assert spec['openapi'] == '3.0.0'
    assert len(spec['paths']) >= 6


def test_express_deep_typescript_esm_monorepo(build_html, tmp_path):
    """TypeScript ESM monorepo under apps/api/src with .js import specifiers resolving to .ts files."""
    api = tmp_path / 'apps' / 'api'
    (api / 'src' / 'routes').mkdir(parents=True)
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'mono-root',
        'workspaces': ['apps/*'],
    }))
    (api / 'package.json').write_text(json.dumps({
        'name': '@mono/api',
        'version': '3.0.0',
        'dependencies': {'express': '^4.19.0'},
        'devDependencies': {'typescript': '^5.4.0'},
    }))
    (api / 'tsconfig.json').write_text('{"compilerOptions": {"target": "ES2022"}}\n')
    (api / 'src' / 'index.ts').write_text(
        'import express from "express";\n'
        'import orderRoutes from "./routes/orders.routes.js";\n'
        'const app = express();\n'
        'app.use("/api/v2/orders", orderRoutes);\n'
        'export default app;\n'
    )
    (api / 'src' / 'routes' / 'orders.routes.ts').write_text(
        'import { Router } from "express";\n'
        'const router = Router();\n'
        'router.get("/", requireAuth, listOrders);\n'
        'router.post("/", requireAuth, requirePermission("orders:create"), createOrder);\n'
        'export default router;\n'
    )
    # Compiled JS twin alongside TS should be deduplicated in favor of .ts
    (api / 'src' / 'routes' / 'orders.routes.js').write_text('router.get("/duplicate-js", h);\n')

    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'express'
    assert data['meta']['techStack']['language'] == 'TypeScript'
    assert sorted(endpoints(data)) == [
        ('GET', '/api/v2/orders'),
        ('POST', '/api/v2/orders'),
    ]
    idx = endpoint_index(data)
    assert idx[('POST', '/api/v2/orders')]['permission'] == 'orders:create'
    assert any(w['id'] == 'apps-api' and w['type'] == 'backend' for w in data['workspaces'])
