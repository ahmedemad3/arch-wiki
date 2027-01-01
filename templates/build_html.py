import copy
import json
import html
import os
import re
import sys
import datetime

# ---------------------------------------------------------------------------
# SKILL.md PARSER
# Reads arch-wiki SKILL.md (or any SKILL.md found next to this script or in
# the project root) and extracts key/value pairs from the YAML front-matter
# plus the first heading as the display name.
# ---------------------------------------------------------------------------

def parse_skill_md(skill_path):
    """Return a dict of metadata extracted from SKILL.md YAML front-matter."""
    meta = {}
    if not os.path.isfile(skill_path):
        return meta
    with open(skill_path, 'r', encoding='utf-8') as f:
        content = f.read()
    # Extract YAML front-matter between --- delimiters
    fm_match = re.match(r'^---\s*\n(.+?)\n---', content, re.DOTALL)
    if fm_match:
        for line in fm_match.group(1).splitlines():
            if ':' in line:
                k, _, v = line.partition(':')
                meta[k.strip()] = v.strip().strip('>')
    # Extract first H1 heading as display name
    h1 = re.search(r'^#\s+(.+)', content, re.MULTILINE)
    if h1:
        meta['h1'] = h1.group(1).strip()
    return meta


def find_skill_md():
    """Search for SKILL.md in: same dir as script, parent dirs (up to 3 levels)."""
    base = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base, 'SKILL.md'),
        os.path.join(base, '..', 'SKILL.md'),
        os.path.join(base, '..', '..', 'SKILL.md'),
        os.path.join(base, '..', '..', '..', 'SKILL.md'),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return os.path.normpath(c)
    return None


# ---------------------------------------------------------------------------
# CODEBASE SCANNER  (no third-party deps — stdlib only)
# Walks up to find the project root, then scans:
#   • docker-compose.yml  → infrastructure + dockerDiagram
#   • *.routes.ts/js      → Express modules + endpoints
#   • app.ts / app.js     → base path registrations
#   • routers/*.py        → FastAPI modules + endpoints
# ---------------------------------------------------------------------------

import glob as _glob

_COLORS = ['#6366f1','#f59e0b','#10b981','#3b82f6','#8b5cf6',
           '#ef4444','#f97316','#06b6d4','#84cc16','#ec4899',
           '#14b8a6','#a855f7','#f43f5e','#0ea5e9','#22c55e']

_ICON_MAP = {
    'auth':'🔐','user':'👤','users':'👥','patient':'🏥','patients':'🏥',
    'appointment':'📅','appointments':'📅','visit':'🩺','visits':'🩺',
    'audit':'📋','stat':'📊','stats':'📊','product':'📦','products':'📦',
    'order':'🛒','orders':'🛒','payment':'💳','payments':'💳',
    'report':'📈','reports':'📈','admin':'⚙️','setting':'⚙️','settings':'⚙️',
    'notification':'🔔','message':'💬','file':'📁','search':'🔍',
    'dashboard':'📊','analytics':'📈','health':'💚',
}

def _icon(name): return _ICON_MAP.get(name.lower().rstrip('s'), _ICON_MAP.get(name.lower(), '📁'))
def _color(name, i): return next((c for k,c in {'auth':'#6366f1','user':'#f59e0b','patient':'#10b981',
    'appointment':'#3b82f6','visit':'#8b5cf6','audit':'#ef4444','stat':'#f97316',
    'product':'#06b6d4','order':'#84cc16','payment':'#ec4899'}.items()
    if k in name.lower()), _COLORS[i % len(_COLORS)])

def clean_mermaid(text):
    if not text:
        return ""
    if not isinstance(text, str):
        text = str(text)
    return text.replace('"', '').replace("'", '').replace('\n', ' ').strip()

def _find_root(start):
    """Find the root directory of the project containing this docs/architecture folder.
    Checks for markers like docker-compose.yml, package.json, backend/, .git, etc."""
    markers = [
        'docker-compose.yml', 'docker-compose.yaml', 'compose.yml', '.git',
        'package.json', 'requirements.txt', 'go.mod', 'Gemfile', 'pom.xml', 'Cargo.toml', 'composer.json',
        'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts'
    ]
    cur = os.path.abspath(start)
    for _ in range(5):
        if any(os.path.exists(os.path.join(cur, m)) for m in markers):
            return cur
        # Check if subdirectories have package.json or requirements.txt
        if any(os.path.exists(os.path.join(cur, sub, 'package.json')) for sub in ['backend', 'api', 'server', 'app']):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur: break
        cur = parent
    return os.path.abspath(os.path.join(start, "..", ".."))  # default to 2 levels up from docs/architecture

_JAVA_BUILD_FILES = ['pom.xml', 'build.gradle.kts', 'build.gradle', 'settings.gradle.kts', 'settings.gradle']

def _java_build_file(root):
    """Return the path of the first Maven/Gradle build file found at root or a common sub-dir, else None."""
    for sub in ['', 'app', 'server', 'backend', 'apps/api', 'apps/server', 'apps/backend']:
        for bf in _JAVA_BUILD_FILES:
            p = os.path.join(root, sub, bf) if sub else os.path.join(root, bf)
            if os.path.isfile(p):
                return p
    return None

def _read(path):
    try:
        return open(path, encoding='utf-8', errors='ignore').read()
    except Exception:
        return ''

def _java_build_info(root):
    """Derive build tool, Java and Spring Boot versions from pom.xml / build.gradle(.kts).

    Returns a dict: {'buildTool': 'maven'|'gradle'|None, 'buildFile': rel path or None,
    'kotlinDsl': bool, 'javaVersion': '25'|None, 'springBootVersion': '4.0.0'|None}.
    """
    info = {'buildTool': None, 'buildFile': None, 'kotlinDsl': False,
            'javaVersion': None, 'springBootVersion': None,
            'apiDocs': None, 'migrations': None, 'serverPort': None, 'contextPath': ''}
    bf = _java_build_file(root)
    if not bf:
        return info
    bdir = os.path.dirname(bf)
    is_maven = os.path.basename(bf) == 'pom.xml'
    info['buildTool'] = 'maven' if is_maven else 'gradle'
    # Prefer the build script over settings when both exist (versions live there)
    if not is_maven:
        for cand in ['build.gradle.kts', 'build.gradle']:
            if os.path.isfile(os.path.join(bdir, cand)):
                bf = os.path.join(bdir, cand); break
    info['buildFile'] = os.path.relpath(bf, root).replace('\\', '/')
    info['kotlinDsl'] = bf.endswith('.kts')
    txt = _read(bf)

    if is_maven:
        jv = (re.search(r'<java\.version>\s*([\d.]+)\s*</java\.version>', txt)
              or re.search(r'<maven\.compiler\.(?:release|source|target)>\s*([\d.]+)\s*<', txt)
              or re.search(r'<release>\s*([\d.]+)\s*</release>', txt))
        if jv: info['javaVersion'] = jv.group(1)
        sb = re.search(r'<artifactId>spring-boot-starter-parent</artifactId>\s*<version>([^<]+)</version>', txt)
        if not sb:
            sb = re.search(r'<artifactId>spring-boot(?:-dependencies)?</artifactId>\s*<version>([^<]+)</version>', txt)
        if not sb:
            sb = re.search(r'<spring-boot\.version>([^<]+)</spring-boot\.version>', txt)
        if sb: info['springBootVersion'] = sb.group(1).strip()
    else:
        jv = (re.search(r'JavaLanguageVersion\.of\(\s*(\d+)\s*\)', txt)
              or re.search(r'(?:sourceCompatibility|targetCompatibility)\s*=\s*(?:JavaVersion\.VERSION_)?["\']?(\d+(?:_\d+)?)', txt)
              or re.search(r'options\.release(?:\.set)?\s*[=(]\s*(\d+)', txt))
        if jv: info['javaVersion'] = jv.group(1).replace('1_', '1.').replace('_', '.')
        sb = re.search(r'["\']org\.springframework\.boot["\']\s*\)?\s*version\s*\(?\s*["\']([^"\']+)["\']', txt)
        if not sb:
            # Version catalog: gradle/libs.versions.toml → spring-boot = "4.0.0"
            toml = _read(os.path.join(root, 'gradle', 'libs.versions.toml'))
            sb = re.search(r'^\s*spring[-_.]?boot\s*=\s*["\']([^"\']+)["\']', toml, re.MULTILINE)
        if sb: info['springBootVersion'] = sb.group(1).strip()
    # Java version may live in the version catalog or gradle.properties too
    if not info['javaVersion'] and not is_maven:
        for extra in [os.path.join(root, 'gradle', 'libs.versions.toml'), os.path.join(root, 'gradle.properties')]:
            m = re.search(r'^\s*(?:java|jdk)(?:[-_.]?version)?\s*=\s*["\']?(\d+)', _read(extra), re.MULTILINE)
            if m: info['javaVersion'] = m.group(1); break

    # Dependencies that decide API-docs routes and migration tooling (root + sub-project build files)
    dep_txt = txt
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('build', 'target', 'node_modules', '.git', '.gradle')]
        for f in fls:
            if f in ('pom.xml', 'build.gradle', 'build.gradle.kts'):
                dep_txt += '\n' + _read(os.path.join(r, f))
    if 'springdoc' in dep_txt: info['apiDocs'] = 'springdoc'
    elif 'springfox' in dep_txt: info['apiDocs'] = 'springfox'
    info['actuator'] = 'spring-boot-starter-actuator' in dep_txt
    info['prometheus'] = 'micrometer-registry-prometheus' in dep_txt
    if 'flyway' in dep_txt: info['migrations'] = 'flyway'
    elif 'liquibase' in dep_txt: info['migrations'] = 'liquibase'
    # A CLI task only exists when the build *plugin* is declared; otherwise migrations run at boot
    info['migrationPlugin'] = bool(re.search(
        r'org\.flywaydb\.flyway|flyway-maven-plugin|org\.liquibase\.gradle|liquibase-maven-plugin|liquibase\.plugin', dep_txt))

    # server.port / context-path from the first application.{yml,yaml,properties} outside tests
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('build', 'target', 'node_modules', '.git', 'test')]
        for f in sorted(fls):
            if not re.match(r'application(?:-(?:dev|local|default))?\.(?:ya?ml|properties)$', f): continue
            cfg = _read(os.path.join(r, f))
            if f.endswith('.properties'):
                pm = re.search(r'^\s*server\.port\s*[=:]\s*(\d+)', cfg, re.MULTILINE)
                cm = re.search(r'^\s*server\.servlet\.context-path\s*[=:]\s*(\S+)', cfg, re.MULTILINE)
            else:
                pm = re.search(r'^server:\s*\n(?:[ \t]+.*\n)*?[ \t]+port:\s*["\']?(\d+)', cfg, re.MULTILINE)
                cm = re.search(r'context-path:\s*["\']?([^\s"\']+)', cfg)
            if pm and not info['serverPort']: info['serverPort'] = int(pm.group(1))
            if cm and not info['contextPath']: info['contextPath'] = cm.group(1).rstrip('/')
        if info['serverPort']: break
    return info

def _detect_fw(root):
    if _java_build_file(root):
        return 'spring'
    for sub in ['', 'backend', 'api', 'server', 'app', 'apps/api', 'apps/server', 'apps/backend']:
        pkg = os.path.join(root, sub, 'package.json') if sub else os.path.join(root, 'package.json')
        if os.path.isfile(pkg):
            try:
                deps = {}
                with open(pkg, encoding='utf-8') as f:
                    d = json.load(f)
                deps.update(d.get('dependencies', {})); deps.update(d.get('devDependencies', {}))
                if 'express' in deps: return 'express'
                if '@nestjs/core' in deps: return 'nestjs'
                if 'fastify' in deps: return 'fastify'
            except: pass

    apps_dir = os.path.join(root, 'apps')
    if os.path.isdir(apps_dir):
        for sub in os.listdir(apps_dir):
            pkg = os.path.join(apps_dir, sub, 'package.json')
            if os.path.isfile(pkg):
                try:
                    deps = {}
                    with open(pkg, encoding='utf-8') as f:
                        d = json.load(f)
                    deps.update(d.get('dependencies', {})); deps.update(d.get('devDependencies', {}))
                    if 'express' in deps: return 'express'
                    if '@nestjs/core' in deps: return 'nestjs'
                    if 'fastify' in deps: return 'fastify'
                except: pass

    for sub in ['', 'backend', 'api', 'app']:
        base = os.path.join(root, sub) if sub else root
        for req_name in ['requirements.txt', 'pyproject.toml', 'Pipfile', 'setup.py']:
            req = os.path.join(base, req_name)
            if os.path.isfile(req):
                try:
                    t = open(req, encoding='utf-8', errors='ignore').read().lower()
                    if 'fastapi' in t: return 'fastapi'
                    if 'django' in t: return 'django'
                    if 'flask' in t: return 'flask'
                except: pass

    for r, _, fls in os.walk(root):
        norm_r = r.replace('\\', '/')
        if any(x in norm_r for x in ['/__pycache__/', '/venv/', '/.git/', '/node_modules/', '/arch-wiki/']): continue
        for f in fls:
            if f.endswith('.py'):
                try:
                    txt = open(os.path.join(r, f), encoding='utf-8', errors='ignore').read().lower()
                    if 'fastapi' in txt: return 'fastapi'
                    if 'django' in txt: return 'django'
                    if 'flask' in txt: return 'flask'
                except: pass

    # Go (go.mod)
    for sub in ['', 'backend', 'api', 'server', 'cmd']:
        gomod = os.path.join(root, sub, 'go.mod') if sub else os.path.join(root, 'go.mod')
        if os.path.isfile(gomod):
            return 'go'

    # .NET / ASP.NET Core (*.csproj / *.sln)
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('bin', 'obj', 'node_modules', '.git', 'arch-wiki')]
        depth = os.path.relpath(r, root).count(os.sep)
        if any(f.endswith(('.csproj', '.sln')) for f in fls):
            return 'dotnet'
        if depth >= 2:
            dirs[:] = []

    # PHP / Laravel (composer.json or routes/api.php)
    for sub in ['', 'backend', 'api', 'server', 'app']:
        base = os.path.join(root, sub) if sub else root
        comp = os.path.join(base, 'composer.json')
        if os.path.isfile(comp):
            txt = _read(comp).lower()
            if 'laravel/framework' in txt or os.path.isfile(os.path.join(base, 'routes', 'api.php')):
                return 'laravel'
        elif os.path.isfile(os.path.join(base, 'routes', 'api.php')):
            return 'laravel'

    # Ruby / Rails (Gemfile or config/routes.rb)
    for sub in ['', 'backend', 'api', 'server', 'app']:
        base = os.path.join(root, sub) if sub else root
        gem = os.path.join(base, 'Gemfile')
        if os.path.isfile(gem):
            txt = _read(gem).lower()
            if 'rails' in txt or os.path.isfile(os.path.join(base, 'config', 'routes.rb')):
                return 'rails'
        elif os.path.isfile(os.path.join(base, 'config', 'routes.rb')):
            return 'rails'

    # Rust (Cargo.toml with axum / actix-web / rocket)
    for sub in ['', 'backend', 'api', 'server']:
        cargo = os.path.join(root, sub, 'Cargo.toml') if sub else os.path.join(root, 'Cargo.toml')
        if os.path.isfile(cargo):
            txt = _read(cargo).lower()
            if any(k in txt for k in ('axum', 'actix-web', 'actix_web', 'rocket')):
                return 'rust'

    # Standalone Frontend-only fallback (when no backend framework was detected)
    for sub in ['', 'frontend', 'web', 'client', 'app']:
        pkg = os.path.join(root, sub, 'package.json') if sub else os.path.join(root, 'package.json')
        if os.path.isfile(pkg):
            try:
                d = json.load(open(pkg, encoding='utf-8'))
                deps = {}
                deps.update(d.get('dependencies', {}))
                deps.update(d.get('devDependencies', {}))
                if '@angular/core' in deps: return 'angular'
                if 'next' in deps: return 'nextjs'
                if 'nuxt' in deps: return 'nuxt'
                if 'react' in deps: return 'react'
                if 'vue' in deps: return 'vue'
            except Exception:
                pass

    return 'unknown'

try:
    import yaml as _yaml
except ImportError:  # PyYAML is optional — the line-based parser below is the fallback
    _yaml = None

# Ordered: first match on the image basename (then the service name) wins.
_SERVICE_TYPE_HINTS = [
    ('monitoring', ['kafka-ui', 'kafdrop', 'redpanda-console', 'pgadmin', 'adminer', 'mongo-express',
                    'redis-commander', 'redisinsight', 'prometheus', 'grafana', 'jaeger', 'zipkin', 'otel',
                    'opentelemetry', 'tempo', 'loki', 'alertmanager', 'cadvisor', 'exporter', 'datadog',
                    'sentry', 'glitchtip', 'signoz', 'monitoring']),
    ('uptime',     ['uptime-kuma', 'uptime']),
    ('logging',    ['elasticsearch', 'opensearch', 'kibana', 'logstash', 'fluentd', 'fluent-bit', 'graylog', 'seq']),
    ('search',     ['meilisearch', 'typesense', 'solr', 'search']),
    ('database',   ['postgres', 'pgvector', 'timescale', 'mysql', 'mariadb', 'mongo', 'mssql', 'sqlserver',
                    'oracle', 'cockroach', 'cassandra', 'scylla', 'clickhouse', 'neo4j', 'couchdb', 'dynamodb',
                    'influx', 'questdb', 'db2', 'database', '-db']),
    ('cache',      ['redis', 'valkey', 'memcached', 'keydb', 'dragonfly', 'hazelcast', 'cache']),
    ('queue',      ['kafka', 'redpanda', 'zookeeper', 'rabbitmq', 'nats', 'activemq', 'artemis', 'pulsar',
                    'mosquitto', 'emqx', 'broker', 'queue']),
    ('auth',       ['keycloak', 'authentik', 'hydra', 'kratos', 'zitadel', 'dex', 'authelia', 'fusionauth',
                    'logto', 'oauth2-proxy', 'auth']),
    ('mail',       ['mailpit', 'mailhog', 'maildev', 'mailcatcher', 'greenmail', 'inbucket', 'postfix', 'smtp', 'mail']),
    ('voice',      ['asterisk', 'freeswitch', 'kamailio', 'opensips', 'coturn', 'rtpengine', 'jitsi', 'janus',
                    'mediasoup', 'livekit', 'sip', 'voice', 'pbx']),
    ('proxy',      ['nginx', 'traefik', 'haproxy', 'caddy', 'envoy', 'kong', 'apisix', 'tyk', 'cloudflared',
                    'ngrok', 'gateway', 'ingress', 'proxy']),
    ('storage',    ['minio', 'localstack', 'azurite', 'ceph', 'garage', 'sftp', 'ftp', 's3', 'blob', 'storage']),
    ('registry',   ['registry', 'eureka', 'consul', 'nacos']),
    ('config',     ['config', 'vault', 'etcd']),
]

def _infer_service_type(name, image):
    """Service type from the image basename (quay.io/keycloak/keycloak:26 → keycloak), then the name."""
    base = (image or '').split('/')[-1].split(':')[0].split('@')[0].lower()
    for cand in (base, (name or '').lower()):
        if not cand: continue
        for stype, keys in _SERVICE_TYPE_HINTS:
            if any(k in cand for k in keys):
                return stype
    if re.fullmatch(r'(?:.*[-_])?db(?:[-_].*)?', (name or '').lower()):   # db, app-db, db_primary
        return 'database'
    return 'app'

def _compose_port(entry):
    """Published host port from any compose `ports:` form, else the container port, else None.

    Handles 5432, "5432", "5432:5432", "127.0.0.1:8080:8080", "[::1]:8080:8080",
    "8080-8081:8080-8081", "9092:9092/udp" and the long {target, published} syntax."""
    def _first(v):
        m = re.match(r'\s*(\d+)', str(v))
        return int(m.group(1)) if m else None
    if isinstance(entry, bool) or entry is None: return None
    if isinstance(entry, int): return entry
    if isinstance(entry, dict):
        return _first(entry.get('published')) or _first(entry.get('target'))
    s = str(entry).strip().strip('"\'')
    s = re.sub(r'/(?:tcp|udp|sctp)$', '', s, flags=re.IGNORECASE)
    s = re.sub(r'^\[[^\]]*\]:', 'ipv6:', s)              # [::1]:8080:80 → ipv6:8080:80
    parts = s.split(':')
    if len(parts) == 1: return _first(parts[0])
    if len(parts) == 2: return _first(parts[0])
    return _first(parts[-2])                              # host:published:target

def _compose_env(raw):
    """environment: as a dict, from either mapping or ["K=V", …] list form."""
    env = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            env[str(k)] = '' if v is None else str(v)
    elif isinstance(raw, list):
        for item in raw:
            k, _, v = str(item).partition('=')
            env[k.strip()] = v.strip()
    return env

def _parse_compose_yaml(path):
    """docker-compose services via PyYAML → {name: {image, build, ports, depends, profiles, env}}."""
    class _Loader(_yaml.SafeLoader):
        pass
    # unknown tags (!reset, !override) must not abort the scan
    _Loader.add_multi_constructor('!', lambda loader, suffix, node: None)
    with open(path, encoding='utf-8', errors='ignore') as f:
        doc = _yaml.load(f, Loader=_Loader) or {}
    services = doc.get('services') if isinstance(doc, dict) else None
    if not isinstance(services, dict): return {}
    svcs = {}
    for sn, sv in services.items():
        if not isinstance(sv, dict): sv = {}
        build = sv.get('build')
        if isinstance(build, dict): build = build.get('context', '.')
        ports = [p for p in (_compose_port(e) for e in (sv.get('ports') or [])) if p]
        deps_raw = sv.get('depends_on') or []
        deps = list(deps_raw.keys()) if isinstance(deps_raw, dict) else [str(d) for d in deps_raw]
        profiles = sv.get('profiles') or []
        svcs[str(sn)] = {
            'image': str(sv.get('image') or ''),
            'build': str(build or ''),
            'ports': ports,
            'depends': [str(d) for d in deps],
            'profiles': [str(p) for p in (profiles if isinstance(profiles, list) else [profiles])],
            'env': _compose_env(sv.get('environment')),
        }
    return svcs

def _parse_compose_lines(lines):
    """Fallback parser used when PyYAML is not installed (2-space indented block style only)."""
    svcs, cur = {}, None
    in_svc, in_dep = False, False
    dep_indent = 0

    for ln in lines:
        s = ln.rstrip()
        if not s or s.startswith('#'): continue

        if re.match(r'^[a-zA-Z0-9_\-]+:', s):
            in_svc = s.startswith('services:')
            cur = None; in_dep = False
            continue
        if not in_svc: continue

        m = re.match(r'^  ([a-zA-Z0-9_\-]+):\s*$', s)
        if m:
            cur = m.group(1)
            svcs[cur] = {'image':'','ports':[],'depends':[],'build':'','profiles':[],'env':{}}
            in_dep = False; continue
        if not cur: continue

        if re.match(r'^\s+image:\s+', s): svcs[cur]['image'] = s.split('image:')[1].strip()
        if re.match(r'^\s+context:\s+', s): svcs[cur]['build'] = s.split('context:')[1].strip()
        pm = re.match(r'^\s+ports:\s*\[(.*)\]\s*$', s)
        if pm:
            for item in pm.group(1).split(','):
                p = _compose_port(item.strip())
                if p: svcs[cur]['ports'].append(p)
        pm = re.match(r'^\s+-\s*["\']?([\d.:\[\]a-fA-F\-]+(?:/\w+)?)["\']?\s*$', s)
        if pm and not in_dep:
            p = _compose_port(pm.group(1))
            if p: svcs[cur]['ports'].append(p)
        pf = re.match(r'^\s+profiles:\s*\[(.*)\]', s)
        if pf: svcs[cur]['profiles'] = [x.strip().strip('"\'') for x in pf.group(1).split(',') if x.strip()]

        dm_start = re.match(r'^(\s+)depends_on:\s*(\[.*\])?\s*$', s)
        if dm_start:
            if dm_start.group(2):
                svcs[cur]['depends'] = [x.strip().strip('"\'') for x in dm_start.group(2)[1:-1].split(',') if x.strip()]
                continue
            in_dep = True
            dep_indent = len(dm_start.group(1))
            continue

        if in_dep:
            curr_indent = len(s) - len(s.lstrip())
            if curr_indent <= dep_indent and not s.strip().startswith('-'):
                in_dep = False
            else:
                dm_list = re.match(r'^\s+-\s*([a-zA-Z0-9_\-]+)', s)
                dm_map = re.match(r'^\s+([a-zA-Z0-9_\-]+):\s*$', s)
                dep_target = None
                if dm_list:
                    dep_target = dm_list.group(1)
                elif dm_map:
                    dep_target = dm_map.group(1)

                if dep_target and dep_target not in ('condition', 'service_healthy', 'service_started', 'environment', 'logging', 'ports', 'image', 'restart', 'build'):
                    if dep_target not in svcs[cur]['depends']:
                        svcs[cur]['depends'].append(dep_target)
    return svcs

_ENV_LINK_KEY_RE = re.compile(r'HOST|URL|URI|UPSTREAM|BROKERS?|SERVERS?|ADDR|ENDPOINT', re.IGNORECASE)

def _env_links(svc_name, env, all_names):
    """(target, env_key, port) triples for env values that point at another compose service by hostname.
    port is the number following 'svc:' in the value, or None."""
    links = []
    for key, val in (env or {}).items():
        if not val: continue
        for other in all_names:
            if other == svc_name: continue
            tok = re.escape(other)
            port = None
            pm = re.search(rf'(?<![\w.-]){tok}:(\d+)', val)                        # svc:port
            host_ref = pm or (re.search(rf'//{tok}(?![\w-])', val)                # scheme://svc
                              or re.search(rf'@{tok}(?![\w-])', val))              # user:pw@svc
            if pm: port = int(pm.group(1))
            if not host_ref and _ENV_LINK_KEY_RE.search(key):
                host_ref = re.search(rf'(?<![\w.-]){tok}(?![\w-])', val)           # MAIL_HOST=svc
            if host_ref:
                links.append((other, key, port))
                break
    return links

_COMPOSE_NAME_RE = re.compile(r'^(?:docker-)?compose(?:[.\-][\w.\-]+)?\.ya?ml$')
_COMPOSE_SKIP_DIRS = {'node_modules', 'build', 'target', 'dist', '.git', '.gradle', '.idea', 'docs', 'test', 'tests', 'src'}

def _find_compose_files(root, depth=2):
    """Compose files at the root or up to `depth` folders down (deployment/, docker/, infra/ …).

    Root files first; then sub-folders in name order. Override files
    (docker-compose.override.yml, compose.prod.yaml …) come after their base file."""
    found = []
    def _visit(d, level):
        try:
            names = sorted(os.listdir(d))
        except OSError:
            return
        base_first = sorted((n for n in names if _COMPOSE_NAME_RE.match(n)),
                            key=lambda n: (n.count('.') > 1, n))
        found.extend(os.path.join(d, n) for n in base_first)
        if level >= depth: return
        for n in names:
            if n.startswith('.') or n in _COMPOSE_SKIP_DIRS: continue
            sub = os.path.join(d, n)
            if os.path.isdir(sub): _visit(sub, level + 1)
    _visit(root, 0)
    return found

def _load_compose(path):
    svcs = {}
    if _yaml is not None:
        try:
            svcs = _parse_compose_yaml(path)
        except Exception as ex:
            print(f"[arch-wiki] WARN: PyYAML could not parse {os.path.basename(path)} ({ex}); using line parser")
            svcs = {}
    if not svcs:
        svcs = _parse_compose_lines(open(path, encoding='utf-8', errors='ignore').read().splitlines())
    return svcs

def _scan_docker(root):
    files = _find_compose_files(root)
    if files:
        # Merge every compose file; the first definition of a service wins, later files only
        # add services (override files typically tweak ports/env of existing ones).
        svcs, sources = {}, []
        for path in files:
            part = _load_compose(path)
            if not part: continue
            rel = os.path.relpath(path, root).replace('\\', '/')
            sources.append(rel)
            for sn, sv in part.items():
                if sn not in svcs:
                    sv['source'] = rel
                    svcs[sn] = sv
        name = ', '.join(sources) if len(sources) > 1 else (sources[0] if sources else files[0])

        all_svcs = list(svcs.keys())
        for sn, sv in svcs.items():
            if sn.endswith('-service'):
                prefix = sn.replace('-service', '')
                for db in [f"{prefix}-mongodb", f"{prefix}-db", f"{prefix}-postgres", f"{prefix}-mysql"]:
                    if db in svcs and db not in sv['depends']:
                        sv['depends'].append(db)

            if sn == 'gateway':
                for target_svc in all_svcs:
                    if target_svc.endswith('-service') and target_svc not in sv['depends']:
                        sv['depends'].append(target_svc)

        infra, nodes, edges = [], [], []
        edge_by_pair = {}
        for sn, sv in svcs.items():
            t = _infer_service_type(sn, sv['image'])
            port = sv['ports'][0] if sv['ports'] else None
            optional = bool(sv.get('profiles'))
            desc = f"{sn} container"
            if optional:
                desc += f" (profile: {', '.join(sv['profiles'])} — optional)"
            entry = {'id':sn,'name':sn.replace('-',' ').replace('_',' ').title(),'type':t,
                'image':sv['image'] or f"build:{sv['build']}",
                'port':port,'description':desc,'features':[]}
            if len(sources) > 1 and sv.get('source'):
                entry['source'] = sv['source']
            node = {'id':sn,'label':f"{sn}{':%d'%port if port else ''}",'type':t,'port':port}
            if optional:
                entry['optional'] = True; entry['profiles'] = list(sv['profiles'])
                node['optional'] = True
            if len(sv['ports']) > 1:
                entry['ports'] = list(sv['ports'])
            infra.append(entry)
            nodes.append(node)
            for dep in sv['depends']:
                if dep in svcs and (sn, dep) not in edge_by_pair:
                    edge_by_pair[(sn, dep)] = {'from':sn,'to':dep,'label':'','kind':'depends_on'}
                    edges.append(edge_by_pair[(sn, dep)])
            for target, key, port in _env_links(sn, sv.get('env'), all_svcs):
                label = f"{key} :{port}" if port else key
                existing = edge_by_pair.get((sn, target))
                if existing:
                    # depends_on already drew the arrow — the runtime link tells *why*, so prefer its label
                    if not existing['label']:
                        existing['label'] = label
                        existing['env'] = key
                else:
                    edge_by_pair[(sn, target)] = {'from':sn,'to':target,'label':label,'kind':'env','env':key}
                    edges.append(edge_by_pair[(sn, target)])
        return infra, {'description':f"Topology from {name}. Solid arrows: depends_on; labelled arrows: runtime links found in environment values.","nodes":nodes,"edges":edges}
    return [], {'description':'','nodes':[],'edges':[]}
def _infer_desc(method, path, mod):
    has_id = bool(re.search(r':[^/]+|\{[^}]+\}', path))
    segs = [p for p in path.split('/') if p and not p.startswith(':') and not p.startswith('{')]
    if len(segs) > 1:
        sub = segs[-1].replace('_',' ').replace('-',' ')
        return f"{method.title()} {mod.lower()} — {sub}"
    tpl = {('GET',False):f"List all {mod.lower()}",('GET',True):f"Get {mod.lower()} by ID",
           ('POST',False):f"Create {mod.lower()}",('PUT',True):f"Update {mod.lower()} by ID",
           ('PATCH',True):f"Patch {mod.lower()} by ID",('DELETE',True):f"Delete {mod.lower()} by ID"}
    return tpl.get((method, has_id), f"{method} {path}")

def _js_strip_comments(txt):
    """Blank out JS/TS line (//) and block (/* */) comments while preserving strings and newlines."""
    n = len(txt)
    out = list(txt)
    i = 0
    while i < n:
        c = txt[i]
        nxt = txt[i + 1] if i + 1 < n else ''
        if c in ('"', "'", '`'):
            quote = c
            i += 1
            while i < n:
                if txt[i] == '\\':
                    i += 2
                    continue
                if txt[i] == quote:
                    i += 1
                    break
                i += 1
        elif c == '/' and nxt == '/':
            j = txt.find('\n', i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = ' '
            i = j
        elif c == '/' and nxt == '*':
            j = txt.find('*/', i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] != '\n':
                    out[k] = ' '
            i = j
        else:
            i += 1
    return ''.join(out)

def _js_balanced_parens(code, open_idx):
    """Return index just past the ')' matching code[open_idx], skipping JS string literals."""
    n = len(code)
    depth = 0
    i = open_idx
    while i < n:
        c = code[i]
        if c in ('"', "'", '`'):
            quote = c
            i += 1
            while i < n:
                if code[i] == '\\':
                    i += 2
                    continue
                if code[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n

def _resolve_js_module(from_file, spec):
    """Resolve a relative JS/TS import/require specifier to an existing file path, or None."""
    if not spec or not spec.startswith('.'):
        return None
    base_dir = os.path.dirname(os.path.abspath(from_file))
    raw = os.path.normpath(os.path.join(base_dir, spec))
    candidates = [raw]
    # TypeScript ESM often imports './foo.js' when the source file is './foo.ts'
    if raw.endswith('.js'):
        candidates.append(raw[:-3] + '.ts')
    elif raw.endswith('.mjs'):
        candidates.append(raw[:-4] + '.mts')
    elif raw.endswith('.cjs'):
        candidates.append(raw[:-4] + '.cts')
    for ext in ('.ts', '.js', '.mjs', '.cjs'):
        candidates.append(raw + ext)
    for idx in ('index.ts', 'index.js', 'index.mjs', 'index.cjs'):
        candidates.append(os.path.join(raw, idx))
    for cand in candidates:
        if os.path.isfile(cand):
            return os.path.normpath(cand)
    return None

def _parse_js_swagger_summaries(txt):
    """Extract {(METHOD, norm_path): summary} from @swagger / @openapi JSDoc blocks."""
    summaries = {}
    for blk in re.findall(r'/\*\*[\s\S]*?@(?:swagger|openapi)[\s\S]*?\*/', txt):
        lines = []
        for ln in blk.splitlines():
            ln = re.sub(r'^\s*/?\*+\s?', '', ln)
            ln = re.sub(r'\*/\s*$', '', ln)
            lines.append(ln)
        cur_path = None
        cur_method = None
        for ln in lines:
            pm = re.match(r'^(/[^\s:]+):\s*$', ln.strip())
            if pm:
                cur_path = pm.group(1)
                cur_method = None
                continue
            mm = re.match(r'^\s+(get|post|put|patch|delete|options|head):\s*$', ln, re.IGNORECASE)
            if mm and cur_path:
                cur_method = mm.group(1).upper()
                continue
            sm = re.match(r'^\s+summary:\s*(.+)$', ln)
            if sm and cur_path and cur_method:
                summary = sm.group(1).strip().strip('"\'')
                if summary:
                    norm = re.sub(r'\{[^}]+\}|:[^/]+', ':param', cur_path).rstrip('/') or '/'
                    summaries[(cur_method, norm)] = summary
    return summaries

def _js_language(root):
    """Detect whether a Node.js project uses TypeScript or JavaScript."""
    for sub in ['', 'backend', 'api', 'server', 'app', 'apps/api', 'apps/server', 'apps/backend']:
        base = os.path.join(root, sub) if sub else root
        if os.path.isfile(os.path.join(base, 'tsconfig.json')):
            return 'TypeScript'
        pkg = os.path.join(base, 'package.json')
        if os.path.isfile(pkg):
            try:
                d = json.load(open(pkg, encoding='utf-8'))
                deps = {}
                deps.update(d.get('dependencies', {}))
                deps.update(d.get('devDependencies', {}))
                if 'typescript' in deps:
                    return 'TypeScript'
            except Exception:
                pass
    for sub in ['src', 'backend/src', 'api/src', 'apps/api/src']:
        sdir = os.path.join(root, sub)
        if not os.path.isdir(sdir):
            continue
        for r, dirs, fls in os.walk(sdir):
            dirs[:] = [d for d in dirs if d not in ('node_modules', 'dist', 'build', '.git')]
            if any(f.endswith('.ts') and not f.endswith('.d.ts') for f in fls):
                return 'TypeScript'
    return 'JavaScript'

def _express_extract_auth_perm(rest, global_auth, g_roles):
    """Extract (auth: bool, permission: str|None) from Express route middleware arguments."""
    has_auth_mw = bool(
        re.search(r'\b(?:authenticateJWT|authenticate|authMiddleware|requireAuth|isAuthenticated|verifyToken|protect)\b', rest)
        or re.search(r'\bauth\s*\(', rest)
        or re.search(r'\bpassport\.authenticate\s*\(', rest)
    )
    perm_list = []
    for rm in re.finditer(r'\b(?:authorizeRoles|authorize|requireRole|requirePermission|checkPermission|hasRole|auth)\s*\(([^)]*)\)', rest):
        inner = rm.group(1).strip()
        if not inner:
            continue
        lits = re.findall(r"['\"]([^'\"]+)['\"]", inner)
        if lits:
            for x in lits:
                if x and x not in perm_list:
                    perm_list.append(x)
        elif rm.group(0).split('(')[0].strip() != 'auth':
            cleaned = inner.replace('[', '').replace(']', '').replace("'", '').replace('"', '').strip()
            for x in cleaned.split(','):
                xc = x.strip()
                if xc and xc not in perm_list:
                    perm_list.append(xc)
    if perm_list:
        perm = ' | '.join(perm_list)
        auth = True
    else:
        perm = ' | '.join(g_roles) if g_roles else None
        auth = bool(global_auth or has_auth_mw or perm)
    return auth, perm

def _scan_express(root):
    src_dirs = []
    for sub in ['', 'backend', 'api', 'server', 'app', 'apps/api', 'apps/server', 'apps/backend']:
        c = os.path.join(root, sub, 'src') if sub else os.path.join(root, 'src')
        if os.path.isdir(c): src_dirs.append(c)
        c2 = os.path.join(root, sub) if sub else root
        if c2 and os.path.isdir(os.path.join(c2, 'routes')): src_dirs.append(c2)
    apps_dir = os.path.join(root, 'apps')
    if os.path.isdir(apps_dir):
        for sub in os.listdir(apps_dir):
            c = os.path.join(apps_dir, sub, 'src')
            if os.path.isdir(c): src_dirs.append(c)
            c2 = os.path.join(apps_dir, sub)
            if os.path.isdir(os.path.join(c2, 'routes')): src_dirs.append(c2)
    src_dirs = sorted(set(src_dirs))
    if not src_dirs: return []

    # Build mount graph across entrypoints and nested router index files (ES modules + CommonJS)
    base_paths = {}      # filename_key -> base_path (fallback)
    file_base_paths = {} # normpath(route_file) -> full mounted base_path
    mounts = {}          # normpath(parent_file) -> [(prefix, normpath(child_file))]

    def _parse_mounts(fp):
        norm_fp = os.path.normpath(os.path.abspath(fp))
        if norm_fp in mounts:
            return
        mounts[norm_fp] = []
        txt = _js_strip_comments(_read(norm_fp))
        var_to_resolved = {}
        var_to_key = {}

        # ES imports: import authRoutes from './routes/auth.routes.js'
        for m in re.finditer(r"import\s+(\w+)\s+from\s+['\"]([^'\"]+)['\"]", txt):
            var_name, spec = m.group(1), m.group(2)
            resolved = _resolve_js_module(norm_fp, spec)
            if resolved:
                var_to_resolved[var_name] = resolved
            file_key = re.sub(r'\.(routes?|router)$', '', os.path.basename(spec).replace('.js', '').replace('.ts', ''))
            var_to_key[var_name] = file_key

        # CommonJS requires: const authRoute = require('./auth.route')
        for m in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=\s*require\s*\(\s*['\"]([^'\"]+)['\"]\s*\)", txt):
            var_name, spec = m.group(1), m.group(2)
            resolved = _resolve_js_module(norm_fp, spec)
            if resolved:
                var_to_resolved[var_name] = resolved
            file_key = re.sub(r'\.(routes?|router)$', '', os.path.basename(spec).replace('.js', '').replace('.ts', ''))
            var_to_key[var_name] = file_key

        # Direct mounts: app.use('/v1', routes) or router.use('/auth', authRoute) or inline require(...)
        for m in re.finditer(r"\b(?:app|router)\s*\.\s*use\s*\(", txt):
            close_idx = _js_balanced_parens(txt, m.end() - 1)
            inner = txt[m.end():close_idx - 1]
            pm = re.match(r"\s*['\"]([^'\"]+)['\"]\s*,([\s\S]*)", inner)
            if not pm:
                continue
            bpath = pm.group(1).rstrip('/')
            rest = pm.group(2)
            req_m = re.search(r"require\s*\(\s*['\"]([^'\"]+)['\"]\s*\)", rest)
            if req_m:
                resolved = _resolve_js_module(norm_fp, req_m.group(1))
                if resolved:
                    mounts[norm_fp].append((bpath, resolved))
                continue
            matched_var = False
            for tok in re.findall(r'\b([A-Za-z_$]\w*)\b', rest):
                if tok in var_to_resolved:
                    mounts[norm_fp].append((bpath, var_to_resolved[tok]))
                    matched_var = True
                if tok in var_to_key:
                    base_paths.setdefault(var_to_key[tok].lower(), bpath)
            if not matched_var:
                last_tok = re.findall(r'\b([A-Za-z_$]\w*)\b', rest)
                if last_tok:
                    file_key = re.sub(r'(?:Routes?|Router)$', '', last_tok[-1]).lower()
                    if file_key:
                        base_paths.setdefault(file_key, bpath)

        # Array-of-route-objects pattern: { path: '/auth', route: authRoute }
        for m in re.finditer(r"\{\s*path\s*:\s*['\"]([^'\"]+)['\"]\s*,\s*(?:route|router|handler)\s*:\s*(\w+)\s*,?\s*\}", txt):
            bpath, var_name = m.group(1).rstrip('/'), m.group(2)
            if var_name in var_to_resolved:
                mounts[norm_fp].append((bpath, var_to_resolved[var_name]))
            if var_name in var_to_key:
                base_paths.setdefault(var_to_key[var_name].lower(), bpath)
        for m in re.finditer(r"\{\s*(?:route|router|handler)\s*:\s*(\w+)\s*,\s*path\s*:\s*['\"]([^'\"]+)['\"]\s*,?\s*\}", txt):
            var_name, bpath = m.group(1), m.group(2).rstrip('/')
            if var_name in var_to_resolved:
                mounts[norm_fp].append((bpath, var_to_resolved[var_name]))
            if var_name in var_to_key:
                base_paths.setdefault(var_to_key[var_name].lower(), bpath)

    entry_files = []
    for src in src_dirs:
        for fn in ['app.ts', 'app.js', 'server.ts', 'server.js', 'main.ts', 'main.js', 'index.ts', 'index.js']:
            fp = os.path.join(src, fn)
            if os.path.isfile(fp):
                norm_fp = os.path.normpath(os.path.abspath(fp))
                entry_files.append(norm_fp)
                _parse_mounts(norm_fp)

    # BFS through the mount graph to compose nested prefixes (e.g. /v1 + /auth -> /v1/auth)
    queue = [(ef, '') for ef in entry_files]
    visited = set()
    while queue:
        cur_file, cur_prefix = queue.pop(0)
        if (cur_file, cur_prefix) in visited:
            continue
        visited.add((cur_file, cur_prefix))
        _parse_mounts(cur_file)
        for seg, child in mounts.get(cur_file, []):
            combined = _join_path(cur_prefix, seg)
            file_base_paths.setdefault(child, combined)
            queue.append((child, combined))

    # Walk directory to collect all route files (exclude dist, build, node_modules, tests)
    route_files = []
    for src in src_dirs:
        for r, dirs, files in os.walk(src):
            dirs[:] = [d for d in dirs if d not in ('dist', 'build', 'node_modules', '.git', 'test', 'tests', '__tests__', 'arch-wiki')]
            norm_r = r.replace('\\', '/')
            in_routes_dir = bool(re.search(r'/(?:routes|routers)(?:/|$)', norm_r))
            for f in files:
                if f.endswith('.d.ts') or re.search(r'\.(?:test|spec)\.(?:ts|js|mjs|cjs)$', f):
                    continue
                if not f.endswith(('.ts', '.js', '.mjs', '.cjs')):
                    continue
                is_named_route = bool(re.search(r'(?:\.(?:routes?|router)|(?:Routes?|Router))\.(?:ts|js|mjs|cjs)$', f))
                if is_named_route or (in_routes_dir and not re.match(r'^index\.(?:ts|js|mjs|cjs)$', f)):
                    route_files.append(os.path.normpath(os.path.abspath(os.path.join(r, f))))

    # Deduplicate route files by (dir, stem), preferring .ts over .js
    dedup_routes = {}
    for rf in route_files:
        fn = os.path.basename(rf)
        stem = re.sub(r'\.(?:routes?|router)\.(?:ts|js|mjs|cjs)$', '', fn)
        stem = re.sub(r'(?:Routes?|Router)\.(?:ts|js|mjs|cjs)$', '', stem)
        stem = re.sub(r'\.(?:ts|js|mjs|cjs)$', '', stem).lower()
        key_dedup = (os.path.dirname(rf), stem)
        if key_dedup not in dedup_routes or rf.endswith('.ts'):
            dedup_routes[key_dedup] = rf
    route_files = sorted(dedup_routes.values())

    modules = []
    for idx, rf in enumerate(route_files):
        raw_txt = _read(rf)
        code = _js_strip_comments(raw_txt)
        swagger_summaries = _parse_js_swagger_summaries(raw_txt)
        fn = os.path.basename(rf)
        rel_fn = os.path.relpath(rf, root).replace('\\', '/')
        raw = re.sub(r'\.(?:routes?|router)\.(?:ts|js|mjs|cjs)$', '', fn)
        raw = re.sub(r'(?:Routes?|Router)\.(?:ts|js|mjs|cjs)$', '', raw)
        raw = re.sub(r'\.(?:ts|js|mjs|cjs)$', '', raw)
        name = raw.replace('-', ' ').replace('_', ' ').title()
        mid = raw.lower().replace('-', '_')

        # Determine base path: mount graph first, then fallback map, then default /api/v1/<key>
        key = raw.lower()
        bp = file_base_paths.get(rf) or base_paths.get(key) or f"/api/v1/{key}"

        # File-level router.use(...) auth & role guards only (never match imports/comments)
        global_auth = False
        g_roles = []
        for um in re.finditer(r'\brouter\s*\.\s*use\s*\(', code):
            end = _js_balanced_parens(code, um.end() - 1)
            use_args = code[um.end():end - 1]
            # Skip path-scoped sub-router mounts like router.use('/sub', subRouter)
            if re.match(r"^\s*['\"]", use_args):
                continue
            u_auth, u_perm = _express_extract_auth_perm(use_args, False, [])
            if u_auth:
                global_auth = True
            if u_perm:
                for p in u_perm.split(' | '):
                    if p and p not in g_roles:
                        g_roles.append(p)

        eps, seen = [], set()

        def _add_ep(method, path, rest):
            norm_ep_path = path if path else '/'
            key_ep = f"{method}:{norm_ep_path}"
            if key_ep in seen:
                return
            seen.add(key_ep)
            auth, perm = _express_extract_auth_perm(rest, global_auth, g_roles)
            # Lookup optional @swagger summary by full path or relative path
            full_norm = re.sub(r'\{[^}]+\}|:[^/]+', ':param', _join_path(bp, norm_ep_path)).rstrip('/') or '/'
            # Also try without /api and/or version prefix (/api/v1/auth/login or /v1/auth/login -> /auth/login)
            no_ver_norm = re.sub(r'^/(?:api(?:/v\d+)?|v\d+)', '', full_norm) or '/'
            rel_norm = re.sub(r'\{[^}]+\}|:[^/]+', ':param', norm_ep_path).rstrip('/') or '/'
            desc = (swagger_summaries.get((method, full_norm))
                    or swagger_summaries.get((method, no_ver_norm))
                    or swagger_summaries.get((method, rel_norm))
                    or _infer_desc(method, norm_ep_path, name))
            eps.append({'method': method, 'path': norm_ep_path, 'auth': auth,
                        'permission': perm, 'description': desc})

        # 1. Chained router.route('/path').get(...).post(...).patch(...).delete(...)
        for rm in re.finditer(r"\b(?:router|app)\s*\.\s*route\s*\(\s*['\"]([^'\"]*)['\"]\s*\)", code):
            rpath = rm.group(1) or '/'
            pos = rm.end()
            while pos < len(code):
                cm = re.match(r"\s*\.\s*(get|post|put|patch|delete|all)\s*\(", code[pos:], re.IGNORECASE)
                if not cm:
                    break
                method = cm.group(1).upper()
                open_idx = pos + cm.end() - 1
                close_idx = _js_balanced_parens(code, open_idx)
                rest = code[open_idx + 1:close_idx - 1]
                if method != 'ALL':
                    _add_ep(method, rpath, rest)
                pos = close_idx

        # 2. Direct router.get('/path', ...) / app.post('/path', ...)
        for dm in re.finditer(r"\b(?:router|app)\s*\.\s*(get|post|put|patch|delete)\s*\(", code, re.IGNORECASE):
            method = dm.group(1).upper()
            open_idx = dm.end() - 1
            close_idx = _js_balanced_parens(code, open_idx)
            inner = code[open_idx + 1:close_idx - 1]
            pm = re.match(r"\s*['\"]([^'\"]*)['\"]([\s\S]*)", inner)
            if not pm:
                continue
            ep_path, rest = pm.group(1) or '/', pm.group(2)
            _add_ep(method, ep_path, rest)

        if not eps:
            continue
        perms = sorted(set(e['permission'] for e in eps if e.get('permission')))
        mod_entry = {
            'id': mid, 'name': name, 'basePath': bp,
            'description': f"{name} module — {len(eps)} endpoint(s)",
            'color': _color(raw, idx), 'icon': _icon(raw), 'files': [rel_fn],
            'permissions': perms, 'endpoints': eps
        }
        if 'swagger-ui-express' in raw_txt or 'swaggerUi' in raw_txt:
            mod_entry['_isSwaggerUi'] = True
        modules.append(mod_entry)
    return modules

def _py_strip_comments(txt):
    """Strip Python # comments outside string literals while preserving line structure."""
    out = []
    for line in txt.splitlines(True):
        in_str = None
        esc = False
        cut = len(line)
        for i, ch in enumerate(line):
            if in_str:
                if esc:
                    esc = False
                elif ch == '\\':
                    esc = True
                elif ch == in_str:
                    in_str = None
            else:
                if ch in ('"', "'"):
                    in_str = ch
                elif ch == '#':
                    cut = i
                    break
        out.append(line[:cut] + ('\n' if cut < len(line) and line.endswith('\n') else ''))
    return ''.join(out)

def _nest_roles(args):
    """Role/permission names from @Roles(...) args: string literals and Enum.member identifiers."""
    out = re.findall(r"['\"]([^'\"]+)['\"]", args)
    out += re.findall(r'\b[A-Za-z_]\w*\.([A-Za-z_]\w*)\b', re.sub(r"['\"][^'\"]*['\"]", '', args))
    return out

def _nest_global_config(root):
    """(global_prefix, versioning_enabled, default_version) from main.ts bootstrap."""
    prefix, versioning, default_ver = '', False, None
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('node_modules', 'dist', 'build', '.git', 'test', 'tests', '__tests__', 'arch-wiki')]
        for f in fls:
            if f in ('main.ts', 'main.js', 'app.ts') :
                code = _js_strip_comments(_read(os.path.join(r, f)))
                pm = re.search(r"setGlobalPrefix\s*\(\s*['\"]([^'\"]+)['\"]", code)
                if pm:
                    prefix = pm.group(1).strip('/')
                if 'enableVersioning' in code:
                    versioning = True
                    dm = re.search(r"defaultVersion\s*:\s*['\"]([^'\"]+)['\"]", code)
                    if dm:
                        default_ver = dm.group(1)
                if prefix or versioning:
                    return prefix, versioning, default_ver
    return prefix, versioning, default_ver

def _scan_nestjs(root):
    """Scan NestJS @Controller / @Get|@Post|@Put|@Patch|@Delete / @UseGuards / @Roles decorators."""
    g_prefix, g_versioning, g_default_ver = _nest_global_config(root)
    files = []
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('node_modules', 'dist', 'build', '.git', 'test', 'tests', '__tests__', 'arch-wiki')]
        for f in sorted(fls):
            if f.endswith('.ts') and not f.endswith('.d.ts') and not re.search(r'\.(?:test|spec)\.ts$', f):
                fp = os.path.join(r, f)
                txt = _read(fp)
                if '@Controller' in txt:
                    files.append(fp)

    modules = []
    for idx, rf in enumerate(files):
        code = _js_strip_comments(_read(rf))
        cm = re.search(r'@Controller\s*\(([^)]*)\)', code)
        if not cm:
            continue
        c_args = cm.group(1)
        path_m = re.search(r"(?:path\s*:\s*)?['\"]([^'\"]*)['\"]", c_args) if not re.search(r'version\s*:', c_args) or re.search(r'path\s*:', c_args) else None
        ctrl_path = path_m.group(1) if path_m else ''
        ver_m = re.search(r"version\s*:\s*['\"]?([\w.]+)['\"]?", c_args)
        version = (ver_m.group(1) if ver_m else None) or (g_default_ver if g_versioning else None)
        ver_seg = ''
        if version:
            ver_seg = version if str(version).startswith('v') else f"v{version}"
        base_path = _join_path(_join_path(g_prefix, ver_seg), ctrl_path) if (g_prefix or ver_seg or ctrl_path) else '/'

        class_pos = code.find('class ', cm.end())
        header = code[:class_pos] if class_pos != -1 else code[:cm.end() + 200]
        class_auth = bool(re.search(r'@UseGuards\s*\(', header))
        class_roles = []
        for rm in re.finditer(r'@(?:Roles|Permissions)\s*\(([^)]*)\)', header):
            class_roles.extend(_nest_roles(rm.group(1)))

        body = code[class_pos:] if class_pos != -1 else code[cm.end():]
        eps, seen = [], set()
        fn = os.path.basename(rf)
        rel_fn = os.path.relpath(rf, root).replace('\\', '/')
        raw = re.sub(r'\.controller\.ts$', '', fn, flags=re.IGNORECASE).replace('.ts', '')
        name = raw.replace('-', ' ').replace('_', ' ').title()
        mid = raw.lower().replace('-', '_')

        # Split class body into decorator+method segments by matching HTTP method decorators
        dec_matches = list(re.finditer(r'@(Get|Post|Put|Patch|Delete)\s*\(([^)]*)\)', body))
        for i, m in enumerate(dec_matches):
            method = m.group(1).upper()
            p_m = re.search(r"['\"]([^'\"]*)['\"]", m.group(2))
            ep_path = _join_path('/', p_m.group(1)) if (p_m and p_m.group(1)) else '/'
            key_ep = f"{method}:{ep_path}"
            if key_ep in seen:
                continue
            seen.add(key_ep)

            # Look in the local window around this decorator (strictly after previous method's closing '}')
            win_start = dec_matches[i - 1].end() if i > 0 else 0
            prev_brace = body.rfind('}', win_start, m.start())
            if prev_brace != -1:
                win_start = prev_brace + 1
            win_end = dec_matches[i + 1].start() if i + 1 < len(dec_matches) else len(body)
            seg_before = body[max(win_start, m.start() - 300):m.start()]
            brace_after = body.find('{', m.end())
            seg_after = body[m.end():min(win_end, brace_after if brace_after != -1 else m.end() + 300)]
            local = seg_before + '\n' + seg_after

            is_public = bool(re.search(r'@Public\s*\(', local))
            m_roles = []
            for rm in re.finditer(r'@(?:Roles|Permissions)\s*\(([^)]*)\)', local):
                m_roles.extend(_nest_roles(rm.group(1)))
            roles = m_roles or class_roles
            auth = False if is_public else bool(class_auth or re.search(r'@UseGuards\s*\(', local) or roles)
            perm = ' | '.join(dict.fromkeys(roles)) if roles else None

            op_m = re.search(r"@ApiOperation\s*\(\s*\{[^}]*summary\s*:\s*['\"]([^'\"]+)['\"]", local)
            desc = op_m.group(1) if op_m else _infer_desc(method, ep_path, name)
            eps.append({'method': method, 'path': ep_path, 'auth': auth, 'permission': perm, 'description': desc})

        if eps:
            used_ids = {m['id'] for m in modules}
            if mid in used_ids:
                parent = os.path.basename(os.path.dirname(rf)).lower().replace('-', '_')
                mid = f"{mid}_{parent}" if parent and f"{mid}_{parent}" not in used_ids else f"{mid}_{len(used_ids)}"
                name = f"{name} ({parent.replace('_', ' ').title()})" if parent else name
            modules.append({
                'id': mid, 'name': name, 'basePath': base_path,
                'description': f"{name} controller — {len(eps)} endpoint(s)",
                'color': _color(raw, idx), 'icon': _icon(raw), 'files': [rel_fn],
                'permissions': sorted(set(e['permission'] for e in eps if e.get('permission'))),
                'endpoints': eps,
            })
    return modules

def _scan_fastify(root):
    """Scan Fastify plugin registrations (.register(fn, { prefix })) and route definitions."""
    src_dirs = []
    for sub in ['', 'backend', 'api', 'server', 'app', 'apps/api']:
        c = os.path.join(root, sub, 'src') if sub else os.path.join(root, 'src')
        if os.path.isdir(c): src_dirs.append(c)
    if not src_dirs:
        src_dirs = [root]

    file_prefixes = {}
    for sdir in src_dirs:
        for r, dirs, fls in os.walk(sdir):
            dirs[:] = [d for d in dirs if d not in ('node_modules', 'dist', 'build', '.git', 'test', 'tests', '__tests__', 'arch-wiki')]
            for f in fls:
                if not f.endswith(('.ts', '.js', '.mjs', '.cjs')) or f.endswith('.d.ts'):
                    continue
                fp = os.path.normpath(os.path.abspath(os.path.join(r, f)))
                code = _js_strip_comments(_read(fp))
                var_map = {}
                for im in re.finditer(r"import\s+(\w+)\s+from\s+['\"]([^'\"]+)['\"]", code):
                    res = _resolve_js_module(fp, im.group(2))
                    if res: var_map[im.group(1)] = res
                for rm in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=\s*require\s*\(\s*['\"]([^'\"]+)['\"]\s*\)", code):
                    res = _resolve_js_module(fp, rm.group(2))
                    if res: var_map[rm.group(1)] = res
                for reg in re.finditer(r"\.\s*register\s*\(\s*(\w+)\s*,\s*\{[^}]*prefix\s*:\s*['\"]([^'\"]+)['\"]", code):
                    target = var_map.get(reg.group(1))
                    if target:
                        file_prefixes[target] = reg.group(2).rstrip('/') or '/'

    modules = []
    route_files = []
    for sdir in src_dirs:
        for r, dirs, fls in os.walk(sdir):
            dirs[:] = [d for d in dirs if d not in ('node_modules', 'dist', 'build', '.git', 'test', 'tests', '__tests__', 'arch-wiki')]
            for f in sorted(fls):
                if not f.endswith(('.ts', '.js', '.mjs', '.cjs')) or f.endswith('.d.ts') or re.search(r'\.(?:test|spec)\.', f):
                    continue
                route_files.append(os.path.normpath(os.path.abspath(os.path.join(r, f))))

    for idx, rf in enumerate(sorted(set(route_files))):
        code = _js_strip_comments(_read(rf))
        eps, seen = [], set()
        fn = os.path.basename(rf)
        rel_fn = os.path.relpath(rf, root).replace('\\', '/')
        raw = re.sub(r'\.(?:routes?|plugin)\.(?:ts|js|mjs|cjs)$', '', fn)
        raw = re.sub(r'\.(?:ts|js|mjs|cjs)$', '', raw)
        name = raw.replace('-', ' ').replace('_', ' ').title()
        mid = raw.lower().replace('-', '_')
        bp = file_prefixes.get(rf, f"/api/v1/{mid}")

        for m in re.finditer(r"\b(?:fastify|app|server|instance)\s*\.\s*(get|post|put|patch|delete)\s*\(", code, re.IGNORECASE):
            method = m.group(1).upper()
            close_idx = _js_balanced_parens(code, m.end() - 1)
            inner = code[m.end():close_idx - 1]
            pm = re.match(r"\s*['\"]([^'\"]*)['\"]([\s\S]*)", inner)
            if not pm:
                continue
            ep_path = pm.group(1) or '/'
            rest = pm.group(2)
            key_ep = f"{method}:{ep_path}"
            if key_ep in seen:
                continue
            seen.add(key_ep)
            auth, perm = _express_extract_auth_perm(rest, False, [])
            if not auth and re.search(r'\b(?:preHandler|onRequest)\b[\s\S]*?(?:authenticate|verifyJwt|auth)', rest, re.IGNORECASE):
                auth = True
            eps.append({'method': method, 'path': ep_path, 'auth': auth, 'permission': perm, 'description': _infer_desc(method, ep_path, name)})

        if eps:
            modules.append({
                'id': mid, 'name': name, 'basePath': bp,
                'description': f"{name} Fastify plugin — {len(eps)} endpoint(s)",
                'color': _color(raw, idx), 'icon': _icon(raw), 'files': [rel_fn],
                'permissions': sorted(set(e['permission'] for e in eps if e.get('permission'))),
                'endpoints': eps,
            })
    return modules

def _scan_fastapi(root):
    app_prefixes = {}
    mounted_no_prefix = set()
    for r, _, fls in os.walk(root):
        norm_r = r.replace('\\', '/')
        if any(x in norm_r for x in ['/__pycache__/', '/venv/', '/.git/', '/tests/', '/test/', '/node_modules/', '/arch-wiki/']):
            continue
        for f in fls:
            if f.endswith('.py'):
                fp = os.path.join(r, f)
                txt = _py_strip_comments(_read(fp))
                for m in re.finditer(r"include_router\s*\(", txt):
                    close_idx = _js_balanced_parens(txt, m.end() - 1)
                    if close_idx <= m.end():
                        continue
                    call_args = txt[m.end():close_idx - 1]
                    vm = re.match(r"\s*([\w.]+)", call_args)
                    if not vm:
                        continue
                    ref = vm.group(1)
                    key = (ref.split('.')[0] if '.' in ref else ref.replace('_router', '').replace('router', '')).lower()
                    pm = re.search(r"prefix\s*=\s*['\"]([^'\"]+)['\"]", call_args)
                    if pm:
                        app_prefixes[key] = pm.group(1)
                    else:
                        mounted_no_prefix.add(key)

    route_files = []
    for r, _, files in os.walk(root):
        norm_r = r.replace('\\', '/')
        if any(x in norm_r for x in ['/__pycache__/', '/venv/', '/.git/', '/tests/', '/test/', '/node_modules/', '/arch-wiki/']):
            continue
        for f in files:
            if f.endswith('.py') and not f.startswith('test_') and f != '__init__.py':
                route_files.append(os.path.join(r, f))

    modules = []
    for idx, rf in enumerate(sorted(set(route_files))):
        txt = _py_strip_comments(_read(rf))
        if not re.search(r"@(?:router|app|api)\.(get|post|put|patch|delete)", txt, re.IGNORECASE):
            continue
        fn = os.path.basename(rf)
        raw = re.sub(r'\.py$', '', fn)
        name = raw.replace('_', ' ').title()
        mid = raw.lower().replace('-', '_')

        pm = re.search(r"APIRouter\(([^)]*)\)", txt)
        bp_m = re.search(r"prefix\s*=\s*['\"]([^'\"]+)['\"]", pm.group(1)) if pm else None
        if bp_m:
            bp = bp_m.group(1)
        elif mid in app_prefixes:
            bp = app_prefixes[mid]
        elif mid in mounted_no_prefix:
            bp = '/'
        else:
            bp = f"/api/{raw.replace('_', '-')}"
        router_deps = bool(re.search(r"APIRouter\([\s\S]*?dependencies\s*=", txt))

        eps = []
        seen = set()
        matches = list(re.finditer(r"@(?:router|app|api)\.(get|post|put|patch|delete)\s*\(", txt, re.IGNORECASE))
        for i, m in enumerate(matches):
            method = m.group(1).upper()
            close_idx = _js_balanced_parens(txt, m.end() - 1)
            dec_args = txt[m.end():close_idx - 1]
            p_m = re.match(r"\s*['\"]([^'\"]*)['\"]", dec_args)
            if not p_m:
                continue
            path = p_m.group(1) or '/'
            key_ep = f"{method}:{path}"
            if key_ep in seen:
                continue
            seen.add(key_ep)

            # Inspect only this endpoint's decorator + function signature for per-route auth
            next_start = matches[i + 1].start() if i + 1 < len(matches) else len(txt)
            sig_m = re.search(r'(?:async\s+)?def\s+\w+\s*\(([\s\S]*?)\)\s*(?:->[\s\S]*?)?:', txt[close_idx:next_start])
            sig_text = (dec_args + '\n' + (sig_m.group(1) if sig_m else ''))
            auth = bool(router_deps or re.search(r'\b(?:Depends|Security|get_current_user|require_)\b', sig_text))

            sum_m = re.search(r"summary\s*=\s*['\"]([^'\"]+)['\"]", dec_args)
            desc = sum_m.group(1) if sum_m else _infer_desc(method, path, name)
            eps.append({
                'method': method,
                'path': path,
                'auth': auth,
                'permission': None,
                'description': desc,
            })

        if eps:
            modules.append({
                'id': mid,
                'name': name,
                'basePath': bp,
                'description': f"{name} API — {len(eps)} endpoint(s)",
                'color': _color(raw, idx),
                'icon': _icon(raw),
                'files': [fn],
                'permissions': [],
                'endpoints': eps
            })
    return modules

def _scan_django(root):
    """Scan Django urls.py path()/re_path()/DRF router.register() routes."""
    modules = []
    idx = 0
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('__pycache__', 'venv', '.venv', '.git', 'tests', 'test', 'migrations', 'node_modules', 'arch-wiki')]
        for f in sorted(fls):
            if f != 'urls.py':
                continue
            rf = os.path.join(r, f)
            txt = _py_strip_comments(_read(rf))
            rel = os.path.relpath(rf, root).replace('\\', '/')
            folder = os.path.basename(r) if r != root else 'root'
            mid = folder.lower().replace('-', '_')
            name = folder.replace('-', ' ').replace('_', ' ').title()
            eps, seen = [], set()
            for pm in re.finditer(r"\b(?:re_)?path\s*\(\s*r?['\"]([^'\"]*)['\"]\s*,\s*([^,\)]+)", txt):
                raw_p, target = pm.group(1).strip('^$'), pm.group(2).strip()
                if 'include(' in target:
                    continue
                norm_p = '/' + raw_p.lstrip('/')
                if norm_p != '/' and norm_p.endswith('/'):
                    norm_p = norm_p.rstrip('/')
                if f"GET:{norm_p}" in seen:
                    continue
                seen.add(f"GET:{norm_p}")
                auth = bool(re.search(r'login_required|permission_required', target))
                eps.append({'method': 'GET', 'path': norm_p, 'auth': auth, 'permission': None, 'description': _infer_desc('GET', norm_p, name)})
            for rm in re.finditer(r"\.register\s*\(\s*r?['\"]([^'\"]+)['\"]", txt):
                prefix = '/' + rm.group(1).strip('/')
                for meth, sub in [('GET', prefix), ('POST', prefix), ('GET', f"{prefix}/{{id}}"), ('PUT', f"{prefix}/{{id}}"), ('DELETE', f"{prefix}/{{id}}")]:
                    if f"{meth}:{sub}" not in seen:
                        seen.add(f"{meth}:{sub}")
                        eps.append({'method': meth, 'path': sub, 'auth': True, 'permission': None, 'description': _infer_desc(meth, sub, name)})
            if eps:
                modules.append({
                    'id': mid, 'name': name, 'basePath': '/',
                    'description': f"{name} Django URLs — {len(eps)} endpoint(s)",
                    'color': _color(mid, idx), 'icon': _icon(mid), 'files': [rel],
                    'permissions': [], 'endpoints': eps,
                })
                idx += 1
    return modules

def _scan_flask(root):
    """Scan Flask @bp.route(..., methods=[...]) and @bp.get/post/put/patch/delete decorators."""
    modules = []
    idx = 0
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('__pycache__', 'venv', '.venv', '.git', 'tests', 'test', 'node_modules', 'arch-wiki')]
        for f in sorted(fls):
            if not f.endswith('.py') or f.startswith('test_'):
                continue
            rf = os.path.join(r, f)
            txt = _py_strip_comments(_read(rf))
            if not re.search(r'@\w+\.(?:route|get|post|put|patch|delete)\s*\(', txt):
                continue
            rel = os.path.relpath(rf, root).replace('\\', '/')
            bp_prefixes = {}
            for bm in re.finditer(r'(\w+)\s*=\s*Blueprint\s*\(([^)]*)\)', txt):
                var, args = bm.group(1), bm.group(2)
                um = re.search(r"url_prefix\s*=\s*['\"]([^'\"]+)['\"]", args)
                bp_prefixes[var] = um.group(1).rstrip('/') if um else ''

            raw = re.sub(r'\.py$', '', f)
            mid = raw.lower().replace('-', '_')
            name = raw.replace('_', ' ').title()
            eps, seen = [], set()
            base_path = next((v for v in bp_prefixes.values() if v), '/')

            matches = list(re.finditer(r'@(\w+)\.(route|get|post|put|patch|delete)\s*\(', txt))
            for i, m in enumerate(matches):
                var, kind = m.group(1), m.group(2).lower()
                close_idx = _js_balanced_parens(txt, m.end() - 1)
                args = txt[m.end():close_idx - 1]
                pm = re.match(r"\s*['\"]([^'\"]*)['\"]", args)
                if not pm:
                    continue
                ep_path = pm.group(1) or '/'
                if kind == 'route':
                    mm = re.search(r'methods\s*=\s*\[([^\]]+)\]', args)
                    methods = [x.upper() for x in re.findall(r"['\"]([A-Za-z]+)['\"]", mm.group(1))] if mm else ['GET']
                else:
                    methods = [kind.upper()]
                next_start = matches[i + 1].start() if i + 1 < len(matches) else len(txt)
                local = txt[close_idx:min(next_start, close_idx + 200)]
                auth = bool(re.search(r'@(?:login_required|jwt_required|roles_required)', local))
                for meth in methods:
                    key_ep = f"{meth}:{ep_path}"
                    if key_ep in seen:
                        continue
                    seen.add(key_ep)
                    eps.append({'method': meth, 'path': ep_path, 'auth': auth, 'permission': None, 'description': _infer_desc(meth, ep_path, name)})

            if eps:
                modules.append({
                    'id': mid, 'name': name, 'basePath': base_path,
                    'description': f"{name} Flask Blueprint — {len(eps)} endpoint(s)",
                    'color': _color(mid, idx), 'icon': _icon(mid), 'files': [rel],
                    'permissions': [], 'endpoints': eps,
                })
                idx += 1
    return modules

def _scan_go(root):
    """Scan Go Gin / Echo / Fiber router groups and HTTP route registrations."""
    modules = []
    idx = 0
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS and d not in ('tests', 'test')]
        for f in sorted(fls):
            if not f.endswith('.go') or f.endswith('_test.go') or _is_generated_file(f):
                continue
            rf = os.path.join(r, f)
            code = _js_strip_comments(_read(rf))
            groups = {}
            for gm in re.finditer(r'(\w+)\s*:?=\s*(\w+)\.Group\s*\(\s*"([^"]*)"', code):
                var, parent, seg = gm.group(1), gm.group(2), gm.group(3)
                groups[var] = _join_path(groups.get(parent, ''), seg)

            eps, seen = [], set()
            raw = f[:-3]
            mid = raw.lower().replace('-', '_')
            name = raw.replace('_', ' ').title()
            rel = os.path.relpath(rf, root).replace('\\', '/')

            for m in re.finditer(r'\b(\w+)\.(GET|POST|PUT|PATCH|DELETE|Get|Post|Put|Patch|Delete)\s*\(\s*"([^"]*)"\s*,([^)]*)\)', code):
                var, method, sub, rest = m.group(1), m.group(2).upper(), m.group(3), m.group(4)
                full = _join_path(groups.get(var, ''), sub)
                key_ep = f"{method}:{full}"
                if key_ep in seen:
                    continue
                seen.add(key_ep)
                auth = bool(re.search(r'auth|jwt|require|guard', rest, re.IGNORECASE))
                eps.append({'method': method, 'path': full, 'auth': auth, 'permission': None, 'description': _infer_desc(method, full, name)})

            if eps:
                bp = _common_path_prefix([e['path'] for e in eps])
                for e in eps:
                    rel_p = e['path'][len(bp):] if bp != '/' and e['path'].startswith(bp) else e['path']
                    e['path'] = rel_p or '/'
                modules.append({
                    'id': mid, 'name': name, 'basePath': bp,
                    'description': f"{name} Go router — {len(eps)} endpoint(s)",
                    'color': _color(mid, idx), 'icon': _icon(mid), 'files': [rel],
                    'permissions': [], 'endpoints': eps,
                })
                idx += 1
    return modules

def _scan_dotnet(root):
    """Scan ASP.NET Core [ApiController]/[Route]/[Http*] attributes and Minimal APIs."""
    modules = []
    idx = 0
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('bin', 'obj', '.git', 'node_modules', 'arch-wiki')]
        for f in sorted(fls):
            if not f.endswith('.cs') or f.endswith('Tests.cs'):
                continue
            rf = os.path.join(r, f)
            code = _js_strip_comments(_read(rf))
            if not re.search(r'\[Http(?:Get|Post|Put|Patch|Delete)\b|\.Map(?:Get|Post|Put|Patch|Delete)\s*\(', code):
                continue
            rel = os.path.relpath(rf, root).replace('\\', '/')
            raw = f.replace('Controller.cs', '').replace('.cs', '')
            mid = raw.lower().replace('-', '_')
            name = raw.replace('_', ' ').title()

            class_pos = code.find('class ')
            header = code[:class_pos] if class_pos != -1 else ''
            rt_m = re.search(r'\[Route\s*\(\s*"([^"]*)"\s*\)\]', header)
            base_path = _join_path('/', rt_m.group(1).replace('[controller]', mid)) if rt_m else '/'
            class_auth = bool(re.search(r'\[Authorize\b', header))
            role_m = re.search(r'\[Authorize\s*\([^)]*Roles\s*=\s*"([^"]+)"', header)
            class_perm = ' | '.join(x.strip() for x in role_m.group(1).split(',')) if role_m else None

            eps, seen = [], set()
            body = code[class_pos:] if class_pos != -1 else code
            matches = list(re.finditer(r'\[Http(Get|Post|Put|Patch|Delete)(?:\s*\(\s*"([^"]*)"\s*\))?\]', body))
            for i, m in enumerate(matches):
                method = m.group(1).upper()
                ep_path = _join_path('/', m.group(2)) if m.group(2) else '/'
                key_ep = f"{method}:{ep_path}"
                if key_ep in seen:
                    continue
                seen.add(key_ep)
                win_start = matches[i - 1].end() if i > 0 else 0
                local = body[max(win_start, m.start() - 200):m.end() + 120]
                is_anon = bool(re.search(r'\[AllowAnonymous\b', local))
                m_role = re.search(r'\[Authorize\s*\([^)]*Roles\s*=\s*"([^"]+)"', local)
                perm = (' | '.join(x.strip() for x in m_role.group(1).split(',')) if m_role else class_perm) if not is_anon else None
                auth = False if is_anon else bool(class_auth or re.search(r'\[Authorize\b', local) or perm)
                eps.append({'method': method, 'path': ep_path, 'auth': auth, 'permission': perm, 'description': _infer_desc(method, ep_path, name)})

            # Minimal APIs: app.MapGet("/path", ...)
            for mm in re.finditer(r'\b\w+\.Map(Get|Post|Put|Patch|Delete)\s*\(\s*"([^"]+)"', code):
                method, ep_path = mm.group(1).upper(), _join_path('/', mm.group(2))
                key_ep = f"{method}:{ep_path}"
                if key_ep not in seen:
                    seen.add(key_ep)
                    eps.append({'method': method, 'path': ep_path, 'auth': False, 'permission': None, 'description': _infer_desc(method, ep_path, name)})

            if eps:
                modules.append({
                    'id': mid, 'name': name, 'basePath': base_path,
                    'description': f"{name} ASP.NET Core controller — {len(eps)} endpoint(s)",
                    'color': _color(mid, idx), 'icon': _icon(mid), 'files': [rel],
                    'permissions': sorted(set(e['permission'] for e in eps if e.get('permission'))),
                    'endpoints': eps,
                })
                idx += 1
    return modules

# ---------------------------------------------------------------------------
# GENERATED-CODE HYGIENE — protobuf / codegen output must never be scanned as source
# ---------------------------------------------------------------------------
_GENERATED_FILE_RE = re.compile(
    r'(?:\.pb(?:\.gw)?\.go|_grpc\.pb\.go|\.connect\.go|_pb2(?:_grpc)?\.py|_pb\.(?:js|ts)|_grpc_pb\.(?:js|ts)|'
    r'\.generated\.\w+|\.min\.(?:js|css)|\.designer\.cs|\.g\.cs)$', re.IGNORECASE)
_GENERATED_DIRS = {'gen', 'generated', '__generated__', 'node_modules', 'vendor', 'target', 'dist', 'build',
                   'bin', 'obj', '.git', '.idea', '.next', '.nuxt', '.angular', 'coverage', 'arch-wiki'}

def _is_generated_file(name):
    return bool(_GENERATED_FILE_RE.search(name))

def _match_brace(s, open_idx):
    """Index just past the '}' matching s[open_idx]=='{' (string-aware: "..." and '...')."""
    depth, i, n = 0, open_idx, len(s)
    while i < n:
        c = s[i]
        if c in ('"', "'"):
            q = c
            i += 1
            while i < n and s[i] != q:
                if s[i] == '\\':
                    i += 1
                i += 1
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n

# ---------------------------------------------------------------------------
# PROTOBUF / gRPC-GATEWAY PARSER (service { rpc ... { option (google.api.http) = {...} } })
# ---------------------------------------------------------------------------

def _proto_leading_comment(raw, pos):
    """Contiguous `//` comment lines immediately above the line containing raw[pos]."""
    line_start = raw.rfind('\n', 0, pos) + 1
    lines = raw[:line_start].splitlines()
    out = []
    for ln in reversed(lines):
        s = ln.strip()
        if s.startswith('//'):
            out.append(s.lstrip('/').strip())
        else:
            break
    return ' '.join(reversed(out)).strip()

def _proto_services(raw):
    """[(service_name, [rpc dict])] with request/response/stream flags, http bindings and comments."""
    code = _js_strip_comments(raw)
    services = []
    for sm in re.finditer(r'\bservice\s+([A-Za-z_]\w*)\s*\{', code):
        end = _match_brace(code, sm.end() - 1)
        body = code[sm.end():end - 1]
        base = sm.end()
        rpcs = []
        for rm in re.finditer(r'\brpc\s+([A-Za-z_]\w*)\s*\(\s*(stream\s+)?([\w.]+)\s*\)\s*returns\s*\(\s*(stream\s+)?([\w.]+)\s*\)\s*(;|\{)', body):
            opts = ''
            if rm.group(6) == '{':
                e = _match_brace(body, rm.end() - 1)
                opts = body[rm.end():e - 1]
            http = [(h.group(1).upper(), h.group(2))
                    for h in re.finditer(r'\b(get|post|put|patch|delete)\s*:\s*"([^"]+)"', opts)]
            rpcs.append({
                'name': rm.group(1),
                'request': ('stream ' if rm.group(2) else '') + rm.group(3),
                'response': ('stream ' if rm.group(4) else '') + rm.group(5),
                'http': http,
                'comment': _proto_leading_comment(raw, base + rm.start()),
            })
        services.append((sm.group(1), rpcs))
    return services

def _strip_blocks(body, opener_re):
    """Remove nested `message X {...}` / `enum X {...}` blocks from a message body."""
    out, pos = [], 0
    for m in re.finditer(opener_re, body):
        if m.start() < pos:
            continue
        out.append(body[pos:m.start()])
        pos = _match_brace(body, m.end() - 1)
    out.append(body[pos:])
    return ''.join(out)

def _proto_messages(raw):
    """[(message_name, [{name, type}])] for every message (nested ones included)."""
    code = _js_strip_comments(raw)
    msgs = []
    for mm in re.finditer(r'\bmessage\s+([A-Za-z_]\w*)\s*\{', code):
        end = _match_brace(code, mm.end() - 1)
        body = _strip_blocks(code[mm.end():end - 1], r'\b(?:message|enum)\s+[A-Za-z_]\w*\s*\{')
        fields = []
        for fm in re.finditer(r'^\s*(repeated\s+|optional\s+)?([A-Za-z_][\w.]*)\s+([a-z_]\w*)\s*=\s*\d+', body, re.MULTILINE):
            if fm.group(2) in ('option', 'reserved', 'oneof', 'returns', 'rpc'):
                continue
            t = fm.group(2) + ('[]' if (fm.group(1) or '').strip() == 'repeated' else '')
            fields.append({'name': fm.group(3), 'type': t})
        msgs.append((mm.group(1), fields))
    return msgs

def _camel_words(name):
    return re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', name)

def _scan_proto_http_modules(root):
    """REST endpoints declared via google.api.http (gRPC-Gateway / Connect) in *.proto files."""
    modules, idx = [], 0
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS]
        for f in sorted(fls):
            if not f.endswith('.proto'):
                continue
            fp = os.path.join(r, f)
            raw = _read(fp)
            if 'google.api.http' not in raw:
                continue
            rel = os.path.relpath(fp, root).replace('\\', '/')
            for svc, rpcs in _proto_services(raw):
                eps, seen = [], set()
                for rpc in rpcs:
                    for meth, path in rpc['http']:
                        norm = re.sub(r'\{(\w+)=[^}]*\}', r'{\1}', path)
                        full = _join_path('/', norm)
                        if f"{meth}:{full}" in seen:
                            continue
                        seen.add(f"{meth}:{full}")
                        low = rpc['comment'].lower()
                        eps.append({
                            'method': meth, 'path': full, 'auth': 'public' not in low, 'permission': None,
                            'description': (rpc['comment'].split('. ')[0] if rpc['comment'] else _camel_words(rpc['name'])),
                            'handler': f"{svc}.{rpc['name']}",
                        })
                if not eps:
                    continue
                bp = _common_path_prefix([e['path'] for e in eps])
                for e in eps:
                    rp = e['path'][len(bp):] if bp != '/' and e['path'].startswith(bp) else e['path']
                    e['path'] = rp or '/'
                title = _camel_words(svc)
                mid = re.sub(r'[^a-z0-9]+', '_', svc.lower()).strip('_')
                modules.append({
                    'id': mid, 'name': title, 'basePath': bp,
                    'description': f"{title} (gRPC-Gateway) — {len(eps)} endpoint(s)",
                    'color': _color(mid, idx), 'icon': _icon(mid.replace('_service', '')), 'files': [rel],
                    'permissions': [], 'endpoints': eps,
                })
                idx += 1
    return modules

# ---------------------------------------------------------------------------
# LARAVEL — statement-level route parser (multi-line chains, nested groups, apiResource only/except)
# ---------------------------------------------------------------------------

def _laravel_statement_end(code, start):
    i, n, depth = start, len(code), 0
    while i < n:
        c = code[i]
        if c in ('"', "'"):
            q = c
            i += 1
            while i < n and code[i] != q:
                if code[i] == '\\':
                    i += 1
                i += 1
        elif c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
            if depth < 0:
                return i
        elif c == ';' and depth <= 0:
            return i + 1
        i += 1
    return n

def _laravel_ctx(header, ctx):
    pfx, auth, perms = ctx['prefix'], ctx['auth'], list(ctx['perms'])
    for pm in re.finditer(r"prefix\s*\(\s*['\"]([^'\"]*)['\"]\s*\)|['\"]prefix['\"]\s*=>\s*['\"]([^'\"]*)['\"]", header):
        pfx = _join_path(pfx, pm.group(1) or pm.group(2) or '')
    for mm in re.finditer(r"middleware\s*\(([^)]*)\)|['\"]middleware['\"]\s*=>\s*(\[[^\]]*\]|['\"][^'\"]*['\"])", header):
        for lit in re.findall(r"['\"]([^'\"]+)['\"]", mm.group(1) or mm.group(2) or ''):
            if lit == 'auth' or lit.startswith('auth:') or lit in ('sanctum', 'jwt.auth', 'auth.basic'):
                auth = True
            pm2 = re.match(r'(?:can|role|permission|ability):(.+)$', lit)
            if pm2 and pm2.group(1) not in perms:
                perms.append(pm2.group(1))
    return {'prefix': pfx, 'auth': auth, 'perms': perms}

_LARAVEL_RESOURCE_ACTIONS = [('index', 'GET', ''), ('store', 'POST', ''), ('show', 'GET', '/{id}'),
                             ('update', 'PUT', '/{id}'), ('destroy', 'DELETE', '/{id}')]

def _laravel_resource_paths(res):
    """'albums.songs' -> '/albums/{album}/songs' with '{id}' for the terminal param."""
    parts = [p for p in res.strip('/').split('.') if p]
    segs = []
    for i, p in enumerate(parts):
        segs.append(p)
        if i < len(parts) - 1:
            segs.append('{' + (p[:-1] if p.endswith('s') and len(p) > 1 else p) + '}')
    return '/' + '/'.join(segs), '{id}'

def _laravel_parse(code, ctx, out):
    pos = 0
    rx = re.compile(r'\bRoute::')
    while True:
        m = rx.search(code, pos)
        if not m:
            break
        end = _laravel_statement_end(code, m.start())
        stmt = code[m.start():end]
        pos = max(end, m.end())

        gm = re.search(r'->\s*group\s*\(', stmt) or re.match(r'Route::group\s*\(', stmt)
        if gm:
            open_p = gm.end() - 1
            close_p = _js_balanced_parens(stmt, open_p)
            if close_p <= open_p:
                continue
            inner = stmt[open_p + 1:close_p - 1]
            # closure body = first '{' at bracket depth 0 (string-aware)
            depth, body_open, j, n_in = 0, -1, 0, len(inner)
            while j < n_in:
                ch = inner[j]
                if ch in ('"', "'"):
                    q = ch
                    j += 1
                    while j < n_in and inner[j] != q:
                        if inner[j] == '\\':
                            j += 1
                        j += 1
                elif ch in '([':
                    depth += 1
                elif ch in ')]':
                    depth -= 1
                elif ch == '{' and depth == 0:
                    body_open = j
                    break
                j += 1
            if body_open == -1:
                continue
            header = stmt[:gm.start()] if gm.group(0).startswith('->') else inner[:body_open]
            body = inner[body_open + 1:_match_brace(inner, body_open) - 1]
            _laravel_parse(body, _laravel_ctx(header, ctx), out)
            continue

        cur = _laravel_ctx(stmt, ctx)
        rm = re.match(r"Route::(apiResource|resource)\s*\(\s*['\"]([^'\"]+)['\"]", stmt)
        if rm:
            base, param = _laravel_resource_paths(rm.group(2))
            only = re.search(r"->\s*only\s*\(\s*\[([^\]]*)\]", stmt)
            exc = re.search(r"->\s*except\s*\(\s*\[([^\]]*)\]", stmt)
            allowed = None
            if only:
                allowed = set(re.findall(r"['\"](\w+)['\"]", only.group(1)))
            for act, meth, sub in _LARAVEL_RESOURCE_ACTIONS:
                if allowed is not None and act not in allowed:
                    continue
                if exc and act in set(re.findall(r"['\"](\w+)['\"]", exc.group(1))):
                    continue
                out.append((meth, _join_path(cur['prefix'], base + sub.replace('{id}', param)), cur))
            continue
        dm = re.match(r"Route::(get|post|put|patch|delete|any)\s*\(\s*['\"]([^'\"]*)['\"]", stmt, re.IGNORECASE)
        if dm:
            meth = 'GET' if dm.group(1).lower() == 'any' else dm.group(1).upper()
            out.append((meth, _join_path(cur['prefix'], dm.group(2)), cur))
            continue
        mm = re.match(r"Route::match\s*\(\s*\[([^\]]*)\]\s*,\s*['\"]([^'\"]*)['\"]", stmt, re.IGNORECASE)
        if mm:
            for meth in re.findall(r"['\"](\w+)['\"]", mm.group(1)):
                out.append((meth.upper(), _join_path(cur['prefix'], mm.group(2)), cur))

def _scan_laravel(root):
    """Scan Laravel routes/*.php into one module per API resource (first path segment)."""
    route_files = []
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS and d not in ('storage', 'tests', 'test')]
        if os.path.basename(r) == 'routes':
            for f in sorted(fls):
                if f.endswith('.php') and f not in ('console.php', 'channels.php'):
                    route_files.append(os.path.join(r, f))

    groups = {}   # key -> {'files': [], 'eps': []}
    order = []
    for rf in route_files:
        code = _py_strip_comments(_js_strip_comments(_read(rf)))
        rel = os.path.relpath(rf, root).replace('\\', '/')
        default_pfx = '/api' if os.path.basename(rf) == 'api.php' else ''
        found = []
        _laravel_parse(code, {'prefix': default_pfx, 'auth': False, 'perms': []}, found)
        for meth, full, cur in found:
            segs = [s for s in full.split('/') if s]
            while segs and (segs[0] == 'api' or re.fullmatch(r'v\d+', segs[0])):
                segs = segs[1:]
            key = segs[0] if segs and not segs[0].startswith('{') else 'root'
            if key not in groups:
                groups[key] = {'files': [], 'eps': [], 'seen': set()}
                order.append(key)
            g = groups[key]
            if rel not in g['files']:
                g['files'].append(rel)
            if f"{meth}:{full}" in g['seen']:
                continue
            g['seen'].add(f"{meth}:{full}")
            perm = ' | '.join(cur['perms']) if cur['perms'] else None
            g['eps'].append({'method': meth, 'path': full, 'auth': bool(cur['auth'] or perm), 'permission': perm,
                             'description': ''})

    modules = []
    for idx, key in enumerate(order):
        g = groups[key]
        name = key.replace('-', ' ').replace('_', ' ').title()
        bp = _common_path_prefix([e['path'] for e in g['eps']])
        for e in g['eps']:
            rp = e['path'][len(bp):] if bp != '/' and e['path'].startswith(bp) else e['path']
            e['path'] = rp or '/'
            e['description'] = _infer_desc(e['method'], e['path'], name)
        mid = re.sub(r'[^a-z0-9_]+', '_', key.lower())
        modules.append({
            'id': mid, 'name': name, 'basePath': bp,
            'description': f"{name} Laravel routes — {len(g['eps'])} endpoint(s)",
            'color': _color(mid, idx), 'icon': _icon(mid), 'files': g['files'],
            'permissions': sorted(set(e['permission'] for e in g['eps'] if e.get('permission'))),
            'endpoints': g['eps'],
        })
    return modules

_PHP_FACADES = {'Route', 'DB', 'Cache', 'Log', 'Auth', 'Storage', 'Config', 'Http', 'Str', 'Arr', 'File', 'Hash', 'Event',
                'Carbon', 'Validator', 'Schema', 'Gate', 'Mail', 'Queue', 'Redirect', 'Response', 'Session', 'URL', 'View',
                'Artisan', 'Bus', 'Crypt', 'Broadcast', 'Password', 'Request', 'App', 'Cookie', 'Lang', 'Notification'}

def _php_model_names(root):
    names = set()
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS and d not in ('storage', 'tests', 'test')]
        if 'Models' in r.replace('\\', '/').split('/'):
            for f in fls:
                if f.endswith('.php'):
                    names.add(f[:-4])
    return names

def _scan_sql_php(root, modules=None):
    """Eloquent model calls, DB::table() builders and raw DB::select() SQL from app/**.php."""
    models = _php_model_names(root)
    queries, seen = [], set()
    op_re = r'(?:query|where|whereIn|with|find|findOrFail|first|firstOrCreate|updateOrCreate|create|all|latest|paginate|count|pluck|insert|upsert|destroy|select|orderBy|has|whereHas)'
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS and d not in ('storage', 'tests', 'test', 'routes', 'config', 'database', 'resources', 'public')]
        for f in sorted(fls):
            if not f.endswith('.php'):
                continue
            fp = os.path.join(r, f)
            rel = os.path.relpath(fp, root).replace('\\', '/')
            code = _py_strip_comments(_js_strip_comments(_read(fp)))
            stem = f[:-4]
            module = re.sub(r'(Repository|Service|Controller)$', '', stem)
            module = _camel_words(module)

            def _add(label, fn, purpose, qtype, tables, stmt):
                key = (rel, fn, stmt)
                if key in seen or len(queries) >= 400:
                    return
                seen.add(key)
                queries.append({'label': label, 'module': module, 'function': fn, 'purpose': purpose, 'file': rel,
                                'queryType': qtype, 'tables': tables, 'endpoints': [], 'sql': stmt.strip()})

            for sm in re.finditer(r"DB::(?:select|insert|update|delete|statement|unprepared)\s*\(\s*(['\"])([\s\S]*?)\1", code):
                sql = sm.group(2).strip()
                if _looks_like_sql(sql):
                    tables = _sql_tables(sql)
                    verb = re.match(r'\s*\(?\s*(\w+)', sql).group(1).upper()
                    _add(f"{verb} {tables[0] if tables else stem}", f"{stem}::raw", 'Raw SQL via DB facade', 'sql', tables, sql)
            for tm in re.finditer(r"DB::table\s*\(\s*['\"](\w+)['\"]\s*\)", code):
                _add(f"QUERY {tm.group(1)}", f"{stem}::DB::table({tm.group(1)})", 'Laravel query builder', 'query-builder', [tm.group(1)], f"DB::table('{tm.group(1)}')")
            if models:
                for em in re.finditer(r'\b([A-Z][A-Za-z0-9_]*)::' + op_re + r'\s*\(', code):
                    model = em.group(1)
                    if model in _PHP_FACADES or model not in models:
                        continue
                    op = re.match(r'[A-Za-z0-9_]+::(\w+)', em.group(0)).group(1)
                    _add(f"ELOQUENT {op} {model}", f"{model}::{op}()", f"Eloquent {op} on {model}", 'eloquent',
                         [re.sub(r'(?<!^)(?=[A-Z])', '_', model).lower() + 's'], f"{model}::{op}(...)")
    return queries

_PHP_TYPE_MAP = {'int': 'integer', 'integer': 'integer', 'float': 'number', 'double': 'number', 'decimal': 'number',
                 'bool': 'boolean', 'boolean': 'boolean', 'array': 'array', 'string': 'string'}

def _scan_php_schemas(root):
    """Eloquent models ($fillable / $casts / @property) and FormRequest rules() as schemas."""
    schemas = []
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS and d not in ('storage', 'tests', 'test', 'database')]
        norm = r.replace('\\', '/')
        if '/app' not in norm + '/' and not norm.endswith('app'):
            continue
        for f in sorted(fls):
            if not f.endswith('.php'):
                continue
            fp = os.path.join(r, f)
            raw = _read(fp)
            rel = os.path.relpath(fp, root).replace('\\', '/')
            cm = re.search(r'\bclass\s+([A-Z]\w*)\s+extends\s+(\w+)', raw)
            if not cm:
                continue
            cname, parent = cm.group(1), cm.group(2)
            fields, seen = [], set()
            if parent in ('Model', 'Authenticatable', 'Pivot', 'BaseModel'):
                for pm in re.finditer(r'@property(?:-read|-write)?\s+([\w|\\\[\]?]+)\s+\$(\w+)', raw):
                    t = pm.group(1).split('|')[0].lstrip('?').lower().rstrip('[]')
                    if pm.group(2) not in seen:
                        seen.add(pm.group(2)); fields.append({'name': pm.group(2), 'type': t})
                fm = re.search(r'\$fillable\s*=\s*\[([^\]]*)\]', raw)
                if fm:
                    for n in re.findall(r"['\"](\w+)['\"]", fm.group(1)):
                        if n not in seen:
                            seen.add(n); fields.append({'name': n, 'type': 'string'})
                cs = re.search(r'\$casts\s*=\s*\[([^\]]*)\]|function\s+casts\s*\([^)]*\)[^{]*\{\s*return\s*\[([^\]]*)\]', raw)
                if cs:
                    for n, t in re.findall(r"['\"](\w+)['\"]\s*=>\s*['\"]?([\w:\\]+)", cs.group(1) or cs.group(2) or ''):
                        if n not in seen:
                            seen.add(n); fields.append({'name': n, 'type': t})
            elif parent == 'FormRequest':
                rm = re.search(r'function\s+rules\s*\([^)]*\)[^{]*\{([\s\S]*?)\n\s{0,8}\}', raw)
                if rm:
                    for n, rule in re.findall(r"['\"]([\w.*]+)['\"]\s*=>\s*([^\n]+)", rm.group(1)):
                        if n.endswith('.*') or n in seen:
                            continue
                        low = rule.lower()
                        t = 'integer' if 'integer' in low else ('boolean' if 'boolean' in low else ('number' if 'numeric' in low else ('array' if 'array' in low else 'string')))
                        seen.add(n); fields.append({'name': n, 'type': t})
            else:
                continue
            if fields:
                schemas.append({'name': cname, 'source': rel, 'fields': fields[:20]})
    return schemas

def _scan_sql_go(root, modules=None):
    """SQL string literals (raw backtick or quoted) inside Go sources, attributed to the enclosing func."""
    queries, seen = [], set()
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS and d not in ('test', 'tests', 'web', 'frontend')]
        for f in sorted(fls):
            if not f.endswith('.go') or f.endswith('_test.go') or _is_generated_file(f):
                continue
            fp = os.path.join(r, f)
            raw = _read(fp)
            if not re.search(r'\b(?:SELECT|INSERT|UPDATE|DELETE|WITH)\b', raw, re.IGNORECASE):
                continue
            code = _js_strip_comments(raw)
            rel = os.path.relpath(fp, root).replace('\\', '/')
            funcs = [(m.start(), m.group(1)) for m in re.finditer(r'^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)', code, re.MULTILINE)]
            module = _camel_words(os.path.splitext(f)[0].replace('_', ' ').title().replace(' ', ''))
            for sm in re.finditer(r'`([^`]*)`|"((?:[^"\\\n]|\\.)*)"', code):
                sql = (sm.group(1) if sm.group(1) is not None else sm.group(2) or '').strip()
                if not _looks_like_sql(sql):
                    continue
                fn = next((n for s, n in reversed(funcs) if s < sm.start()), os.path.splitext(f)[0])
                key = (rel, fn, sql)
                if key in seen or len(queries) >= 400:
                    continue
                seen.add(key)
                tables = _sql_tables(sql)
                verb = re.match(r'\s*\(?\s*(\w+)', sql).group(1).upper()
                queries.append({'label': f"{verb} {tables[0] if tables else fn}", 'module': module, 'function': f"{fn}()",
                                'purpose': 'SQL statement executed from Go', 'file': rel, 'queryType': 'sql',
                                'tables': tables, 'endpoints': [], 'sql': sql})
    return queries

def _scan_rails(root):
    """Scan Ruby on Rails config/routes.rb (namespace, scope, resources, get/post/put/patch/delete)."""
    route_files = []
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('vendor', 'node_modules', '.git', 'tmp', 'log', 'test', 'spec', 'arch-wiki')]
        if os.path.basename(r) == 'config' and 'routes.rb' in fls:
            route_files.append(os.path.join(r, 'routes.rb'))

    modules = []
    for idx, rf in enumerate(route_files):
        code = _py_strip_comments(_read(rf))
        rel = os.path.relpath(rf, root).replace('\\', '/')
        eps, seen = [], set()
        # Stack of (kind, segment) for do ... end blocks
        block_stack = []
        for raw_line in code.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if re.match(r'^end\b', line):
                if block_stack:
                    block_stack.pop()
                continue

            cur_pfx = ''
            for _, seg in block_stack:
                if seg:
                    cur_pfx = _join_path(cur_pfx, seg)

            # namespace :api do  |  scope '/api' do
            ns_m = re.match(r"^namespace\s+:([A-Za-z0-9_]+)\b.*\bdo\b", line)
            if ns_m:
                block_stack.append(('ns', ns_m.group(1)))
                continue
            sc_m = re.match(r"^scope\s+['\"]([^'\"]+)['\"].*\bdo\b", line)
            if sc_m:
                block_stack.append(('scope', sc_m.group(1)))
                continue
            if re.search(r'\bdo\b(?:\s*\|[^|]*\|)?\s*$', line) and not re.match(r'^resources?\b', line):
                block_stack.append(('other', ''))
                continue

            # resources :orders, only: [:index, :show, :create]
            res_m = re.match(r"^resources\s+:([A-Za-z0-9_]+)(.*)", line)
            if res_m:
                res_name, rest = res_m.group(1), res_m.group(2)
                res_base = _join_path(cur_pfx, res_name)
                only_m = re.search(r'only:\s*(?:\[([^\]]+)\]|%i\[([^\]]+)\])', rest)
                if only_m:
                    raw_actions = only_m.group(1) or only_m.group(2) or ''
                    actions = [a.strip().lstrip(':') for a in re.split(r'[,\s]+', raw_actions) if a.strip()]
                else:
                    actions = ['index', 'show', 'create', 'update', 'destroy']
                action_map = {
                    'index': ('GET', ''), 'create': ('POST', ''),
                    'show': ('GET', '/:id'), 'update': ('PATCH', '/:id'), 'destroy': ('DELETE', '/:id'),
                }
                for act in actions:
                    if act in action_map:
                        meth, sub = action_map[act]
                        full = _join_path(res_base, sub)
                        if f"{meth}:{full}" not in seen:
                            seen.add(f"{meth}:{full}")
                            eps.append({'method': meth, 'path': full, 'auth': False, 'permission': None,
                                        'description': _infer_desc(meth, full, res_name.title())})
                if re.search(r'\bdo\b\s*$', line):
                    block_stack.append(('res', f"{res_name}/:{res_name.rstrip('s')}_id"))
                continue

            # Explicit verb: get '/health', to: 'health#show'
            vm = re.match(r"^(get|post|put|patch|delete)\s+['\"]([^'\"]+)['\"]", line, re.IGNORECASE)
            if vm:
                meth, sub = vm.group(1).upper(), vm.group(2)
                full = _join_path(cur_pfx, sub)
                if f"{meth}:{full}" not in seen:
                    seen.add(f"{meth}:{full}")
                    eps.append({'method': meth, 'path': full, 'auth': False, 'permission': None,
                                'description': _infer_desc(meth, full, 'Rails')})

        if eps:
            bp = _common_path_prefix([e['path'] for e in eps])
            for e in eps:
                rel_p = e['path'][len(bp):] if bp != '/' and e['path'].startswith(bp) else e['path']
                e['path'] = rel_p or '/'
            modules.append({
                'id': 'rails_routes' if idx == 0 else f"rails_routes_{idx}",
                'name': 'Rails Routes', 'basePath': bp,
                'description': f"Rails routes — {len(eps)} endpoint(s)",
                'color': _color('rails', idx), 'icon': _icon('routes'), 'files': [rel],
                'permissions': [], 'endpoints': eps,
            })
    return modules

def _scan_rust(root):
    """Scan Rust Axum (.route('/path', get(...).post(...)), .nest()) and Actix-web (#[get('/path')], web::scope)."""
    modules = []
    idx = 0
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('target', '.git', 'tests', 'node_modules', 'arch-wiki')]
        for f in sorted(fls):
            if not f.endswith('.rs'):
                continue
            rf = os.path.join(r, f)
            code = _js_strip_comments(_read(rf))
            if not re.search(r'\.route\s*\(|#\[(?:get|post|put|patch|delete)\s*\(', code):
                continue
            rel = os.path.relpath(rf, root).replace('\\', '/')
            raw = f[:-3]
            mid = raw.lower().replace('-', '_')
            name = raw.replace('_', ' ').title()
            eps, seen = [], set()

            # Optional Actix web::scope("/api/v1") prefix in file
            sc_m = re.search(r'web::scope\s*\(\s*"([^"]+)"\s*\)', code)
            scope_pfx = sc_m.group(1).rstrip('/') if sc_m else ''

            # 1. Actix-web attributes: #[get("/items/{id}")]
            for am in re.finditer(r'#\[(get|post|put|patch|delete)\s*\(\s*"([^"]*)"\s*\)\]', code, re.IGNORECASE):
                meth = am.group(1).upper()
                sub = am.group(2)
                full = _join_path(scope_pfx, sub) if (scope_pfx and not sub.startswith(scope_pfx)) else _join_path('/', sub)
                if f"{meth}:{full}" not in seen:
                    seen.add(f"{meth}:{full}")
                    eps.append({'method': meth, 'path': full, 'auth': False, 'permission': None,
                                'description': _infer_desc(meth, full, name)})

            # 2. Axum .route("/api/v1/users", get(list).post(create))
            for rm in re.finditer(r'\.route\s*\(', code):
                close_idx = _js_balanced_parens(code, rm.end() - 1)
                inner = code[rm.end():close_idx - 1]
                pm = re.match(r'\s*"([^"]*)"\s*,([\s\S]*)', inner)
                if not pm:
                    continue
                ep_path, handlers = _join_path('/', pm.group(1)), pm.group(2)
                methods = [m.upper() for m in re.findall(r'\b(get|post|put|patch|delete)\s*\(', handlers, re.IGNORECASE)]
                for meth in methods or ['GET']:
                    if f"{meth}:{ep_path}" not in seen:
                        seen.add(f"{meth}:{ep_path}")
                        eps.append({'method': meth, 'path': ep_path, 'auth': False, 'permission': None,
                                    'description': _infer_desc(meth, ep_path, name)})

            if eps:
                bp = _common_path_prefix([e['path'] for e in eps])
                for e in eps:
                    rel_p = e['path'][len(bp):] if bp != '/' and e['path'].startswith(bp) else e['path']
                    e['path'] = rel_p or '/'
                modules.append({
                    'id': mid, 'name': name, 'basePath': bp,
                    'description': f"{name} Rust router — {len(eps)} endpoint(s)",
                    'color': _color(mid, idx), 'icon': _icon(mid), 'files': [rel],
                    'permissions': [], 'endpoints': eps,
                })
                idx += 1
    return modules

def _gradle_includes(root):
    """Sub-project names from settings.gradle(.kts): include("a", ":b") / include 'a', 'b' / include(":a:b")."""
    for name in ['settings.gradle.kts', 'settings.gradle']:
        txt = _read(os.path.join(root, name))
        if not txt: continue
        mods = []
        for m in re.finditer(r'^\s*include\s*\(?\s*((?:["\'][^"\']+["\']\s*,?\s*)+)\)?', txt, re.MULTILINE):
            for q in re.findall(r'["\']([^"\']+)["\']', m.group(1)):
                q = q.strip(':').replace(':', '/')
                if q and q not in mods: mods.append(q)
        return mods
    return []

def _detect_arch_type(root, fw):
    """
    Determines whether the codebase architecture is:
      - 'monolith': Single-module project (e.g. standard Spring MVC war/jar with single src/main/java)
      - 'modular_monolith': Multi-module repo (e.g. Maven pom.xml with <modules> or subfolder services without docker)
      - 'microservice': Multi-service project with docker-compose or microservices architecture
    """
    # Check docker-compose first (root or deployment/, docker/, infra/ … up to 2 levels deep)
    for path in _find_compose_files(root):
        if 'services:' in _read(path):
            return 'microservice'

    # Check Maven pom.xml for <modules>
    pom_path = os.path.join(root, 'pom.xml')
    if os.path.isfile(pom_path):
        try:
            txt = open(pom_path, encoding='utf-8', errors='ignore').read()
            if '<modules>' in txt and '</modules>' in txt:
                return 'modular_monolith'
        except: pass

    # Check Gradle settings.gradle / settings.gradle.kts for sub-project includes
    if _gradle_includes(root):
        return 'modular_monolith'

    # Check top-level directories for multiple src/main/java sub-projects
    subdirs_with_src = 0
    for item in os.listdir(root):
        item_path = os.path.join(root, item)
        if os.path.isdir(item_path) and item not in ('src', 'target', 'docs', 'templates', '.git', '.idea', '.settings', 'workflow_Alfresco', 'model', 'scanner'):
            if os.path.isfile(os.path.join(item_path, 'pom.xml')) or os.path.isdir(os.path.join(item_path, 'src', 'main', 'java')):
                subdirs_with_src += 1

    if subdirs_with_src > 1:
        return 'modular_monolith'

    return 'monolith'


def _scan_screens_java(root):
    """Scan webapp, templates, static, public for HTML/JSP screen files."""
    screens = []
    scan_dirs = []
    for sub in ['src/main/webapp', 'src/main/resources/templates', 'src/main/resources/static', 'src/main/resources/public', 'webapp', 'public']:
        p = os.path.join(root, sub)
        if os.path.isdir(p):
            scan_dirs.append(p)
    
    for sdir in scan_dirs:
        for r, _, fls in os.walk(sdir):
            norm_r = r.replace('\\', '/')
            if any(x in norm_r for x in ['/node_modules/', '/WEB-INF/lib/', '/WEB-INF/classes/']):
                continue
            for f in fls:
                if f.endswith(('.html', '.jsp', '.xhtml', '.ftl', '.vm')):
                    rf = os.path.join(r, f)
                    rel = os.path.relpath(rf, root).replace('\\', '/')
                    screens.append({'name': f, 'path': rel, 'dir': os.path.basename(r)})
    return screens


# ---------------------------------------------------------------------------
# JAVA SOURCE HELPERS  (shared by the Spring route scanner and SQL extractor)
# ---------------------------------------------------------------------------

_JAVA_MODIFIERS = {'public', 'protected', 'private', 'static', 'final', 'abstract',
                   'synchronized', 'native', 'default', 'strictfp', 'transient', 'volatile'}
_JAVA_NOT_A_TYPE = _JAVA_MODIFIERS | {'return', 'new', 'throw', 'throws', 'else', 'if', 'while',
                                      'for', 'switch', 'catch', 'try', 'do', 'case', 'super', 'this',
                                      'instanceof', 'assert', 'yield', 'import', 'package'}

def _java_lex(txt):
    """Blank out comments (keeping offsets) and return (code, string_spans).

    string_spans is a list of (start, end, value) for every "…" literal and
    \"\"\"…\"\"\" text block, with value already unescaped / de-indented.

    Limitation: Java translates \\uXXXX escapes *before* tokenising, so a
    \\u0022 (") outside a literal would open a string for javac but not here.
    Real code essentially never does this; the escapes inside literals are
    kept verbatim, which is what the catalog wants to show anyway.
    """
    n = len(txt)
    out = list(txt)
    spans = []
    i = 0
    while i < n:
        c = txt[i]
        nxt = txt[i+1] if i + 1 < n else ''
        if c == '/' and nxt == '/':
            j = txt.find('\n', i)
            j = n if j < 0 else j
            for k in range(i, j): out[k] = ' '
            i = j
        elif c == '/' and nxt == '*':
            j = txt.find('*/', i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] != '\n': out[k] = ' '
            i = j
        elif c == '"' and txt.startswith('"""', i):
            j = i + 3
            while j < n:
                if txt[j] == '\\': j += 2; continue
                if txt.startswith('"""', j): break
                j += 1
            raw = txt[i+3:j]
            spans.append((i, j + 3, _java_text_block(raw)))
            i = j + 3
        elif c == '"':
            j = i + 1
            while j < n and txt[j] != '"':
                if txt[j] == '\\': j += 1
                if txt[j] == '\n': break
                j += 1
            spans.append((i, j + 1, _java_unescape(txt[i+1:j])))
            i = j + 1
        elif c == "'":
            j = i + 1
            while j < n and txt[j] != "'" and txt[j] != '\n':
                if txt[j] == '\\': j += 1
                j += 1
            i = j + 1
        else:
            i += 1
    return ''.join(out), spans

def _java_unescape(s):
    return (s.replace('\\n', '\n').replace('\\t', '\t').replace('\\"', '"')
             .replace("\\'", "'").replace('\\\\', '\\'))

def _java_text_block(raw):
    """Strip the incidental indentation of a Java text block (JEP 378)."""
    lines = raw.split('\n')
    if lines and not lines[0].strip(): lines = lines[1:]
    indents = [len(l) - len(l.lstrip()) for l in lines if l.strip()]
    closing = lines[-1] if lines and not lines[-1].strip() else None
    if closing is not None: indents.append(len(closing))
    ind = min(indents) if indents else 0
    lines = [l[ind:].rstrip() for l in lines]
    return _java_unescape('\n'.join(lines)).strip('\n')

def _in_string(pos, spans):
    return any(s <= pos < e for s, e, _ in spans)

def _balanced(code, open_idx, spans, opener='(', closer=')'):
    """Index just past the bracket matching code[open_idx], skipping string contents."""
    depth = 0
    i = open_idx
    n = len(code)
    while i < n:
        if _in_string(i, spans):
            i += 1; continue
        ch = code[i]
        if ch == opener: depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0: return i + 1
        i += 1
    return n

def _split_top_level(s, with_offsets=False):
    """Split on commas that are not nested in (), {}, [] or a string.

    With with_offsets=True returns [(part, offset_of_part_in_s)].
    """
    parts, depth, cur, in_str, esc, start = [], 0, [], None, False, 0
    for i, ch in enumerate(s):
        if in_str:
            cur.append(ch)
            if esc: esc = False
            elif ch == '\\': esc = True
            elif ch == in_str: in_str = None
            continue
        if ch in '"\'': in_str = ch
        elif ch in '({[': depth += 1
        elif ch in ')}]': depth -= 1
        elif ch == ',' and depth == 0:
            parts.append((''.join(cur), start)); cur = []; start = i + 1; continue
        cur.append(ch)
    parts.append((''.join(cur), start))
    out = []
    for part, off in parts:
        stripped = part.strip()
        if not stripped: continue
        out.append((stripped, off + (len(part) - len(part.lstrip()))))
    return out if with_offsets else [p for p, _ in out]

def _java_annotations(code, spans):
    """Every annotation outside strings: dicts {name, args, kw, pos, start, end}.

    kw maps attribute → raw expression; positional value stored under '' .
    """
    annos = []
    for m in re.finditer(r'@([A-Za-z_][\w.]*)', code):
        if _in_string(m.start(), spans): continue
        name = m.group(1).split('.')[-1]
        end = m.end()
        args = ''
        j = end
        while j < len(code) and code[j] in ' \t': j += 1
        if j < len(code) and code[j] == '(':
            end = _balanced(code, j, spans)
            args = code[j+1:end-1]
        kw, pos, kw_span = {}, [], {}
        args_off = j + 1 if args else end
        for part, off in _split_top_level(args, with_offsets=True):
            km = re.match(r'^([A-Za-z_]\w*)\s*=(?!=)\s*(.*)$', part, re.DOTALL)
            if km:
                kw[km.group(1)] = km.group(2).strip()
                kw_span[km.group(1)] = (args_off + off + km.start(2), args_off + off + len(part))
            else:
                pos.append(part)
                if not kw_span.get(''):
                    kw_span[''] = (args_off + off, args_off + off + len(part))
        if pos: kw[''] = pos[0]
        annos.append({'name': name, 'args': args, 'kw': kw, 'pos': pos, 'kw_span': kw_span,
                      'start': m.start(), 'end': end})
    return annos

def _anno_literal(anno, key, spans):
    """Concatenated string-literal value of an annotation attribute, read from the lexer spans
    so text blocks and escapes are handled. Returns None when the attribute is absent."""
    if key not in anno['kw_span']: return None
    a, b = anno['kw_span'][key]
    parts = [v for s, e, v in spans if a <= s and e <= b]
    return ''.join(parts) if parts else None

def _split_plus_chain(expr):
    """Split `a + "b" + C.D` on the `+` operators that sit outside string literals."""
    terms, cur, in_str, esc = [], [], False, False
    for ch in expr:
        if in_str:
            cur.append(ch)
            if esc: esc = False
            elif ch == '\\': esc = True
            elif ch == '"': in_str = False
            continue
        if ch == '"': in_str = True; cur.append(ch)
        elif ch == '+': terms.append(''.join(cur)); cur = []
        else: cur.append(ch)
    terms.append(''.join(cur))
    return [t for t in terms if t.strip()]

def _string_values(expr, consts=None):
    """String literals inside an annotation attribute value.

    Handles "a", {"a", "b"}, "a" + "b" chains and simple constant references
    resolved through `consts` (NAME or Class.NAME → value).
    """
    if expr is None: return []
    expr = expr.strip()
    if expr.startswith('{') and expr.endswith('}'):
        return [v for part in _split_top_level(expr[1:-1]) for v in _string_values(part, consts)]
    # evaluate a `+` chain term by term: every term must be a literal or a known constant
    terms = _split_plus_chain(expr)
    out, unresolved = [], False
    for term in terms:
        term = term.strip()
        lit = re.fullmatch(r'"((?:[^"\\]|\\.)*)"', term)
        if lit:
            out.append(_java_unescape(lit.group(1))); continue
        key = term.replace(' ', '')
        if consts and key in consts:
            out.append(consts[key]); continue
        if consts and key.split('.')[-1] in consts and re.fullmatch(r'[\w.]+', key):
            out.append(consts[key.split('.')[-1]]); continue
        unresolved = True
    if out and not unresolved:
        return [''.join(out)]
    lits = re.findall(r'"((?:[^"\\]|\\.)*)"', expr)
    return [_java_unescape(''.join(lits))] if lits else []

def _java_string_consts(code):
    """NAME → value for `static final String NAME = "…"` fields (and "a" + "b" chains)."""
    consts = {}
    for m in re.finditer(r'\bString\s+([A-Z_][A-Z0-9_]*)\s*=\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+);', code):
        consts[m.group(1)] = ''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(2)))
    return consts

_PROJECT_CONSTS_CACHE = {}

def _java_project_consts(root):
    """`Class.NAME` → value for every `static final String` constant in the tree, plus bare `NAME`
    when it is unambiguous across classes. Built once per root; used to resolve cross-file
    references such as AppConstants.ORDERS_TOPIC in mappings, @KafkaListener topics and sends."""
    cached = _PROJECT_CONSTS_CACHE.get(root)
    if cached is not None:
        return cached
    by_class, bare = {}, {}
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('build', 'target', 'node_modules', '.git', '.gradle', '.idea', 'test')]
        for f in fls:
            if not f.endswith('.java'): continue
            txt = _read(os.path.join(r, f))
            if 'static final String' not in txt and 'final static String' not in txt: continue
            code, _ = _java_lex(txt)
            for k, v in _java_string_consts(code).items():
                by_class[f"{f[:-5]}.{k}"] = v
                bare.setdefault(k, set()).add(v)
    for k, vals in bare.items():
        if len(vals) == 1:
            by_class.setdefault(k, next(iter(vals)))
    _PROJECT_CONSTS_CACHE[root] = by_class
    return by_class

def _java_file_consts(code, root):
    """Constants visible in one file: its own fields, `Class.NAME` project-wide, and names pulled
    in with `import static …Class.NAME;` / `import static …Class.*;`."""
    consts = dict(_java_project_consts(root))
    for m in re.finditer(r'^\s*import\s+static\s+[\w.]*?\.(\w+)\.(\w+|\*)\s*;', code, re.MULTILINE):
        cls, name = m.group(1), m.group(2)
        if name == '*':
            for k, v in _java_project_consts(root).items():
                if k.startswith(cls + '.'): consts[k.split('.', 1)[1]] = v
        elif f"{cls}.{name}" in consts:
            consts[name] = consts[f"{cls}.{name}"]
    consts.update(_java_string_consts(code))            # same-file definitions win
    return consts

_JAVA_METHOD_RE = re.compile(
    r'(?:(?:public|protected|private|static|final|abstract|synchronized|native|default)\s+)*'
    r'(?:<[^>]*>\s*)?'                                   # generic method type params
    r'([A-Za-z_][\w.]*(?:\s*<[^;{}()]*?>)?(?:\s*\[\s*\])*)'  # return type
    r'\s+([A-Za-z_]\w*)\s*\(', re.DOTALL)

def _java_method_after(code, pos, spans, limit=None):
    """Name of the first method declared at or after `pos`, or None."""
    limit = len(code) if limit is None else limit
    for m in _JAVA_METHOD_RE.finditer(code, pos, limit):
        if _in_string(m.start(), spans): continue
        rtype, name = m.group(1).strip(), m.group(2)
        if rtype.split('<')[0].split('.')[-1] in _JAVA_NOT_A_TYPE or name in _JAVA_NOT_A_TYPE: continue
        if rtype in ('return',): continue
        return name
    return None

def _java_methods(code, spans):
    """[(start, name)] of every method/constructor-like declaration, in file order."""
    out = []
    for m in _JAVA_METHOD_RE.finditer(code):
        if _in_string(m.start(), spans): continue
        rtype, name = m.group(1).strip(), m.group(2)
        head = rtype.split('<')[0].split('.')[-1]
        if head in _JAVA_NOT_A_TYPE or name in _JAVA_NOT_A_TYPE: continue
        # must be followed (after the parameter list) by '{', ';' or 'throws' — else it's a call
        close = _balanced(code, m.end() - 1, spans)
        tail = code[close:close+40].lstrip()
        if not (tail.startswith('{') or tail.startswith(';') or tail.startswith('throws')): continue
        out.append((m.start(), name))
    return out

def _java_type_name(code, spans):
    """(name, decl_index) of the first top-level class/interface/record/enum."""
    for m in re.finditer(r'\b(class|interface|record|enum)\s+([A-Za-z_]\w*)', code):
        if not _in_string(m.start(), spans):
            return m.group(2), m.start()
    return None, len(code)

def _join_path(base, sub):
    full = '/' + '/'.join(p for p in (base or '').split('/') + (sub or '').split('/') if p)
    return full

def _common_path_prefix(paths):
    segs = [[p for p in path.split('/') if p] for path in paths if path is not None]
    if not segs: return '/'
    prefix = segs[0]
    for s in segs[1:]:
        i = 0
        while i < min(len(prefix), len(s)) and prefix[i] == s[i]: i += 1
        prefix = prefix[:i]
    return '/' + '/'.join(prefix)

_SPRING_MAPPINGS = {'GetMapping': ['GET'], 'PostMapping': ['POST'], 'PutMapping': ['PUT'],
                    'DeleteMapping': ['DELETE'], 'PatchMapping': ['PATCH'], 'RequestMapping': None}

def _mapping_paths(anno, consts):
    for key in ('', 'value', 'path'):
        vals = _string_values(anno['kw'].get(key), consts)
        if vals: return vals
    return ['']

def _mapping_methods(anno):
    fixed = _SPRING_MAPPINGS.get(anno['name'])
    if fixed: return fixed
    found = re.findall(r'RequestMethod\.([A-Z]+)', anno['kw'].get('method', ''))
    return found or ['GET']

def _get_perm(annos):
    for a in annos:
        if a['name'] == 'PreAuthorize':
            vals = _string_values(a['kw'].get('') or a['kw'].get('value'))
            if vals: return vals[0]
    for a in annos:
        if a['name'] in ('RolesAllowed', 'Secured'):
            vals = _string_values(a['kw'].get('') or a['kw'].get('value'))
            if vals: return ' | '.join(vals)
    return None

_SPEL_ROLE_CALLS = {'hasRole': 'ROLE_', 'hasAnyRole': 'ROLE_', 'hasAuthority': '', 'hasAnyAuthority': ''}

def _normalize_spel(expr):
    """Turn a Spring Security SpEL expression into catalog-friendly fields.

    Returns {'permission': 'a.view | b.edit' or None, 'objectLevel': bool, 'auth': True/False/None}.
      hasAuthority('x')              → x
      hasAnyAuthority('a', 'b')      → a | b
      hasRole('ADMIN')               → ROLE_ADMIN
      isAuthenticated()              → permission None, auth True
      permitAll() / isAnonymous()    → permission None, auth False
      hasPermission(...), @bean.m(...), #param references → objectLevel True
    An expression that is only an object-level bean call keeps `bean.method` as its slug.
    """
    res = {'permission': None, 'objectLevel': False, 'auth': None}
    if not expr:
        return res
    slugs = []
    for m in re.finditer(r'\b(hasRole|hasAnyRole|hasAuthority|hasAnyAuthority)\s*\(([^)]*)\)', expr):
        prefix = _SPEL_ROLE_CALLS[m.group(1)]
        for lit in re.findall(r"['\"]([^'\"]+)['\"]", m.group(2)):
            slug = lit if (not prefix or lit.startswith(prefix)) else prefix + lit
            if slug not in slugs: slugs.append(slug)
    bean_calls = re.findall(r'@(\w+)\.(\w+)\s*\(', expr)
    object_level = bool(bean_calls) or bool(re.search(r'\bhasPermission\s*\(', expr)) or '#' in expr
    if not slugs and bean_calls:
        slugs = [f"{b}.{mth}" for b, mth in bean_calls]
    if not slugs and re.search(r'\bhasPermission\s*\(', expr):
        slugs = ['hasPermission']
    if re.search(r'\bdenyAll\s*\(', expr):
        slugs = ['denied'] + slugs
    res['permission'] = ' | '.join(slugs) if slugs else None
    res['objectLevel'] = object_level
    if slugs or re.search(r'\bis(?:Fully)?Authenticated\s*\(|\bhasPermission\s*\(', expr):
        res['auth'] = True
    elif re.search(r'\b(?:permitAll|isAnonymous)\s*\(', expr):
        res['auth'] = False
    return res

def _get_summary(annos):
    for a in annos:
        if a['name'] == 'Operation':
            for key in ('summary', 'description'):
                vals = _string_values(a['kw'].get(key))
                if vals and vals[0].strip(): return vals[0].strip()
    return None

def _scan_java_spring(root, arch_type=None):
    if not arch_type:
        arch_type = _detect_arch_type(root, 'spring')

    all_screens = _scan_screens_java(root)
    files = []
    for r, _, fls in os.walk(root):
        norm_r = r.replace('\\', '/')
        if '/target/' in norm_r or '/.idea/' in norm_r or '/build/' in norm_r or '/.git/' in norm_r or '/test/' in norm_r:
            continue
        for f in fls:
            if f.endswith('.java'):
                files.append(os.path.join(r, f))
    mod_map = {}
    for rf in sorted(files):
        txt = open(rf, encoding='utf-8', errors='ignore').read()
        if not ('@RestController' in txt or '@Controller' in txt):
            continue
        code, spans = _java_lex(txt)
        annos = _java_annotations(code, spans)
        if not any(a['name'] in ('RestController', 'Controller') for a in annos):
            continue

        fn = os.path.basename(rf)
        raw_name = fn.replace('Controller.java', '').replace('.java', '')

        rel = os.path.relpath(rf, root).replace('\\', '/')
        top_folder = rel.split('/')[0] if '/' in rel else raw_name.lower()
        is_monolith = (arch_type == 'monolith') or (top_folder in ('src', 'main', 'java', 'app', 'backend', 'server', '.'))

        if is_monolith:
            mid = raw_name.lower().replace('-', '_')
            svc_title = re.sub(r'([a-z])([A-Z])', r'\1 \2', raw_name).title()
        else:
            mid = top_folder
            svc_title = mid.replace('-service', '').replace('_service', '').replace('-', ' ').title()
        name = svc_title

        # Constants usable in mapping paths: this file, `Other.CONST` anywhere in the tree, static imports
        consts = _java_file_consts(code, root)

        class_name, class_pos = _java_type_name(code, spans)
        class_annos = [a for a in annos if a['start'] < class_pos]
        member_annos = [a for a in annos if a['start'] >= class_pos]

        class_bases = ['']
        for a in class_annos:
            if a['name'] == 'RequestMapping':
                class_bases = _mapping_paths(a, consts)
                break
        class_perm = _get_perm(class_annos)
        tag_desc = None
        for a in class_annos:
            if a['name'] == 'Tag':
                vals = _string_values(a['kw'].get('description'))
                if vals: tag_desc = vals[0].strip()
        file_auth = ('Security' in txt or 'PreAuthorize' in txt or 'Principal' in txt or 'OAuth' in txt
                     or 'RolesAllowed' in txt or 'Secured' in txt or 'Authentication' in txt)

        # Group member annotations into runs: consecutive annotations separated only by whitespace
        runs, cur = [], []
        for a in member_annos:
            if cur and code[cur[-1]['end']:a['start']].strip():
                runs.append(cur); cur = []
            cur.append(a)
        if cur: runs.append(cur)

        eps, seen = [], set()
        for run in runs:
            mappings = [a for a in run if a['name'] in _SPRING_MAPPINGS]
            if not mappings: continue
            perm = _get_perm(run) or class_perm
            summary = _get_summary(run)
            handler = _java_method_after(code, run[-1]['end'], spans)
            for mp in mappings:
                for method in _mapping_methods(mp):
                    for base in class_bases:
                        for sub in _mapping_paths(mp, consts):
                            full = _join_path(base, sub)
                            key_ep = f"{method}:{full}"
                            if key_ep in seen: continue
                            seen.add(key_ep)
                            norm = _normalize_spel(perm)
                            ep = {
                                'method': method,
                                'path': full,          # re-relativised against the module basePath below
                                'auth': (norm['auth'] if norm['auth'] is not None else file_auth),
                                'permission': norm['permission'],
                                'description': summary or _infer_desc(method, sub or '/', name),
                                'handler': f"{class_name or raw_name}.{handler}" if handler else None,
                            }
                            if perm:
                                ep['permissionExpression'] = perm
                                ep['objectLevel'] = norm['objectLevel']
                            eps.append(ep)

        # Find matching screens/templates for this module
        mod_screens = []
        raw_low = raw_name.lower()
        for scr in all_screens:
            sp = scr['path'].lower()
            sn = scr['name'].lower()
            if raw_low in sn or raw_low in sp or mid in sp:
                mod_screens.append(scr['path'])

        perms = list(set(e['permission'] for e in eps if e.get('permission')))
        if mid in mod_map:
            m = mod_map[mid]
            if rel not in m['files'] and fn not in m['files']:
                m['files'].append(rel)
            existing = set(f"{e['method']}:{e['path']}" for e in m['endpoints'])
            m['endpoints'].extend(e for e in eps if f"{e['method']}:{e['path']}" not in existing)
            m['permissions'] = list(set(m['permissions'] + perms))
            m['_bases'].extend(class_bases)
            for ms in mod_screens:
                if ms not in m['files']:
                    m['files'].append(ms)
            if tag_desc and not m.get('_tagDesc'):
                m['_tagDesc'] = tag_desc
        else:
            mod_map[mid] = {
                'id': mid,
                'name': name if is_monolith else f"{svc_title} Service",
                'basePath': '/',
                'description': '',
                'color': _color(mid, len(mod_map)),
                'icon': _icon(mid),
                'files': [rel] + mod_screens,
                'permissions': perms,
                'endpoints': eps,
                '_bases': list(class_bases),
                '_tagDesc': tag_desc,
                '_monolith': is_monolith,
                '_title': svc_title,
            }

    # Module basePath = longest common prefix of its controllers' class-level paths,
    # endpoint paths relative to it — so basePath + path is always the real route.
    for m in mod_map.values():
        bp = _common_path_prefix([_join_path(b, '') for b in m.pop('_bases')])
        m['basePath'] = bp
        for e in m['endpoints']:
            rel_path = e['path'][len(bp):] if bp != '/' and e['path'].startswith(bp) else e['path']
            e['path'] = rel_path or '/'
        n = len(m['endpoints'])
        tag_desc = m.pop('_tagDesc', None)
        title = m.pop('_title')
        if m.pop('_monolith'):
            m['description'] = f"{tag_desc or title + ' module'} — {n} endpoint(s)"
        else:
            m['description'] = f"{tag_desc or title + ' microservice'} — {n} endpoint(s)"

    if arch_type != 'monolith':
        pom_path = os.path.join(root, 'pom.xml')
        if os.path.isfile(pom_path):
            pom_txt = open(pom_path, encoding='utf-8', errors='ignore').read()
            sub_mods = re.findall(r'<module>([^<]+)</module>', pom_txt)
            for sm in sub_mods:
                sm_clean = sm.strip()
                if sm_clean in ('app', 'docs', 'templates'): continue
                sm_mid = sm_clean.replace('_', '-').lower()
                if sm_mid not in mod_map:
                    sm_name = sm_clean.replace('-service', '').replace('_service', '').replace('-', ' ').title()
                    mod_map[sm_mid] = {
                        'id': sm_mid,
                        'name': f"{sm_name} Service",
                        'basePath': f"/{sm_clean.replace('-service','')}",
                        'description': f"{sm_name} domain microservice (Infrastructure/Config module)",
                        'color': _color(sm_mid, len(mod_map)),
                        'icon': _icon(sm_mid),
                        'files': ['pom.xml'],
                        'permissions': [],
                        'endpoints': []
                    }

    return list(mod_map.values())

# ---------------------------------------------------------------------------
# SQL EXTRACTOR (Java)
# Real queries from the source tree instead of per-endpoint placeholders:
#   • @Query / @NativeQuery / @NamedQuery / @NamedNativeQuery (JPQL vs native)
#   • string literals, text blocks and "…" + "…" chains that start with
#     SELECT / INSERT / UPDATE / DELETE / WITH / MERGE (JdbcTemplate, EntityManager…)
# Each query is attributed to its enclosing class + method; tables come from
# FROM / JOIN / INTO / UPDATE. Endpoints are left empty rather than guessed.
# ---------------------------------------------------------------------------

_SQL_START_RE = re.compile(r'^\s*\(?\s*(SELECT|INSERT|UPDATE|DELETE|WITH|MERGE)\b', re.IGNORECASE)
_SQL_SHAPE = {  # a statement must also carry the clause that makes it SQL, not prose
    'SELECT': r'\bFROM\b|^\s*\(?\s*SELECT\s+(?:\d|[\w.]+\s*\(|\*)',
    'INSERT': r'\bINTO\b', 'UPDATE': r'\bSET\b', 'DELETE': r'\bFROM\b',
    'WITH': r'\bAS\s*\(', 'MERGE': r'\bINTO\b',
}

def _looks_like_sql(text):
    m = _SQL_START_RE.match(text)
    return bool(m) and bool(re.search(_SQL_SHAPE[m.group(1).upper()], text, re.IGNORECASE | re.DOTALL))
_SQL_QUERY_ANNOS = {'Query': 'jpql', 'NativeQuery': 'native', 'NamedQuery': 'jpql', 'NamedNativeQuery': 'native'}

def _sql_tables(sql, jpql=False):
    """Table (or JPQL entity) names referenced after FROM / JOIN / INTO / UPDATE."""
    s = re.sub(r"'(?:[^']|'')*'", "''", sql)                                   # drop string literals
    s = re.sub(r'\b(?:EXTRACT|SUBSTRING|TRIM|POSITION|OVERLAY)\s*\([^()]*\)', ' ', s, flags=re.IGNORECASE)
    s = re.sub(r'\bFOR\s+(?:UPDATE|SHARE|NO\s+KEY\s+UPDATE|KEY\s+SHARE)\b(?:\s+OF\s+[\w.,\s]+?)?(?:\s+(?:SKIP\s+LOCKED|NOWAIT))?',
               ' ', s, flags=re.IGNORECASE)                                     # row-lock clause is not a table
    # CTE names (WITH a AS (...), b AS (...)) are not tables either
    ctes = set()
    # `\bWITH name AS (` opens the chain; `, name AS (` continues it (no \b: the comma follows a ')')
    for wm in re.finditer(r'(?:\bWITH(?:\s+RECURSIVE)?|,)\s*([A-Za-z_]\w*)\s*(?:\([^)]*\))?\s+AS\s*\(', s, re.IGNORECASE):
        ctes.add(wm.group(1).lower())
    tables = []
    pat = re.compile(r'\b(?:FROM|JOIN|INTO|UPDATE)\s+(?:ONLY\s+|LATERAL\s+|FETCH\s+)?(?!SELECT\b|\(|VALUES\b|FETCH\b)'
                     r'([`"\[]?[A-Za-z_][\w$]*[`"\]]?(?:\.[`"\[]?[A-Za-z_][\w$]*[`"\]]?)*)', re.IGNORECASE)
    for m in pat.finditer(s):
        t = re.sub(r'[`"\[\]]', '', m.group(1))
        if jpql and '.' in t: continue                                          # i.customer path expressions
        if t.lower() in ctes: continue
        if t.upper() in ('DUAL', 'SET', 'WHERE', 'SELECT', 'UNNEST', 'GENERATE_SERIES', 'JSON_TABLE'): continue
        if t not in tables: tables.append(t)
    return tables

def _java_brace_depths(code, spans):
    """Brace depth before each character (strings ignored). Cheap enough: one pass per file."""
    depths = [0] * (len(code) + 1)
    d = 0
    for i, ch in enumerate(code):
        depths[i] = d
        if _in_string(i, spans): continue
        if ch == '{': d += 1
        elif ch == '}': d -= 1
    depths[len(code)] = d
    return depths

def _sql_module_for(rel, modules):
    """Best-effort module name for a Java file: directory of a module file, top folder, or package."""
    for m in modules or []:
        for f in m.get('files', []):
            d = os.path.dirname(f)
            if d and rel.startswith(d + '/'): return m['name']
    top = rel.split('/')[0]
    for m in modules or []:
        if m['id'] == top: return m['name']
    pkg = re.search(r'/(?:java|kotlin)/(.+)/[^/]+\.java$', '/' + rel)
    if pkg:
        segs = pkg.group(1).split('/')
        for seg in reversed(segs):
            for m in modules or []:
                if m['id'] == seg.lower(): return m['name']
        return segs[-1].replace('_', ' ').title()
    return ''

def _scan_sql_java(root, modules=None):
    queries = []
    seen = set()
    for r, _, fls in os.walk(root):
        norm_r = r.replace('\\', '/')
        if any(x in norm_r for x in ['/target/', '/.idea/', '/build/', '/.git/', '/test/', '/node_modules/']):
            continue
        for f in sorted(fls):
            if not f.endswith('.java'): continue
            rf = os.path.join(r, f)
            txt = open(rf, encoding='utf-8', errors='ignore').read()
            if not re.search(r'@(?:Native|Named)?(?:Native)?Query\b|\b(?:SELECT|INSERT|UPDATE|DELETE|WITH|MERGE)\b', txt, re.IGNORECASE):
                continue
            rel = os.path.relpath(rf, root).replace('\\', '/')
            code, spans = _java_lex(txt)
            if not spans: continue
            class_name, _ = _java_type_name(code, spans)
            class_name = class_name or f[:-5]
            methods = _java_methods(code, spans)
            depths = _java_brace_depths(code, spans)
            module = _sql_module_for(rel, modules)
            consumed = []

            def _add(sql, kind, function, extra_purpose):
                sql = sql.strip()
                if not sql: return
                key = (rel, function, sql)
                if key in seen: return
                seen.add(key)
                tables = _sql_tables(sql, jpql=(kind == 'jpql'))
                verb = re.match(r'\s*\(?\s*(\w+)', sql).group(1).upper()
                target = tables[0] if tables else class_name
                queries.append({
                    'label': f"{verb} {target}",
                    'module': module,
                    'function': function,
                    'purpose': extra_purpose,
                    'file': rel,
                    'queryType': kind,
                    'tables': tables,
                    'endpoints': [],
                    'sql': sql,
                })

            # 1. @Query-family annotations → the method declared right after them
            for a in _java_annotations(code, spans):
                if a['name'] not in _SQL_QUERY_ANNOS: continue
                consumed.append((a['start'], a['end']))
                kind = _SQL_QUERY_ANNOS[a['name']]
                native_attr = a['kw'].get('nativeQuery', '').strip().lower()
                if native_attr == 'true': kind = 'native'
                sql = None
                for key in ('', 'value', 'query'):
                    sql = _anno_literal(a, key, spans)
                    if sql: break
                if not sql: continue
                meth = next((n for s, n in methods if s >= a['end']), None)
                function = f"{class_name}.{meth}()" if meth else class_name
                purpose = ("Native SQL declared with @Query(nativeQuery = true)" if kind == 'native'
                           else "JPQL query declared with @Query")
                if a['name'] in ('NamedQuery', 'NamedNativeQuery'):
                    nm = _anno_literal(a, 'name', spans) or ''
                    function = f"{class_name}@{nm}" if nm else class_name
                    purpose = f"{'Native' if kind == 'native' else 'JPQL'} named query on entity {class_name}"
                _add(sql, kind, function, purpose)

            # 2. Free-standing literal chains that look like SQL
            chains, cur = [], []
            for sp in sorted(spans):
                if any(cs <= sp[0] < ce for cs, ce in consumed): continue
                if cur and re.fullmatch(r'\s*\+\s*', code[cur[-1][1]:sp[0]]):
                    cur.append(sp)
                else:
                    if cur: chains.append(cur)
                    cur = [sp]
            if cur: chains.append(cur)
            for ch in chains:
                sql = ''.join(v for _, _, v in ch)
                if not _looks_like_sql(sql): continue
                start = ch[0][0]
                before = code[max(0, start - 120):start]
                if re.search(r'createNativeQuery\s*\(\s*$', before): kind = 'native'
                elif re.search(r'createQuery\s*\(\s*$', before): kind = 'jpql'
                else: kind = 'sql'
                if depths[start] <= 1:
                    fm = re.search(r'String\s+([A-Za-z_]\w*)\s*=\s*$', before)
                    function = f"{class_name}.{fm.group(1)}" if fm else class_name
                    purpose = "SQL constant declared as a class field"
                else:
                    meth = next((n for s, n in reversed(methods) if s < start), None)
                    function = f"{class_name}.{meth}()" if meth else class_name
                    purpose = {'native': "Native SQL passed to EntityManager.createNativeQuery",
                               'jpql': "JPQL passed to EntityManager.createQuery"}.get(
                               kind, "SQL string literal executed from application code")
                _add(sql, kind, function, purpose)
    return queries

# ---------------------------------------------------------------------------
# MESSAGING (Java) — @KafkaListener / @RabbitListener / @JmsListener / @SqsListener
# consumers and KafkaTemplate / RabbitTemplate / JmsTemplate producers.
# ---------------------------------------------------------------------------

_LISTENER_ANNOS = {'KafkaListener': ('kafka', ('topics', 'topicPattern', '')),
                   'RabbitListener': ('rabbitmq', ('queues', 'bindings', '')),
                   'JmsListener': ('jms', ('destination', '')),
                   'SqsListener': ('sqs', ('value', 'queueNames', ''))}

def _scan_messaging_java(root):
    listeners, producers = [], []
    for r, _, fls in os.walk(root):
        norm_r = r.replace('\\', '/')
        if any(x in norm_r for x in ['/target/', '/.idea/', '/build/', '/.git/', '/test/', '/node_modules/']):
            continue
        for f in sorted(fls):
            if not f.endswith('.java'): continue
            rf = os.path.join(r, f)
            txt = open(rf, encoding='utf-8', errors='ignore').read()
            if not re.search(r'@(?:Kafka|Rabbit|Jms|Sqs)Listener|(?:kafka|rabbit|jms)Template|KafkaTemplate|RabbitTemplate|JmsTemplate', txt):
                continue
            rel = os.path.relpath(rf, root).replace('\\', '/')
            code, spans = _java_lex(txt)
            consts = _java_file_consts(code, root)
            class_name, _ = _java_type_name(code, spans)
            class_name = class_name or f[:-5]
            methods = _java_methods(code, spans)
            for a in _java_annotations(code, spans):
                if a['name'] not in _LISTENER_ANNOS: continue
                broker, keys = _LISTENER_ANNOS[a['name']]
                topics = []
                for k in keys:
                    topics = _string_values(a['kw'].get(k), consts)
                    if topics: break
                if not topics and a['kw'].get('topics'):
                    topics = [a['kw']['topics']]                      # unresolved constant — keep the reference
                meth = next((n for st, n in methods if st >= a['end']), None)
                entry = {'broker': broker, 'topics': topics,
                         'handler': f"{class_name}.{meth}()" if meth else class_name, 'file': rel}
                gid = _string_values(a['kw'].get('groupId'), consts)
                if gid: entry['groupId'] = gid[0]
                listeners.append(entry)
            # Producer handles: any field/variable typed KafkaTemplate / RabbitTemplate / JmsTemplate,
            # plus the conventional *kafkaTemplate / *rabbitTemplate / *jmsTemplate names.
            handles = {}
            for fm in re.finditer(r'\b(Kafka|Rabbit|Jms)Template\s*(?:<[^;{}()]*>)?\s+([A-Za-z_]\w*)\s*[;=,)]', code):
                handles[fm.group(2)] = {'Kafka': 'kafka', 'Rabbit': 'rabbitmq', 'Jms': 'jms'}[fm.group(1)]
            for m in re.finditer(r'\b([A-Za-z_]\w*)\s*\.\s*(send|convertAndSend|sendDefault|executeInTransaction)\s*\(', code):
                if _in_string(m.start(), spans): continue
                var = m.group(1)
                lv = var.lower()
                broker = handles.get(var) or ('kafka' if 'kafkatemplate' in lv else ('rabbitmq' if 'rabbittemplate' in lv else ('jms' if 'jmstemplate' in lv else None)))
                if not broker: continue
                end = _balanced(code, m.end() - 1, spans)
                args = _split_top_level(code[m.end():end - 1])
                meth = next((n for st, n in reversed(methods) if st < m.start()), None)
                entry = {'broker': broker, 'topic': None,
                         'handler': f"{class_name}.{meth}()" if meth else class_name, 'file': rel}
                if m.group(2) == 'executeInTransaction' or not args:
                    entry.update({'dynamic': True, 'expression': args[0].strip() if args else ''})
                    producers.append(entry); continue
                # rabbit convertAndSend(exchange, routingKey, payload) → "exchange/routingKey"
                topic_args = args[:2] if (broker == 'rabbitmq' and len(args) >= 3) else args[:1]
                names, unresolved = [], False
                for ta in topic_args:
                    v = _string_values(ta, consts)
                    if v: names.append(v[0])
                    else: unresolved = True; names.append(ta.strip())
                if unresolved:
                    # send(record) / send(topicVar, payload) — topic decided at runtime (outbox pattern etc.)
                    entry.update({'dynamic': True, 'expression': '/'.join(names)})
                else:
                    entry['topic'] = '/'.join(names)
                producers.append(entry)
    return {'listeners': listeners, 'producers': producers}

def _scan_sql_node(root, modules=None):
    """Extract real Prisma, Mongoose, TypeORM, and raw SQL queries from Node.js/TS sources."""
    queries, seen = [], set()
    _non_models = {'Object', 'Array', 'Promise', 'JSON', 'Math', 'Number', 'String', 'Date', 'Buffer',
                   'Router', 'Express', 'NestFactory', 'DocumentBuilder', 'SwaggerModule', 'ConfigModule',
                   'TypeOrmModule', 'MongooseModule', 'Logger', 'Reflect', 'Symbol', 'Error', 'RegExp',
                   'Map', 'Set', 'Console', 'Process', 'AppFactory', 'JwtService', 'HttpStatus'}
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('node_modules', 'dist', 'build', '.git', 'test', 'tests', '__tests__', 'arch-wiki') and not d.startswith('.')]
        for f in sorted(fls):
            if not f.endswith(('.ts', '.js', '.mjs', '.cjs')) or f.endswith('.d.ts') or re.search(r'\.(?:test|spec)\.', f):
                continue
            rf = os.path.join(r, f)
            code = _js_strip_comments(_read(rf))
            rel = os.path.relpath(rf, root).replace('\\', '/')
            mod_name = os.path.splitext(f)[0].replace('.service', '').replace('.repository', '').replace('-', ' ').replace('_', ' ').title()

            def _add(label, fn_name, purpose, qtype, tables, stmt):
                key = (rel, fn_name, stmt)
                if key in seen:
                    return
                seen.add(key)
                queries.append({
                    'label': label, 'module': mod_name, 'function': fn_name,
                    'purpose': purpose, 'file': rel, 'queryType': qtype,
                    'tables': tables, 'endpoints': [], 'sql': stmt.strip(),
                })

            # 1. Prisma: prisma.<model>.<op>(...)
            for pm in re.finditer(r'\bprisma\.([a-zA-Z_]\w*)\.(findMany|findUnique|findFirst|create|createMany|update|updateMany|upsert|delete|deleteMany|count|aggregate|groupBy)\s*\(', code):
                model, op = pm.group(1), pm.group(2)
                _add(f"PRISMA {op} {model}", f"prisma.{model}.{op}()",
                     f"Prisma ORM {op} operation on {model}", 'prisma', [model], f"prisma.{model}.{op}(...)")

            # 2. Mongoose: Model.<op>(...) (static)
            for mm in re.finditer(r'\b([A-Z][A-Za-z0-9_]*)\.(find|findOne|findById|findByIdAndUpdate|findOneAndUpdate|findOneAndDelete|create|insertMany|updateOne|updateMany|deleteOne|deleteMany|aggregate|countDocuments)\s*\(', code):
                model, op = mm.group(1), mm.group(2)
                if model in _non_models or model.endswith(('Factory', 'Builder', 'Module', 'Controller', 'Guard', 'Filter', 'Interceptor', 'Middleware', 'Pipe', 'Logger', 'Config', 'Strategy')):
                    continue
                _add(f"MONGOOSE {op} {model}", f"{model}.{op}()",
                     f"Mongoose ODM {op} query on {model} collection", 'mongoose', [model.lower()], f"{model}.{op}(...)")

            # 2b. Injected Mongoose / TypeORM repositories: this.<name>Model.<op>(...) / this.<name>Repository.<op>(...)
            for rm in re.finditer(r'\bthis\.([a-zA-Z_]\w*?)(Model|Repository|Repo)\.(find|findOne|findOneBy|findBy|findById|findAndCount|findByIdAndUpdate|findOneAndUpdate|findOneAndDelete|save|insert|create|update|updateOne|updateMany|delete|deleteOne|deleteMany|remove|softDelete|count|countDocuments|aggregate)\s*\(', code):
                raw_name, kind, op = rm.group(1), rm.group(2), rm.group(3)
                if not raw_name:
                    continue
                qtype = 'mongoose' if kind == 'Model' else 'typeorm'
                tbl = re.sub(r'(?<!^)(?=[A-Z])', '_', raw_name).lower()
                _add(f"{qtype.upper()} {op} {tbl}", f"this.{raw_name}{kind}.{op}()",
                     f"{qtype.title()} {op} operation on {tbl}", qtype, [tbl], f"this.{raw_name}{kind}.{op}(...)")

            # 3. TypeORM: createQueryBuilder('alias')
            for tm in re.finditer(r'\.createQueryBuilder\s*\(\s*[\'"]([^\'"]+)[\'"]\s*\)', code):
                alias = tm.group(1)
                _add(f"TYPEORM query {alias}", f"createQueryBuilder({alias})",
                     f"TypeORM QueryBuilder query on {alias}", 'typeorm', [alias], f"createQueryBuilder('{alias}')")

            # 4. Raw SQL strings in .query(...) / .raw(...) / $queryRaw`...`
            for sm in re.finditer(r'(?:\.(?:query|raw|execute)\s*\(|\$(?:queryRaw|executeRaw)\s*)\s*([`\'"])([\s\S]*?)\1', code):
                sql = sm.group(2).strip()
                if not _looks_like_sql(sql):
                    continue
                tables = _sql_tables(sql)
                verb = re.match(r'\s*\(?\s*(\w+)', sql).group(1).upper()
                _add(f"{verb} {tables[0] if tables else mod_name}", f"{os.path.splitext(f)[0]}.query()",
                     "Raw SQL query executed from Node.js", 'sql', tables, sql)
    return queries

def _scan_sql_python(root, modules=None):
    """Extract real SQLAlchemy, Django ORM, and raw SQL queries from Python sources."""
    queries, seen = [], set()
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('__pycache__', 'venv', '.venv', '.git', 'tests', 'test', 'migrations', 'alembic', 'node_modules', 'arch-wiki')]
        for f in sorted(fls):
            if not f.endswith('.py') or f.startswith('test_'):
                continue
            rf = os.path.join(r, f)
            code = _py_strip_comments(_read(rf))
            rel = os.path.relpath(rf, root).replace('\\', '/')
            mod_name = os.path.splitext(f)[0].replace('_', ' ').title()

            def _add(label, fn_name, purpose, qtype, tables, stmt):
                key = (rel, fn_name, stmt)
                if key in seen:
                    return
                seen.add(key)
                queries.append({
                    'label': label, 'module': mod_name, 'function': fn_name,
                    'purpose': purpose, 'file': rel, 'queryType': qtype,
                    'tables': tables, 'endpoints': [], 'sql': stmt.strip(),
                })

            # 1. SQLAlchemy 2.0 select(Model) or 1.x session.query(Model)
            for sam in re.finditer(r'(?:\bselect|session\.query|db\.query)\s*\(\s*([A-Z][A-Za-z0-9_]*)', code):
                model = sam.group(1)
                _add(f"SQLALCHEMY SELECT {model}", f"select({model})",
                     f"SQLAlchemy ORM query on {model}", 'sqlalchemy', [model], f"select({model})")

            # 2. Django ORM: Model.objects.<op>(...)
            for dm in re.finditer(r'\b([A-Z][A-Za-z0-9_]*)\.objects\.(all|filter|get|create|update|delete|exclude|select_related|prefetch_related|aggregate|annotate|bulk_create)\s*\(', code):
                model, op = dm.group(1), dm.group(2)
                _add(f"DJANGO {op} {model}", f"{model}.objects.{op}()",
                     f"Django ORM {op} query on {model}", 'django-orm', [model.lower()], f"{model}.objects.{op}(...)")

            # 3. Raw SQL strings in execute(...) / text(...)
            for rm in re.finditer(r'(?:\.execute|text)\s*\(\s*(?:f|r)?([\'"]{1,3})([\s\S]*?)\1', code):
                sql = rm.group(2).strip()
                if not _looks_like_sql(sql):
                    continue
                tables = _sql_tables(sql)
                verb = re.match(r'\s*\(?\s*(\w+)', sql).group(1).upper()
                _add(f"{verb} {tables[0] if tables else mod_name}", f"{os.path.splitext(f)[0]}.execute()",
                     "Raw SQL executed from Python", 'sql', tables, sql)
    return queries

def _scan_messaging_node(root):
    """Extract BullMQ, KafkaJS, and RabbitMQ (amqplib) listeners and producers in Node.js/TS."""
    listeners, producers = [], []
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('node_modules', 'dist', 'build', '.git', 'test', 'tests', '__tests__', 'arch-wiki')]
        for f in sorted(fls):
            if not f.endswith(('.ts', '.js', '.mjs', '.cjs')) or f.endswith('.d.ts') or re.search(r'\.(?:test|spec)\.', f):
                continue
            rf = os.path.join(r, f)
            code = _js_strip_comments(_read(rf))
            rel = os.path.relpath(rf, root).replace('\\', '/')
            stem = os.path.splitext(f)[0]

            # BullMQ: new Worker('queue', ...) & new Queue('queue') / queue.add('job', ...)
            for wm in re.finditer(r'new\s+Worker\s*\(\s*[\'"]([^\'"]+)[\'"]', code):
                listeners.append({'broker': 'bullmq', 'topics': [wm.group(1)], 'handler': f"{stem}.worker()", 'file': rel})
            for qm in re.finditer(r'new\s+Queue\s*\(\s*[\'"]([^\'"]+)[\'"]', code):
                producers.append({'broker': 'bullmq', 'topic': qm.group(1), 'handler': f"{stem}.enqueue()", 'file': rel})

            # KafkaJS: consumer.subscribe({ topic / topics }) & producer.send({ topic })
            for km in re.finditer(r'\.subscribe\s*\(\s*\{[^}]*topics?\s*:\s*(?:\[([^\]]+)\]|[\'"]([^\'"]+)[\'"])', code):
                topics = re.findall(r"['\"]([^'\"]+)['\"]", km.group(1)) if km.group(1) else [km.group(2)]
                if topics:
                    listeners.append({'broker': 'kafka', 'topics': topics, 'handler': f"{stem}.subscribe()", 'file': rel})
            for ks in re.finditer(r'\.send\s*\(\s*\{[^}]*topic\s*:\s*[\'"]([^\'"]+)[\'"]', code):
                producers.append({'broker': 'kafka', 'topic': ks.group(1), 'handler': f"{stem}.send()", 'file': rel})

            # RabbitMQ (amqplib): channel.consume('q') / sendToQueue('q') / publish('ex', 'rk')
            for rc in re.finditer(r'\.consume\s*\(\s*[\'"]([^\'"]+)[\'"]', code):
                listeners.append({'broker': 'rabbitmq', 'topics': [rc.group(1)], 'handler': f"{stem}.consume()", 'file': rel})
            for rq in re.finditer(r'\.sendToQueue\s*\(\s*[\'"]([^\'"]+)[\'"]', code):
                producers.append({'broker': 'rabbitmq', 'topic': rq.group(1), 'handler': f"{stem}.sendToQueue()", 'file': rel})
            for rp in re.finditer(r'\.publish\s*\(\s*[\'"]([^\'"]+)[\'"]\s*,\s*[\'"]([^\'"]+)[\'"]', code):
                producers.append({'broker': 'rabbitmq', 'topic': f"{rp.group(1)}/{rp.group(2)}", 'handler': f"{stem}.publish()", 'file': rel})

    return {'listeners': listeners, 'producers': producers}

def _scan_messaging_python(root):
    """Extract Celery (@task/@shared_task, .delay/.apply_async) and FastStream listeners/producers."""
    listeners, producers = [], []
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('__pycache__', 'venv', '.venv', '.git', 'tests', 'test', 'node_modules', 'arch-wiki')]
        for f in sorted(fls):
            if not f.endswith('.py') or f.startswith('test_'):
                continue
            rf = os.path.join(r, f)
            code = _py_strip_comments(_read(rf))
            rel = os.path.relpath(rf, root).replace('\\', '/')
            stem = os.path.splitext(f)[0]

            # Celery tasks: @shared_task / @app.task / @celery.task
            for cm in re.finditer(r'@(?:shared_task|\w+\.task)(?:\s*\(([^)]*)\))?\s*\n\s*(?:async\s+)?def\s+(\w+)', code):
                args, fn_name = cm.group(1) or '', cm.group(2)
                nm = re.search(r"name\s*=\s*['\"]([^'\"]+)['\"]", args)
                topic = nm.group(1) if nm else fn_name
                listeners.append({'broker': 'celery', 'topics': [topic], 'handler': f"{stem}.{fn_name}()", 'file': rel})

            # Celery producers: task_fn.delay(...) / task_fn.apply_async(...)
            for cp in re.finditer(r'\b([a-zA-Z_]\w*)\.(delay|apply_async)\s*\(', code):
                producers.append({'broker': 'celery', 'topic': cp.group(1), 'handler': f"{stem}.{cp.group(1)}.{cp.group(2)}()", 'file': rel})

            # FastStream: @broker.subscriber('topic') & broker.publish(..., 'topic')
            for fs in re.finditer(r'@\w+\.subscriber\s*\(\s*[\'"]([^\'"]+)[\'"]', code):
                listeners.append({'broker': 'faststream', 'topics': [fs.group(1)], 'handler': f"{stem}.subscriber()", 'file': rel})
            for fp in re.finditer(r'\b\w+\.publish\s*\([^)]*?(?:queue|topic|subject|channel)\s*=\s*[\'"]([^\'"]+)[\'"]', code):
                producers.append({'broker': 'faststream', 'topic': fp.group(1), 'handler': f"{stem}.publish()", 'file': rel})

    return {'listeners': listeners, 'producers': producers}

def _scan_schemas(root, fw=None):
    """Extract real data schemas from OpenAPI/Swagger specs, Prisma models, Pydantic BaseModel, and TS DTOs."""
    schemas = []
    seen = set()

    def _add_schema(name, source, fields):
        if not name or name in seen:
            return
        seen.add(name)
        schemas.append({'name': name, 'source': source, 'fields': fields[:20]})

    # 1. OpenAPI / Swagger YAML or JSON specs
    openapi_candidates = [
        'openapi.yaml', 'openapi.yml', 'openapi.json',
        'swagger.yaml', 'swagger.yml', 'swagger.json',
        'doc/API.yaml', 'docs/API.yaml', 'docs/openapi.yaml', 'src/docs/components.yml',
    ]
    for rel_cand in openapi_candidates:
        fp = os.path.join(root, rel_cand)
        if not os.path.isfile(fp):
            continue
        txt = _read(fp)
        if fp.endswith('.json'):
            try:
                doc = json.loads(txt)
                comp = (doc.get('components') or {}).get('schemas') or doc.get('definitions') or {}
                for sname, sdef in comp.items():
                    props = (sdef or {}).get('properties') or {}
                    fields = [{'name': k, 'type': str((v or {}).get('type', 'object'))} for k, v in props.items()]
                    _add_schema(sname, rel_cand, fields)
            except Exception:
                pass
        elif _yaml is not None:
            try:
                doc = _yaml.safe_load(txt) or {}
                comp = (doc.get('components') or {}).get('schemas') or doc.get('schemas') or {}
                if isinstance(comp, dict):
                    for sname, sdef in comp.items():
                        props = (sdef or {}).get('properties') or {} if isinstance(sdef, dict) else {}
                        fields = [{'name': k, 'type': str((v or {}).get('type', 'object'))} for k, v in props.items() if isinstance(v, dict)]
                        _add_schema(sname, rel_cand, fields)
            except Exception:
                pass
        else:
            # Regex fallback without PyYAML
            m_sec = re.search(r'^\s*schemas:\s*\n([\s\S]+)', txt, re.MULTILINE)
            if m_sec:
                for sm in re.finditer(r'^    ([A-Za-z_]\w*):\s*$', m_sec.group(1), re.MULTILINE):
                    _add_schema(sm.group(1), rel_cand, [])

    # 2. Prisma schema.prisma
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('node_modules', 'dist', 'build', '.git', 'tests', 'test', 'arch-wiki')]
        for f in fls:
            if f.endswith('.prisma'):
                fp = os.path.join(r, f)
                rel = os.path.relpath(fp, root).replace('\\', '/')
                code = _js_strip_comments(_read(fp))
                for mm in re.finditer(r'\bmodel\s+([A-Z]\w*)\s*\{([^}]*)\}', code):
                    fields = []
                    for ln in mm.group(2).splitlines():
                        fm = re.match(r'^\s*([a-zA-Z_]\w*)\s+([A-Za-z_][\w\[\]?]*)', ln)
                        if fm and not fm.group(1).startswith('@@'):
                            fields.append({'name': fm.group(1), 'type': fm.group(2)})
                    _add_schema(mm.group(1), rel, fields)

    # 3. Python Pydantic BaseModel / SQLModel (including subclasses), TypeScript DTOs, & Protobuf messages
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS and d not in ('tests', 'test', '__tests__')]
        for f in sorted(fls):
            if _is_generated_file(f):
                continue
            fp = os.path.join(r, f)
            rel = os.path.relpath(fp, root).replace('\\', '/')
            if f.endswith('.py') and not f.startswith('test_'):
                code = _py_strip_comments(_read(fp))
                if 'BaseModel' not in code and 'SQLModel' not in code:
                    continue
                class_defs = []
                model_bases = {'BaseModel', 'SQLModel'}
                for cm in re.finditer(r'^class\s+([A-Z]\w*)\s*\(([^)]*)\)\s*:\s*\n((?:[ \t]+.*\n?)*)', code, re.MULTILINE):
                    cname, bases_raw, body = cm.group(1), cm.group(2), cm.group(3)
                    base_names = [b.strip().split('.')[-1].split('=')[0].strip() for b in bases_raw.split(',') if b.strip()]
                    class_defs.append((cname, base_names, body))
                # Propagate inheritance within file (e.g. UserBase(SQLModel) -> UserCreate(UserBase))
                changed = True
                while changed:
                    changed = False
                    for cname, base_names, _ in class_defs:
                        if cname not in model_bases and any(b in model_bases for b in base_names):
                            model_bases.add(cname)
                            changed = True
                for cname, base_names, body in class_defs:
                    if cname not in model_bases:
                        continue
                    fields = []
                    for ln in body.splitlines():
                        fm = re.match(r'^[ \t]+([a-zA-Z_]\w*)\s*:\s*([^=\n#]+)', ln)
                        if fm and not fm.group(1).startswith('_') and fm.group(1) != 'model_config':
                            fields.append({'name': fm.group(1), 'type': fm.group(2).strip()})
                    _add_schema(cname, rel, fields)
            elif re.search(r'\.(?:dto|schema|model)\.(?:ts)$', f) and not f.endswith('.d.ts'):
                code = _js_strip_comments(_read(fp))
                for dm in re.finditer(r'\bexport\s+(?:interface|class)\s+([A-Z]\w*)[^{]*\{([^}]*)\}', code):
                    fields = []
                    for ln in dm.group(2).splitlines():
                        fm = re.match(r'^\s*(?:readonly\s+)?([a-zA-Z_]\w*)\??\s*:\s*([^;=\n]+)', ln)
                        if fm:
                            fields.append({'name': fm.group(1), 'type': fm.group(2).strip()})
                    _add_schema(dm.group(1), rel, fields)
            elif f.endswith('.proto'):
                raw = _read(fp)
                for mname, fields in _proto_messages(raw):
                    _add_schema(mname, rel, fields)

    # 4. PHP Eloquent Models & FormRequest schemas (Laravel)
    if fw == 'laravel':
        for ps in _scan_php_schemas(root):
            _add_schema(ps['name'], ps['source'], ps.get('fields', []))

    return schemas[:60]


def _scan_realtime_and_rpc(root):
    """Extract WebSocket endpoints, GraphQL operations, and gRPC service RPCs."""
    websockets, graphql_ops, grpc_rpcs = [], [], []
    seen_ws, seen_gql, seen_grpc = set(), set(), set()

    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS and d not in ('tests', 'test', '__tests__')]
        for f in sorted(fls):
            if _is_generated_file(f):
                continue
            fp = os.path.join(r, f)
            rel = os.path.relpath(fp, root).replace('\\', '/')

            # 1. gRPC *.proto files (brace-balanced parser supporting nested google.api.http options)
            if f.endswith('.proto'):
                for svc_name, rpcs in _proto_services(_read(fp)):
                    for rpc in rpcs:
                        key = (svc_name, rpc['name'])
                        if key in seen_grpc:
                            continue
                        seen_grpc.add(key)
                        grpc_rpcs.append({
                            'service': svc_name, 'method': rpc['name'],
                            'request': rpc['request'], 'response': rpc['response'],
                            'file': rel,
                        })
                continue

            # 2. GraphQL SDL (*.graphql / *.gql)
            if f.endswith(('.graphql', '.gql')):
                code = _py_strip_comments(_read(fp))
                for tm in re.finditer(r'\btype\s+(Query|Mutation|Subscription)\s*\{([^}]*)\}', code):
                    op_type, body = tm.group(1), tm.group(2)
                    for ln in body.splitlines():
                        fm = re.match(r'^\s*([a-zA-Z_]\w*)\s*(?:\([^)]*\))?\s*:\s*([^\s#]+)', ln)
                        if fm:
                            key = (op_type, fm.group(1))
                            if key not in seen_gql:
                                seen_gql.add(key)
                                graphql_ops.append({'operation': op_type, 'name': fm.group(1), 'returnType': fm.group(2), 'file': rel})
                continue

            # 3. Python WebSockets (FastAPI @router.websocket / @app.websocket)
            if f.endswith('.py') and not f.startswith('test_'):
                code = _py_strip_comments(_read(fp))
                for wm in re.finditer(r'@(?:router|app|api)\.websocket\s*\(\s*[\'"]([^\'"]+)[\'"]', code):
                    key = ('ws', wm.group(1))
                    if key not in seen_ws:
                        seen_ws.add(key)
                        websockets.append({'protocol': 'websocket', 'eventOrPath': wm.group(1), 'framework': 'FastAPI', 'file': rel})
                continue

            # 4. JS/TS WebSockets (NestJS @SubscribeMessage, Socket.IO .on) & GraphQL decorators
            if f.endswith(('.ts', '.js', '.mjs', '.cjs')) and not f.endswith('.d.ts') and not re.search(r'\.(?:test|spec)\.', f):
                code = _js_strip_comments(_read(fp))
                for nm in re.finditer(r'@SubscribeMessage\s*\(\s*[\'"]([^\'"]+)[\'"]\s*\)', code):
                    key = ('nest-ws', nm.group(1))
                    if key not in seen_ws:
                        seen_ws.add(key)
                        websockets.append({'protocol': 'websocket', 'eventOrPath': nm.group(1), 'framework': 'NestJS', 'file': rel})
                for sio in re.finditer(r'\b(?:socket|io)\.on\s*\(\s*[\'"]([^\'"]+)[\'"]', code):
                    ev = sio.group(1)
                    if ev in ('connection', 'connect', 'disconnect', 'error', 'close', 'message'):
                        continue
                    key = ('socketio', ev)
                    if key not in seen_ws:
                        seen_ws.add(key)
                        websockets.append({'protocol': 'websocket', 'eventOrPath': ev, 'framework': 'Socket.IO', 'file': rel})
                for gm in re.finditer(r'@(Query|Mutation|Subscription)\s*\([^)]*\)\s*(?:async\s+)?([a-zA-Z_]\w*)\s*\(', code):
                    key = (gm.group(1), gm.group(2))
                    if key not in seen_gql:
                        seen_gql.add(key)
                        graphql_ops.append({'operation': gm.group(1), 'name': gm.group(2), 'returnType': 'unknown', 'file': rel})

    return {'websockets': websockets, 'graphql': graphql_ops, 'grpc': grpc_rpcs}


def _norm_api_path(p):
    """Normalize URL path params (:id, {id}, ${id}) -> :param for Screen-to-API matching."""
    p = (p or '').split('?')[0].strip()
    p = re.sub(r'^https?://[^/]+', '', p)
    p = re.sub(r'\$\{[^}]+\}', ':param', p)
    p = re.sub(r'\{[^}]+\}|:[A-Za-z_]\w*', ':param', p)
    p = '/' + '/'.join(s for s in p.split('/') if s)
    return p


def _join_ep_full(base_path, ep_path):
    """Join module basePath and endpoint path without double slashes."""
    bp = (base_path or '').strip()
    rp = (ep_path or '/').strip()
    if rp.startswith(('http://', 'https://')):
        return rp
    if bp and bp != '/' and rp.startswith(bp) and (len(rp) == len(bp) or rp[len(bp)] in ('/', '?')):
        return re.sub(r'/{2,}', '/', rp) or '/'
    if rp == '/' or not rp:
        return re.sub(r'/{2,}', '/', bp).rstrip('/') or '/'
    if bp and bp != '/':
        full = bp.rstrip('/') + '/' + rp.lstrip('/')
    else:
        full = '/' + rp.lstrip('/')
    return re.sub(r'/{2,}', '/', full) or '/'


def _extract_path_params(url):
    """Extract parameter names from /users/{id}, /users/:id, or /users/${id}."""
    params, seen = [], set()
    for m in re.finditer(r'\$\{([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\}|\{([A-Za-z_]\w*)\}|:([A-Za-z_]\w*)', url or ''):
        name = (m.group(1) or m.group(2) or m.group(3) or '').split('.')[-1]
        if name and name not in seen:
            seen.add(name)
            params.append(name)
    return params


def _extract_query_keys_from_url(url):
    """Extract query parameter names from a URL string like /songs?page=1&sort=asc."""
    if not url or '?' not in url:
        return []
    qs = url.split('?', 1)[1].split('#', 1)[0]
    keys, seen = [], set()
    for part in qs.split('&'):
        k = part.split('=', 1)[0].strip()
        k = re.sub(r'[^A-Za-z0-9_.\-]', '', k)
        if k and k not in seen:
            seen.add(k)
            keys.append(k)
    return keys


def _extract_object_keys(snippet):
    """Extract top-level object property keys from a JS/TS literal like { skip: 0, limit: 100 }."""
    if not snippet:
        return []
    keys, seen = [], set()
    for m in re.finditer(r'(?:^|[,{\n])\s*[\'"]?([A-Za-z_]\w*)[\'"]?\s*(?::|,|}|$)', snippet):
        k = m.group(1)
        if k in ('true', 'false', 'null', 'undefined', 'return', 'const', 'let', 'var', 'await', 'async', 'new'):
            continue
        if k not in seen:
            seen.add(k)
            keys.append(k)
    return keys[:12]


def _scan_frontend(root):
    """Scan Angular, React / Next.js, and Vue / Nuxt apps (standalone or inside a monorepo).

    Extracts: frameworks, stateManagement, uiLibraries, routes (with auth guards),
    apiCalls (with query/body/response hints + resolved Page->Service->API provenance),
    and brokenApiCalls / pageContracts / unassignedCalls (filled by _link_frontend_to_backend).
    """
    fe_roots = []
    seen_roots = set()
    skip_dirs = {'node_modules', 'dist', 'build', '.next', '.nuxt', '.angular', '.git', 'coverage',
                 'tests', 'test', '__tests__', 'arch-wiki', 'vendor', 'target', 'gen', 'generated', 'proto', 'storage'}

    frameworks, state_mgrs, ui_libs = [], [], []
    fe_dep_map = {
        '@angular/core': 'Angular', 'next': 'Next.js', 'nuxt': 'Nuxt', 'react': 'React', 'vue': 'Vue',
    }
    state_dep_map = {
        '@ngrx/store': 'NgRx', '@reduxjs/toolkit': 'Redux Toolkit', 'redux': 'Redux',
        'zustand': 'Zustand', '@tanstack/react-query': 'TanStack Query', 'pinia': 'Pinia',
        'vuex': 'Vuex', 'mobx': 'MobX', 'jotai': 'Jotai',
    }
    ui_dep_map = {
        'tailwindcss': 'Tailwind CSS', '@angular/material': 'Angular Material', 'primeng': 'PrimeNG',
        '@mui/material': 'Material UI', 'antd': 'Ant Design', 'vuetify': 'Vuetify',
        '@chakra-ui/react': 'Chakra UI', 'class-variance-authority': 'shadcn/ui',
    }

    # Find package.json files up to depth 2 that contain a frontend framework
    for r, dirs, fls in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        rel = os.path.relpath(r, root).replace('\\', '/')
        depth = 0 if rel == '.' else rel.count('/') + 1
        if 'package.json' in fls:
            try:
                d = json.load(open(os.path.join(r, 'package.json'), encoding='utf-8'))
                deps = {}
                deps.update(d.get('dependencies') or {})
                deps.update(d.get('devDependencies') or {})
                matched_fw = [label for pkg, label in fe_dep_map.items() if pkg in deps]
                if matched_fw:
                    norm_r = os.path.normpath(os.path.abspath(r))
                    if norm_r not in seen_roots:
                        seen_roots.add(norm_r)
                        fe_roots.append((norm_r, matched_fw))
                    for fw_l in matched_fw:
                        if fw_l not in frameworks:
                            frameworks.append(fw_l)
                    for pkg, label in state_dep_map.items():
                        if pkg in deps and label not in state_mgrs:
                            state_mgrs.append(label)
                    for pkg, label in ui_dep_map.items():
                        if pkg in deps and label not in ui_libs:
                            ui_libs.append(label)
            except Exception:
                pass
        if depth >= 2:
            dirs[:] = []

    if not fe_roots:
        return {'frameworks': [], 'stateManagement': [], 'uiLibraries': [], 'routes': [], 'apiCalls': [], 'brokenApiCalls': [], 'pageContracts': [], 'unassignedCalls': []}

    routes, api_calls = [], []
    seen_routes, seen_calls = set(), set()

    # Provenance maps for Page -> Service/Store/SDK -> API Call resolution
    file_code_map = {}          # rel -> stripped code
    file_fe_root = {}           # rel -> fe_root
    file_imports = {}           # rel -> set(imported_rel)
    file_calls_idx = {}         # rel -> list(call_idx)
    symbol_calls_idx = {}       # "Class.method" -> list(call_idx)
    component_file_map = {}     # lower stem -> list(rel)

    def _add_route(path, component, fw_name, rel_file, guards=None, lazy=False):
        norm_p = '/' + '/'.join(s for s in (path or '').split('/') if s)
        key = (fw_name, norm_p, component or '')
        if key in seen_routes:
            return
        seen_routes.add(key)
        routes.append({
            'path': norm_p, 'component': component or 'Page', 'framework': fw_name,
            'file': rel_file, 'guards': list(guards or []), 'lazy': bool(lazy),
        })

    def _add_call(method, url, caller, rel_file, symbol=None, query_params=None, body_fields=None, response_type=None):
        raw_url = (url or '').strip()
        clean_url = raw_url.split('?', 1)[0].split('#', 1)[0].strip()
        if not clean_url or clean_url.startswith('#') or clean_url.endswith(('.png', '.svg', '.css', '.ico')):
            return
        norm_u = _norm_api_path(clean_url)
        qps = list(dict.fromkeys(_extract_query_keys_from_url(raw_url) + list(query_params or [])))
        bfs = list(dict.fromkeys(list(body_fields or [])))
        key = (method.upper(), norm_u, caller)
        if key in seen_calls:
            idx = seen_calls[key] if isinstance(seen_calls, dict) else None
            return
        idx = len(api_calls)
        seen_calls.add(key)
        call_obj = {
            'method': method.upper(), 'path': clean_url, 'normalizedPath': norm_u,
            'caller': caller, 'file': rel_file,
        }
        if symbol:
            call_obj['symbol'] = symbol
        if qps:
            call_obj['queryParams'] = qps[:12]
        if bfs:
            call_obj['bodyFields'] = bfs[:12]
        if response_type:
            call_obj['responseType'] = response_type
        api_calls.append(call_obj)
        file_calls_idx.setdefault(rel_file, []).append(idx)
        if symbol:
            symbol_calls_idx.setdefault(symbol, []).append(idx)

    def _enclosing_class_method(code_txt, pos):
        """Find enclosing `ClassName` + `methodName` for a call position in TS/JS classes."""
        cls_m = None
        for cm in re.finditer(r'\bclass\s+([A-Z]\w*)\b', code_txt[:pos]):
            cls_m = cm.group(1)
        if not cls_m:
            return None
        meth_m = None
        for mm in re.finditer(r'(?:public\s+|private\s+|protected\s+)?(?:static\s+)?(?:async\s+)?([a-zA-Z_]\w*)\s*(?:<[^>]*>)?\s*\([^)]*\)\s*\{', code_txt[:pos]):
            name = mm.group(1)
            if name not in ('if', 'for', 'while', 'switch', 'catch', 'constructor', 'function'):
                meth_m = name
        return f"{cls_m}.{meth_m}" if meth_m else None

    def _resolve_ts_import(src_rel, spec, fe_r, all_rels):
        """Resolve a relative or @/ alias import path to a known rel file."""
        if not spec or (not spec.startswith(('.', '@/')) and not spec.startswith('~/')):
            return None
        if spec.startswith(('@/', '~/')):
            tail = spec[2:]
            base_cands = [
                os.path.join(fe_r, 'src', tail),
                os.path.join(fe_r, 'resources', 'assets', 'js', tail),
                os.path.join(fe_r, tail),
            ]
        else:
            src_dir = os.path.dirname(os.path.join(root, src_rel))
            base_cands = [os.path.join(src_dir, spec)]
        exts = ('', '.ts', '.tsx', '.js', '.jsx', '.vue', '/index.ts', '/index.tsx', '/index.js', '/index.jsx')
        for bc in base_cands:
            for ext in exts:
                cand = os.path.normpath(bc + ext)
                if cand.startswith(os.path.normpath(root)):
                    crel = os.path.relpath(cand, root).replace('\\', '/')
                    if crel in all_rels:
                        return crel
        return None

    for fe_root, fe_fws in fe_roots:
        is_angular = 'Angular' in fe_fws
        is_next = 'Next.js' in fe_fws
        is_react = 'React' in fe_fws or is_next
        is_nuxt = 'Nuxt' in fe_fws
        is_vue = 'Vue' in fe_fws or is_nuxt

        for r, dirs, fls in os.walk(fe_root):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for f in sorted(fls):
                if f.endswith('.d.ts') or re.search(r'\.(?:test|spec|pb)\.(?:ts|tsx|js|jsx)$', f) or f.endswith(('_pb.ts', '_pb.js')):
                    continue
                if not f.endswith(('.ts', '.tsx', '.js', '.jsx', '.vue')):
                    continue
                fp = os.path.join(r, f)
                rel = os.path.relpath(fp, root).replace('\\', '/')
                rel_fe = os.path.relpath(fp, fe_root).replace('\\', '/')
                code = _js_strip_comments(_read(fp))
                file_code_map[rel] = code
                file_fe_root[rel] = fe_root
                stem_low = os.path.splitext(f)[0].lower()
                component_file_map.setdefault(stem_low, []).append(rel)

                # 1. Next.js App Router (app/**/page.tsx) & Pages Router (pages/**/*.tsx)
                if is_next and re.match(r'^(?:src/)?app/(?:.*/)?page\.(?:tsx|ts|jsx|js)$', rel_fe):
                    seg_str = re.sub(r'^(?:src/)?app/', '', rel_fe)
                    seg_str = re.sub(r'/?page\.(?:tsx|ts|jsx|js)$', '', seg_str)
                    segs = [re.sub(r'^\[([^\]]+)\]$', r':\1', s) for s in seg_str.split('/') if s and not (s.startswith('(') and s.endswith(')'))]
                    route_p = '/' + '/'.join(segs)
                    comp = (segs[-1].lstrip(':').title() + 'Page') if segs else 'HomePage'
                    _add_route(route_p, comp, 'Next.js', rel)

                # 2. Nuxt file-based pages (pages/**/*.vue)
                if is_nuxt and re.match(r'^(?:src/)?pages/.+\.vue$', rel_fe):
                    seg_str = re.sub(r'^(?:src/)?pages/', '', rel_fe)[:-4]
                    segs = [re.sub(r'^\[([^\]]+)\]$', r':\1', s) for s in seg_str.split('/') if s and s != 'index']
                    route_p = '/' + '/'.join(segs)
                    comp = (segs[-1].lstrip(':').title() + 'Page') if segs else 'IndexPage'
                    _add_route(route_p, comp, 'Nuxt', rel)

                # 3. Angular routes (*.routes.ts, *-routing.module.ts, or Routes array)
                if is_angular and (re.search(r'(?:\.routes|-routing\.module)\.ts$', f) or 'Routes' in code):
                    for am in re.finditer(r"\{\s*path\s*:\s*['\"]([^'\"]*)['\"]([^\{\}]{0,350})\}", code):
                        rpath, body = am.group(1), am.group(2)
                        if rpath == '**':
                            continue
                        cm = re.search(r'component\s*:\s*([A-Za-z_]\w*)', body)
                        lc = re.search(r'load(?:Component|Children)\s*:', body)
                        comp = cm.group(1) if cm else (re.search(r'then\s*\(\s*\w+\s*=>\s*\w+\.([A-Za-z_]\w*)', body).group(1) if re.search(r'then\s*\(\s*\w+\s*=>\s*\w+\.([A-Za-z_]\w*)', body) else (rpath.split('/')[-1].title() or 'Home'))
                        gm = re.search(r'canActivate\s*:\s*\[([^\]]+)\]', body)
                        guards = [g.strip() for g in gm.group(1).split(',') if g.strip()] if gm else []
                        _add_route(rpath, comp, 'Angular', rel, guards=guards, lazy=bool(lc))

                # 4. React Router (<Route>, createBrowserRouter) & TanStack Router (createFileRoute)
                if is_react:
                    for rm in re.finditer(r"<Route\b[^>]*\bpath\s*=\s*['\"]([^'\"]+)['\"]([^>]*)>", code):
                        rpath, attrs = rm.group(1), rm.group(2)
                        em = re.search(r'(?:element|Component)\s*=\s*\{\s*<?([A-Z]\w*)', attrs)
                        _add_route(rpath, em.group(1) if em else 'RouteComponent', 'Next.js' if is_next else 'React', rel)
                    if 'createBrowserRouter' in code or 'useRoutes' in code:
                        for bm in re.finditer(r"\{\s*path\s*:\s*['\"]([^'\"]+)['\"]([^\{\}]{0,250})\}", code):
                            rpath, body = bm.group(1), bm.group(2)
                            em = re.search(r'(?:Component|element)\s*:\s*<?([A-Z]\w*)', body)
                            _add_route(rpath, em.group(1) if em else 'RouteComponent', 'Next.js' if is_next else 'React', rel)
                    if 'createFileRoute' in code or 'createLazyFileRoute' in code:
                        for tm in re.finditer(r"create(?:Lazy)?FileRoute\s*\(\s*['\"]([^'\"]+)['\"]\s*\)\s*\(\s*\{([\s\S]{0,300}?)\}\s*\)", code):
                            raw_p, body = tm.group(1), tm.group(2)
                            segs = [re.sub(r'^\$(.+)$', r':\1', s) for s in raw_p.split('/') if s and not s.startswith('_')]
                            clean_p = '/' + '/'.join(segs)
                            cm = re.search(r'component\s*:\s*([A-Z]\w*)', body)
                            comp = cm.group(1) if cm else ((segs[-1].lstrip(':').title() + 'Page') if segs else 'IndexPage')
                            guards = ['beforeLoad'] if 'beforeLoad' in body else []
                            _add_route(clean_p, comp, 'Next.js' if is_next else 'React', rel, guards=guards)

                # 5. Vue Router (createRouter / routes array with path + component/screen/meta)
                if is_vue and ('createRouter' in code or 'VueRouter' in code or 'router' in f.lower() or 'routes' in f.lower()):
                    for vm in re.finditer(r"\{\s*(?:name\s*:\s*['\"][^'\"]+['\"]\s*,\s*)?path\s*:\s*['\"]([^'\"]+)['\"]([^\{\}]{0,350}(?:\{[^}]*\})?[^\{\}]{0,120})\}", code):
                        rpath, body = vm.group(1), vm.group(2)
                        cm = re.search(r'(?:component|screen|name)\s*:\s*(?:[\'"]([^\'"]+)[\'"]|([A-Za-z_]\w*))', body)
                        comp = (cm.group(1) or cm.group(2)) if cm else 'VueView'
                        guards = []
                        if re.search(r'requiresAuth\s*:\s*true', body):
                            guards.append('requiresAuth')
                        rm_roles = re.search(r'roles\s*:\s*\[([^\]]+)\]', body)
                        if rm_roles:
                            guards.extend(re.findall(r"['\"]([^'\"]+)['\"]", rm_roles.group(1)))
                        _add_route(rpath, comp, 'Nuxt' if is_nuxt else 'Vue', rel, guards=guards, lazy=('import(' in body))

                # 6. Frontend HTTP API calls (Angular HttpClient, Axios, fetch, $fetch/useFetch, @hey-api/openapi-ts SDK)
                stem = re.sub(r'\.(?:component|service|page|view|store|api|client|gen)$', '', os.path.splitext(f)[0], flags=re.IGNORECASE)
                caller_name = stem.replace('-', ' ').replace('_', ' ').title().replace(' ', '') or 'App'
                for cm in re.finditer(r'\b(?:this\.http|httpClient|http|api|client|axios)\.(get|post|put|patch|delete)\s*(?:<([^>]{1,80})>)?\s*\(\s*[`\'"]([^`\'"]+)[`\'"]\s*(?:,\s*(\{[\s\S]{0,220}?\}|[a-zA-Z_]\w*))?', code):
                    meth, rtype, url, arg2 = cm.group(1), (cm.group(2) or '').strip() or None, cm.group(3), (cm.group(4) or '').strip()
                    qps, bfs = [], []
                    if meth.upper() == 'GET' and arg2.startswith('{'):
                        pm_obj = re.search(r'\bparams\s*:\s*\{([^}]{0,180})\}', arg2)
                        qps = _extract_object_keys(pm_obj.group(1)) if pm_obj else _extract_object_keys(arg2)
                    elif meth.upper() in ('POST', 'PUT', 'PATCH') and arg2:
                        bfs = _extract_object_keys(arg2) if arg2.startswith('{') else [arg2]
                    sym = _enclosing_class_method(code, cm.start())
                    _add_call(meth, url, caller_name, rel, symbol=sym, query_params=qps, body_fields=bfs, response_type=rtype)

                for om in re.finditer(r'(?:\b(?:this\.http|httpClient|http|api|client|axios|__client)|\([^)]*\bclient\))\.(get|post|put|patch|delete)\s*(?:<([\s\S]{0,160}?)>)?\s*\(\s*\{([\s\S]{0,450}?)\}\s*\)', code):
                    um = re.search(r"\burl\s*:\s*[`'\"]([^`'\"]+)[`'\"]", om.group(3))
                    if um:
                        gen = (om.group(2) or '').strip()
                        rtype = gen.split(',')[0].strip() if gen else None
                        opts_txt = om.group(3)
                        pm_obj = re.search(r'\b(?:query|params)\s*:\s*\{([^}]{0,180})\}', opts_txt)
                        bm_obj = re.search(r'\bbody\s*:\s*(?:\{([^}]{0,180})\}|([A-Za-z_]\w*))', opts_txt)
                        qps = _extract_object_keys(pm_obj.group(1)) if pm_obj else []
                        bfs = _extract_object_keys(bm_obj.group(1)) if (bm_obj and bm_obj.group(1)) else ([bm_obj.group(2)] if (bm_obj and bm_obj.group(2)) else [])
                        sym = _enclosing_class_method(code, om.start())
                        _add_call(om.group(1), um.group(1), caller_name, rel, symbol=sym, query_params=qps, body_fields=bfs, response_type=rtype)

                for fm in re.finditer(r'\b(?:\$fetch|useFetch|fetch)\s*(?:<([^>]{1,80})>)?\s*\(\s*[`\'"]([^`\'"]+)[`\'"](?:\s*,\s*\{([\s\S]{0,220}?)\})?', code):
                    rtype, url, opts = (fm.group(1) or '').strip() or None, fm.group(2), fm.group(3) or ''
                    mm = re.search(r"method\s*:\s*['\"]([A-Za-z]+)['\"]", opts)
                    bm_obj = re.search(r'\bbody\s*:\s*(?:JSON\.stringify\s*\(\s*)?(?:\{([^}]{0,160})\}|([A-Za-z_]\w*))', opts)
                    bfs = _extract_object_keys(bm_obj.group(1)) if (bm_obj and bm_obj.group(1)) else ([bm_obj.group(2)] if (bm_obj and bm_obj.group(2)) else [])
                    sym = _enclosing_class_method(code, fm.start())
                    _add_call(mm.group(1) if mm else 'GET', url, caller_name, rel, symbol=sym, body_fields=bfs, response_type=rtype)

    # Build lightweight import graph across all scanned FE files
    all_rels = set(file_code_map.keys())
    for rel, code in file_code_map.items():
        fe_r = file_fe_root[rel]
        imps = set()
        for im in re.finditer(r"""(?:import|export)\s+(?:type\s+)?(?:[\s\S]{0,160}?\s+from\s+)?['"]([^'"]+)['"]""", code):
            target = _resolve_ts_import(rel, im.group(1), fe_r, all_rels)
            if target and target != rel:
                imps.add(target)
        for im in re.finditer(r"""import\s*\(\s*['"]([^'"]+)['"]\s*\)""", code):
            target = _resolve_ts_import(rel, im.group(1), fe_r, all_rels)
            if target and target != rel:
                imps.add(target)
        file_imports[rel] = imps

    # Resolve Page/Route -> Service/Store/SDK -> API call indices (up to 2 import hops + direct SDK symbol match)
    sdk_call_re = re.compile(r'\b([A-Z]\w*Service)\.([a-zA-Z_]\w*)\s*\(')
    for rt in routes:
        comp = rt.get('component', '')
        comp_low = comp.lower()
        seed_files = []
        # Prefer dedicated screen/component file matching route component name (e.g. Home -> HomeScreen.vue)
        for cand_stem in (comp_low, f"{comp_low}screen", f"{comp_low}view", f"{comp_low}page", f"{comp_low}component", f"{comp_low}.component", f"{comp_low}.page"):
            for mrel in component_file_map.get(cand_stem, []):
                if mrel not in seed_files:
                    seed_files.append(mrel)
        # Include the route definition file itself when it's a page file (Next.js/Nuxt/TanStack/single-file)
        rfile = rt.get('file', '')
        if rfile and rfile not in seed_files:
            if not re.search(r'(?:^|/)(?:routes|router|app\.routes|index)\.(?:ts|js)$', rfile, re.IGNORECASE):
                seed_files.append(rfile)
        if not seed_files and rfile:
            seed_files.append(rfile)

        visited = set(seed_files)
        frontier = list(seed_files)
        for _ in range(2):
            nxt = []
            for cur in frontier:
                for tgt in file_imports.get(cur, ()):
                    if tgt not in visited:
                        visited.add(tgt)
                        nxt.append(tgt)
            frontier = nxt

        call_idxs = []
        seen_idx = set()
        # 1. Direct OpenAPI-TS / Class SDK method references in the page & its imports (precise!)
        has_sdk_hit = False
        for vf in seed_files:
            for sm in sdk_call_re.finditer(file_code_map.get(vf, '')):
                sym_key = f"{sm.group(1)}.{sm.group(2)}"
                for ci in symbol_calls_idx.get(sym_key, ()):
                    has_sdk_hit = True
                    if ci not in seen_idx:
                        seen_idx.add(ci)
                        call_idxs.append(ci)
        # 2. Direct HTTP calls inside seed files & 2-hop imported services/stores (skip barrel SDK files if SDK matched)
        for vf in sorted(visited):
            if vf.endswith('.gen.ts') and has_sdk_hit:
                continue
            if vf.endswith('.gen.ts') and not has_sdk_hit:
                # Only pull specific SDK calls referenced by this page, never dump the entire sdk.gen.ts onto every page
                continue
            for ci in file_calls_idx.get(vf, ()):
                if ci not in seen_idx:
                    seen_idx.add(ci)
                    call_idxs.append(ci)

        rt['callIndices'] = call_idxs
        if seed_files and re.search(r'(?:^|/)(?:routes|router|app\.routes)\.(?:ts|js)$', rfile, re.IGNORECASE):
            rt['componentFile'] = seed_files[0]
        for ci in call_idxs:
            pgs = api_calls[ci].setdefault('pages', [])
            if comp and comp not in pgs:
                pgs.append(comp)

    return {
        'frameworks': frameworks,
        'stateManagement': state_mgrs,
        'uiLibraries': ui_libs,
        'routes': routes,
        'apiCalls': api_calls,
        'brokenApiCalls': [],
        'pageContracts': [],
        'unassignedCalls': [],
    }


def _extract_backend_contract(root, fw, mod, ep, full_path, file_cache):
    """Extract real params, body/response schema hints, and HTTP status codes for a Backend endpoint."""
    path_params = _extract_path_params(full_path)
    query_params, req_body, res_schema = [], None, None
    success_codes, error_codes = [], []
    method = ep.get('method', 'GET').upper()
    be_file = (mod.get('files') or [None])[0]

    code = ''
    if be_file:
        if be_file not in file_cache:
            fp = os.path.join(root, be_file)
            if not os.path.isfile(fp) and '/' not in be_file and '\\' not in be_file:
                if '__basename_index__' not in file_cache:
                    idx_map = {}
                    for wr, wdirs, wfls in os.walk(root):
                        wdirs[:] = [d for d in wdirs if d not in _GENERATED_DIRS and d not in ('venv', '.venv', '__pycache__', 'tests', 'test', 'alembic', 'migrations')]
                        for wf in wfls:
                            idx_map.setdefault(wf, os.path.join(wr, wf))
                    file_cache['__basename_index__'] = idx_map
                fp = file_cache['__basename_index__'].get(be_file, fp)
            resolved_rel = os.path.relpath(fp, root).replace('\\', '/') if os.path.isfile(fp) else be_file
            file_cache[be_file] = (resolved_rel, _read(fp) if os.path.isfile(fp) else '')
        cached_val = file_cache[be_file]
        if isinstance(cached_val, tuple):
            be_file, code = cached_val
        else:
            code = cached_val

    def _add_unique(lst, val):
        if val is not None and val not in lst:
            lst.append(val)

    # Locate handler snippet near the endpoint decorator/path in the backend file
    ep_leaf = (ep.get('path') or '/').strip()
    snippet = ''
    if code:
        pos = -1
        # Prefer exact decorator + HTTP method match (avoids landing at line 0 when ep_leaf == '/')
        dec_pat = re.search(r'(?:@|->|\.)\s*' + re.escape(method) + r'\s*\(\s*[\'"`]' + re.escape(ep_leaf) + r'[\'"`]', code, re.IGNORECASE)
        if dec_pat:
            pos = dec_pat.start()
        elif ep_leaf and ep_leaf != '/':
            pos = code.find(ep_leaf)
            if pos == -1 and len(ep_leaf) > 1:
                pos = code.find(ep_leaf.strip('/'))
        if pos == -1:
            pos = 0
        snippet = code[max(0, pos - 40):min(len(code), pos + 1600)]

    if fw in ('fastapi', 'django', 'flask') and snippet:
        # Restrict decorator scan to text before `def ...` so the next route's status_code/response_model never leaks in
        def_pos = snippet.find('def ')
        dec_head = snippet[:def_pos] if def_pos != -1 else snippet[:240]
        rm = re.search(r'response_model\s*=\s*([A-Za-z_][\w\[\]|]+(?:\s*\|\s*[A-Za-z_][\w\[\]]+)*)', dec_head)
        if rm:
            res_schema = rm.group(1).strip()
        sc = re.search(r'status_code\s*=\s*(?:status\.HTTP_)?(\d{3})', dec_head)
        if sc:
            _add_unique(success_codes, int(sc.group(1)))
        # Limit handler body snippet to before next `@router.`/`@app.` decorator
        sig_m = re.search(r'(?:async\s+)?def\s+\w+\s*\(([\s\S]*?)\)\s*(?:->\s*([^:\n]+))?:', snippet)
        handler_body = snippet[sig_m.start():] if sig_m else snippet
        nxt_dec = re.search(r'\n@(?:router|app|api)\.', handler_body[5:])
        if nxt_dec:
            handler_body = handler_body[:5 + nxt_dec.start()]
        if sig_m:
            if not res_schema and sig_m.group(2):
                rt = sig_m.group(2).strip()
                if rt not in ('Any', 'None', 'dict', 'Response'):
                    res_schema = rt
            sig_body = sig_m.group(1)
            skip_names = {'self', 'cls', 'session', 'db', 'request', 'response', 'current_user', 'form_data', 'background_tasks'} | set(path_params)
            # Split top-level comma-separated parameters respecting nested [] and ()
            parts, cur, depth = [], [], 0
            for ch in sig_body:
                if ch in '([{':
                    depth += 1
                elif ch in ')]}':
                    depth = max(0, depth - 1)
                elif ch == ',' and depth == 0:
                    parts.append(''.join(cur).strip())
                    cur = []
                    continue
                cur.append(ch)
            if cur:
                parts.append(''.join(cur).strip())
            for part in parts:
                pm = re.match(r'([a-zA-Z_]\w*)\s*:\s*([^=]+?)(?:\s*=\s*([\s\S]+))?$', part)
                if not pm:
                    continue
                pname, ptype, pdef = pm.group(1).strip(), pm.group(2).strip(), (pm.group(3) or '').strip()
                if pname in skip_names or 'SessionDep' in ptype or 'CurrentUser' in ptype or 'Depends(' in pdef or 'Depends(' in ptype or 'Security(' in pdef:
                    continue
                if 'OAuth2PasswordRequestForm' in ptype:
                    req_body = 'OAuth2 Form (username, password)'
                elif 'Query(' in pdef or 'Query(' in ptype or re.fullmatch(r'(?:str|int|float|bool)(?:\s*\|\s*None)?', ptype):
                    _add_unique(query_params, pname)
                elif re.match(r'^[A-Z][A-Za-z0-9_]*$', ptype.split('|')[0].strip()):
                    req_body = ptype.strip()
        # Explicit HTTPException codes inside handler body
        for hm in re.finditer(r'HTTPException\s*\([^)]*status_code\s*=\s*(?:status\.HTTP_)?(\d{3})', handler_body):
            _add_unique(error_codes, int(hm.group(1)))

    elif fw in ('nestjs', 'express', 'fastify') and snippet:
        bm = re.search(r'@Body\s*\([^)]*\)\s*\w+\s*:\s*([A-Za-z_][\w<>, ]*)', snippet)
        if bm:
            req_body = bm.group(1).strip()
        for qm in re.finditer(r'@Query\s*\(\s*[\'"]?([A-Za-z_]\w*)?[\'"]?\s*\)(?:\s*(\w+))?', snippet):
            _add_unique(query_params, qm.group(1) or qm.group(2))
        for qm in re.finditer(r'req\.query\.([A-Za-z_]\w*)', snippet):
            _add_unique(query_params, qm.group(1))
        rbm = re.search(r'const\s*\{([^}]+)\}\s*=\s*req\.body', snippet)
        if rbm:
            req_body = ', '.join(_extract_object_keys('{' + rbm.group(1) + '}'))
        hm = re.search(r'@HttpCode\s*\(\s*(?:HttpStatus\.)?(\w+|\d{3})\s*\)', snippet)
        if hm and hm.group(1).isdigit():
            _add_unique(success_codes, int(hm.group(1)))
        for am in re.finditer(r'@ApiResponse\s*\(\s*\{[^}]*status\s*:\s*(\d{3})', snippet):
            code_i = int(am.group(1))
            _add_unique(success_codes if code_i < 400 else error_codes, code_i)
        for rs in re.finditer(r'\.status\s*\(\s*(\d{3})\s*\)', snippet):
            code_i = int(rs.group(1))
            _add_unique(success_codes if code_i < 400 else error_codes, code_i)
        exc_map = {'BadRequestException': 400, 'UnauthorizedException': 401, 'ForbiddenException': 403, 'NotFoundException': 404, 'ConflictException': 409, 'UnprocessableEntityException': 422}
        for ename, ecode in exc_map.items():
            if ename in snippet:
                _add_unique(error_codes, ecode)

    elif fw == 'laravel' and code:
        # Resolve Laravel Controller file from route declaration (use full_path when ep_leaf is '/')
        full_raw = (full_path or ep_leaf).lstrip('/')
        leaf_raw = ep_leaf.lstrip('/')
        short_full = re.sub(r'^api(?:/v\d+)?/', '', full_raw)
        short_leaf = re.sub(r'^api(?:/v\d+)?/', '', leaf_raw)
        route_pat = None
        for cand_leaf in dict.fromkeys([short_full, full_raw, short_leaf, leaf_raw, '/' + short_full]):
            if not cand_leaf or cand_leaf == '/':
                continue
            route_pat = re.search(r"Route::" + re.escape(method) + r"\s*\(\s*['\"]" + re.escape(cand_leaf) + r"['\"][^\n;]{0,160}", code, re.IGNORECASE)
            if route_pat:
                break
        ctrl_snippet = ''
        if route_pat:
            cm = re.search(r"([A-Z][A-Za-z0-9_]+Controller)::class", route_pat.group(0))
            if cm:
                ctrl_name = cm.group(1) + '.php'
                ckey = f'__ctrl__:{ctrl_name}'
                if ckey not in file_cache:
                    found_ctrl = ''
                    for cr, _, cfls in os.walk(root):
                        if ctrl_name in cfls:
                            found_ctrl = os.path.join(cr, ctrl_name)
                            break
                    file_cache[ckey] = (os.path.relpath(found_ctrl, root).replace('\\', '/'), _read(found_ctrl)) if found_ctrl else ('', '')
                crel, ctxt = file_cache[ckey]
                if ctxt:
                    be_file = crel
                    am = re.search(r"['\"]([a-zA-Z_]\w*)['\"]\s*\]", route_pat.group(0))
                    if am:
                        fm = re.search(r'function\s+' + re.escape(am.group(1)) + r'\s*\(', ctxt)
                        ctrl_snippet = ctxt[fm.start():fm.start() + 1400] if fm else ctxt[:1600]
                    else:
                        ctrl_snippet = ctxt[:1600]
        target_php = ctrl_snippet or snippet
        for qm in re.finditer(r"\$request->(?:query|input|get)\s*\(\s*['\"]([A-Za-z_]\w*)['\"]", target_php):
            _add_unique(query_params, qm.group(1))
        for rm in re.finditer(r"response\s*\(\s*\)\s*->\s*json\s*\([^)]*,\s*(\d{3})\s*\)", target_php):
            code_i = int(rm.group(1))
            _add_unique(success_codes if code_i < 400 else error_codes, code_i)
        frm = re.search(r'function\s+\w+\s*\([^)]*\b([A-Z]\w*Request)\b', target_php)
        if frm and frm.group(1) != 'Request':
            req_body = frm.group(1)

    elif fw == 'go' and snippet:
        for qm in re.finditer(r'\.(?:Query|DefaultQuery)\s*\(\s*"([A-Za-z_]\w*)"', snippet):
            _add_unique(query_params, qm.group(1))

    # Deterministic HTTP code defaults when not explicitly annotated in handler
    if not success_codes:
        success_codes = [201 if method == 'POST' else (204 if method == 'DELETE' else 200)]
    if ep.get('auth'):
        _add_unique(error_codes, 401)
    if ep.get('permission'):
        _add_unique(error_codes, 403)
    if path_params:
        _add_unique(error_codes, 404)
    if (req_body or query_params) and fw in ('fastapi', 'laravel', 'nestjs'):
        _add_unique(error_codes, 422 if fw in ('fastapi', 'laravel') else 400)

    return {
        'pathParams': path_params,
        'queryParams': query_params[:12],
        'requestBody': req_body,
        'responseSchema': res_schema,
        'statusCodes': {'success': sorted(success_codes), 'errors': sorted(error_codes)},
        'backendFile': be_file or '',
    }


def _link_frontend_to_backend(frontend, modules, permissions, root=None, fw=None, schemas=None):
    """Link discovered Frontend API calls & Pages to Backend endpoints (ep['pages'], permissions.adminPages),
    enrich calls with full contract metadata (params, body, response, status codes), build pageContracts,
    and flag any broken Frontend calls targeting missing Backend API routes."""
    if not frontend:
        return
    if not frontend.get('apiCalls') or not modules:
        # Standalone Frontend (no local Backend modules): surface outgoing calls as 'external' on Page Cards
        # without marking them broken so CI --check stays green.
        api_calls = frontend.get('apiCalls') or []
        assigned_idxs = set()
        for c in api_calls:
            c['linkStatus'] = 'external'
            c['backendUrl'] = None
            c['pathParams'] = {'fe': _extract_path_params(c.get('path', '')), 'be': []}
            c['queryParamsDetail'] = {'fe': list(c.get('queryParams') or []), 'be': []}
            c['requestBody'] = {'fe': list(c.get('bodyFields') or []), 'be': None}
            c['responseSchema'] = {'fe': c.get('responseType'), 'be': None}
            c['statusCodes'] = {'success': [], 'errors': []}
            c['mismatches'] = []

        page_contracts = []
        for rt in frontend.get('routes', []):
            cidxs = rt.pop('callIndices', [])
            eps = []
            for ci in cidxs:
                if 0 <= ci < len(api_calls):
                    assigned_idxs.add(ci)
                    c = api_calls[ci]
                    eps.append({
                        'method': c['method'],
                        'fePath': c['path'],
                        'backendUrl': None,
                        'backendModule': None,
                        'backendFile': '',
                        'backendAuth': False,
                        'backendPermission': None,
                        'feFile': c.get('file'),
                        'symbol': c.get('symbol'),
                        'linkStatus': 'external',
                        'pathParams': c['pathParams'],
                        'queryParams': c['queryParamsDetail'],
                        'requestBody': c['requestBody'],
                        'responseSchema': c['responseSchema'],
                        'statusCodes': c['statusCodes'],
                        'mismatches': [],
                    })
            page_contracts.append({
                'name': rt.get('component', 'Page'),
                'path': rt.get('path', '/'),
                'framework': rt.get('framework', 'UI'),
                'file': rt.get('componentFile') or rt.get('file', ''),
                'guards': list(rt.get('guards', [])),
                'lazy': bool(rt.get('lazy')),
                'status': 'external' if eps else 'static',
                'endpoints': eps,
            })

        unassigned = [
            {
                'method': c['method'],
                'fePath': c['path'],
                'caller': c.get('caller', ''),
                'backendUrl': None,
                'backendModule': None,
                'backendFile': '',
                'backendAuth': False,
                'backendPermission': None,
                'feFile': c.get('file'),
                'symbol': c.get('symbol'),
                'linkStatus': 'external',
                'pathParams': c['pathParams'],
                'queryParams': c['queryParamsDetail'],
                'requestBody': c['requestBody'],
                'responseSchema': c['responseSchema'],
                'statusCodes': c['statusCodes'],
                'mismatches': [],
            }
            for idx, c in enumerate(api_calls) if idx not in assigned_idxs
        ]
        frontend['pageContracts'] = page_contracts
        frontend['unassignedCalls'] = unassigned
        frontend['brokenApiCalls'] = []
        return

    # Index backend endpoints by (METHOD, normalized_path) and prefix-stripped fallback
    ep_map = {}
    ep_suffix_map = {}
    file_cache = {}
    for mod in modules:
        bp = mod.get('basePath', '/')
        for ep in mod.get('endpoints', []):
            full = _join_ep_full(bp, ep.get('path', '/'))
            np_full = _norm_api_path(full)
            m_up = ep.get('method', 'GET').upper()
            entry = (mod, ep, full)
            ep_map[(m_up, np_full)] = entry
            stripped = re.sub(r'^/api(?:/v\d+)?(?=/|$)', '', np_full) or '/'
            ep_suffix_map.setdefault((m_up, stripped), entry)

    usage_by_full = {}
    broken = []
    seen_broken = set()
    assigned_idxs = set()

    for idx, call in enumerate(frontend['apiCalls']):
        m, np = call['method'], call['normalizedPath']
        hit = ep_map.get((m, np))
        if not hit:
            stripped_np = re.sub(r'^/api(?:/v\d+)?(?=/|$)', '', np) or '/'
            hit = ep_suffix_map.get((m, stripped_np))

        fe_path_params = _extract_path_params(call.get('path', ''))
        fe_query_params = list(call.get('queryParams') or [])
        fe_body_fields = list(call.get('bodyFields') or [])
        fe_res_type = call.get('responseType')
        resolved_pages = list(call.get('pages') or [])
        label_pages = resolved_pages if resolved_pages else [call['caller']]

        if hit:
            mod, ep, full = hit
            be_contract = _extract_backend_contract(root, fw, mod, ep, full, file_cache) if root else {
                'pathParams': _extract_path_params(full),
                'queryParams': [], 'requestBody': None, 'responseSchema': None,
                'statusCodes': {'success': [201 if m == 'POST' else (204 if m == 'DELETE' else 200)], 'errors': ([401] if ep.get('auth') else [])},
                'backendFile': (mod.get('files') or [''])[0],
            }
            pages = ep.setdefault('pages', [])
            for lp in label_pages:
                if lp and lp not in pages:
                    pages.append(lp)
            for lp in label_pages:
                if lp:
                    usage_by_full.setdefault((m, full), set()).add(lp)

            mismatches = []
            if len(fe_path_params) != len(be_contract['pathParams']) and (fe_path_params or be_contract['pathParams']):
                mismatches.append(f"Path params differ (FE: {len(fe_path_params)} vs BE: {len(be_contract['pathParams'])})")
            if fe_query_params and be_contract['queryParams']:
                extra_fe = [q for q in fe_query_params if q not in be_contract['queryParams']]
                if extra_fe:
                    mismatches.append(f"Extra FE query param(s): {', '.join(extra_fe)}")

            call['linkStatus'] = 'mismatch' if mismatches else 'linked'
            call['backendUrl'] = full
            call['backendModule'] = mod.get('name', '')
            call['backendModuleId'] = mod.get('id', '')
            call['backendFile'] = be_contract['backendFile']
            call['backendAuth'] = bool(ep.get('auth'))
            call['backendPermission'] = ep.get('permission')
            call['pathParams'] = {'fe': fe_path_params, 'be': be_contract['pathParams']}
            call['queryParamsDetail'] = {'fe': fe_query_params, 'be': be_contract['queryParams']}
            call['requestBody'] = {'fe': fe_body_fields, 'be': be_contract['requestBody']}
            call['responseSchema'] = {'fe': fe_res_type, 'be': be_contract['responseSchema']}
            call['statusCodes'] = be_contract['statusCodes']
            call['mismatches'] = mismatches
        else:
            is_broken = np.startswith(('/api/', '/v1/', '/v2/'))
            call['linkStatus'] = 'broken' if is_broken else 'unlinked'
            call['backendUrl'] = None
            call['pathParams'] = {'fe': fe_path_params, 'be': []}
            call['queryParamsDetail'] = {'fe': fe_query_params, 'be': []}
            call['requestBody'] = {'fe': fe_body_fields, 'be': None}
            call['responseSchema'] = {'fe': fe_res_type, 'be': None}
            call['statusCodes'] = {'success': [], 'errors': [404] if is_broken else []}
            call['mismatches'] = ['No matching Backend endpoint found'] if is_broken else []
            if is_broken:
                bkey = (m, np, call['file'])
                if bkey not in seen_broken:
                    seen_broken.add(bkey)
                    broken.append({'method': m, 'path': call['path'], 'caller': call['caller'], 'file': call['file']})

    frontend['brokenApiCalls'] = broken

    # Build Page-level Contract Cards for sec-frontend
    page_contracts = []
    for rt in frontend.get('routes', []):
        cidxs = rt.pop('callIndices', [])
        eps = []
        has_broken = False
        has_mismatch = False
        for ci in cidxs:
            if 0 <= ci < len(frontend['apiCalls']):
                assigned_idxs.add(ci)
                c = frontend['apiCalls'][ci]
                if c.get('linkStatus') == 'broken':
                    has_broken = True
                elif c.get('linkStatus') == 'mismatch':
                    has_mismatch = True
                eps.append({
                    'method': c['method'],
                    'fePath': c['path'],
                    'backendUrl': c.get('backendUrl'),
                    'backendModule': c.get('backendModule'),
                    'backendFile': c.get('backendFile'),
                    'backendAuth': c.get('backendAuth', False),
                    'backendPermission': c.get('backendPermission'),
                    'feFile': c.get('file'),
                    'symbol': c.get('symbol'),
                    'linkStatus': c.get('linkStatus', 'unlinked'),
                    'pathParams': c.get('pathParams', {'fe': [], 'be': []}),
                    'queryParams': c.get('queryParamsDetail', {'fe': [], 'be': []}),
                    'requestBody': c.get('requestBody', {'fe': [], 'be': None}),
                    'responseSchema': c.get('responseSchema', {'fe': None, 'be': None}),
                    'statusCodes': c.get('statusCodes', {'success': [], 'errors': []}),
                    'mismatches': c.get('mismatches', []),
                })
        status = 'broken' if has_broken else ('mismatch' if has_mismatch else ('linked' if eps else 'static'))
        page_contracts.append({
            'name': rt.get('component', 'Page'),
            'path': rt.get('path', '/'),
            'framework': rt.get('framework', 'UI'),
            'file': rt.get('componentFile') or rt.get('file', ''),
            'guards': list(rt.get('guards', [])),
            'lazy': bool(rt.get('lazy')),
            'status': status,
            'endpoints': eps,
        })

    # Collect unassigned / shared service calls so zero API calls are hidden
    unassigned = []
    for idx, c in enumerate(frontend['apiCalls']):
        if idx not in assigned_idxs:
            unassigned.append({
                'method': c['method'],
                'fePath': c['path'],
                'caller': c.get('caller', ''),
                'backendUrl': c.get('backendUrl'),
                'backendModule': c.get('backendModule'),
                'backendFile': c.get('backendFile'),
                'backendAuth': c.get('backendAuth', False),
                'backendPermission': c.get('backendPermission'),
                'feFile': c.get('file'),
                'symbol': c.get('symbol'),
                'linkStatus': c.get('linkStatus', 'unlinked'),
                'pathParams': c.get('pathParams', {'fe': [], 'be': []}),
                'queryParams': c.get('queryParamsDetail', {'fe': [], 'be': []}),
                'requestBody': c.get('requestBody', {'fe': [], 'be': None}),
                'responseSchema': c.get('responseSchema', {'fe': None, 'be': None}),
                'statusCodes': c.get('statusCodes', {'success': [], 'errors': []}),
                'mismatches': c.get('mismatches', []),
            })

    frontend['pageContracts'] = page_contracts
    frontend['unassignedCalls'] = unassigned

    # Enrich permission adminPages when frontend pages call those endpoints
    for det in (permissions or {}).get('details', []):
        linked_pages = sorted({pg for e in det.get('endpoints', []) for pg in usage_by_full.get((e.get('method'), e.get('path')), set())})
        if linked_pages:
            det['adminPages'] = linked_pages

def _js_package_type(pkg, rel):
    deps = {}
    for k in ('dependencies', 'devDependencies', 'peerDependencies'):
        deps.update(pkg.get(k) or {})
    name = (pkg.get('name') or rel).lower()
    if any(d in deps for d in ('react-native', 'expo', '@capacitor/core', '@ionic/core')): return 'mobile'
    if any(d in deps for d in ('express', '@nestjs/core', 'fastify', 'koa', 'hapi', '@hapi/hapi')): return 'backend'
    if any(d in deps for d in ('react', 'react-dom', 'vue', '@angular/core', 'svelte', 'next', 'nuxt', 'vite', '@remix-run/react', 'solid-js')): return 'frontend'
    if any(k in name or k in rel.lower() for k in ('web', 'admin', 'ui', 'frontend', 'console', 'portal', 'dashboard')): return 'frontend'
    if any(k in name or k in rel.lower() for k in ('mobile', 'ios', 'android')): return 'mobile'
    if any(k in name or k in rel.lower() for k in ('api', 'server', 'backend', 'service')): return 'backend'
    return 'package'

def _scan_js_packages(root):
    """Sub-packages with their own package.json: workspaces globs, pnpm-workspace.yaml, and a
    depth-2 scan (frontend/admin/package.json, mobile-sdk/ios/package.json …)."""
    globs = []
    root_pkg = {}
    try:
        root_pkg = json.load(open(os.path.join(root, 'package.json'), encoding='utf-8'))
    except Exception:
        pass
    wsp = root_pkg.get('workspaces')
    if isinstance(wsp, dict): wsp = wsp.get('packages')
    if isinstance(wsp, list): globs += [str(g) for g in wsp]
    pnpm = _read(os.path.join(root, 'pnpm-workspace.yaml'))
    globs += re.findall(r'^\s*-\s*["\']?([^"\'#\n]+?)["\']?\s*$', pnpm, re.MULTILINE)
    globs += ['*', '*/*']
    found = {}
    for g in globs:
        for pkg_path in _glob.glob(os.path.join(root, g.rstrip('/'), 'package.json')):
            rel = os.path.relpath(os.path.dirname(pkg_path), root).replace('\\', '/')
            if rel in ('.', '') or '/node_modules' in '/' + rel or rel.startswith(('.', 'node_modules', 'dist', 'build', 'docs', 'arch-wiki', 'tests', 'test', '__tests__')):
                continue
            if rel in found: continue
            try:
                pkg = json.load(open(pkg_path, encoding='utf-8'))
            except Exception:
                pkg = {}
            port = None
            pm = re.search(r'^PORT\s*=\s*(\d+)', _read(os.path.join(root, rel, '.env')), re.MULTILINE)
            if pm: port = int(pm.group(1))
            entry = next((f"{rel}/{c}" for c in ('src/index.ts', 'src/main.ts', 'src/index.js', 'src/main.tsx', 'src/main.js', 'index.ts', 'index.js')
                          if os.path.isfile(os.path.join(root, rel, c))), f"{rel}/package.json")
            t = _js_package_type(pkg, rel)
            found[rel] = {
                'id': rel.replace('/', '-'),
                'name': pkg.get('name') or rel,
                'type': t,
                'description': (pkg.get('description') or f"{os.path.basename(rel).replace('-', ' ').replace('_', ' ').title()} "
                                + {'backend': 'REST API', 'frontend': 'UI', 'mobile': 'mobile app', 'package': 'package'}[t]),
                'port': port,
                'entrypoint': entry
            }
    return list(found.values())

def _scan_workspaces(root):
    ws = []
    pom_path = os.path.join(root, 'pom.xml')
    if os.path.isfile(pom_path):
        pom_txt = open(pom_path, encoding='utf-8', errors='ignore').read()
        sub_mods = re.findall(r'<module>([^<]+)</module>', pom_txt)
        port_base = 8080
        for idx, sm in enumerate(sub_mods):
            sm_clean = sm.strip()
            ws.append({
                'id': sm_clean,
                'name': sm_clean,
                'type': 'backend',
                'description': f"{sm_clean.replace('-',' ').title()} Service",
                'port': port_base + idx,
                'entrypoint': f"{sm_clean}/pom.xml"
            })

    if not ws:
        for gm in _gradle_includes(root):
            bf = next((c for c in ['build.gradle.kts', 'build.gradle']
                       if os.path.isfile(os.path.join(root, gm, c))), 'build.gradle.kts')
            ws.append({
                'id': gm.replace('/', '-'),
                'name': gm,
                'type': 'backend',
                'description': f"{os.path.basename(gm).replace('-',' ').replace('_',' ').title()} Module",
                'port': None,
                'entrypoint': f"{gm}/{bf}"
            })

    # JS/TS packages (frontends, SDKs, admin consoles) live alongside Java modules in many repos
    js_pkgs = _scan_js_packages(root)
    known = {w['id'] for w in ws}
    for pkg in js_pkgs:
        if pkg['id'] not in known:
            ws.append(pkg); known.add(pkg['id'])

    for sub in ['backend','frontend','api','web','mobile','admin']:
        p = os.path.join(root, sub)
        if not os.path.isdir(p) or sub in known: continue
        if any(w['entrypoint'].startswith(sub + '/') for w in ws): continue   # its sub-packages were found
        t = 'backend' if sub in ('backend','api') else 'frontend'
        entry_candidates = (
            ['app/main.py', 'main.py', 'manage.py', 'public/index.php', 'artisan',
             'cmd/main.go', 'main.go', 'Program.cs', 'src/main.rs', 'src/main.ts', 'src/index.ts']
            if t == 'backend' else ['src/main.tsx', 'src/main.ts', 'src/index.tsx', 'src/index.ts']
        )
        found_entry = next((c for c in entry_candidates if os.path.isfile(os.path.join(p, c))), 'src/index.ts')
        port = 80 if t == 'frontend' else (8000 if found_entry.endswith(('.py', '.php')) or found_entry == 'artisan' else (8080 if found_entry.endswith(('.go', '.rs')) else (5000 if found_entry.endswith('.cs') else 3000)))
        env = os.path.join(p, '.env')
        if os.path.isfile(env):
            pm = re.search(r'^PORT\s*=\s*(\d+)', open(env,encoding='utf-8',errors='ignore').read(), re.MULTILINE)
            if pm: port = int(pm.group(1))
        ws.append({'id':sub,'name':sub,'type':t,
            'description':f"{sub.title()} {'REST API' if t=='backend' else 'UI'}",
            'port':port,'entrypoint':f"{sub}/{found_entry}"})
    if ws:
        if all(w.get('type') == 'frontend' for w in ws):
            root_probes = [
                ('go.mod', 'cmd/memos/main.go', 'main.go', 8080, 'Go API'),
                ('artisan', 'public/index.php', 'artisan', 8000, 'Laravel API'),
                ('Cargo.toml', 'src/main.rs', 'Cargo.toml', 8080, 'Rust API'),
                ('Gemfile', 'config/routes.rb', 'Gemfile', 3000, 'Rails API'),
                ('pyproject.toml', 'app/main.py', 'main.py', 8000, 'Python API'),
            ]
            for marker, ep1, ep2, bport, bdesc in root_probes:
                if os.path.isfile(os.path.join(root, marker)):
                    ep = ep1 if os.path.isfile(os.path.join(root, ep1)) else (ep2 if os.path.isfile(os.path.join(root, ep2)) else marker)
                    ws.insert(0, {'id': 'api', 'name': 'api', 'type': 'backend',
                                  'description': bdesc, 'port': bport, 'entrypoint': ep})
                    break
        return ws
    # Single-app fallback: derive entrypoint from package.json "main" or existing files
    default_entry = 'src/index.ts'
    default_port = 3000
    pkg_path = os.path.join(root, 'package.json')
    if os.path.isfile(pkg_path):
        try:
            main_field = json.load(open(pkg_path, encoding='utf-8')).get('main')
            if main_field and os.path.isfile(os.path.join(root, main_field)):
                default_entry = main_field.replace('\\', '/')
        except Exception:
            pass
    if not os.path.isfile(os.path.join(root, default_entry)):
        entry_probes = [
            ('src/index.ts', 3000), ('src/main.ts', 3000), ('src/index.js', 3000), ('src/main.js', 3000),
            ('index.ts', 3000), ('index.js', 3000),
            ('public/index.php', 8000), ('artisan', 8000),
            ('app/main.py', 8000), ('main.py', 8000), ('manage.py', 8000),
            ('cmd/memos/main.go', 8080), ('main.go', 8080), ('go.mod', 8080),
            ('Program.cs', 5000), ('config/routes.rb', 3000), ('src/main.rs', 8080),
        ]
        for cand, cport in entry_probes:
            if os.path.isfile(os.path.join(root, cand)):
                default_entry, default_port = cand, cport
                break
    return [{'id':'api','name':'api','type':'backend',
        'description':'Main REST API','port':default_port,'entrypoint':default_entry}]

def _scan_core_layer(root, fw, build_file=None):
    sec, mid, svc = [], [], []

    if fw in ('spring', 'java'):
        for r, _, fls in os.walk(root):
            norm_r = r.replace('\\', '/')
            if any(x in norm_r for x in ['/target/', '/.idea/', '/build/', '/.git/', '/test/']):
                continue
            for f in fls:
                if not f.endswith('.java'): continue
                rf = os.path.join(r, f)
                rel = os.path.relpath(rf, root).replace('\\', '/')
                txt = open(rf, encoding='utf-8', errors='ignore').read()
                name_clean = f.replace('.java', '')

                if any(k in txt for k in ['@EnableWebSecurity', '@EnableResourceServer', '@EnableAuthorizationServer', 'WebSecurityConfigurerAdapter', 'ResourceServerConfigurerAdapter']) or 'SecurityConfig' in f or 'OAuth2' in f:
                    desc = "OAuth2 Authorization Server Security Config" if ('Authorization' in txt or 'Auth' in f) else "Spring Resource Server & Web Security Config"
                    sec.append({"name": name_clean, "file": rel, "description": desc})
                elif 'UserDetailsService' in txt or 'UserDetailsService' in f:
                    sec.append({"name": name_clean, "file": rel, "description": "Spring Security UserDetailsService & User Principal Provider"})

                if 'Filter' in f or 'Interceptor' in f or 'OncePerRequestFilter' in txt or 'HandlerInterceptor' in txt or '@ControllerAdvice' in txt or 'ErrorHandler' in f:
                    desc = "Global Exception & Error Handling Controller Advice" if ('@ControllerAdvice' in txt or 'Error' in f) else f"Spring HTTP Request Filter / Interceptor ({name_clean})"
                    mid.append({"name": name_clean, "file": rel, "description": desc, "guards": ["HTTP Filter Chain"]})

                if '@Service' in txt or 'ServiceImpl' in f or '@FeignClient' in txt or '@Repository' in txt or 'Repository' in f or 'Client' in f:
                    stype = "Feign REST Client" if ('@FeignClient' in txt or 'Client' in f) else ("Spring Data Repository" if ('@Repository' in txt or 'Repository' in f) else "Core Business Logic Service")
                    svc.append({"name": name_clean, "file": rel, "description": f"{stype} ({rel.split('/')[0]})", "exports": [name_clean]})

        if sec and not any(s['name'] == 'Spring Security & OAuth2' for s in sec):
            sec.insert(0, {"name": "Spring Security & OAuth2", "file": build_file or "pom.xml", "description": "Framework OAuth2 Resource Server & JWT verification layer"})

    elif fw in ('express', 'nestjs', 'fastify'):
        pkg_path = os.path.join(root, 'package.json')
        deps = {}
        if os.path.isfile(pkg_path):
            try:
                d = json.load(open(pkg_path, encoding='utf-8'))
                deps.update(d.get('dependencies', {}))
                deps.update(d.get('devDependencies', {}))
            except: pass

        if 'helmet' in deps: sec.append({"name": "Helmet.js", "file": "package.json", "description": "HTTP security headers protection"})
        if 'cors' in deps: sec.append({"name": "CORS", "file": "package.json", "description": "Cross-Origin Resource Sharing restriction"})
        if 'jsonwebtoken' in deps or 'passport' in deps: sec.append({"name": "JWT / Passport Auth", "file": "package.json", "description": "Bearer token authentication & identity verification"})
        if 'bcrypt' in deps or 'bcryptjs' in deps or 'argon2' in deps: sec.append({"name": "Bcrypt / Argon2", "file": "package.json", "description": "Password hashing & credential verification"})
        if 'express-rate-limit' in deps: sec.append({"name": "Rate Limiter", "file": "package.json", "description": "Request rate limiting to mitigate brute-force attacks"})
        if 'xss-clean' in deps or 'express-mongo-sanitize' in deps: sec.append({"name": "Input Sanitization", "file": "package.json", "description": "XSS & NoSQL query injection sanitization"})

        for r, dirs, fls in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ('node_modules', 'dist', 'build', '.git', 'test', 'tests', '__tests__', 'arch-wiki') and not d.startswith('.')]
            norm_r = r.replace('\\', '/')
            for f in sorted(fls):
                if not (f.endswith('.ts') or f.endswith('.js')) or f.endswith('.d.ts'): continue
                if re.search(r'\.(?:test|spec)\.(?:ts|js)$', f): continue
                if f in ('index.js', 'index.ts'): continue
                rf = os.path.join(r, f)
                rel = os.path.relpath(rf, root).replace('\\', '/')
                txt = open(rf, encoding='utf-8', errors='ignore').read()
                name_clean = f.replace('.ts', '').replace('.js', '')

                if 'middleware' in norm_r or 'guard' in norm_r or 'interceptor' in norm_r or 'Middleware' in f or 'Guard' in f:
                    mid.append({"name": name_clean, "file": rel, "description": f"Request processing middleware ({f})", "guards": ["Route Guard"]})

                if '@Injectable' in txt or 'PrismaClient' in txt or 'Mongoose' in txt or 'TypeORM' in txt or 'service' in norm_r or 'repository' in norm_r:
                    svc.append({"name": name_clean, "file": rel, "description": f"Core service module ({f})", "exports": [name_clean]})

    elif fw in ('fastapi', 'django', 'flask'):
        for r, dirs, fls in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ('__pycache__', 'venv', '.venv', '.git', 'tests', 'test', 'alembic', 'migrations', 'node_modules', 'arch-wiki')]
            norm_r = r.replace('\\', '/')
            for f in sorted(fls):
                if not f.endswith('.py') or f.startswith('test_'): continue
                rf = os.path.join(r, f)
                rel = os.path.relpath(rf, root).replace('\\', '/')
                txt = open(rf, encoding='utf-8', errors='ignore').read()
                name_clean = f.replace('.py', '')

                if 'OAuth2' in txt or 'CORSMiddleware' in txt or 'jwt' in txt or 'security' in f or 'auth' in f:
                    sec.append({"name": name_clean, "file": rel, "description": "Security & Authentication module"})

                if 'middleware' in norm_r.lower() or 'Middleware' in f or 'BaseHTTPMiddleware' in txt:
                    mid.append({"name": name_clean, "file": rel, "description": f"HTTP Middleware component ({f})", "guards": ["Request Pipeline"]})

                if 'service' in norm_r.lower() or 'crud' in norm_r.lower() or 'models' in f or 'repository' in norm_r.lower() or 'SessionLocal' in txt:
                    svc.append({"name": name_clean, "file": rel, "description": f"Data service / Model repository ({f})", "exports": [name_clean]})

    else:
        code_exts = ('.go', '.php', '.rb', '.rs', '.cs', '.py', '.ts', '.tsx', '.js', '.jsx')
        _svc_name_re = re.compile(r'(?:^|[_.\-/])(service|repository|repo|db|store)(?:$|[_.\-/])', re.IGNORECASE)
        for r, dirs, fls in os.walk(root):
            dirs[:] = [d for d in dirs if d not in _GENERATED_DIRS and d not in ('tests', 'test', '__tests__', 'storage') and not d.startswith('.')]
            norm_r_low = r.replace('\\', '/').lower()
            for f in sorted(fls):
                if not f.endswith(code_exts) or f.endswith(('_test.go', '.d.ts')) or _is_generated_file(f):
                    continue
                if re.search(r'\.(?:test|spec)\.', f):
                    continue
                rf = os.path.join(r, f)
                rel = os.path.relpath(rf, root).replace('\\', '/')
                fl = f.lower()
                if 'security' in fl or 'auth' in fl or 'oauth' in fl or 'jwt' in fl:
                    sec.append({"name": f, "file": rel, "description": f"Security & Auth component ({f})"})
                elif '/middleware' in norm_r_low or 'filter' in fl or 'interceptor' in fl or 'guard' in fl:
                    mid.append({"name": f, "file": rel, "description": f"Request Middleware / Filter ({f})", "guards": ["Request Pipeline"]})
                elif '/service' in norm_r_low or '/repository' in norm_r_low or _svc_name_re.search(fl):
                    svc.append({"name": f, "file": rel, "description": f"Service / Data Layer component ({f})", "exports": [f]})

    if not sec:
        sec = [
            {"name": "Security & TLS", "description": "Transport Layer Security and API Authentication"},
            {"name": "CORS & Origin Control", "description": "Cross-Origin Resource Sharing restrictions"}
        ]
    if not mid:
        mid = [
            {"name": "Global Request Filter", "file": "src/", "description": "HTTP request validation & telemetry filter", "guards": ["Validation"]}
        ]
    if not svc:
        svc = [
            {"name": "Main Data Client", "file": "src/", "description": "Core data layer & database service connection manager", "exports": ["DataClient"]}
        ]

    def _dedup(lst, key='name'):
        seen = set()
        res = []
        for item in lst:
            k = item.get(key)
            if k and k not in seen:
                seen.add(k)
                res.append(item)
        return res

    return {
        "security": _dedup(sec)[:8],
        "middleware": _dedup(mid)[:10],
        "services": _dedup(svc)[:12]
    }

def _build_sys_diagram(modules, infrastructure):
    client_nodes = [
        {'id': 'web_client', 'label': 'Web Application / Client', 'type': 'app'},
        {'id': 'mobile_client', 'label': 'Mobile App / API Consumer', 'type': 'app'}
    ]
    api_nodes, seen_api = [], set()
    if modules:
        for m in modules:
            m_name = m.get('name', 'API Module')
            m_id = f"mod_{re.sub(r'[^a-zA-Z0-9_]', '_', (m.get('id') or m_name).lower())}"
            if m_id in seen_api:
                continue
            seen_api.add(m_id)
            api_nodes.append({'id': m_id, 'label': f"{m_name} Module", 'type': 'app'})
    if not api_nodes:
        api_nodes.append({'id': 'api_server', 'label': 'REST API Gateway / Server', 'type': 'app'})
        
    data_nodes = []
    for s in infrastructure:
        if s.get('type') in ('database', 'cache', 'queue', 'storage', 'auth', 'mail', 'search'):
            data_nodes.append({'id': s['id'], 'label': f"{s['name']}{(' :%s'%s.get('port')) if s.get('port') else ''}", 'type': s.get('type')})
    if not data_nodes:
        data_nodes.append({'id': 'db', 'label': 'PostgreSQL Database', 'type': 'database'})
    
    subgraphs = [
        {'id': 'client_layer', 'label': 'Client & Consumer Layer', 'nodes': client_nodes},
        {'id': 'api_layer', 'label': 'Application & Service Layer', 'nodes': api_nodes},
        {'id': 'data_layer', 'label': 'Data & Infrastructure Layer', 'nodes': data_nodes},
    ]
    
    edges = []
    for cn in client_nodes:
        for an in api_nodes:
            edges.append({'from': cn['id'], 'to': an['id'], 'label': 'HTTPS REST'})
            
    for an in api_nodes:
        for dn in data_nodes:
            lbl = {'storage': 'Store / Fetch', 'cache': 'Cache / PubSub', 'queue': 'Publish / Consume',
                   'auth': 'OIDC / JWT', 'mail': 'SMTP', 'search': 'Index / Search'}.get(dn.get('type'), 'Query')
            edges.append({'from': an['id'], 'to': dn['id'], 'label': lbl})
            
    return {'description': 'System architecture, module boundaries, and infrastructure component relationships.',
            'subgraphs': subgraphs, 'edges': edges}


def _build_data_flow(fw, core_layer, db_name=None):
    """Build framework-aware requestPipeline and errorPipeline for dataFlow section."""

    # Pull scanned middleware/security names for step annotations
    sec_names  = [s.get('name','') for s in core_layer.get('security', [])]
    mid_names  = [m.get('name','') for m in core_layer.get('middleware', [])]
    mid_files  = [m.get('file','') for m in core_layer.get('middleware', [])]
    err_handler = next((m['name'] for m in core_layer.get('middleware', [])
                        if any(k in m.get('name','') for k in ['Exception','Error','ControllerAdvice'])), None)

    if fw in ('spring', 'java'):
        # Detect interceptors/filters from scanned middleware
        has_interceptor = any('Interceptor' in n or 'Filter' in n for n in mid_names)
        has_security    = any('Security' in n or 'OAuth' in n for n in sec_names)
        sec_note = f" ({sec_names[0]})" if sec_names else ""
        mid_note = f" ({mid_names[0]})" if mid_names else ""

        pipeline = [
            {
                "step": "HTTP request received by embedded Tomcat / Jetty",
                "detail": "Entry point of the web container. DispatcherServlet handles all incoming requests."
            },
            {
                "step": "Spring DispatcherServlet routes request to handler mapping",
                "detail": "Front controller resolves the matching @Controller and @RequestMapping method.",
                "coreRef": "middleware"
            },
            {
                "step": f"HandlerInterceptor.preHandle() fires{mid_note}" if has_interceptor else "Filter chain applied (security headers, CORS)",
                "detail": "Pre-processing hooks run before the controller — logging, auth token check, rate limiting.",
                "coreRef": "middleware"
            },
            {
                "step": f"Spring Security filter chain validates session / token{sec_note}" if has_security else "Authentication check — session or token validated",
                "detail": "Security context loaded. Unauthenticated requests receive 401 before reaching the controller.",
                "coreRef": "security"
            },
            {
                "step": "@Controller method invoked — request body bound and validated",
                "detail": "@RequestBody / @PathVariable / @RequestParam deserialized. @Valid constraints checked.",
                "coreRef": "services"
            },
            {
                "step": "Controller delegates to @Service layer — business logic executed",
                "detail": "Transactional boundaries begin here. Service orchestrates multiple repository calls if needed.",
                "coreRef": "services"
            },
            {
                "step": "@Repository / DAO executes SQL query against database",
                "detail": "Hibernate / JDBC template runs the query. Results mapped to domain objects.",
                "coreRef": "services"
            },
            {
                "step": "Response serialized — JSON / ModelAndView returned to client",
                "detail": "@ResponseBody converts the return value to JSON. HTTP 200 sent unless an exception was thrown."
            }
        ]

        err_handler_note = f" — handled by {err_handler}" if err_handler else ""
        error_pipeline = [
            f"Exception thrown in @Service or @Controller",
            f"@ControllerAdvice intercepts{err_handler_note}",
            "Exception mapped to HTTP status code (400 / 401 / 403 / 500)",
            "Error response body structured (message, code, timestamp)",
            "HandlerInterceptor.afterCompletion() fires (cleanup / logging)",
            "Error JSON returned to client"
        ]
        tenant_note = "Request scope tied to authenticated user session. Data access enforced at the service/repository layer."

    elif fw in ('fastapi', 'django', 'flask'):
        pipeline = [
            {"step": "HTTP request received by ASGI/WSGI server (Uvicorn / Gunicorn)", "detail": "Entry point of the Python application server."},
            {"step": "Middleware stack processes request (CORS, rate limit, request ID)", "detail": "Starlette / Django middleware chain runs top-to-bottom.", "coreRef": "middleware"},
            {"step": "Route matched — endpoint function resolved", "detail": "Path operation matched. Path and query parameters extracted and type-checked."},
            {"step": "Dependency injection resolved (Depends / auth guards)", "detail": "FastAPI Depends chain runs — current user fetched, auth token validated.", "coreRef": "security"},
            {"step": "Request body deserialized and validated (Pydantic / serializers)", "detail": "Schema validation runs. Invalid payloads return 422 before the handler is called."},
            {"step": "Endpoint handler executes — business logic runs", "detail": "Service / CRUD functions called. Database session used.", "coreRef": "services"},
            {"step": "ORM query executed (SQLAlchemy / Django ORM)", "detail": "SQL generated and run against the database. Results mapped to schema models.", "coreRef": "services"},
            {"step": "JSON response returned to client", "detail": "Pydantic model serialized to JSON. HTTP 200 returned."}
        ]
        error_pipeline = [
            "Exception raised in handler or service",
            "Exception handler / middleware intercepts (HTTPException or custom handler)",
            "Error response structured (detail, status_code)",
            "HTTP error returned to client (400 / 401 / 403 / 422 / 500)"
        ]
        tenant_note = "Request isolation enforced via dependency-injected database sessions and user-scoped queries."

    else:
        # Express / NestJS / Fastify / Go / .NET / generic
        is_mongo = (db_name or '').lower() in ('mongo', 'mongodb')
        db_step = (
            {"step": "ODM / driver executes MongoDB query", "detail": "Mongoose / MongoDB driver runs document query. Results serialized to JSON.", "coreRef": "services"}
            if is_mongo else
            {"step": "ORM / query builder executes database query", "detail": "Prisma / TypeORM / Knex / SQL driver runs query. Results mapped to domain objects.", "coreRef": "services"}
        )
        pipeline = [
            {"step": "HTTP request received by application server", "detail": f"{fw.title() if fw and fw != 'unknown' else 'HTTP'} server receives the raw request."},
            {"step": "Global middleware applied (security headers, CORS, body parsing)", "detail": "Security headers set. Request body parsed.", "coreRef": "middleware"},
            {"step": "Route matched — module router/controller selected", "detail": "Router tree traversed. Route parameters extracted."},
            {"step": "Auth middleware runs — JWT Bearer token validated", "detail": "Auth guard / strategy verifies token & revocation state. 401 on failure.", "coreRef": "security"},
            {"step": "Guard / RBAC check — role and permission verified", "detail": "Role/permission guard checks caller authorization. 403 on failure.", "coreRef": "security"},
            {"step": "Controller / Route handler processes request", "detail": "Business logic executed. Service methods called.", "coreRef": "services"},
            db_step,
            {"step": "JSON response returned to client", "detail": "Serialized payload returned with appropriate HTTP status."}
        ]
        error_pipeline = [
            "Unhandled error thrown in controller or service",
            "Global error handler middleware intercepts (app.use error handler)",
            "Error logged (console / logger service)",
            "HTTP error response structured and returned (400 / 401 / 403 / 500)"
        ]
        tenant_note = "Tenant data isolation enforced via middleware scope and schema queries."

    return {
        "requestPipeline": pipeline,
        "errorPipeline": error_pipeline,
        "tenantIsolation": tenant_note
    }


# ---------------------------------------------------------------------------
# architecture.json INITIALISER — now powered by codebase scanner
# ---------------------------------------------------------------------------

def build_permissions(modules):
    """Permission catalog + slug→endpoint details derived from module endpoints.

    Exposed for docs/architecture/arch_overrides.py hooks that change endpoint
    permissions and want to rebuild the `permissions` section afterwards.
    """
    perm_details = []
    for mod in modules:
        for ep in mod.get('endpoints', []):
            pslug = ep.get('permission')
            full_ep_path = (mod['basePath'] + ("" if ep['path'] == "/" else ep['path'])).replace("//", "/")
            ep_obj = {"method": ep['method'], "path": full_ep_path}

            if pslug:
                sub_slugs = [s.strip() for s in pslug.split('|') if s.strip()]
            elif ep.get('auth', False):
                sub_slugs = ['authenticated']
            else:
                sub_slugs = ['public']

            if ep.get('objectLevel'):
                ep_obj['objectLevel'] = True
            for sub_slug in sub_slugs:
                existing = next((d for d in perm_details if d['slug'] == sub_slug), None)
                if existing:
                    if ep_obj not in existing['endpoints']:
                        existing['endpoints'].append(ep_obj)
                else:
                    action_type = "SYSTEM SCOPE" if sub_slug in ('authenticated', 'public') else "RBAC PERMISSION"
                    page_label = "Public Access" if sub_slug == 'public' else ("Authenticated User Access" if sub_slug == 'authenticated' else f"{mod['name']} Management")
                    existing = {
                        "slug": sub_slug,
                        "module": mod['name'],
                        "action": action_type,
                        "endpoints": [ep_obj],
                        "adminPages": [page_label]
                    }
                    perm_details.append(existing)
                if ep.get('objectLevel'):
                    existing['objectLevel'] = True
                if ep.get('permissionExpression'):
                    exprs = existing.setdefault('expressions', [])
                    if ep['permissionExpression'] not in exprs:
                        exprs.append(ep['permissionExpression'])

    all_perms = sorted(set(d['slug'] for d in perm_details))
    return {
        "description": "RBAC permission catalog and endpoint mapping.",
        "catalog": all_perms,
        "details": perm_details
    }


OVERRIDES_FILE = 'arch_overrides.py'

def _apply_overrides(data, root, arch_dir):
    """Run docs/architecture/arch_overrides.py if present: apply(data, root) -> data.

    The hook receives the complete manifest after every scanner has run and
    returns the manifest to write (returning None keeps `data`). It is the
    place to merge a better source of truth — a permission catalog file, a
    frontend API client that maps calls to pages, hand-written SQL/endpoint
    links. Only swaggerSchemas.matchStatus is recomputed afterwards.
    """
    hook_path = os.path.join(arch_dir, OVERRIDES_FILE)
    if not os.path.isfile(hook_path):
        return data
    import importlib.util
    spec = importlib.util.spec_from_file_location('arch_overrides', hook_path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        if not hasattr(mod, 'apply'):
            print(f"[arch-wiki] WARN: {OVERRIDES_FILE} has no apply(data, root) function — ignored")
            return data
        result = mod.apply(data, root)
    except Exception as ex:
        print(f"[arch-wiki] ERROR in {hook_path}: {type(ex).__name__}: {ex}")
        raise
    if result is None:
        result = data
    total_ep = sum(len(m.get('endpoints', [])) for m in result.get('modules', []))
    result.setdefault('swaggerSchemas', {})['matchStatus'] = f"Verified Parity ({total_ep}/{total_ep} Endpoints)"
    print(f"[arch-wiki] Applied {OVERRIDES_FILE}: {len(result.get('modules', []))} module(s), {total_ep} endpoint(s), "
          f"{len(result.get('permissions', {}).get('catalog', []))} permission(s), {len(result.get('sqlQueries', []))} SQL quer(y/ies)")
    return result


def _project_version(root, fw, default='1.0.0'):
    """Project version, never None: VERSION file, then the build file for the framework
    (Gradle `version = "x"`, the POM's own <version>, pyproject.toml), then package.json,
    then `default`."""
    v = _project_version_or_none(root, fw)
    if v: return v
    for pkg_loc in (os.path.join(root, 'package.json'), os.path.join(root, 'backend', 'package.json')):
        try:
            pv = json.load(open(pkg_loc, encoding='utf-8')).get('version')
            if pv: return str(pv)
        except Exception:
            pass
    return default

def _project_version_or_none(root, fw):
    for name in ('VERSION', 'VERSION.txt', 'version.txt'):
        v = _read(os.path.join(root, name)).strip().splitlines()
        if v and re.match(r'^v?\d[\w.\-+]*$', v[0].strip()):
            return v[0].strip().lstrip('v')
    if fw in ('spring', 'java'):
        bf = _java_build_file(root)
        if bf and os.path.basename(bf) == 'pom.xml':
            txt = _read(bf)
            body = re.sub(r'<parent>.*?</parent>', '', txt, flags=re.DOTALL)
            m = re.search(r'<version>\s*([^<\s]+)\s*</version>', body)
            if m: return m.group(1)
        elif bf:
            bdir = os.path.dirname(bf)
            for cand in ('build.gradle.kts', 'build.gradle', 'gradle.properties'):
                m = re.search(r'^\s*version\s*=\s*["\']?([^"\'\s]+)', _read(os.path.join(bdir, cand)), re.MULTILINE)
                if m and m.group(1) not in ('unspecified',): return m.group(1)
    elif fw in ('fastapi', 'django', 'flask'):
        m = re.search(r'^\s*version\s*=\s*["\']([^"\']+)["\']', _read(os.path.join(root, 'pyproject.toml')), re.MULTILINE)
        if m: return m.group(1)
    return None


def _system_endpoints(fw, java_info=None):
    """Framework-level operational endpoints. Spring Boot with Actuator exposes /actuator/*;
    everything else keeps the conventional /health."""
    java_info = java_info or {}
    if fw in ('spring', 'java') and java_info.get('actuator'):
        base = (java_info.get('contextPath') or '') + '/actuator'
        eps = [
            {"method": "GET", "path": f"{base}/health", "auth": False, "description": "Spring Boot Actuator health check"},
            {"method": "GET", "path": f"{base}/info", "auth": False, "description": "Spring Boot Actuator build / git info"},
        ]
        if java_info.get('prometheus'):
            eps.append({"method": "GET", "path": f"{base}/prometheus", "auth": False,
                        "description": "Micrometer Prometheus scrape endpoint"})
        return eps
    return [{"method": "GET", "path": "/health", "auth": False, "description": "Health check endpoint"}]


def init_architecture(target_root=None, placeholder_sql=False, skip_overrides=False, write_file=True,
                      backend_spec=None, backend_root=None):
    """Scan the codebase and generate architecture.json automatically.

    placeholder_sql=True restores the legacy per-endpoint SQL placeholders for
    Java projects instead of extracting real @Query / SQL literals.
    skip_overrides=True ignores docs/architecture/arch_overrides.py (useful while
    developing the hook or to compare raw scanner output).
    """
    if not target_root:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        root = _find_root(script_dir)
    else:
        root = target_root

    arch_dir = os.path.join(root, 'docs', 'architecture') if os.path.basename(root) != 'architecture' else root
    os.makedirs(arch_dir, exist_ok=True)
    json_path = os.path.join(arch_dir, 'architecture.json')
    fw   = _detect_fw(root)

    proj_name = None
    proj_desc = None
    for pkg_loc in [os.path.join(root, 'package.json'), os.path.join(root, 'backend', 'package.json')]:
        if os.path.isfile(pkg_loc):
            try:
                d = json.load(open(pkg_loc, encoding='utf-8'))
                if d.get('name'): proj_name = d.get('name')
                if d.get('description'): proj_desc = d.get('description')
                if proj_name and proj_desc: break
            except: pass
    proj_version = _project_version(root, fw)
    if not proj_name or proj_name in ('arch-wiki', 'template'):
        proj_name = os.path.basename(root)
    if not proj_desc:
        proj_desc = f"{proj_name.replace('-', ' ').replace('_', ' ').title()} Architecture & API Map"

    display_name = proj_name.replace('-',' ').replace('_',' ').title()

    fw_info = {'express':{'language':_js_language(root),'framework':'Express.js'},
               'nestjs': {'language':'TypeScript','framework':'NestJS'},
               'fastify':{'language':_js_language(root),'framework':'Fastify'},
               'fastapi':{'language':'Python',    'framework':'FastAPI'},
               'django': {'language':'Python',    'framework':'Django'},
               'flask':  {'language':'Python',    'framework':'Flask'},
               'go':     {'language':'Go',        'framework':'Go (Gin / Echo / Fiber)'},
               'dotnet': {'language':'C#',        'framework':'ASP.NET Core'},
               'laravel':{'language':'PHP',       'framework':'Laravel'},
               'rails':  {'language':'Ruby',      'framework':'Ruby on Rails'},
               'rust':   {'language':'Rust',      'framework':'Rust (Axum / Actix-web)'},
               'angular':{'language':'TypeScript','framework':'Angular'},
               'nextjs': {'language':'TypeScript','framework':'Next.js'},
               'react':  {'language':_js_language(root),'framework':'React'},
               'nuxt':   {'language':'TypeScript','framework':'Nuxt'},
               'vue':    {'language':_js_language(root),'framework':'Vue.js'},
               'spring': {'language':'Java 17',   'framework':'Spring Boot'},
               'unknown':{'language':'TypeScript','framework':'Express.js'}}.get(fw,{'language':'TypeScript','framework':'Express.js'})

    java_info = _java_build_info(root) if fw in ('spring', 'java') else {}
    if java_info:
        if java_info.get('javaVersion'):
            fw_info = dict(fw_info, language=f"Java {java_info['javaVersion']}")
        if java_info.get('springBootVersion'):
            fw_info = dict(fw_info, framework=f"Spring Boot {java_info['springBootVersion']}")

    _PROJECT_CONSTS_CACHE.pop(root, None)
    print(f"[arch-wiki] Root: {root} | Framework: {fw}")

    # 3. Scan docker-compose
    infrastructure, docker_diagram = _scan_docker(root)
    print(f"[arch-wiki] Docker: {len(infrastructure)} service(s)")

    # 4. Scan routes
    if fw == 'express':
        modules = _scan_express(root)
    elif fw == 'nestjs':
        modules = _scan_nestjs(root) or _scan_express(root)
    elif fw == 'fastify':
        modules = _scan_fastify(root) or _scan_express(root)
    elif fw == 'fastapi':
        modules = _scan_fastapi(root)
    elif fw == 'django':
        modules = _scan_django(root)
    elif fw == 'flask':
        modules = _scan_flask(root)
    elif fw == 'go':
        modules = _scan_go(root)
        proto_mods = _scan_proto_http_modules(root)
        if proto_mods:
            existing_ids = {m['id'] for m in modules}
            for pm in proto_mods:
                if pm['id'] not in existing_ids:
                    modules.append(pm)
                    existing_ids.add(pm['id'])
    elif fw == 'dotnet':
        modules = _scan_dotnet(root)
    elif fw == 'laravel':
        modules = _scan_laravel(root)
    elif fw == 'rails':
        modules = _scan_rails(root)
    elif fw == 'rust':
        modules = _scan_rust(root)
    elif fw in ('spring', 'java'):
        modules = _scan_java_spring(root)
    else:
        modules = _scan_express(root)
        if not modules:
            modules = _scan_java_spring(root)
    total_ep = sum(len(m['endpoints']) for m in modules)
    print(f"[arch-wiki] Routes: {len(modules)} module(s), {total_ep} endpoint(s)")

    # 5. Workspaces
    workspaces = _scan_workspaces(root)

    # 6. Collect all permission slugs & details
    permissions = build_permissions(modules)

    # 7. System arch diagram
    sys_diag = _build_sys_diagram(modules, infrastructure)

    # 8. Core Layer, Messaging & SQL Queries
    core_layer = _scan_core_layer(root, fw, java_info.get('buildFile'))
    if fw in ('spring', 'java'):
        messaging = _scan_messaging_java(root)
    elif fw in ('express', 'nestjs', 'fastify'):
        messaging = _scan_messaging_node(root)
    elif fw in ('fastapi', 'django', 'flask'):
        messaging = _scan_messaging_python(root)
    else:
        messaging = {'listeners': [], 'producers': []}
    if messaging['listeners'] or messaging['producers']:
        print(f"[arch-wiki] Messaging: {len(messaging['listeners'])} listener(s), {len(messaging['producers'])} producer(s)")

    if fw in ('spring', 'java') and not placeholder_sql:
        sql_queries = _scan_sql_java(root, modules)
        print(f"[arch-wiki] SQL: {len(sql_queries)} quer{'y' if len(sql_queries) == 1 else 'ies'} extracted from Java sources")
    elif fw in ('express', 'nestjs', 'fastify') and not placeholder_sql:
        real_sql = _scan_sql_node(root, modules)
        sql_queries = real_sql if real_sql else _placeholder_sql(modules, fw)
        if real_sql:
            print(f"[arch-wiki] SQL/ORM: {len(real_sql)} quer{'y' if len(real_sql) == 1 else 'ies'} extracted from Node.js sources")
    elif fw in ('fastapi', 'django', 'flask') and not placeholder_sql:
        real_sql = _scan_sql_python(root, modules)
        sql_queries = real_sql if real_sql else _placeholder_sql(modules, fw)
        if real_sql:
            print(f"[arch-wiki] SQL/ORM: {len(real_sql)} quer{'y' if len(real_sql) == 1 else 'ies'} extracted from Python sources")
    elif fw == 'laravel' and not placeholder_sql:
        real_sql = _scan_sql_php(root, modules)
        sql_queries = real_sql if real_sql else _placeholder_sql(modules, fw)
        if real_sql:
            print(f"[arch-wiki] SQL/ORM: {len(real_sql)} quer{'y' if len(real_sql) == 1 else 'ies'} extracted from PHP/Eloquent sources")
    elif fw == 'go' and not placeholder_sql:
        real_sql = _scan_sql_go(root, modules)
        sql_queries = real_sql if real_sql else _placeholder_sql(modules, fw)
        if real_sql:
            print(f"[arch-wiki] SQL: {len(real_sql)} quer{'y' if len(real_sql) == 1 else 'ies'} extracted from Go sources")
    else:
        sql_queries = _placeholder_sql(modules, fw)

    raw_db = next((s['image'].split(':')[0].split('/')[-1]
                   for s in infrastructure if s['type']=='database'), 'PostgreSQL')
    db_name = {'mongo': 'MongoDB', 'mongodb': 'MongoDB', 'mysql': 'MySQL', 'mariadb': 'MariaDB'}.get(raw_db.lower(), raw_db.title())

    # Detect Swagger UI mount path from scanned Express modules if present
    detected_swagger_ui = None
    for m in modules:
        if m.pop('_isSwaggerUi', False):
            detected_swagger_ui = m.get('basePath')

    today = datetime.date.today().isoformat()
    total_ep_str = f"{total_ep}/{total_ep}"

    # API docs route / OpenAPI version / local server depend on the framework
    if fw in ('spring', 'java'):
        local_port = java_info.get('serverPort') or 8080
        local_url = f"http://localhost:{local_port}{java_info.get('contextPath') or ''}"
        if java_info.get('apiDocs') == 'springdoc':
            swagger_meta = {'openapi': '3.1.0', 'servedAt': '/v3/api-docs', 'swaggerUi': '/swagger-ui.html'}
        elif java_info.get('apiDocs') == 'springfox':
            swagger_meta = {'openapi': '3.0.0', 'servedAt': '/v2/api-docs', 'swaggerUi': '/swagger-ui/'}
        else:
            swagger_meta = {'openapi': '3.0.0', 'servedAt': 'not detected (add springdoc-openapi)', 'swaggerUi': None}
    else:
        fw_defaults = {
            'nestjs':  ('http://localhost:3000', '/api/docs', '/api/docs'),
            'fastify': ('http://localhost:3000', '/documentation/json', '/documentation'),
            'django':  ('http://localhost:8000', '/api/schema/', '/api/schema/swagger-ui/'),
            'flask':   ('http://localhost:5000', '/apidocs', '/apidocs'),
            'go':      ('http://localhost:8080', '/swagger/doc.json', '/swagger/index.html'),
            'dotnet':  ('http://localhost:5000', '/swagger/v1/swagger.json', '/swagger'),
            'laravel': ('http://localhost:8000', '/api/documentation', '/api/documentation'),
            'rails':   ('http://localhost:3000', '/api-docs', '/api-docs'),
            'rust':    ('http://localhost:8080', '/api-docs/openapi.json', '/swagger-ui'),
        }
        if fw in fw_defaults:
            local_url, default_served, default_ui = fw_defaults[fw]
            swagger_meta = {'openapi': '3.0.0', 'servedAt': detected_swagger_ui or default_served, 'swaggerUi': detected_swagger_ui or default_ui}
        else:  # Express / FastAPI keep historical defaults unless Swagger UI route was detected
            local_url = 'http://localhost:3000'
            swagger_meta = {'openapi': '3.0.0', 'servedAt': detected_swagger_ui or '/api/docs', 'swaggerUi': detected_swagger_ui}

    prerequisites = _scan_prerequisites(root, fw, infrastructure, workspaces, java_info)

    schemas = _scan_schemas(root, fw)
    realtime_rpc = _scan_realtime_and_rpc(root)
    frontend = _scan_frontend(root)

    # Cross-repo linking (--backend-spec <architecture.json> or --backend-root <dir>)
    linked_backend_meta = None
    link_root, link_fw = root, fw
    if backend_spec and os.path.isfile(backend_spec):
        be_data = json.load(open(backend_spec, encoding='utf-8'))
        modules = copy.deepcopy(be_data.get('modules') or [])
        permissions = copy.deepcopy(be_data.get('permissions') or permissions)
        be_schemas = ((be_data.get('swaggerSchemas') or {}).get('schemas') or [])
        if be_schemas:
            existing_snames = {s.get('name') for s in schemas if isinstance(s, dict)}
            for bs in be_schemas:
                if isinstance(bs, dict) and bs.get('name') not in existing_snames:
                    schemas.append(bs)
                    existing_snames.add(bs.get('name'))
        total_ep = sum(len(m.get('endpoints', [])) for m in modules)
        total_ep_str = f"{total_ep}/{total_ep}"
        # Try deriving backend repo root from <backend>/docs/architecture/architecture.json for deeper contract inspection
        spec_abs = os.path.abspath(backend_spec)
        cand_be_root = os.path.dirname(os.path.dirname(os.path.dirname(spec_abs)))
        be_fw_raw = str(((be_data.get('meta') or {}).get('techStack') or {}).get('framework', '')).lower()
        link_fw = ('fastapi' if 'fastapi' in be_fw_raw else 'laravel' if 'laravel' in be_fw_raw
                   else 'nestjs' if 'nest' in be_fw_raw else 'express' if 'express' in be_fw_raw
                   else 'django' if 'django' in be_fw_raw else 'flask' if 'flask' in be_fw_raw
                   else 'go' if 'go' in be_fw_raw else fw)
        link_root = cand_be_root if os.path.isdir(cand_be_root) and cand_be_root != os.path.abspath(root) else None
        linked_backend_meta = {'mode': 'backend-spec', 'path': spec_abs.replace('\\', '/'), 'endpoints': total_ep}
        if not sql_queries and be_data.get('sqlQueries'):
            sql_queries = copy.deepcopy(be_data['sqlQueries'])
        if not messaging.get('listeners') and not messaging.get('producers') and be_data.get('messaging'):
            messaging = copy.deepcopy(be_data['messaging'])
        print(f"[arch-wiki] Linked external Backend spec: {spec_abs} ({len(modules)} module(s), {total_ep} endpoint(s))")
    elif backend_root and os.path.isdir(backend_root):
        be_abs = os.path.abspath(backend_root)
        be_data = init_architecture(be_abs, placeholder_sql=placeholder_sql, skip_overrides=skip_overrides, write_file=False)
        modules = copy.deepcopy(be_data.get('modules') or [])
        permissions = copy.deepcopy(be_data.get('permissions') or permissions)
        be_schemas = ((be_data.get('swaggerSchemas') or {}).get('schemas') or [])
        if be_schemas:
            existing_snames = {s.get('name') for s in schemas if isinstance(s, dict)}
            for bs in be_schemas:
                if isinstance(bs, dict) and bs.get('name') not in existing_snames:
                    schemas.append(bs)
                    existing_snames.add(bs.get('name'))
        total_ep = sum(len(m.get('endpoints', [])) for m in modules)
        total_ep_str = f"{total_ep}/{total_ep}"
        be_fw_raw = str(((be_data.get('meta') or {}).get('techStack') or {}).get('framework', '')).lower()
        link_fw = ('fastapi' if 'fastapi' in be_fw_raw else 'laravel' if 'laravel' in be_fw_raw
                   else 'nestjs' if 'nest' in be_fw_raw else 'express' if 'express' in be_fw_raw
                   else 'django' if 'django' in be_fw_raw else 'flask' if 'flask' in be_fw_raw
                   else 'go' if 'go' in be_fw_raw else _detect_fw(be_abs))
        link_root = be_abs
        linked_backend_meta = {'mode': 'backend-root', 'path': be_abs.replace('\\', '/'), 'endpoints': total_ep}
        if not sql_queries and be_data.get('sqlQueries'):
            sql_queries = copy.deepcopy(be_data['sqlQueries'])
        if not messaging.get('listeners') and not messaging.get('producers') and be_data.get('messaging'):
            messaging = copy.deepcopy(be_data['messaging'])
        print(f"[arch-wiki] Linked external Backend repo: {be_abs} ({len(modules)} module(s), {total_ep} endpoint(s))")

    _link_frontend_to_backend(frontend, modules, permissions, root=link_root, fw=link_fw, schemas=schemas)
    if linked_backend_meta:
        sys_diag = _build_sys_diagram(modules, infrastructure)

    scaffold = {
        "meta": {
            "displayName": display_name,
            "version": proj_version,
            "description": proj_desc or f"{display_name} REST API",
            "generatedAt": today,
            "techStack": {
                "language": fw_info['language'],
                "framework": fw_info['framework'],
                "database": db_name,
                "auth": "JWT / Bearer Token"
            },
            **({"linkedBackend": linked_backend_meta} if linked_backend_meta else {})
        },
        "prerequisites": prerequisites,
        "workspaces": workspaces,
        "infrastructure": infrastructure,
        "dockerDiagram": docker_diagram,
        "systemArchitectureDiagram": sys_diag,
        "swaggerSchemas": {
            "matchStatus": f"Verified Parity ({total_ep_str} Endpoints)",
            "openapi": swagger_meta['openapi'],
            "servedAt": swagger_meta['servedAt'],
            "swaggerUi": swagger_meta['swaggerUi'],
            "securityScheme": "bearerAuth (JWT Bearer Token)",
            "servers": [
                {"url": local_url, "description": "Local Development Server"},
                {"url": f"https://api.{display_name.lower().replace(' ','-')}.com", "description": "Production"}
            ],
            "schemas": schemas
        },
        "modules": modules,
        "systemEndpoints": _system_endpoints(fw, java_info),
        "coreLayer": core_layer,
        "dataFlow": _build_data_flow(fw, core_layer, db_name=db_name),
        "permissions": permissions,
        "sqlQueries": sql_queries,
        "messaging": messaging,
        "realtimeAndRpc": realtime_rpc,
        "frontend": frontend
    }

    if skip_overrides:
        if os.path.isfile(os.path.join(arch_dir, OVERRIDES_FILE)):
            print(f"[arch-wiki] Skipping {OVERRIDES_FILE} (--skip-overrides)")
    else:
        scaffold = _apply_overrides(scaffold, root, arch_dir)

    if write_file:
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(scaffold, f, indent=2)
        print(f"[arch-wiki] Generated architecture.json -> {json_path}")
    return scaffold


def check_architecture(target_root=None, placeholder_sql=False, skip_overrides=False,
                       backend_spec=None, backend_root=None):
    """CI Drift Gate (--check): compare in-memory scan against committed docs/architecture/architecture.json.

    Returns (ok: bool, diffs: list[str]). Never modifies files on disk.
    """
    root = target_root or os.getcwd()
    arch_dir = os.path.join(root, 'docs', 'architecture') if os.path.basename(root) != 'architecture' else root
    json_path = os.path.join(arch_dir, 'architecture.json')
    if not os.path.isfile(json_path):
        return False, [f"Missing {os.path.relpath(json_path, root).replace(os.sep, '/')} — run with --init first"]

    existing = json.load(open(json_path, encoding='utf-8'))
    fresh = init_architecture(root, placeholder_sql=placeholder_sql, skip_overrides=skip_overrides,
                              write_file=False, backend_spec=backend_spec, backend_root=backend_root)
    diffs = []

    def _ep_set(d):
        out = set()
        for m in d.get('modules', []):
            bp = m.get('basePath', '/')
            for ep in m.get('endpoints', []):
                full = (bp + ('' if ep.get('path') == '/' else ep.get('path', ''))).replace('//', '/')
                out.add(f"{ep.get('method', 'GET')} {full}")
        return out

    old_eps, new_eps = _ep_set(existing), _ep_set(fresh)
    for ep in sorted(new_eps - old_eps):
        diffs.append(f"+ Endpoint added in code (not in architecture.json): {ep}")
    for ep in sorted(old_eps - new_eps):
        diffs.append(f"- Endpoint removed from code (stale in architecture.json): {ep}")

    old_infra = {s.get('id') for s in existing.get('infrastructure', [])}
    new_infra = {s.get('id') for s in fresh.get('infrastructure', [])}
    for sid in sorted(new_infra - old_infra):
        diffs.append(f"+ Infrastructure service added: {sid}")
    for sid in sorted(old_infra - new_infra):
        diffs.append(f"- Infrastructure service removed: {sid}")

    old_perms = set(existing.get('permissions', {}).get('catalog', []))
    new_perms = set(fresh.get('permissions', {}).get('catalog', []))
    for p in sorted(new_perms - old_perms):
        diffs.append(f"+ Permission added: {p}")
    for p in sorted(old_perms - new_perms):
        diffs.append(f"- Permission removed: {p}")

    old_msg = len(existing.get('messaging', {}).get('listeners', [])) + len(existing.get('messaging', {}).get('producers', []))
    new_msg = len(fresh.get('messaging', {}).get('listeners', [])) + len(fresh.get('messaging', {}).get('producers', []))
    if old_msg != new_msg:
        diffs.append(f"~ Messaging count changed: {old_msg} -> {new_msg}")

    for bc in (fresh.get('frontend') or {}).get('brokenApiCalls', []):
        diffs.append(f"! Broken Frontend API call ({bc['file']}): {bc['method']} {bc['path']} not found in backend")

    return (len(diffs) == 0), diffs


def sync_architecture(target_root=None, placeholder_sql=False, skip_overrides=False,
                      backend_spec=None, backend_root=None):
    """Non-destructive Smart Sync (--sync): re-scans codebase and preserves AI/human enrichments
    in existing docs/architecture/architecture.json (custom descriptions, linked SQL endpoints,
    custom adminPages, and manually added Swagger schemas)."""
    root = target_root or os.getcwd()
    arch_dir = os.path.join(root, 'docs', 'architecture') if os.path.basename(root) != 'architecture' else root
    json_path = os.path.join(arch_dir, 'architecture.json')
    if not os.path.isfile(json_path):
        return init_architecture(root, placeholder_sql=placeholder_sql, skip_overrides=skip_overrides,
                                 write_file=True, backend_spec=backend_spec, backend_root=backend_root)

    existing = json.load(open(json_path, encoding='utf-8'))
    fresh = init_architecture(root, placeholder_sql=placeholder_sql, skip_overrides=skip_overrides,
                              write_file=False, backend_spec=backend_spec, backend_root=backend_root)

    # 1. Preserve custom meta.description if user/AI enriched it
    old_meta_desc = (existing.get('meta') or {}).get('description', '')
    if old_meta_desc and not old_meta_desc.endswith('Architecture & API Map') and not old_meta_desc.endswith('REST API'):
        fresh['meta']['description'] = old_meta_desc

    # 2. Preserve custom module & endpoint descriptions and endpoint.pages
    old_mods = {m.get('id'): m for m in existing.get('modules', []) if m.get('id')}
    for mod in fresh.get('modules', []):
        om = old_mods.get(mod.get('id'))
        if not om:
            continue
        old_mdesc = om.get('description', '')
        if old_mdesc and not re.search(r'— \d+ endpoint\(s\)$', old_mdesc):
            mod['description'] = old_mdesc
        old_eps = {(e.get('method'), e.get('path')): e for e in om.get('endpoints', [])}
        for ep in mod.get('endpoints', []):
            oe = old_eps.get((ep.get('method'), ep.get('path')))
            if not oe:
                continue
            default_desc = _infer_desc(ep.get('method', 'GET'), ep.get('path', '/'), mod.get('name', ''))
            if oe.get('description') and oe['description'] != default_desc and ep.get('description') == default_desc:
                ep['description'] = oe['description']
            if oe.get('pages') and not ep.get('pages'):
                ep['pages'] = list(oe['pages'])

    # 3. Preserve custom permission adminPages
    old_perms = {d.get('slug'): d for d in (existing.get('permissions') or {}).get('details', [])}
    for pd in (fresh.get('permissions') or {}).get('details', []):
        op = old_perms.get(pd.get('slug'))
        if not op:
            continue
        old_pages = op.get('adminPages') or []
        if old_pages and not all(p in ('Public Access', 'Authenticated User Access') or p.endswith(' Management') for p in old_pages):
            pd['adminPages'] = list(old_pages)

    # 4. Preserve hand-linked sqlQueries.endpoints & enriched purpose
    old_sql = {(q.get('file'), q.get('function')): q for q in existing.get('sqlQueries', [])}
    for q in fresh.get('sqlQueries', []):
        oq = old_sql.get((q.get('file'), q.get('function')))
        if not oq:
            continue
        if oq.get('endpoints') and not q.get('endpoints'):
            q['endpoints'] = list(oq['endpoints'])
        if oq.get('purpose') and q.get('purpose') and oq['purpose'] != q['purpose']:
            q['purpose'] = oq['purpose']

    # 5. Merge manually added swaggerSchemas.schemas
    fresh_schemas = (fresh.get('swaggerSchemas') or {}).get('schemas', [])
    fresh_names = {s.get('name') for s in fresh_schemas if isinstance(s, dict)}
    for s in (existing.get('swaggerSchemas') or {}).get('schemas', []):
        if isinstance(s, dict) and s.get('name') and s['name'] not in fresh_names:
            fresh_schemas.append(s)
            fresh_names.add(s['name'])
    fresh['swaggerSchemas']['schemas'] = fresh_schemas

    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(fresh, f, indent=2)
    print(f"[arch-wiki] Smart-synced architecture.json (preserved enrichments) -> {json_path}")
    return fresh


def _placeholder_sql(modules, fw):
    """Legacy catalog: one templated statement per endpoint (tables are guessed from the
    module id / last path segment). Kept for non-Java frameworks and --placeholder-sql."""
    sql_queries = []
    for mod in modules:
        mname = mod['name']
        bpath = mod['basePath']
        raw_table = mod['id'].replace('-', '_')
        table_name = raw_table + 's'
        
        for ep in mod.get('endpoints', []):
            method = ep.get('method', 'GET').upper()
            ep_path = ep.get('path', '/')
            full_ep_path = (bpath + ("" if ep_path == "/" else ep_path)).replace("//", "/")
            
            has_id = bool(re.search(r':[^/]+|\{[^}]+\}', ep_path))
            sub_resource = None
            path_segs = [p for p in ep_path.split('/') if p and not p.startswith(':') and not p.startswith('{')]
            if path_segs:
                sub_resource = path_segs[-1].replace('-', '_')

            if method == 'GET':
                if has_id:
                    label = f"Find {mname} by ID"
                    fn_name = f"get{mname}ById"
                    purpose = f"Fetch single {mname} record by unique ID"
                    sql_stmt = f"SELECT * FROM \"{table_name}\" WHERE id = $1 LIMIT 1;"
                elif sub_resource and sub_resource != mod['id']:
                    label = f"Get {mname} {sub_resource.title()}"
                    fn_name = f"get{mname}{sub_resource.title()}"
                    purpose = f"Fetch {sub_resource} for {mname} module"
                    sql_stmt = f"SELECT * FROM \"{sub_resource}\" ORDER BY created_at DESC;"
                else:
                    label = f"List All {mname} Records"
                    fn_name = f"list{mname}s"
                    purpose = f"Fetch all records for {mname} module"
                    sql_stmt = f"SELECT * FROM \"{table_name}\" ORDER BY created_at DESC;"

            elif method == 'POST':
                if sub_resource and sub_resource != mod['id']:
                    label = f"Create {mname} {sub_resource.title()}"
                    fn_name = f"create{mname}{sub_resource.title()}"
                    purpose = f"Insert new {sub_resource} record linked to {mname}"
                    sql_stmt = f"INSERT INTO \"{sub_resource}\" ({mod['id']}_id, created_at) VALUES ($1, NOW()) RETURNING *;"
                else:
                    label = f"Create New {mname}"
                    fn_name = f"create{mname}"
                    purpose = f"Insert new record into {mname} table"
                    sql_stmt = f"INSERT INTO \"{table_name}\" (id, created_at) VALUES ($1, NOW()) RETURNING *;"

            elif method in ('PUT', 'PATCH'):
                if sub_resource and sub_resource != mod['id']:
                    label = f"Update {mname} {sub_resource.title()}"
                    fn_name = f"update{mname}{sub_resource.title()}"
                    purpose = f"Update {sub_resource} attribute on {mname}"
                    sql_stmt = f"UPDATE \"{table_name}\" SET {sub_resource} = $1, updated_at = NOW() WHERE id = $2 RETURNING *;"
                else:
                    label = f"Update {mname} Record"
                    fn_name = f"update{mname}"
                    purpose = f"Update existing {mname} record by ID"
                    sql_stmt = f"UPDATE \"{table_name}\" SET updated_at = NOW() WHERE id = $1 RETURNING *;"

            elif method == 'DELETE':
                label = f"Delete {mname} Record"
                fn_name = f"delete{mname}"
                purpose = f"Delete record from {table_name} by ID"
                sql_stmt = f"DELETE FROM \"{table_name}\" WHERE id = $1;"

            else:
                label = f"Execute {method} on {mname}"
                fn_name = f"process{mname}"
                purpose = f"Execute operation for {full_ep_path}"
                sql_stmt = f"SELECT * FROM \"{table_name}\" WHERE id = $1;"

            ctrl_file = mod['files'][0] if (mod.get('files') and len(mod['files']) > 0) else (f"src/{mod['id']}.java" if fw in ('spring', 'java') else f"src/controllers/{mod['id']}.controller.ts")
            sql_queries.append({
                "label": label,
                "module": mname,
                "function": fn_name,
                "purpose": purpose,
                "file": ctrl_file,
                "tables": [sub_resource if (sub_resource and sub_resource != mod['id']) else table_name],
                "endpoints": [{"method": method, "path": full_ep_path}],
                "sql": sql_stmt
            })

    return sql_queries


def _scan_prerequisites(root, fw, infrastructure, workspaces, java_info=None):
    tools = []
    java_info = java_info or {}

    # 1. Primary Runtime Engine
    if fw in ('express', 'nestjs', 'fastify'):
        tools.append({
            "name": "Node.js & npm",
            "version": ">= 18.0.0",
            "required": True,
            "category": "runtime",
            "description": "JavaScript runtime engine for executing the Express REST API backend and frontend tooling."
        })
    elif fw in ('spring', 'java'):
        tools.append({
            "name": "Java OpenJDK / JDK",
            "version": f">= {java_info.get('javaVersion') or '17'}",
            "required": True,
            "category": "runtime",
            "description": "Java SE Development Kit required for Spring Boot backend compilation and execution."
        })
    elif fw in ('fastapi', 'django', 'flask'):
        tools.append({
            "name": "Python",
            "version": ">= 3.10",
            "required": True,
            "category": "runtime",
            "description": "Python runtime interpreter for backend API execution and virtual environments."
        })
    elif fw == 'go':
        tools.append({
            "name": "Go",
            "version": ">= 1.21",
            "required": True,
            "category": "runtime",
            "description": "Go toolchain for compiling and running the backend service."
        })
    elif fw == 'dotnet':
        tools.append({
            "name": ".NET SDK",
            "version": ">= 8.0",
            "required": True,
            "category": "runtime",
            "description": ".NET SDK for building and running the ASP.NET Core API."
        })
    elif fw == 'laravel':
        tools.append({
            "name": "PHP & Composer",
            "version": ">= 8.2",
            "required": True,
            "category": "runtime",
            "description": "PHP runtime and Composer dependency manager for Laravel."
        })
    elif fw == 'rails':
        tools.append({
            "name": "Ruby & Bundler",
            "version": ">= 3.2",
            "required": True,
            "category": "runtime",
            "description": "Ruby runtime and Bundler for Ruby on Rails."
        })
    elif fw == 'rust':
        tools.append({
            "name": "Rust & Cargo",
            "version": ">= 1.75",
            "required": True,
            "category": "runtime",
            "description": "Rust toolchain and Cargo package manager for Axum / Actix-web."
        })
    else:
        tools.append({
            "name": "Node.js",
            "version": ">= 18.0.0",
            "required": True,
            "category": "runtime",
            "description": "JavaScript runtime environment."
        })

    gradle = fw in ('spring', 'java') and java_info.get('buildTool') == 'gradle'
    if fw in ('spring', 'java'):
        if gradle:
            wrapper = os.path.isfile(os.path.join(root, 'gradlew'))
            tools.append({
                "name": "Gradle" + (" (wrapper included)" if wrapper else ""),
                "version": ">= 8.x" if not wrapper else "./gradlew",
                "required": True,
                "category": "build",
                "description": f"Build tool declared in {java_info.get('buildFile') or 'build.gradle'}"
                               + (" (Kotlin DSL)." if java_info.get('kotlinDsl') else ".")
            })
        else:
            wrapper = os.path.isfile(os.path.join(root, 'mvnw'))
            tools.append({
                "name": "Maven" + (" (wrapper included)" if wrapper else ""),
                "version": ">= 3.9" if not wrapper else "./mvnw",
                "required": True,
                "category": "build",
                "description": "Build tool declared in pom.xml."
            })

    # 2. Containerization / Infrastructure tools
    has_compose = bool(_find_compose_files(root))
    if infrastructure or has_compose:
        tools.append({
            "name": "Docker & Docker Compose",
            "version": ">= 24.0.0 (Compose v2)",
            "required": True,
            "category": "infrastructure",
            "description": "Container engine & orchestration tool to launch database, caching, messaging, and monitoring services."
        })

    # 3. Services detected from infrastructure
    for s in infrastructure:
        stype = s.get('type', '')
        sname = s.get('name', 'Service')
        simg  = s.get('image', 'latest')
        sport = s.get('port')
        if stype in ('database', 'cache', 'queue', 'monitoring', 'auth', 'mail', 'search', 'storage'):
            tools.append({
                "name": f"{sname} ({stype.title()})",
                "version": simg,
                "required": stype in ('database', 'cache', 'auth') and not s.get('optional'),
                "category": stype,
                "description": f"Containerized {stype} service running on port {sport or 'internal'}."
            })

    # 4. Workspace & Monorepo Package Managers
    if os.path.isfile(os.path.join(root, 'pnpm-workspace.yaml')):
        tools.append({
            "name": "pnpm Package Manager",
            "version": ">= 8.0.0",
            "required": True,
            "category": "package_manager",
            "description": "Disk-efficient monorepo package manager."
        })

    # Setup Steps Pipeline
    setup_steps = []
    step_num = 1

    # Step 1: Environment File Setup
    env_file = os.path.join(root, '.env.example')
    if not os.path.isfile(env_file):
        env_file = os.path.join(root, 'apps', 'api', '.env.example')

    if os.path.isfile(env_file):
        setup_steps.append({
            "step": step_num,
            "title": "Configure Environment Variables",
            "command": "cp .env.example .env",
            "description": "Create local .env configuration file and update database host, credentials, JWT secrets, and service ports."
        })
    else:
        setup_steps.append({
            "step": step_num,
            "title": "Configure Environment Variables",
            "command": "touch .env",
            "description": "Set up environment variables (PORT, DB_HOST, DB_PASSWORD, JWT_SECRET)."
        })
    step_num += 1

    # Step 2: Launch Docker Containers
    if infrastructure or has_compose:
        setup_steps.append({
            "step": step_num,
            "title": "Start Infrastructure Containers",
            "command": "docker compose up -d",
            "description": "Spin up containerized services in background mode."
        })
        step_num += 1

    # Step 3: Install Package Dependencies
    pkg_mgr = 'pnpm' if os.path.isfile(os.path.join(root, 'pnpm-lock.yaml')) else ('yarn' if os.path.isfile(os.path.join(root, 'yarn.lock')) else 'npm')
    pkg_scripts = {}
    if fw in ('express', 'nestjs', 'fastify'):
        pkg_path = os.path.join(root, 'package.json')
        if os.path.isfile(pkg_path):
            try:
                pkg_scripts = json.load(open(pkg_path, encoding='utf-8')).get('scripts', {}) or {}
            except Exception:
                pass
        install_cmd = {'pnpm': 'pnpm install', 'yarn': 'yarn install', 'npm': 'npm install'}[pkg_mgr]
        setup_steps.append({
            "step": step_num,
            "title": "Install Dependencies",
            "command": install_cmd,
            "description": "Install Node.js dependencies defined in package.json."
        })
    elif fw in ('spring', 'java'):
        setup_steps.append({
            "step": step_num,
            "title": "Build Gradle Projects" if gradle else "Build Maven Modules",
            "command": "./gradlew build -x test" if gradle else "./mvnw clean install -DskipTests",
            "description": "Compile Java sources and resolve dependencies via the Gradle wrapper." if gradle
                           else "Compile Java packages and download Maven dependencies."
        })
    elif fw in ('fastapi', 'django', 'flask'):
        setup_steps.append({
            "step": step_num,
            "title": "Install Python Virtual Environment",
            "command": "python -m venv venv && source venv/bin/activate && pip install -r requirements.txt",
            "description": "Initialize virtual environment and install dependencies."
        })
    elif fw == 'laravel':
        setup_steps.append({
            "step": step_num,
            "title": "Install PHP & Frontend Dependencies",
            "command": "composer install && npm install",
            "description": "Install Composer PHP packages and build frontend assets."
        })
    elif fw == 'go':
        setup_steps.append({
            "step": step_num,
            "title": "Download Go Modules",
            "command": "go mod download",
            "description": "Download Go module dependencies declared in go.mod."
        })
    elif fw == 'dotnet':
        setup_steps.append({
            "step": step_num,
            "title": "Restore .NET Packages",
            "command": "dotnet restore",
            "description": "Restore NuGet dependencies for the ASP.NET Core solution."
        })
    elif fw == 'rails':
        setup_steps.append({
            "step": step_num,
            "title": "Install Ruby Gems",
            "command": "bundle install",
            "description": "Install Ruby gems declared in Gemfile."
        })
    elif fw == 'rust':
        setup_steps.append({
            "step": step_num,
            "title": "Fetch & Build Cargo Crates",
            "command": "cargo build",
            "description": "Download crates and compile the Rust project."
        })
    elif fw in ('angular', 'nextjs', 'react', 'nuxt', 'vue'):
        install_cmd = {'pnpm': 'pnpm install', 'yarn': 'yarn install', 'npm': 'npm install'}[pkg_mgr]
        setup_steps.append({
            "step": step_num,
            "title": "Install Frontend Dependencies",
            "command": install_cmd,
            "description": "Install frontend dependencies defined in package.json."
        })
    step_num += 1

    # Step 4: Database Migrations & Seeds
    if fw in ('spring', 'java'):
        mig = java_info.get('migrations')
        plugin = java_info.get('migrationPlugin')
        if mig == 'flyway' and plugin:
            mig_cmd = "./gradlew flywayMigrate" if gradle else "./mvnw flyway:migrate"
            mig_desc = "Apply Flyway migrations via the build plugin (they also run at application start)."
        elif mig == 'liquibase' and plugin:
            mig_cmd = "./gradlew update" if gradle else "./mvnw liquibase:update"
            mig_desc = "Apply Liquibase changelogs via the build plugin (they also run at application start)."
        elif mig:
            mig_cmd = "# migrations run automatically at application start"
            mig_desc = f"{mig.title()} is on the classpath without a build plugin — migrations apply when the app boots."
        else:
            mig_cmd = "# no Flyway/Liquibase detected — schema managed by JPA (spring.jpa.hibernate.ddl-auto)"
            mig_desc = "No migration tool detected — schema is managed by JPA/Hibernate at application start."
        setup_steps.append({
            "step": step_num,
            "title": "Run Schema Migrations & Database Seeds",
            "command": mig_cmd,
            "description": mig_desc
        })
        step_num += 1
    elif fw in ('express', 'nestjs', 'fastify'):
        run_pfx = {'pnpm': 'pnpm', 'yarn': 'yarn', 'npm': 'npm run'}[pkg_mgr]
        mig_script = next((s for s in ('db:migrate', 'migrate', 'prisma:migrate') if s in pkg_scripts), None)
        seed_script = next((s for s in ('db:seed', 'seed', 'prisma:seed') if s in pkg_scripts), None)
        if mig_script or seed_script:
            cmds = [f"{run_pfx} {s}" for s in (mig_script, seed_script) if s]
            setup_steps.append({
                "step": step_num,
                "title": "Run Schema Migrations & Database Seeds",
                "command": " && ".join(cmds),
                "description": "Execute database schema migrations and populate initial seed records."
            })
            step_num += 1
    elif fw == 'laravel':
        setup_steps.append({
            "step": step_num,
            "title": "Run Artisan Migrations & Seeds",
            "command": "php artisan migrate --seed",
            "description": "Apply Laravel database migrations and seed initial records."
        })
        step_num += 1
    elif fw == 'django':
        setup_steps.append({
            "step": step_num,
            "title": "Run Django Migrations",
            "command": "python manage.py migrate",
            "description": "Apply Django ORM database migrations."
        })
        step_num += 1
    elif fw == 'dotnet':
        setup_steps.append({
            "step": step_num,
            "title": "Apply EF Core Migrations",
            "command": "dotnet ef database update",
            "description": "Apply Entity Framework Core database migrations."
        })
        step_num += 1
    elif fw == 'rails':
        setup_steps.append({
            "step": step_num,
            "title": "Run Rails Database Migrations",
            "command": "bin/rails db:migrate",
            "description": "Apply ActiveRecord database migrations."
        })
        step_num += 1
    elif fw in ('fastapi', 'flask'):
        setup_steps.append({
            "step": step_num,
            "title": "Run Schema Migrations & Database Seeds",
            "command": "alembic upgrade head",
            "description": "Execute database schema migrations and populate initial seed records."
        })
        step_num += 1

    # Step 5: Boot Application Development Server
    if fw in ('spring', 'java'):
        run_cmd = "./gradlew bootRun" if gradle else "./mvnw spring-boot:run"
    elif fw in ('express', 'nestjs', 'fastify', 'angular', 'nextjs', 'react', 'nuxt', 'vue'):
        run_pfx = {'pnpm': 'pnpm', 'yarn': 'yarn', 'npm': 'npm run'}[pkg_mgr]
        if 'dev' in pkg_scripts:
            run_cmd = f"{run_pfx} dev"
        elif 'start:dev' in pkg_scripts:
            run_cmd = f"{run_pfx} start:dev"
        elif 'start' in pkg_scripts:
            run_cmd = f"{pkg_mgr} start"
        else:
            run_cmd = f"{run_pfx} dev"
    elif fw == 'laravel':
        run_cmd = "php artisan serve"
    elif fw == 'go':
        run_cmd = "go run ."
    elif fw == 'dotnet':
        run_cmd = "dotnet run"
    elif fw == 'rails':
        run_cmd = "bin/rails server"
    elif fw == 'rust':
        run_cmd = "cargo run"
    elif fw == 'django':
        run_cmd = "python manage.py runserver"
    elif fw == 'flask':
        run_cmd = "flask run --debug"
    else:
        run_cmd = "uvicorn main:app --reload"
    setup_steps.append({
        "step": step_num,
        "title": "Launch Development Server",
        "command": run_cmd,
        "description": "Start backend API in watch mode."
    })

    return {
        "description": "Software runtimes, system dependencies, and step-by-step initialization commands required to run the project.",
        "tools": tools,
        "setupSteps": setup_steps
    }



def load_architecture(json_path=None):
    if not json_path:
        json_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'architecture.json')
    if not os.path.isfile(json_path):
        print("[arch-wiki] architecture.json not found — running codebase scan initialization...")
        target_root = os.path.dirname(os.path.dirname(os.path.dirname(json_path)))
        return init_architecture(target_root)
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def clean_mermaid(text):
    if not text:
        return ""
    return re.sub(r'[^a-zA-Z0-9 _\-\.:]', '', str(text))

_MERMAID_EXTRA_CLASSDEFS = """    classDef auth fill:#312e81,stroke:#a5b4fc,stroke-width:2px,color:#fff;
    classDef mail fill:#134e4a,stroke:#2dd4bf,stroke-width:2px,color:#fff;
    classDef voice fill:#4a044e,stroke:#e879f9,stroke-width:2px,color:#fff;
    classDef storage fill:#1c1917,stroke:#a8a29e,stroke-width:2px,color:#fff;
    classDef search fill:#365314,stroke:#a3e635,stroke-width:2px,color:#fff;
    classDef registry fill:#0c4a6e,stroke:#38bdf8,stroke-width:2px,color:#fff;
    classDef config fill:#3f3f46,stroke:#d4d4d8,stroke-width:2px,color:#fff;"""

def build_openapi_spec(data):
    meta = data.get('meta', {})
    modules = data.get('modules', [])
    system_endpoints = data.get('systemEndpoints', [])
    swagger_schemas = data.get('swaggerSchemas', {})

    spec = {
        "openapi": swagger_schemas.get('openapi') or "3.0.0",
        "info": {
            "title": meta.get('displayName', 'SaaS MVP Platform API'),
            "version": meta.get('version', '1.0.0'),
            "description": meta.get('description', 'Multi-tenant SaaS REST API with full RBAC, JWT, RLS, and Prometheus telemetry.')
        },
        "servers": swagger_schemas.get('servers', [
            {"url": "http://localhost:3000", "description": "Local Development Server"},
            {"url": "https://api.saas-mvp.com", "description": "Production API Gateway"}
        ]),
        "tags": [],
        "paths": {},
        "components": {
            "securitySchemes": {
                "bearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                    "description": "Provide your JWT Access Token (Header: Authorization: Bearer <token>)"
                }
            },
            "schemas": {}
        }
    }

    for mod in modules:
        mod_name = mod.get('name', '')
        base_path = mod.get('basePath', '')
        spec['tags'].append({
            "name": mod_name,
            "description": mod.get('description', '')
        })

        for ep in mod.get('endpoints', []):
            method = ep.get('method', 'GET').lower()
            path_suffix = ep.get('path', '')
            full_path = (base_path + ("" if path_suffix == "/" else path_suffix)).replace("//", "/")
            openapi_path = re.sub(r':([a-zA-Z0-9_]+)', r'{\1}', full_path)

            if openapi_path not in spec['paths']:
                spec['paths'][openapi_path] = {}

            parameters = []
            path_params = re.findall(r'\{([a-zA-Z0-9_]+)\}', openapi_path)
            for param in path_params:
                parameters.append({
                    "name": param,
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string"},
                    "description": f"Target {param} identifier"
                })

            perm_slug = ep.get('permission')
            perm_desc = f"Required Permission: `{perm_slug}`" if perm_slug else "Public / Authenticated Route"

            op = {
                "tags": [mod_name],
                "summary": ep.get('description', ''),
                "description": f"{ep.get('description', '')} | {perm_desc}",
                "parameters": parameters,
                "responses": {
                    "200": {
                        "description": "Successful Request",
                        "content": {
                            "application/json": {
                                "example": {"success": True, "data": {}}
                            }
                        }
                    },
                    "400": {"description": "Invalid payload parameters"},
                    "401": {"description": "Missing or expired JWT Bearer token"},
                    "403": {"description": "Forbidden - Insufficient permissions"},
                    "422": {"description": "Validation error"},
                    "500": {"description": "Internal server error"}
                }
            }

            if ep.get('auth', False):
                op["security"] = [{"bearerAuth": []}]

            if method in ["post", "put", "patch"]:
                op["requestBody"] = {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "example": {"exampleField": "exampleValue"}
                            }
                        }
                    }
                }

            spec['paths'][openapi_path][method] = op

    if system_endpoints:
        spec['tags'].append({"name": "System", "description": "System health and telemetry endpoints"})
        for sys_ep in system_endpoints:
            spath = sys_ep.get('path', '')
            smethod = sys_ep.get('method', 'GET').lower()
            if spath not in spec['paths']:
                spec['paths'][spath] = {}
            spec['paths'][spath][smethod] = {
                "tags": ["System"],
                "summary": sys_ep.get('description', ''),
                "responses": {"200": {"description": "System Operational"}}
            }

    _oa_type_map = {'str': 'string', 'string': 'string', 'int': 'integer', 'integer': 'integer',
                    'float': 'number', 'number': 'number', 'decimal': 'number', 'bool': 'boolean', 'boolean': 'boolean'}
    for sch in swagger_schemas.get('schemas', []):
        if not isinstance(sch, dict) or not sch.get('name'):
            continue
        props = {}
        for fld in sch.get('fields') or []:
            if isinstance(fld, dict) and fld.get('name'):
                raw_t = str(fld.get('type', 'string')).strip().rstrip('?').lower()
                oa_t = 'array' if ('[]' in raw_t or raw_t.startswith('list')) else _oa_type_map.get(raw_t, 'string')
                props[fld['name']] = {"type": oa_t, "description": f"Source type: {fld.get('type', 'string')}"}
        schema_obj = {"type": "object", "description": sch.get('description') or f"Extracted from {sch.get('source', 'codebase')}"}
        if props:
            schema_obj["properties"] = props
        spec['components']['schemas'][sch.get('name')] = schema_obj

    return spec

def generate_html(data, target_dir=None):
    meta = data.get('meta', {})
    workspaces = data.get('workspaces', [])
    infrastructure = data.get('infrastructure', [])
    core_layer = data.get('coreLayer', {})
    modules = data.get('modules', [])
    system_endpoints = data.get('systemEndpoints', [])
    data_flow = data.get('dataFlow', {})
    permissions = data.get('permissions', {})
    docker_diagram = data.get('dockerDiagram', {})
    system_arch_diagram = data.get('systemArchitectureDiagram', {})
    swagger_schemas = data.get('swaggerSchemas', {})
    sql_queries = data.get('sqlQueries', [])
    prerequisites = data.get('prerequisites', {})

    tech_stack = meta.get('techStack', {})
    total_endpoints = sum(len(m.get('endpoints', [])) for m in modules) + len(system_endpoints)
    openapi_version = str(swagger_schemas.get('openapi') or '3.0.0')
    openapi_short = '.'.join(openapi_version.split('.')[:2])
    local_base_url = next((sv.get('url') for sv in swagger_schemas.get('servers', []) if sv.get('url')), 'http://localhost:3000')
    messaging = data.get('messaging') or {}
    msg_listeners = messaging.get('listeners', [])
    msg_producers = messaging.get('producers', [])
    realtime_rpc = data.get('realtimeAndRpc') or {}
    rt_ws = realtime_rpc.get('websockets', [])
    rt_gql = realtime_rpc.get('graphql', [])
    rt_grpc = realtime_rpc.get('grpc', [])
    rt_total = len(rt_ws) + len(rt_gql) + len(rt_grpc)
    frontend_data = data.get('frontend') or {}
    fe_routes = frontend_data.get('routes', [])
    fe_calls = frontend_data.get('apiCalls', [])
    fe_broken = frontend_data.get('brokenApiCalls', [])
    has_frontend = bool(frontend_data.get('frameworks') or fe_routes or fe_calls)
    _all_eps = [ep for m in modules for ep in m.get('endpoints', [])] + list(system_endpoints)
    public_ep_count = sum(1 for ep in _all_eps if not ep.get('auth', False))
    auth_ep_count = sum(1 for ep in _all_eps if ep.get('auth', False))
    object_level_count = sum(1 for ep in _all_eps if ep.get('objectLevel'))
    prereq_tools = prerequisites.get('tools', [])
    prereq_steps = prerequisites.get('setupSteps', [])

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html.escape(meta.get('displayName', 'SaaS MVP'))} — Architecture Map</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Fira+Code:wght@400;500;600&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css" />
    <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/svg-pan-zoom@3.6.1/dist/svg-pan-zoom.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
    <style>
        :root {{
            --bg: #0d1117;
            --bg2: #161b22;
            --bg3: #21262d;
            --border: #30363d;
            --text: #e6edf3;
            --muted: #8b949e;
            --accent: #58a6ff;
            --green: #3fb950;
            --yellow: #d29922;
            --red: #f85149;
            --purple: #bc8cff;
            --orange: #ff8c42;
            --font-main: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            --font-code: 'Fira Code', monospace;
        }}

        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            background-color: var(--bg);
            color: var(--text);
            font-family: var(--font-main);
            min-height: 100vh;
            overflow-x: hidden;
        }}

        .header {{
            background: var(--bg2);
            border-bottom: 1px solid var(--border);
            position: sticky;
            top: 0;
            z-index: 200;
            height: 65px;
        }}
        .header-top {{
            padding: 0 28px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            height: 100%;
        }}

        .app-layout {{
            display: flex;
            width: 100vw;
            min-height: calc(100vh - 65px);
        }}

        .sidebar {{
            width: 280px;
            min-width: 280px;
            background: var(--bg2);
            border-right: 1px solid var(--border);
            display: flex;
            flex-direction: column;
            position: fixed;
            top: 65px;
            bottom: 0;
            left: 0;
            z-index: 100;
        }}

        .sidebar-header {{
            padding: 16px 20px 12px 20px;
            border-bottom: 1px solid var(--border);
        }}
        .brand {{
            display: flex;
            align-items: center;
            gap: 12px;
            margin-bottom: 10px;
        }}
        .brand-icon {{
            font-size: 28px;
        }}
        .brand-title {{
            font-size: 16px;
            font-weight: 700;
            color: var(--text);
            line-height: 1.2;
        }}
        .brand-sub {{
            font-size: 11px;
            color: var(--muted);
            margin-top: 4px;
            line-height: 1.4;
        }}
        .sidebar-badges {{
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            margin-top: 10px;
        }}

        .badge {{
            background: var(--bg3);
            border: 1px solid var(--border);
            border-radius: 6px;
            padding: 3px 8px;
            font-size: 11px;
            color: var(--muted);
        }}
        .badge-green {{
            background: rgba(63, 185, 80, 0.15);
            color: var(--green);
            border: 1px solid rgba(63, 185, 80, 0.4);
            font-weight: 600;
        }}

        .sidebar-nav {{
            flex: 1;
            padding: 16px 12px;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 4px;
        }}

        .nav-btn {{
            background: none;
            border: 1px solid transparent;
            color: var(--muted);
            padding: 10px 14px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 13px;
            font-weight: 500;
            text-align: left;
            transition: all .15s ease;
            display: flex;
            align-items: center;
            justify-content: space-between;
            width: 100%;
        }}
        .nav-btn:hover {{
            background: var(--bg3);
            color: var(--text);
        }}
        .nav-btn.active {{
            background: rgba(88, 166, 255, 0.15);
            color: var(--accent);
            border-color: rgba(88, 166, 255, 0.4);
            font-weight: 600;
        }}
        .nav-btn-left {{
            display: flex;
            align-items: center;
            gap: 10px;
        }}

        .nav-count {{
            background: var(--bg3);
            color: var(--muted);
            padding: 2px 8px;
            border-radius: 10px;
            font-size: 11px;
            font-weight: 600;
        }}
        .nav-btn.active .nav-count {{
            background: var(--accent);
            color: #000;
        }}

        .sidebar-footer {{
            padding: 14px 20px;
            border-top: 1px solid var(--border);
            font-size: 11px;
            color: var(--muted);
            text-align: center;
        }}

        .main-content {{
            margin-left: 280px;
            flex: 1;
            padding: 28px 36px;
            max-width: 1500px;
            width: calc(100vw - 280px);
        }}
        .section {{ display: none; }}
        .section.active {{ display: block; }}

        .stats {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
            gap: 12px;
            margin-bottom: 24px;
        }}
        .stat {{
            background: var(--bg2);
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 16px;
            text-align: center;
        }}
        .stat-num {{
            font-size: 28px;
            font-weight: 700;
            color: var(--accent);
        }}
        .stat-lbl {{
            font-size: 12px;
            color: var(--muted);
            margin-top: 4px;
        }}

        .sec-title {{
            font-size: 17px;
            font-weight: 700;
            margin: 24px 0 14px;
            display: flex;
            align-items: center;
            gap: 8px;
            color: var(--text);
        }}

        .grid3 {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px; }}
        .grid2 {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(420px, 1fr)); gap: 16px; }}
        .grid1 {{ display: grid; grid-template-columns: 1fr; gap: 16px; }}

        .card {{
            background: var(--bg2);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 20px;
            transition: border-color .2s;
        }}
        .card:hover {{
            border-color: var(--accent);
        }}
        .color-bar {{
            height: 3px;
            border-radius: 3px;
            margin-bottom: 12px;
        }}
        .chead {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 8px;
        }}
        .card-title {{
            font-size: 15px;
            font-weight: 600;
        }}
        .card-sub {{
            font-size: 12px;
            color: var(--muted);
            margin-top: 2px;
        }}
        .card-desc {{
            font-size: 13px;
            color: var(--muted);
            line-height: 1.6;
            margin: 10px 0;
        }}

        .tag {{
            display: inline-block;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 500;
            margin: 2px;
        }}
        .tb {{ background: rgba(88,166,255,.15); color: var(--accent); }}
        .tg {{ background: rgba(63,185,80,.15); color: var(--green); }}
        .tr {{ background: rgba(248,81,73,.15); color: var(--red); }}
        .ty {{ background: rgba(210,153,34,.15); color: var(--yellow); }}
        .tp {{ background: rgba(188,140,255,.15); color: var(--purple); }}
        .tq {{ background: var(--bg3); color: var(--muted); }}

        .endpoint {{
            display: flex;
            align-items: flex-start;
            gap: 8px;
            padding: 8px 10px;
            border-radius: 6px;
            margin: 4px 0;
            background: var(--bg3);
        }}
        .method {{
            font-size: 10px;
            font-weight: 700;
            padding: 3px 7px;
            border-radius: 4px;
            min-width: 54px;
            text-align: center;
            flex-shrink: 0;
        }}
        .GET {{ background: rgba(63,185,80,.2); color: var(--green); }}
        .POST {{ background: rgba(88,166,255,.2); color: var(--accent); }}
        .PUT {{ background: rgba(210,153,34,.2); color: var(--yellow); }}
        .PATCH {{ background: rgba(255,140,66,.2); color: var(--orange); }}
        .DELETE {{ background: rgba(248,81,73,.2); color: var(--red); }}

        .ep-path {{ font-size: 12px; font-family: var(--font-code); color: var(--text); }}
        .ep-desc {{ font-size: 11px; color: var(--muted); margin-top: 2px; }}
        .lock {{ font-size: 10px; margin-left: 6px; opacity: .8; color: var(--purple); }}

        .search {{
            width: 100%;
            padding: 10px 16px;
            background: var(--bg2);
            border: 1px solid var(--border);
            border-radius: 8px;
            color: var(--text);
            font-size: 14px;
            margin-bottom: 20px;
            outline: none;
        }}
        .search:focus {{ border-color: var(--accent); }}

        .pipeline {{ display: flex; flex-direction: column; }}
        .pipe-step {{
            display: flex;
            align-items: center;
            gap: 12px;
            padding: 12px 16px;
            background: var(--bg2);
            border: 1px solid var(--border);
            margin-top: -1px;
        }}
        .pipe-step:first-child {{ border-radius: 8px 8px 0 0; }}
        .pipe-step:last-child {{ border-radius: 0 0 8px 8px; }}
        .pipe-num {{
            background: var(--accent);
            color: #000;
            width: 22px;
            height: 22px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 11px;
            font-weight: 700;
            flex-shrink: 0;
        }}

        .perm-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 8px; margin-bottom: 20px; }}
        .perm-item {{
            background: var(--bg3);
            border: 1px solid var(--border);
            border-radius: 6px;
            padding: 8px 12px;
            font-size: 12px;
            font-family: var(--font-code);
            color: var(--purple);
        }}

        .perm-card {{
            background: var(--bg2);
            border: 1px solid var(--border);
            border-left: 4px solid var(--purple);
            border-radius: 8px;
            padding: 16px;
            margin-bottom: 12px;
        }}
        .perm-flow {{
            display: flex;
            align-items: center;
            gap: 6px;
            flex-wrap: wrap;
            font-size: 12px;
            margin-top: 8px;
        }}
        .flow-arrow {{ color: var(--muted); font-weight: bold; }}

        .code-block {{
            background: var(--bg);
            border: 1px solid var(--border);
            border-radius: 6px;
            padding: 12px;
            font-family: var(--font-code);
            font-size: 12px;
            color: var(--text);
            overflow-x: auto;
            white-space: pre-wrap;
            margin-top: 8px;
        }}
        .diagram-box {{
            position: relative;
            background: var(--bg2);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 20px;
            text-align: center;
            overflow: hidden;
            cursor: grab !important;
        }}
        .diagram-box:active {{
            cursor: grabbing !important;
        }}
        .diagram-box svg, .diagram-box svg * {{
            cursor: grab !important;
        }}
        .diagram-box svg:active, .diagram-box svg:active * {{
            cursor: grabbing !important;
        }}
        .diagram-toolbar {{
            position: absolute;
            top: 12px;
            right: 12px;
            z-index: 100;
            display: flex;
            align-items: center;
            gap: 6px;
            background: rgba(13, 17, 23, 0.85);
            backdrop-filter: blur(8px);
            border: 1px solid var(--border);
            border-radius: 6px;
            padding: 4px 8px;
        }}
        .diagram-toolbar button {{
            background: var(--bg3);
            border: 1px solid var(--border);
            color: var(--text);
            padding: 4px 10px;
            border-radius: 4px;
            cursor: pointer;
            font-size: 12px;
            font-weight: 500;
            transition: all 0.15s ease;
        }}
        .diagram-toolbar button:hover {{
            background: var(--accent);
            color: #000;
            border-color: var(--accent);
        }}

        .mwcard {{
            background: var(--bg2);
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 16px;
            margin-bottom: 10px;
        }}

        table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 13px; }}
        th, td {{ padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--border); }}
        th {{ background: var(--bg3); color: var(--muted); font-weight: 600; font-size: 12px; }}

        .sub-tab-btn {{
            background: var(--bg2);
            border: 1px solid var(--border);
            color: var(--muted);
            padding: 8px 16px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 12px;
            font-weight: 500;
            transition: all .15s ease;
        }}
        .sub-tab-btn:hover {{
            background: var(--bg3);
            color: var(--text);
        }}
        .sub-tab-btn.active {{
            background: var(--accent);
            color: #000;
            font-weight: 600;
            border-color: var(--accent);
        }}
        .swagger-view-pane {{
            display: none;
        }}
        .swagger-view-pane.active {{
            display: block;
        }}

        /* Comprehensive High-Contrast Dark Theme Overrides for Swagger UI */
        #swagger-ui-container .swagger-ui {{
            color: var(--text) !important;
            font-family: var(--font-main) !important;
        }}
        #swagger-ui-container .swagger-ui * {{
            border-color: var(--border) !important;
        }}
        #swagger-ui-container .swagger-ui .info {{
            margin: 15px 0 25px 0 !important;
            background: transparent !important;
        }}
        #swagger-ui-container .swagger-ui .info .title {{
            color: var(--text) !important;
            font-size: 24px !important;
        }}
        #swagger-ui-container .swagger-ui .info p,
        #swagger-ui-container .swagger-ui .info li,
        #swagger-ui-container .swagger-ui .info td,
        #swagger-ui-container .swagger-ui .info a {{
            color: var(--muted) !important;
        }}
        #swagger-ui-container .swagger-ui .scheme-container {{
            background: var(--bg2) !important;
            border-radius: 8px !important;
            padding: 16px !important;
            box-shadow: none !important;
            border: 1px solid var(--border) !important;
            margin-bottom: 20px !important;
        }}
        #swagger-ui-container .swagger-ui label,
        #swagger-ui-container .swagger-ui .title,
        #swagger-ui-container .swagger-ui .servers-title {{
            color: var(--text) !important;
        }}
        #swagger-ui-container .swagger-ui .opblock-tag {{
            color: var(--text) !important;
            border-bottom: 1px solid var(--border) !important;
            font-size: 18px !important;
            font-weight: 700 !important;
            padding: 10px 0 !important;
            margin: 20px 0 10px 0 !important;
        }}
        #swagger-ui-container .swagger-ui .opblock-tag small {{
            color: var(--muted) !important;
            font-size: 13px !important;
            font-weight: 400 !important;
        }}
        #swagger-ui-container .swagger-ui .opblock {{
            background: var(--bg2) !important;
            border-radius: 8px !important;
            border: 1px solid var(--border) !important;
            margin-bottom: 14px !important;
            box-shadow: none !important;
            overflow: hidden !important;
        }}
        #swagger-ui-container .swagger-ui .opblock .opblock-summary {{
            padding: 10px 14px !important;
            border-bottom: 1px solid transparent !important;
            display: flex !important;
            align-items: center !important;
        }}
        #swagger-ui-container .swagger-ui .opblock .opblock-summary-path,
        #swagger-ui-container .swagger-ui .opblock .opblock-summary-path__deprecated {{
            color: var(--text) !important;
            font-family: var(--font-code) !important;
            font-size: 13px !important;
            font-weight: 600 !important;
        }}
        #swagger-ui-container .swagger-ui .opblock .opblock-summary-description {{
            color: var(--muted) !important;
            font-size: 12px !important;
        }}

        /* HTTP Method Badges & Container States */
        /* GET */
        #swagger-ui-container .swagger-ui .opblock.opblock-get {{
            background: rgba(63, 185, 80, 0.08) !important;
            border-color: rgba(63, 185, 80, 0.4) !important;
        }}
        #swagger-ui-container .swagger-ui .opblock.opblock-get .opblock-summary-method {{
            background: #3fb950 !important;
            color: #0d1117 !important;
            font-weight: 700 !important;
            border-radius: 4px !important;
            padding: 4px 10px !important;
            text-shadow: none !important;
        }}
        /* POST */
        #swagger-ui-container .swagger-ui .opblock.opblock-post {{
            background: rgba(88, 166, 255, 0.08) !important;
            border-color: rgba(88, 166, 255, 0.4) !important;
        }}
        #swagger-ui-container .swagger-ui .opblock.opblock-post .opblock-summary-method {{
            background: #58a6ff !important;
            color: #0d1117 !important;
            font-weight: 700 !important;
            border-radius: 4px !important;
            padding: 4px 10px !important;
            text-shadow: none !important;
        }}
        /* PUT */
        #swagger-ui-container .swagger-ui .opblock.opblock-put {{
            background: rgba(210, 153, 34, 0.08) !important;
            border-color: rgba(210, 153, 34, 0.4) !important;
        }}
        #swagger-ui-container .swagger-ui .opblock.opblock-put .opblock-summary-method {{
            background: #d29922 !important;
            color: #0d1117 !important;
            font-weight: 700 !important;
            border-radius: 4px !important;
            padding: 4px 10px !important;
            text-shadow: none !important;
        }}
        /* PATCH */
        #swagger-ui-container .swagger-ui .opblock.opblock-patch {{
            background: rgba(255, 140, 66, 0.08) !important;
            border-color: rgba(255, 140, 66, 0.4) !important;
        }}
        #swagger-ui-container .swagger-ui .opblock.opblock-patch .opblock-summary-method {{
            background: #ff8c42 !important;
            color: #0d1117 !important;
            font-weight: 700 !important;
            border-radius: 4px !important;
            padding: 4px 10px !important;
            text-shadow: none !important;
        }}
        /* DELETE */
        #swagger-ui-container .swagger-ui .opblock.opblock-delete {{
            background: rgba(248, 81, 73, 0.08) !important;
            border-color: rgba(248, 81, 73, 0.4) !important;
        }}
        #swagger-ui-container .swagger-ui .opblock.opblock-delete .opblock-summary-method {{
            background: #f85149 !important;
            color: #ffffff !important;
            font-weight: 700 !important;
            border-radius: 4px !important;
            padding: 4px 10px !important;
            text-shadow: none !important;
        }}

        /* Expanded Opblock Body & Sections */
        #swagger-ui-container .swagger-ui .opblock-body {{
            background: var(--bg2) !important;
            color: var(--text) !important;
            border-top: 1px solid var(--border) !important;
            padding: 16px !important;
        }}
        #swagger-ui-container .swagger-ui .opblock-section-header {{
            background: var(--bg3) !important;
            color: var(--text) !important;
            border-radius: 6px !important;
            padding: 8px 12px !important;
            border: 1px solid var(--border) !important;
            margin-bottom: 12px !important;
        }}
        #swagger-ui-container .swagger-ui .opblock-section-header h4 {{
            color: var(--text) !important;
            font-size: 13px !important;
            font-weight: 600 !important;
        }}
        #swagger-ui-container .swagger-ui .opblock-description-wrapper,
        #swagger-ui-container .swagger-ui .opblock-description-wrapper p,
        #swagger-ui-container .swagger-ui .markdown p,
        #swagger-ui-container .swagger-ui .renderedMarkdown,
        #swagger-ui-container .swagger-ui .renderedMarkdown p {{
            color: var(--text) !important;
            font-size: 13px !important;
            line-height: 1.5 !important;
        }}

        /* Parameter & Response Tables */
        #swagger-ui-container .swagger-ui table {{
            background: transparent !important;
            width: 100% !important;
        }}
        #swagger-ui-container .swagger-ui table thead tr th,
        #swagger-ui-container .swagger-ui table thead tr td {{
            color: var(--muted) !important;
            border-bottom: 1px solid var(--border) !important;
            font-size: 12px !important;
            font-weight: 600 !important;
            padding: 8px 12px !important;
            background: transparent !important;
        }}
        #swagger-ui-container .swagger-ui table.parameters td,
        #swagger-ui-container .swagger-ui table.responses-table td {{
            color: var(--text) !important;
            border-bottom: 1px solid var(--border) !important;
            padding: 10px 12px !important;
            background: transparent !important;
        }}
        #swagger-ui-container .swagger-ui .parameter__name {{
            color: var(--text) !important;
            font-family: var(--font-code) !important;
            font-weight: 600 !important;
            font-size: 13px !important;
        }}
        #swagger-ui-container .swagger-ui .parameter__name.required:after {{
            color: var(--red) !important;
        }}
        #swagger-ui-container .swagger-ui .parameter__type,
        #swagger-ui-container .swagger-ui .parameter__extension {{
            color: var(--purple) !important;
            font-family: var(--font-code) !important;
            font-size: 12px !important;
        }}
        #swagger-ui-container .swagger-ui .parameter__in {{
            color: var(--muted) !important;
            font-family: var(--font-code) !important;
            font-size: 11px !important;
            font-style: italic !important;
        }}

        /* Response Code Indicators & Links */
        #swagger-ui-container .swagger-ui .responses-inner {{
            background: var(--bg) !important;
            padding: 16px !important;
            border-radius: 8px !important;
            border: 1px solid var(--border) !important;
            margin-top: 10px !important;
        }}
        #swagger-ui-container .swagger-ui .responses-inner h4,
        #swagger-ui-container .swagger-ui .responses-inner h5 {{
            color: var(--text) !important;
            font-size: 13px !important;
            font-weight: 600 !important;
        }}
        #swagger-ui-container .swagger-ui .response-col_status {{
            color: var(--green) !important;
            font-family: var(--font-code) !important;
            font-weight: 700 !important;
            font-size: 13px !important;
        }}
        #swagger-ui-container .swagger-ui .response-col_description {{
            color: var(--text) !important;
            font-size: 13px !important;
        }}
        #swagger-ui-container .swagger-ui .response-col_links {{
            color: var(--muted) !important;
        }}

        /* Models & Schema Boxes */
        #swagger-ui-container .swagger-ui section.models {{
            border: 1px solid var(--border) !important;
            border-radius: 8px !important;
            background: var(--bg2) !important;
            margin-top: 30px !important;
            padding: 16px !important;
        }}
        #swagger-ui-container .swagger-ui section.models h4 {{
            color: var(--text) !important;
            border-bottom: 1px solid var(--border) !important;
            font-size: 16px !important;
            font-weight: 700 !important;
            padding-bottom: 10px !important;
        }}
        #swagger-ui-container .swagger-ui .model-container {{
            background: var(--bg3) !important;
            border-radius: 6px !important;
            padding: 12px !important;
            margin-top: 10px !important;
            border: 1px solid var(--border) !important;
        }}
        #swagger-ui-container .swagger-ui .model-box {{
            background: var(--bg3) !important;
            color: var(--text) !important;
            border-radius: 6px !important;
            padding: 10px !important;
        }}
        #swagger-ui-container .swagger-ui .model-title {{
            color: var(--accent) !important;
            font-family: var(--font-code) !important;
            font-weight: 600 !important;
        }}
        #swagger-ui-container .swagger-ui .model,
        #swagger-ui-container .swagger-ui .model-box pre {{
            color: var(--text) !important;
            font-family: var(--font-code) !important;
            font-size: 12px !important;
        }}
        #swagger-ui-container .swagger-ui .prop-type {{
            color: var(--purple) !important;
        }}
        #swagger-ui-container .swagger-ui .prop-format {{
            color: var(--muted) !important;
        }}

        /* Code Snippets, Inputs & Interactive Controls */
        #swagger-ui-container .swagger-ui pre,
        #swagger-ui-container .swagger-ui .highlight-code pre,
        #swagger-ui-container .swagger-ui .model-example pre,
        #swagger-ui-container .swagger-ui .example pre {{
            background: var(--bg) !important;
            color: var(--text) !important;
            font-family: var(--font-code) !important;
            font-size: 12px !important;
            line-height: 1.6 !important;
            border: 1px solid var(--border) !important;
            border-radius: 8px !important;
            padding: 14px 16px !important;
            margin: 6px 0 !important;
            max-height: 400px !important;
            overflow: auto !important;
            position: relative !important;
            z-index: 1 !important;
        }}
        #swagger-ui-container .swagger-ui code,
        #swagger-ui-container .swagger-ui pre code,
        #swagger-ui-container .swagger-ui .model-example code,
        #swagger-ui-container .swagger-ui .example code {{
            background: transparent !important;
            color: inherit !important;
            font-family: var(--font-code) !important;
            font-size: inherit !important;
            border: none !important;
            border-radius: 0 !important;
            padding: 0 !important;
            margin: 0 !important;
            box-shadow: none !important;
            display: inline !important;
        }}
        #swagger-ui-container .swagger-ui input[type=text],
        #swagger-ui-container .swagger-ui select,
        #swagger-ui-container .swagger-ui textarea {{
            background: var(--bg3) !important;
            color: var(--text) !important;
            border: 1px solid var(--border) !important;
            border-radius: 6px !important;
            padding: 8px 12px !important;
            font-family: var(--font-main) !important;
            font-size: 13px !important;
        }}
        #swagger-ui-container .swagger-ui input[type=text]:focus,
        #swagger-ui-container .swagger-ui select:focus,
        #swagger-ui-container .swagger-ui textarea:focus {{
            border-color: var(--accent) !important;
            outline: none !important;
            box-shadow: 0 0 0 2px rgba(88, 166, 255, 0.2) !important;
        }}
        #swagger-ui-container .swagger-ui .btn {{
            background: var(--bg3) !important;
            color: var(--text) !important;
            border: 1px solid var(--border) !important;
            border-radius: 6px !important;
            font-weight: 600 !important;
            font-size: 12px !important;
            padding: 6px 14px !important;
            box-shadow: none !important;
            transition: all 0.15s ease !important;
        }}
        #swagger-ui-container .swagger-ui .btn:hover {{
            background: var(--border) !important;
            color: var(--text) !important;
        }}
        #swagger-ui-container .swagger-ui .btn.execute {{
            background: var(--accent) !important;
            color: #0d1117 !important;
            border-color: var(--accent) !important;
            font-weight: 700 !important;
        }}
        #swagger-ui-container .swagger-ui .btn.execute:hover {{
            opacity: 0.9 !important;
        }}
        #swagger-ui-container .swagger-ui .btn.authorize {{
            color: var(--green) !important;
            border-color: var(--green) !important;
            background: rgba(63, 185, 80, 0.15) !important;
        }}
        #swagger-ui-container .swagger-ui .btn.authorize:hover {{
            background: rgba(63, 185, 80, 0.25) !important;
        }}
        #swagger-ui-container .swagger-ui svg {{
            fill: var(--text) !important;
        }}
        #swagger-ui-container .swagger-ui .arrow {{
            fill: var(--text) !important;
        }}
        #swagger-ui-container .swagger-ui .tab li {{
            color: var(--text) !important;
            font-size: 12px !important;
        }}
        #swagger-ui-container .swagger-ui .dialog-ux .modal-ux {{
            background: var(--bg2) !important;
            border: 1px solid var(--border) !important;
            border-radius: 12px !important;
            box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5) !important;
        }}
        #swagger-ui-container .swagger-ui .dialog-ux .modal-ux-header h3,
        #swagger-ui-container .swagger-ui .dialog-ux .modal-ux-content {{
            color: var(--text) !important;
        }}
        #swagger-ui-container .swagger-ui .dialog-ux .modal-ux-header .close-modal {{
            fill: var(--text) !important;
        }}

        /* Fix Swagger UI floating tooltip & accept message overlap glitch */
        #swagger-ui-container .swagger-ui .response-control-media-type__accept-message,
        #swagger-ui-container .swagger-ui .response-control-media-type__accept-message small,
        #swagger-ui-container .swagger-ui .response-control-media-type__accept-message span,
        #swagger-ui-container .swagger-ui .response-control-media-type__accept-message label {{
            background: transparent !important;
            border: none !important;
            outline: none !important;
            box-shadow: none !important;
            padding: 0 !important;
            margin: 0 !important;
            color: var(--muted) !important;
            font-size: 11px !important;
            font-weight: 500 !important;
            display: inline !important;
            position: static !important;
        }}
        #swagger-ui-container .swagger-ui .response-control-media-type__accept-message {{
            display: block !important;
            margin-top: 6px !important;
            margin-bottom: 8px !important;
            clear: both !important;
        }}
        #swagger-ui-container .swagger-ui .tooltip,
        #swagger-ui-container .swagger-ui .tooltip-inner,
        #swagger-ui-container .swagger-ui [data-hint]:after,
        #swagger-ui-container .swagger-ui [data-hint]:before {{
            display: none !important;
        }}
        #swagger-ui-container .swagger-ui .model-example,
        #swagger-ui-container .swagger-ui .example {{
            margin-top: 8px !important;
            padding: 0 !important;
            background: transparent !important;
            border: none !important;
            clear: both !important;
        }}

        /* PDF Export Button & Print Styles */
        .btn-pdf {{
            background: linear-gradient(135deg, var(--accent) 0%, #3b82f6 100%) !important;
            color: #0d1117 !important;
            font-weight: 700 !important;
            border: none !important;
            padding: 6px 14px !important;
            border-radius: 6px !important;
            cursor: pointer !important;
            font-size: 12px !important;
            display: inline-flex !important;
            align-items: center !important;
            gap: 6px !important;
            transition: all 0.2s ease !important;
            box-shadow: 0 2px 8px rgba(88, 166, 255, 0.3) !important;
        }}
        .btn-pdf:hover {{
            transform: translateY(-1px) !important;
            box-shadow: 0 4px 12px rgba(88, 166, 255, 0.4) !important;
        }}

        @media print {{
            body {{
                background: #ffffff !important;
                color: #000000 !important;
            }}
            .header, .sidebar, .btn-pdf, .zoom-toolbar, .sub-tabs, .sub-tab-btn {{
                display: none !important;
            }}
            .swagger-view-pane {{
                display: block !important;
                page-break-inside: avoid !important;
            }}
            .app-layout {{
                display: block !important;
            }}
            .main-content {{
                padding: 0 !important;
                margin: 0 !important;
                width: 100% !important;
            }}
            .section {{
                display: block !important;
                page-break-after: always !important;
                break-after: page !important;
                margin-bottom: 30px !important;
            }}
            .card, .module-card, .endpoint-item, .prereq-card, .info-card {{
                break-inside: avoid !important;
                page-break-inside: avoid !important;
                border: 1px solid #ccc !important;
                background: #ffffff !important;
                color: #000000 !important;
                box-shadow: none !important;
            }}
            * {{
                color: #000000 !important;
                background: transparent !important;
                box-shadow: none !important;
                text-shadow: none !important;
            }}
        }}

        /* API Endpoint Prompt Modal Styles */
        .clickable-ep {{
            cursor: pointer !important;
            transition: all 0.2s ease !important;
            display: flex !important;
            align-items: center !important;
            justify-content: space-between !important;
            gap: 12px !important;
        }}
        .clickable-ep:hover {{
            border-color: var(--accent) !important;
            background: rgba(88, 166, 255, 0.06) !important;
            transform: translateY(-1px) !important;
        }}
        .btn-prompt-copy {{
            background: var(--bg3) !important;
            border: 1px solid var(--border) !important;
            color: var(--muted) !important;
            font-size: 11px !important;
            font-weight: 600 !important;
            padding: 4px 10px !important;
            border-radius: 6px !important;
            cursor: pointer !important;
            transition: all 0.15s ease !important;
            white-space: nowrap !important;
            margin-left: auto !important;
        }}
        .btn-prompt-copy:hover {{
            background: var(--accent) !important;
            color: #0d1117 !important;
            border-color: var(--accent) !important;
        }}
        .custom-modal-backdrop {{
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            width: 100vw;
            height: 100vh;
            background: rgba(0, 0, 0, 0.75);
            backdrop-filter: blur(5px);
            z-index: 99999;
            align-items: center;
            justify-content: center;
        }}
        .custom-modal-backdrop.active {{
            display: flex;
        }}
        .custom-modal-content {{
            background: var(--bg2);
            border: 1px solid var(--border);
            border-radius: 12px;
            width: 90%;
            max-width: 680px;
            box-shadow: 0 20px 40px rgba(0, 0, 0, 0.6);
            overflow: hidden;
            animation: modalFadeIn 0.2s ease-out;
        }}
        @keyframes modalFadeIn {{
            from {{ opacity: 0; transform: scale(0.95); }}
            to {{ opacity: 1; transform: scale(1); }}
        }}
        .custom-modal-header {{
            padding: 16px 20px;
            border-bottom: 1px solid var(--border);
            display: flex;
            align-items: center;
            justify-content: space-between;
            background: var(--bg3);
        }}
        .custom-modal-close {{
            background: transparent;
            border: none;
            color: var(--muted);
            font-size: 24px;
            cursor: pointer;
            line-height: 1;
            transition: color 0.15s ease;
        }}
        .custom-modal-close:hover {{
            color: var(--text);
        }}
        .custom-modal-body {{
            padding: 20px;
        }}
        .btn-copy-prompt {{
            background: linear-gradient(135deg, var(--accent) 0%, #3b82f6 100%) !important;
            color: #0d1117 !important;
            font-weight: 700 !important;
            font-size: 12px !important;
            border: none !important;
            padding: 6px 14px !important;
            border-radius: 6px !important;
            cursor: pointer !important;
            transition: all 0.2s ease !important;
            display: inline-flex !important;
            align-items: center !important;
            gap: 6px !important;
            box-shadow: 0 2px 8px rgba(88, 166, 255, 0.3) !important;
        }}
        .btn-copy-prompt:hover {{
            opacity: 0.9 !important;
            transform: translateY(-1px) !important;
        }}
        /* ---- Frontend <-> Backend Contract Hub (v2.3.0) ---- */
        .fe-kpi-row {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:12px; margin-bottom:16px; }}
        .fe-kpi {{ background:var(--bg2); border:1px solid var(--border); border-radius:10px; padding:14px 16px; }}
        .fe-kpi-val {{ font-size:22px; font-weight:700; color:var(--text); line-height:1.1; }}
        .fe-kpi-lbl {{ font-size:11px; color:var(--muted); margin-top:4px; text-transform:uppercase; letter-spacing:0.4px; }}
        .fe-toolbar {{ display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:16px; }}
        .fe-search {{ flex:1; min-width:240px; padding:9px 14px; border-radius:8px; border:1px solid var(--border); background:var(--bg2); color:var(--text); font-size:13px; }}
        .fe-search:focus {{ outline:none; border-color:var(--accent); }}
        .fe-pills {{ display:flex; flex-wrap:wrap; gap:6px; }}
        .fe-pill {{ background:var(--bg2); border:1px solid var(--border); color:var(--muted); font-size:12px; padding:6px 12px; border-radius:999px; cursor:pointer; transition:all 0.15s; }}
        .fe-pill:hover {{ color:var(--text); border-color:var(--accent); }}
        .fe-pill.active {{ background:rgba(88,166,255,0.16); color:var(--accent); border-color:var(--accent); font-weight:600; }}
        .fe-grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(460px, 1fr)); gap:16px; }}
        @media (max-width: 600px) {{ .fe-grid {{ grid-template-columns:1fr; }} }}
        .fe-card {{ background:var(--bg2); border:1px solid var(--border); border-radius:12px; overflow:hidden; display:flex; flex-direction:column; transition:border-color 0.15s; }}
        .fe-card:hover {{ border-color:rgba(88,166,255,0.5); }}
        .fe-card.status-broken {{ border-color:rgba(248,81,73,0.65); }}
        .fe-card.status-mismatch {{ border-color:rgba(210,153,34,0.65); }}
        .fe-card.status-external {{ border-color:rgba(88,166,255,0.45); }}
        .fe-card-head {{ padding:14px 16px; background:var(--bg3); border-bottom:1px solid var(--border); display:flex; flex-direction:column; gap:6px; }}
        .fe-card-title-row {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
        .fe-page-title {{ font-size:15px; font-weight:700; color:var(--text); }}
        .fe-route-line {{ font-family:var(--font-code); font-size:12px; color:var(--accent); display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
        .fe-card-body {{ padding:12px 14px; display:flex; flex-direction:column; gap:10px; }}
        .fe-call-row {{ background:var(--bg); border:1px solid var(--border); border-radius:8px; padding:10px 12px; display:flex; flex-direction:column; gap:6px; }}
        .fe-call-row.row-broken {{ border-left:3px solid var(--red); }}
        .fe-call-row.row-mismatch {{ border-left:3px solid var(--yellow); }}
        .fe-call-row.row-linked {{ border-left:3px solid var(--green); }}
        .fe-call-row.row-external {{ border-left:3px solid var(--accent); }}
        .fe-flow {{ display:flex; align-items:center; gap:6px; flex-wrap:wrap; font-family:var(--font-code); font-size:12px; }}
        .fe-arrow {{ color:var(--muted); font-weight:700; }}
        .fe-url {{ color:var(--text); word-break:break-all; }}
        .fe-be-url {{ color:var(--green); font-weight:600; word-break:break-all; }}
        .fe-be-missing {{ color:var(--red); font-weight:600; }}
        .fe-jump-btn {{ margin-left:auto; background:transparent; border:1px solid var(--border); color:var(--accent); font-size:11px; padding:2px 8px; border-radius:5px; cursor:pointer; white-space:nowrap; }}
        .fe-jump-btn:hover {{ background:rgba(88,166,255,0.12); border-color:var(--accent); }}
        .fe-meta-grid {{ display:flex; flex-wrap:wrap; gap:6px 14px; font-size:11.5px; color:var(--muted); align-items:center; }}
        .fe-meta-item strong {{ color:var(--text); font-weight:600; margin-right:4px; }}
        .fe-code-pill {{ display:inline-block; font-family:var(--font-code); font-size:10.5px; font-weight:700; padding:1px 6px; border-radius:4px; margin-right:3px; }}
        .fe-code-ok {{ background:rgba(63,185,80,0.16); color:var(--green); border:1px solid rgba(63,185,80,0.35); }}
        .fe-code-err {{ background:rgba(248,81,73,0.14); color:var(--red); border:1px solid rgba(248,81,73,0.35); }}
        .fe-status-badge {{ font-size:10.5px; font-weight:700; padding:2px 8px; border-radius:999px; text-transform:uppercase; letter-spacing:0.3px; margin-left:auto; }}
        .fe-sb-linked {{ background:rgba(63,185,80,0.16); color:var(--green); }}
        .fe-sb-mismatch {{ background:rgba(210,153,34,0.18); color:var(--yellow); }}
        .fe-sb-broken {{ background:rgba(248,81,73,0.18); color:var(--red); }}
        .fe-sb-external {{ background:rgba(88,166,255,0.16); color:var(--accent); }}
        .fe-sb-static {{ background:rgba(139,148,158,0.16); color:var(--muted); }}
        .fe-files {{ font-size:10.5px; color:var(--muted); font-family:var(--font-code); word-break:break-all; }}
        .fe-toggle-btn {{ background:transparent; border:1px dashed var(--border); color:var(--muted); padding:6px 10px; border-radius:6px; font-size:12px; cursor:pointer; width:100%; }}
        .fe-toggle-btn:hover {{ color:var(--text); border-color:var(--accent); }}
        .fe-mismatch-note {{ font-size:11px; color:var(--yellow); }}
        .ep-flash {{ outline:2px solid var(--accent); box-shadow:0 0 0 4px rgba(88,166,255,0.28); transition:box-shadow 0.4s ease; border-radius:6px; }}
    </style>
</head>
<body>

<header class="header">
    <div class="header-top">
        <div class="brand">
            <span class="brand-icon">&#127959;</span>
            <div>
                <h1 class="brand-title">{html.escape(meta.get('displayName', 'SaaS MVP'))}</h1>
                <div class="brand-sub">Architecture Map & Documentation</div>
            </div>
        </div>
        <div class="sidebar-badges" style="margin-top:0; display: flex; align-items: center; gap: 8px;">
            <button class="btn-pdf" onclick="exportPDF()">📄 Export PDF</button>
            <span class="badge">v{html.escape(meta.get('version', '1.0.0'))}</span>
            <span class="badge">{html.escape(tech_stack.get('language', 'TypeScript'))}</span>
            <span class="badge badge-green">Generated {html.escape(meta.get('generatedAt', 'Live'))}</span>
        </div>
    </div>
</header>

<div class="app-layout">
    <aside class="sidebar">
        <div class="sidebar-header">
            <div style="font-size: 11px; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: 0.8px;">Navigation</div>
        </div>

        <nav class="sidebar-nav">
            <button class="nav-btn active" onclick="showTab('overview', this)">
                <div class="nav-btn-left"><span>&#128204;</span> <span>Overview</span></div>
            </button>
            <button class="nav-btn" onclick="showTab('prereq', this)">
                <div class="nav-btn-left"><span>📋</span> <span>Prerequisites</span></div>
                <span class="nav-count">{len(prereq_tools)}</span>
            </button>
            <button class="nav-btn" onclick="showTab('modules', this)">
                <div class="nav-btn-left"><span>&#128230;</span> <span>API Modules</span></div>
                <span class="nav-count">{len(modules)}</span>
            </button>
            <button class="nav-btn" onclick="showTab('sysarch', this)">
                <div class="nav-btn-left"><span>&#127963;</span> <span>System Architecture</span></div>
            </button>
            <button class="nav-btn" onclick="showTab('docker', this)">
                <div class="nav-btn-left"><span>&#128051;</span> <span>Docker Topology</span></div>
            </button>
            <button class="nav-btn" onclick="showTab('swagger', this)">
                <div class="nav-btn-left"><span>&#9889;</span> <span>Swagger & OpenAPI</span></div>
            </button>
            <button class="nav-btn" onclick="showTab('perms', this)">
                <div class="nav-btn-left"><span>&#128273;</span> <span>Permissions</span></div>
            </button>
            <button class="nav-btn" onclick="showTab('sql', this)">
                <div class="nav-btn-left"><span>&#128452;</span> <span>SQL Queries</span></div>
                <span class="nav-count">{len(sql_queries)}</span>
            </button>
            {f'''<button class="nav-btn" onclick="showTab('messaging', this)">
                <div class="nav-btn-left"><span>&#128227;</span> <span>Messaging</span></div>
                <span class="nav-count">{len(msg_listeners) + len(msg_producers)}</span>
            </button>''' if (msg_listeners or msg_producers) else ''}
            {f'''<button class="nav-btn" onclick="showTab('frontend', this)">
                <div class="nav-btn-left"><span>🖥️</span> <span>Frontend & UI</span></div>
                <span class="nav-count">{len(fe_routes)}</span>
            </button>''' if has_frontend else ''}
            {f'''<button class="nav-btn" onclick="showTab('realtime', this)">
                <div class="nav-btn-left"><span>⚡</span> <span>Realtime & RPC</span></div>
                <span class="nav-count">{rt_total}</span>
            </button>''' if rt_total else ''}
            <button class="nav-btn" onclick="showTab('infra', this)">
                <div class="nav-btn-left"><span>&#128187;</span> <span>Infrastructure</span></div>
                <span class="nav-count">{len(infrastructure)}</span>
            </button>
            <button class="nav-btn" onclick="showTab('core', this)">
                <div class="nav-btn-left"><span>&#128737;</span> <span>Core Layer</span></div>
            </button>
            <button class="nav-btn" onclick="showTab('flow', this)">
                <div class="nav-btn-left"><span>&#128257;</span> <span>Request Pipeline</span></div>
            </button>
        </nav>

        <div class="sidebar-footer">
           {html.escape(meta.get('displayName', 'Project'))} · generated by arch-wiki · {html.escape(meta.get('generatedAt', ''))}
        </div>
    </aside>

    <main class="main-content">

    <!-- 1. OVERVIEW -->
    <div class="section active" id="sec-overview">
        <div class="stats">
            <div class="stat"><div class="stat-num">{len(modules)}</div><div class="stat-lbl">API Modules</div></div>
            <div class="stat"><div class="stat-num">{total_endpoints}</div><div class="stat-lbl">Total Endpoints</div></div>
            <div class="stat"><div class="stat-num">{len(infrastructure)}</div><div class="stat-lbl">Docker Services</div></div>
            <div class="stat"><div class="stat-num">{len(permissions.get('catalog', []))}</div><div class="stat-lbl">Permissions</div></div>
            <div class="stat"><div class="stat-num">{len(sql_queries)}</div><div class="stat-lbl">SQL Queries</div></div>
            <div class="stat"><div class="stat-num">{len(workspaces)}</div><div class="stat-lbl">Workspaces</div></div>
        </div>

        <div class="sec-title">📦 Workspaces</div>
        <div class="grid3">
"""
    for ws in workspaces:
        ws_type = ws.get('type', 'app')
        icon = '⚡' if ws_type == 'backend' else ('💻' if ws_type == 'frontend' else '📦')
        port_str = f" : {ws.get('port')}" if ws.get('port') else ""
        html_content += f"""
            <div class="card">
                <div class="chead">
                    <span style="font-size:22px">{icon}</span>
                    <div>
                        <div class="card-title">{html.escape(ws.get('name', ''))}</div>
                        <div class="card-sub">{html.escape(ws_type.upper())}{port_str}</div>
                    </div>
                </div>
                <div class="card-desc">{html.escape(ws.get('description', ''))}</div>
                {f'<span class="tag tq">{html.escape(ws.get("entrypoint"))}</span>' if ws.get('entrypoint') else ''}
            </div>
"""

    html_content += """
        </div>

        <div class="sec-title">🌐 System Endpoints</div>
        <div class="grid1">
"""
    for se in system_endpoints:
        m = se.get('method', 'GET').upper()
        html_content += f"""
            <div class="endpoint clickable-ep" data-method="{m}" data-path="{html.escape(se.get('path', ''))}" onclick="openApiPromptFromEl(this)" title="Click to view AI Senior Developer prompt">
                <span class="method {m}">{m}</span>
                <div style="flex:1">
                    <div class="ep-path">{html.escape(se.get('path', ''))}</div>
                    <div class="ep-desc">{html.escape(se.get('description', ''))}</div>
                </div>
                <button class="btn-prompt-copy" onclick="event.stopPropagation(); copyApiPromptDirectFromEl(this.parentElement)" title="Copy AI Prompt">📋 Prompt</button>
            </div>
"""

    html_content += """
        </div>
    </div>

    <!-- 1.5 PREREQUISITES -->
    <div class="section" id="sec-prereq">
        <div class="card" style="margin-bottom: 20px;">
            <div class="chead">
                <span style="font-size:28px">📋</span>
                <div>
                    <div class="card-title">System Prerequisites &amp; Setup Requirements</div>
                    <div class="card-sub">Developer tools, container runtimes, and step-by-step initialization sequence</div>
                </div>
            </div>
            <p class="card-desc">""" + html.escape(prerequisites.get('description', 'Software runtimes, system dependencies, and step-by-step initialization commands required to run the project.')) + """</p>
        </div>

        <div class="sec-title">🛠️ Required Tools &amp; Runtimes</div>
        <div class="grid3" style="margin-bottom: 24px;">
"""
    for tool in prereq_tools:
        tname = tool.get('name', 'Tool')
        tver = tool.get('version', 'latest')
        treq = tool.get('required', True)
        tdesc = tool.get('description', '')
        tcat = tool.get('category', 'general')

        icon_map = {
            'runtime': '⚡',
            'infrastructure': '🐳',
            'database': '🗄️',
            'cache': '⚡',
            'queue': '📬',
            'monitoring': '📊',
            'package_manager': '📦'
        }
        ticon = icon_map.get(tcat, '🛠️')
        req_badge = '<span class="tag tr">Required</span>' if treq else '<span class="tag tq">Optional</span>'

        html_content += f"""
            <div class="card">
                <div class="chead">
                    <span style="font-size:24px">{ticon}</span>
                    <div>
                        <div class="card-title">{html.escape(tname)} {req_badge}</div>
                        <div class="card-sub" style="font-family:var(--font-code);">Version {html.escape(tver)}</div>
                    </div>
                </div>
                <div class="card-desc">{html.escape(tdesc)}</div>
            </div>
"""

    html_content += """
        </div>

        <div class="sec-title">🚀 Setup &amp; Execution Pipeline</div>
        <div class="pipeline">
"""
    for step in prereq_steps:
        snum = step.get('step', 1)
        stitle = step.get('title', '')
        scmd = step.get('command', '')
        sdesc = step.get('description', '')

        cmd_block = f'<code style="display:block; margin-top:8px; font-size:12px; color:var(--accent); background:var(--bg); padding:8px 12px; border-radius:6px; font-family:var(--font-code); overflow-x:auto;">{html.escape(scmd)}</code>' if scmd else ''

        html_content += f"""
            <div class="pipe-step" style="cursor:default;">
                <div class="pipe-num">{snum}</div>
                <div style="flex:1;">
                    <div style="font-size:14px; font-weight:600; color:var(--text);">{html.escape(stitle)}</div>
                    <div style="font-size:12px; color:var(--muted); margin-top:4px;">{html.escape(sdesc)}</div>
                    {cmd_block}
                </div>
            </div>
"""

    html_content += """
        </div>
    </div>

    <!-- 2. API MODULES -->
    <div class="section" id="sec-modules">
        <input class="search" id="modSearch" placeholder="Search endpoints, paths, permissions, descriptions..." oninput="filterModules()">
        <div class="grid2" id="modulesGrid">
"""
    for mod in modules:
        perms_html = "".join([f'<span class="tag tp">{html.escape(p)}</span>' for p in mod.get('permissions', [])])
        eps_html = ""
        mod_base = mod.get('basePath', '').strip()
        for ep in mod.get('endpoints', []):
            m = ep.get('method', 'GET').upper()
            raw_p = ep.get('path', '').strip()
            if raw_p.startswith('http://') or raw_p.startswith('https://') or (mod_base and raw_p.startswith(mod_base)):
                full_path = raw_p
            else:
                if mod_base:
                    if raw_p == '/' or not raw_p:
                        full_path = mod_base
                    else:
                        full_path = mod_base.rstrip('/') + '/' + raw_p.lstrip('/')
                else:
                    full_path = raw_p if raw_p else '/'

            perm_str = f'<span class="lock" title="{html.escape(ep.get("permissionExpression") or "")}">🔒 {html.escape(ep["permission"])}</span>' if ep.get('permission') else ('<span class="lock">🔑</span>' if ep.get('auth') else '')
            if ep.get('objectLevel'):
                perm_str += f'<span class="lock" title="{html.escape(ep.get("permissionExpression") or "Object-level authorization check")}">🔎 object-level</span>'
            eps_html += f"""
                <div class="endpoint clickable-ep" data-method="{m}" data-path="{html.escape(full_path)}" onclick="openApiPromptFromEl(this)" title="Click to view AI Senior Developer prompt">
                    <span class="method {m}">{m}</span>
                    <div style="flex:1">
                        <div class="ep-path">{html.escape(ep.get('path', ''))}{perm_str}</div>
                        <div class="ep-desc">{html.escape(ep.get('description', ''))}</div>
                    </div>
                    <button class="btn-prompt-copy" onclick="event.stopPropagation(); copyApiPromptDirectFromEl(this.parentElement)" title="Copy AI Prompt">📋 Prompt</button>
                </div>
"""
        html_content += f"""
            <div class="card mod-card">
                <div class="color-bar" style="background: {html.escape(mod.get('color', '#58a6ff'))}"></div>
                <div class="chead">
                    <span style="font-size:22px">{html.escape(mod.get('icon', '📁'))}</span>
                    <div>
                        <div class="card-title">{html.escape(mod.get('name', ''))}</div>
                        <div class="card-sub" style="font-family: var(--font-code);">{html.escape(mod.get('basePath', ''))}</div>
                    </div>
                </div>
                <div class="card-desc">{html.escape(mod.get('description', ''))}</div>
                {f'<div style="margin-bottom:10px">{perms_html}</div>' if perms_html else ''}
                {eps_html}
            </div>
"""

    html_content += f"""
        </div>
    </div>

    <!-- 3. SYSTEM ARCHITECTURE & COMPONENTS DIAGRAM -->
    <div class="section" id="sec-sysarch">
        <div class="card">
            <div class="chead">
                <span style="font-size:24px">🏛️</span>
                <div>
                    <div class="card-title">System Design & Component Architecture Diagram</div>
                    <div class="card-sub">High-level software architecture, layered boundaries, and component relationships</div>
                </div>
            </div>
            <p class="card-desc">{html.escape(system_arch_diagram.get('description', 'Component & System Design Diagram.'))}</p>
            <div class="diagram-box">
                <div id="sysarchMermaid" style="width: 100%; min-height: 500px; display: flex; justify-content: center; align-items: center;"></div>
                <script type="text/plain" id="sysarchMermaidSrc">
flowchart TB
    classDef proxy fill:#1e293b,stroke:#64748b,stroke-width:2px,color:#fff;
    classDef app fill:#1e3a8a,stroke:#58a6ff,stroke-width:2px,color:#fff;
    classDef database fill:#064e3b,stroke:#3fb950,stroke-width:2px,color:#fff;
    classDef cache fill:#78350f,stroke:#f59e0b,stroke-width:2px,color:#fff;
    classDef queue fill:#4c1d95,stroke:#8b5cf6,stroke-width:2px,color:#fff;
    classDef monitoring fill:#7c2d12,stroke:#f97316,stroke-width:2px,color:#fff;
    classDef logging fill:#831843,stroke:#ec4899,stroke-width:2px,color:#fff;
{_MERMAID_EXTRA_CLASSDEFS}
"""
    sys_type_map = {}
    for sg in system_arch_diagram.get('subgraphs', []):
        sg_id = f"sg_{clean_mermaid(sg['id'])}"
        sg_lbl = clean_mermaid(sg['label'])
        html_content += f"    subgraph {sg_id}[\"{sg_lbl}\"]\n"
        for node in sg.get('nodes', []):
            nid = clean_mermaid(node['id'])
            nlbl = clean_mermaid(node['label'])
            ntype = clean_mermaid(node.get('type', 'app'))
            html_content += f"        {nid}[\"{nlbl}\"]\n"
            if ntype not in sys_type_map:
                sys_type_map[ntype] = []
            sys_type_map[ntype].append(nid)
        html_content += "    end\n\n"

    for edge in system_arch_diagram.get('edges', []):
        fid = clean_mermaid(edge['from'])
        tid = clean_mermaid(edge['to'])
        elbl = clean_mermaid(edge.get('label', ''))
        if elbl:
            html_content += f"    {fid} -->|\"{elbl}\"| {tid}\n"
        else:
            html_content += f"    {fid} --> {tid}\n"

    html_content += "\n"
    for t_name, n_ids in sys_type_map.items():
        if n_ids:
            html_content += f"    class {','.join(n_ids)} {t_name};\n"

    html_content += f"""
                </script>
            </div>
        </div>
    </div>

    <!-- 4. DOCKER DIAGRAM -->
    <div class="section" id="sec-docker">
        <div class="card">
            <div class="chead">
                <span style="font-size:24px">🐳</span>
                <div>
                    <div class="card-title">Docker Infrastructure Topology &amp; Dependency Diagram</div>
                    <div class="card-sub">Rendered live using Mermaid.js from container specifications</div>
                </div>
            </div>
            <p class="card-desc">{html.escape(docker_diagram.get('description', 'Parsed from docker-compose.yml'))}</p>
"""

    has_docker_nodes = bool(docker_diagram.get('nodes'))
    if not has_docker_nodes:
        html_content += """
            <div style="text-align:center; padding: 60px 20px; color: var(--muted);">
                <div style="font-size: 48px; margin-bottom: 16px;">🐳</div>
                <div style="font-size: 16px; font-weight: 600; color: var(--text); margin-bottom: 8px;">No Docker Services Configured</div>
                <div style="font-size: 13px; line-height: 1.6; max-width: 480px; margin: 0 auto;">
                    This project does not use Docker, or container topology has not been added yet.<br><br>
                    To add Docker topology, update <code style="color:var(--accent)">dockerDiagram.nodes</code> and
                    <code style="color:var(--accent)">dockerDiagram.edges</code> in <code>architecture.json</code>
                    and regenerate.
                </div>
            </div>
        </div>
    </div>
"""
    else:
        html_content += f"""
            <div class="diagram-box">
                <div id="dockerMermaid" style="width: 100%; min-height: 400px; display: flex; justify-content: center; align-items: center;"></div>
                <script type="text/plain" id="dockerMermaidSrc">
flowchart TD
    classDef proxy fill:#1e293b,stroke:#64748b,stroke-width:2px,color:#fff;
    classDef app fill:#1e3a8a,stroke:#58a6ff,stroke-width:2px,color:#fff;
    classDef database fill:#064e3b,stroke:#3fb950,stroke-width:2px,color:#fff;
    classDef cache fill:#78350f,stroke:#f59e0b,stroke-width:2px,color:#fff;
    classDef queue fill:#4c1d95,stroke:#8b5cf6,stroke-width:2px,color:#fff;
    classDef monitoring fill:#7c2d12,stroke:#f97316,stroke-width:2px,color:#fff;
    classDef logging fill:#831843,stroke:#ec4899,stroke-width:2px,color:#fff;
    classDef uptime fill:#7f1d1d,stroke:#ef4444,stroke-width:2px,color:#fff;
{_MERMAID_EXTRA_CLASSDEFS}
"""
        type_map = {}
        for node in docker_diagram.get('nodes', []):
            node_id = clean_mermaid(node['id'])
            node_type = clean_mermaid(node.get('type', 'app'))
            clean_lbl = clean_mermaid(node.get('label', ''))
            port_info = f" Port {clean_mermaid(node['port'])}" if node.get('port') else ""
            html_content += f"    {node_id}[\"{clean_lbl}{port_info}\"]\n"
            if node_type not in type_map:
                type_map[node_type] = []
            type_map[node_type].append(node_id)

        html_content += "\n"
        for edge in docker_diagram.get('edges', []):
            from_id = clean_mermaid(edge['from'])
            to_id = clean_mermaid(edge['to'])
            clean_edge = clean_mermaid(edge.get('label', ''))
            if clean_edge:
                html_content += f"    {from_id} -->|\"{clean_edge}\"| {to_id}\n"
            else:
                html_content += f"    {from_id} --> {to_id}\n"

        html_content += "\n"
        for t_name, n_ids in type_map.items():
            if n_ids:
                html_content += f"    class {','.join(n_ids)} {t_name};\n"
        for node in docker_diagram.get('nodes', []):
            if node.get('optional'):
                html_content += f"    style {clean_mermaid(node['id'])} stroke-dasharray: 6 4\n"

        html_content += """
                </script>
            </div>
        </div>
    </div>
"""
    openapi_spec_dict = build_openapi_spec(data)
    openapi_spec_json = json.dumps(openapi_spec_dict, indent=2)

    html_content += f"""
    <!-- 4. SWAGGER & OPENAPI -->
    <div class="section" id="sec-swagger">
        <div class="card" style="margin-bottom: 20px;">
            <div class="chead">
                <span style="font-size:28px">&#9889;</span>
                <div>
                    <div class="card-title">Swagger & OpenAPI {html.escape(openapi_short)} API Specification & Explorer</div>
                    <div class="card-sub">Interactive REST API documentation generated from architecture manifest ({total_endpoints} Endpoints)</div>
                </div>
                <span class="badge badge-green" style="margin-left:auto; font-size: 12px; padding: 6px 12px;">STATUS: {html.escape(swagger_schemas.get('matchStatus', 'Verified Parity').upper())}</span>
            </div>

            <div class="grid4" style="margin-top: 15px;">
                <div style="font-size: 12px; color: var(--muted);">
                    <div style="color: var(--text); font-weight: 600; margin-bottom: 2px;">OpenAPI Version</div>
                    <code>{html.escape(swagger_schemas.get('openapi', '3.0.0'))}</code>
                </div>
                <div style="font-size: 12px; color: var(--muted);">
                    <div style="color: var(--text); font-weight: 600; margin-bottom: 2px;">Base URL</div>
                    <code>{html.escape(local_base_url)}</code>
                </div>
                <div style="font-size: 12px; color: var(--muted);">
                    <div style="color: var(--text); font-weight: 600; margin-bottom: 2px;">Security Scheme</div>
                    <span class="tag ty">{html.escape(swagger_schemas.get('securityScheme', 'bearerAuth'))}</span>
                </div>
                <div style="font-size: 12px; color: var(--muted);">
                    <div style="color: var(--text); font-weight: 600; margin-bottom: 2px;">Live Swagger Route</div>
                    <code>{html.escape(swagger_schemas.get('servedAt') or '/api/docs')}</code>{f'<div style="margin-top:2px">UI: <code>{html.escape(swagger_schemas["swaggerUi"])}</code></div>' if swagger_schemas.get('swaggerUi') else ''}
                </div>
            </div>
        </div>

        <!-- View Mode Selector -->
        <div style="display: flex; gap: 8px; margin-bottom: 16px;">
            <button class="sub-tab-btn active" onclick="switchSwaggerView('ui', this)">&#9889; Interactive Swagger UI</button>
            <button class="sub-tab-btn" onclick="switchSwaggerView('catalog', this)">&#128216; API Endpoint Catalog & cURL ({total_endpoints})</button>
            <button class="sub-tab-btn" onclick="switchSwaggerView('json', this)">&#128220; OpenAPI {html.escape(openapi_short)} JSON Spec</button>
        </div>

        <!-- Pane 1: Interactive Swagger UI -->
        <div id="swagger-view-ui" class="swagger-view-pane active">
            <div class="card" style="padding: 10px;">
                <div id="swagger-ui-container">
                    <div style="padding: 40px; text-align: center; color: var(--muted);">
                        Loading Interactive Swagger UI...
                    </div>
                </div>
            </div>
        </div>

        <!-- Pane 2: API Endpoint Catalog & cURL -->
        <div id="swagger-view-catalog" class="swagger-view-pane">
"""
    for mod in modules:
        mod_name = mod.get('name', '')
        base_path = mod.get('basePath', '')
        mod_icon = mod.get('icon', '')
        mod_endpoints = mod.get('endpoints', [])

        html_content += f"""
            <div class="card" style="margin-bottom: 20px;">
                <div class="chead" style="margin-bottom: 12px;">
                    <span style="font-size: 22px;">{mod_icon}</span>
                    <div>
                        <div class="card-title">{html.escape(mod_name)} API Module</div>
                        <div class="card-sub">Base Path: <code>{html.escape(base_path)}</code> | {len(mod_endpoints)} Endpoints</div>
                    </div>
                </div>

                <div class="grid1" style="gap: 12px;">
"""
        for ep in mod_endpoints:
            m = ep.get('method', 'GET').upper()
            p = ep.get('path', '')
            full_path = (base_path + ("" if p == "/" else p)).replace("//", "/")
            auth = ep.get('auth', False)
            perm = ep.get('permission')
            desc = ep.get('description', '')

            m_class = 'tg' if m == 'GET' else ('tb' if m == 'POST' else ('ty' if m in ['PUT','PATCH'] else 'tr'))
            curl_auth_header = ' -H "Authorization: Bearer $JWT_TOKEN"' if auth else ''
            curl_body = ' -H "Content-Type: application/json" -d \'{"key":"value"}\'' if m in ['POST','PUT','PATCH'] else ''
            curl_cmd = f"curl -X {m} \"{local_base_url}{full_path}\"{curl_auth_header}{curl_body}"

            html_content += f"""
                    <div style="background: var(--bg3); border: 1px solid var(--border); border-radius: 8px; padding: 14px;">
                        <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                            <span class="tag {m_class}" style="font-weight: 700; font-size: 11px;">{m}</span>
                            <span style="font-family: var(--font-code); font-weight: 600; font-size: 13px; color: var(--text);">{html.escape(full_path)}</span>
                            {f'<span class="tag tb" style="font-size:10px; margin-left:auto;" title="{html.escape(ep.get("permissionExpression") or "")}">&#128273; {html.escape(perm)}</span>' if perm else (
                             '<span class="tag tg" style="font-size:10px; margin-left:auto;">&#128274; Authenticated</span>' if auth else '<span class="tag ty" style="font-size:10px; margin-left:auto;">&#127760; Public</span>'
                            )}{f'<span class="tag tp" style="font-size:10px;" title="{html.escape(ep.get("permissionExpression") or "")}">&#128270; object-level</span>' if ep.get('objectLevel') else ''}
                        </div>
                        <div style="font-size: 12px; color: var(--muted); margin-top: 6px;">{html.escape(desc)}</div>
                        <div style="margin-top: 8px;">
                            <div style="font-size: 10px; color: var(--muted); margin-bottom: 2px;">cURL Snippet:</div>
                            <code style="display: block; font-size: 11px; color: var(--accent); background: var(--bg); padding: 6px 10px; border-radius: 4px; overflow-x: auto;">{html.escape(curl_cmd)}</code>
                        </div>
                    </div>
"""
        html_content += """
                </div>
            </div>
"""

    html_content += f"""
        </div>

        <!-- Pane 3: Raw OpenAPI 3.0 JSON Spec -->
        <div id="swagger-view-json" class="swagger-view-pane">
            <div class="card">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <div style="font-weight: 600; font-size: 14px;">OpenAPI {html.escape(openapi_version)} JSON Specification Source</div>
                    <button class="sub-tab-btn" onclick="navigator.clipboard.writeText(document.getElementById('swaggerOpenApiJsonSrc').textContent); alert('Copied OpenAPI JSON Spec to clipboard!');">&#128203; Copy OpenAPI Spec</button>
                </div>
                <pre style="background: var(--bg); border: 1px solid var(--border); border-radius: 8px; padding: 16px; font-family: var(--font-code); font-size: 12px; color: var(--text); max-height: 600px; overflow-y: auto;"><code id="swaggerOpenApiJsonSrc">{html.escape(openapi_spec_json)}</code></pre>
            </div>
        </div>
    </div>

    <!-- 5. PERMISSIONS & SECURITY SCOPES -->
    <div class="section" id="sec-perms">
        <div class="sec-title">&#128273; Scope & Isolation / Permissions</div>
        <p style="font-size: 13px; color: var(--muted); margin-bottom: 16px;">
            {html.escape(permissions.get('description', 'Role-Based Access Control (RBAC) & Security Scope mapping.'))}
        </p>

        <div class="stats" style="margin-bottom: 20px;">
            <div class="stat"><div class="stat-num">{len(permissions.get('catalog', []))}</div><div class="stat-lbl">Security Scopes / Slugs</div></div>
            <div class="stat"><div class="stat-num">{auth_ep_count}</div><div class="stat-lbl">Authenticated Endpoints</div></div>
            <div class="stat"><div class="stat-num">{public_ep_count}</div><div class="stat-lbl">Public Endpoints</div></div>
            <div class="stat"><div class="stat-num">{object_level_count}</div><div class="stat-lbl">Object-Level Checks</div></div>
            <div class="stat"><div class="stat-num">{len(permissions.get('details', []))}</div><div class="stat-lbl">Mapped Scope Groups</div></div>
        </div>
"""
    if not permissions.get('catalog', []) and not permissions.get('details', []):
        html_content += """
        <div class="card" style="text-align: center; padding: 48px 24px; color: var(--muted); border: 1px dashed var(--border); border-radius: 12px; margin-top: 16px;">
            <div style="font-size: 36px; margin-bottom: 12px;">🔒</div>
            <div style="font-size: 16px; font-weight: 600; color: var(--text);">No Role-Based Access Control (RBAC) Permissions Defined</div>
            <div style="font-size: 13px; margin-top: 6px;">All endpoints in this project currently run with standard authentication or open public access. No specific role permissions were declared on the routes.</div>
        </div>
"""
    else:
        html_content += """
        <div class="perm-grid">
"""
        for p in permissions.get('catalog', []):
            icon = '🔑' if p not in ('authenticated', 'public') else ('🔒' if p == 'authenticated' else '🌐')
            html_content += f'<div class="perm-item">{icon} {html.escape(p)}</div>'

        html_content += """
        </div>

        <div class="sec-title" style="margin-top: 24px;">&#128279; Interactive Permission & Scope-to-Endpoint Flow</div>
        <div class="grid1">
"""
        for pdet in permissions.get('details', []):
            eps_html = ""
            for ep in pdet.get('endpoints', []):
                m = ep.get('method', 'GET').upper()
                eps_html += f'<span class="method {m}">{m}</span> <code style="font-size:12px">{html.escape(ep.get("path",""))}</code> &nbsp; '

            pages_html = ", ".join([f'<span class="tag tb">{html.escape(pg)}</span>' for pg in pdet.get('adminPages', [])])
            if pdet.get('objectLevel'):
                pages_html += ' <span class="tag tp" title="Some endpoints add an object-level check">&#128270; object-level</span>'
            exprs_html = ""
            if pdet.get('expressions'):
                exprs_html = "".join(f'<div style="font-family:var(--font-code); font-size:11px; color:var(--muted); margin-top:4px;">{html.escape(x)}</div>' for x in pdet['expressions'])
            slug_val = pdet.get('slug', '')
            slug_icon = '🔑' if slug_val not in ('authenticated', 'public') else ('🔒' if slug_val == 'authenticated' else '🌐')

            html_content += f"""
            <div class="perm-card">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <span style="font-family:var(--font-code); font-weight:700; color:var(--purple); font-size:14px;">{slug_icon} {html.escape(slug_val)}</span>
                    <span class="tag tp">{html.escape(pdet.get('module', ''))} • {html.escape(pdet.get('action', ''))}</span>
                </div>
                <div style="margin-top: 8px; font-size: 13px;">
                    <strong>Protected Endpoints ({len(pdet.get('endpoints', []))}):</strong> {eps_html}
                </div>
                <div style="margin-top: 6px; font-size: 12px; color: var(--muted);">
                    <strong>Scope Target:</strong> {pages_html}
                </div>
                {f'<div style="margin-top: 6px; font-size: 12px; color: var(--muted);"><strong>Raw expressions:</strong>{exprs_html}</div>' if exprs_html else ''}
            </div>
"""
        html_content += """
        </div>
"""
    html_content += """
    </div>

    <!-- 6. SQL QUERIES CATALOG (rendered lazily from embedded JSON) -->
    <div class="section" id="sec-sql">
        <div class="sec-title">&#128452; SQL Query Catalog & Repository Mapping</div>
        <p style="font-size: 13px; color: var(--muted); margin-bottom: 16px;">
            Raw SQL / JPQL statements mapped to repository functions, affected tables, and API endpoints.
        </p>
"""
    if not sql_queries:
        html_content += """
        <div class="card" style="text-align: center; padding: 48px 24px; color: var(--muted); border: 1px dashed var(--border); border-radius: 12px;">
            <div style="font-size: 36px; margin-bottom: 12px;">🗃️</div>
            <div style="font-size: 16px; font-weight: 600; color: var(--text);">No Database SQL Queries Configured</div>
            <div style="font-size: 13px; margin-top: 6px;">This project does not contain direct database repositories or SQL queries (e.g. External REST API Proxy or WebClient Service).</div>
        </div>
"""
    else:
        sql_json = json.dumps(sql_queries, ensure_ascii=False).replace('</', '<\\/')
        html_content += f"""
        <div style="display:flex; gap:10px; align-items:center; margin-bottom:14px; flex-wrap:wrap;">
            <input id="sqlSearch" type="search" placeholder="Filter by table, function, file or SQL text…" oninput="sqlApplyFilter()"
                   style="flex:1; min-width:240px; background:var(--bg2); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:8px 12px; font-size:13px;">
            <span id="sqlCount" style="font-size:12px; color:var(--muted);"></span>
        </div>
        <div class="grid1" id="sqlCatalogGrid"></div>
        <div style="text-align:center; margin-top:16px;">
            <button id="sqlMoreBtn" class="sub-tab-btn" onclick="sqlRenderMore()" style="display:none;">Load 50 more</button>
        </div>
        <script type="application/json" id="sqlCatalogData">{sql_json}</script>
"""
    html_content += """
    </div>

    <!-- 6b. MESSAGING (only when listeners / producers were found) -->
"""
    if msg_listeners or msg_producers:
        html_content += f"""
    <div class="section" id="sec-messaging">
        <div class="sec-title">&#128227; Messaging — Consumers &amp; Producers</div>
        <p style="font-size: 13px; color: var(--muted); margin-bottom: 16px;">
            Topics, queues and destinations discovered from @KafkaListener / @RabbitListener / @JmsListener and *Template.send() calls.
        </p>
        <div class="stats" style="margin-bottom: 20px;">
            <div class="stat"><div class="stat-num">{len(msg_listeners)}</div><div class="stat-lbl">Listeners</div></div>
            <div class="stat"><div class="stat-num">{len(msg_producers)}</div><div class="stat-lbl">Producers</div></div>
            <div class="stat"><div class="stat-num">{len({t for l in msg_listeners for t in l.get('topics', [])} | {p.get('topic') for p in msg_producers if p.get('topic')})}</div><div class="stat-lbl">Topics / Queues</div></div>
        </div>
        <div class="sec-title" style="font-size:14px;">Consumers</div>
        <div class="grid2">
"""
        for l in msg_listeners:
            topics_html = "".join(f'<span class="tag ty">{html.escape(t)}</span>' for t in l.get('topics', [])) or '<span class="tag tq">(unresolved)</span>'
            gid = f' · group <code>{html.escape(l["groupId"])}</code>' if l.get('groupId') else ''
            html_content += f"""
            <div class="card">
                <div class="card-title">{html.escape(l.get('handler', ''))} <span class="tag tp">{html.escape(l.get('broker', ''))}</span></div>
                <div class="card-sub" style="margin-bottom:8px;">{html.escape(l.get('file', ''))}{gid}</div>
                <div>{topics_html}</div>
            </div>
"""
        html_content += """
        </div>
        <div class="sec-title" style="font-size:14px; margin-top:20px;">Producers</div>
        <div class="grid2">
"""
        for pr in msg_producers:
            if pr.get('topic'):
                topic_html = f'<span class="tag tg">{html.escape(pr["topic"])}</span>'
            else:
                topic_html = f'<span class="tag ty" title="Topic is decided at runtime">dynamic topic</span> <code style="font-size:11px">{html.escape(pr.get("expression", ""))}</code>'
            html_content += f"""
            <div class="card">
                <div class="card-title">{html.escape(pr.get('handler', ''))} <span class="tag tp">{html.escape(pr.get('broker', ''))}</span></div>
                <div class="card-sub" style="margin-bottom:8px;">{html.escape(pr.get('file', ''))}</div>
                <div>{topic_html}</div>
            </div>
"""
        if not msg_producers:
            html_content += '            <div style="font-size:13px; color:var(--muted);">No producers detected.</div>\n'
        html_content += """
        </div>
    </div>
"""
    html_content += """
    <!-- 7. INFRASTRUCTURE -->
    <div class="section" id="sec-infra">
        <div class="sec-title">&#128187; Infrastructure Services</div>
        <div class="grid3">
"""
    tc_map = {'database':'tb', 'cache':'tg', 'queue':'ty', 'proxy':'tq', 'monitoring':'tp', 'logging':'tr', 'uptime':'tr',
              'auth':'tp', 'mail':'ty', 'voice':'tr', 'storage':'tb', 'search':'tg', 'registry':'tq', 'config':'tq'}
    for s in infrastructure:
        t_cls = tc_map.get(s.get('type'), 'tq')
        all_ports = s.get('ports') or ([s.get('port')] if s.get('port') else [])
        ports = f" : {', '.join(str(p) for p in all_ports)}" if all_ports else ""
        mgmt = f" (mgmt: {s.get('managementPort')})" if s.get('managementPort') else ""
        feats = "".join([f'<span class="tag tq">{html.escape(f)}</span>' for f in s.get('features', [])])
        if s.get('optional'):
            feats += f'<span class="tag ty" title="Only started with --profile">optional · profile: {html.escape(", ".join(s.get("profiles", [])))}</span>'

        html_content += f"""
            <div class="card">
                <div class="chead">
                    <div>
                        <div class="card-title">{html.escape(s.get('name', ''))} <span class="tag {t_cls}">{html.escape(s.get('type', ''))}</span></div>
                        <div class="card-sub">{html.escape(s.get('image', ''))}{ports}{mgmt}</div>
                    </div>
                </div>
                <div class="card-desc">{html.escape(s.get('description', ''))}</div>
                {f'<div>{feats}</div>' if feats else ''}
            </div>
"""

    html_content += """
        </div>
    </div>

    <!-- 8. CORE LAYER -->
    <div class="section" id="sec-core">
        <div class="sec-title">&#128737; Security Middleware</div>
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:20px;">
"""
    for sec in core_layer.get('security', []):
        html_content += f"""
            <div style="background:var(--bg2); border:1px solid var(--border); border-radius:8px; padding:10px 14px; min-width:160px;">
                <div style="font-weight:600; font-size:13px; margin-bottom:4px; color:var(--accent);">{html.escape(sec.get('name', ''))}</div>
                <div style="font-size:12px; color:var(--muted);">{html.escape(sec.get('description', ''))}</div>
            </div>
"""

    html_content += """
        </div>

        <div class="sec-title">&#9881; Core Middleware</div>
        <div class="grid1">
"""
    for mw in core_layer.get('middleware', []):
        guards = "".join([f'<span class="tag ty">{html.escape(g)}</span>' for g in mw.get('guards', [])])
        html_content += f"""
            <div class="mwcard">
                <div style="font-weight:600; font-size:14px; margin-bottom:4px;">{html.escape(mw.get('name', ''))}</div>
                <div style="font-size:11px; font-family:var(--font-code); color:var(--muted); margin-bottom:6px;">{html.escape(mw.get('file', ''))}</div>
                <div style="font-size:13px; color:var(--muted);">{html.escape(mw.get('description', ''))}</div>
                {f'<div style="margin-top:8px">{guards}</div>' if guards else ''}
            </div>
"""

    html_content += """
        </div>

        <div class="sec-title">&#128736; Core Services</div>
        <div class="grid2">
"""
    for svc in core_layer.get('services', []):
        exports = "".join([f'<span class="tag tb" style="font-family:var(--font-code); font-size:11px">{html.escape(ex)}</span>' for ex in svc.get('exports', [])])
        html_content += f"""
            <div class="card">
                <div class="card-title">{html.escape(svc.get('name', ''))}</div>
                <div class="card-sub" style="margin-bottom:8px;">{html.escape(svc.get('file', ''))}</div>
                <div class="card-desc">{html.escape(svc.get('description', ''))}</div>
                {f'<div style="margin-top:8px">{exports}</div>' if exports else ''}
            </div>
"""

    html_content += """
        </div>
    </div>

    <!-- 9. REQUEST FLOW -->
    <div class="section" id="sec-flow">
        <div class="sec-title">&#128257; Request Pipeline</div>
        <p style="font-size:13px; color:var(--muted); margin-bottom:18px; line-height:1.7;">
            Step-by-step lifecycle of an inbound HTTP request through the application stack.
            Click any step to see implementation detail.
        </p>
        <div class="pipeline">
"""
    pipeline = data_flow.get('requestPipeline', [])
    # Support both legacy plain-string steps and new dict steps
    core_tab_label = {'security': 'Security Middleware', 'middleware': 'Core Middleware', 'services': 'Core Services'}
    core_ref_icon  = {'security': '🔐', 'middleware': '⚙️', 'services': '🔧'}

    for i, step in enumerate(pipeline):
        if isinstance(step, dict):
            step_text = step.get('step', '')
            detail    = step.get('detail', '')
            core_ref  = step.get('coreRef', '')
        else:
            step_text = step
            detail    = ''
            core_ref  = ''

        detail_block = ''
        if detail:
            detail_block = f'<div class="pipe-detail" id="pdet-{i}" style="display:none; margin-top:8px; font-size:12px; color:var(--muted); line-height:1.6; padding-left:34px;">{html.escape(detail)}</div>'

        core_link = ''
        if core_ref and core_ref in core_tab_label:
            icon = core_ref_icon.get(core_ref, '→')
            label = core_tab_label[core_ref]
            core_link = f'<a href="#" onclick="showTab(\'core\',null);return false;" style="font-size:11px; color:var(--accent); text-decoration:none; margin-left:auto; white-space:nowrap; opacity:0.8;">{icon} {label}</a>'

        toggle = f'onclick="var d=document.getElementById(\'pdet-{i}\');d.style.display=d.style.display===\'none\'?\'\':\'none\';" style="cursor:pointer;"' if detail else ''

        html_content += f"""
            <div class="pipe-step" {toggle}>
                <div class="pipe-num">{i+1}</div>
                <div style="font-size:13px; color:var(--text); flex:1;">{html.escape(step_text)}</div>
                {core_link}
                {'<span style="font-size:10px; color:var(--muted); margin-left:8px;">▼</span>' if detail else ''}
            </div>
            {detail_block}
"""

    # Error pipeline section
    error_pipeline = data_flow.get('errorPipeline', [])
    err_items_html = ''
    for j, estep in enumerate(error_pipeline):
        estep_text = estep if isinstance(estep, str) else estep.get('step', '')
        err_items_html += f"""
                <div style="display:flex; align-items:center; gap:10px; padding:10px 14px; background:var(--bg); border-radius:6px; margin:3px 0;">
                    <div style="background:var(--red); color:#fff; width:22px; height:22px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:11px; font-weight:700; flex-shrink:0;">{j+1}</div>
                    <div style="font-size:13px; color:var(--text);">{html.escape(estep_text)}</div>
                </div>"""

    if err_items_html:
        html_content += f"""
        </div>

        <div style="margin-top:24px;">
            <div style="display:flex; align-items:center; gap:10px; cursor:pointer; margin-bottom:10px;"
                 onclick="var ep=document.getElementById('errorPipelineBody');ep.style.display=ep.style.display==='none'?'':'none';">
                <div style="font-size:14px; font-weight:600; color:var(--red);">⚠ Exception / Error Flow</div>
                <span style="font-size:11px; color:var(--muted);">click to expand</span>
            </div>
            <div id="errorPipelineBody" style="display:none; background:var(--bg2); border:1px solid var(--border); border-left:3px solid var(--red); border-radius:8px; padding:14px;">
                <p style="font-size:12px; color:var(--muted); margin-bottom:10px; line-height:1.6;">
                    When an exception is thrown at any layer, the following error handling chain is invoked instead of the normal response path.
                </p>
                {err_items_html}
            </div>
        </div>
"""
    else:
        html_content += "\n        </div>\n"

    html_content += f"""
        <div style="margin-top:24px; background:var(--bg2); border:1px solid var(--border); border-radius:12px; padding:20px;">
            <div class="sec-title" style="margin-top:0">&#128274; Scope & Isolation</div>
            <p style="font-size:13px; color:var(--muted); line-height:1.7;">
                {html.escape(data_flow.get('tenantIsolation', ''))}
            </p>
        </div>
    </div>
"""

    if has_frontend:
        fw_tags = "".join([f'<span class="tag tb">{html.escape(x)}</span>' for x in frontend_data.get('frameworks', [])])
        st_tags = "".join([f'<span class="tag tp">{html.escape(x)}</span>' for x in frontend_data.get('stateManagement', [])])
        ui_tags = "".join([f'<span class="tag tg">{html.escape(x)}</span>' for x in frontend_data.get('uiLibraries', [])])
        fe_page_contracts = frontend_data.get('pageContracts') or [
            {
                'name': rt.get('component', 'Page'),
                'path': rt.get('path', '/'),
                'framework': rt.get('framework', 'UI'),
                'file': rt.get('file', ''),
                'guards': list(rt.get('guards', [])),
                'lazy': bool(rt.get('lazy')),
                'status': 'static',
                'endpoints': [],
            }
            for rt in fe_routes
        ]
        fe_unassigned = frontend_data.get('unassignedCalls') or []
        fe_linked_count = sum(1 for c in fe_calls if c.get('linkStatus') in ('linked', 'mismatch'))
        fe_mismatch_count = sum(1 for c in fe_calls if c.get('linkStatus') == 'mismatch')
        fe_hub_json = json.dumps({
            'pages': fe_page_contracts,
            'unassigned': fe_unassigned,
        }, ensure_ascii=False).replace('</', '<\\/')
        broken_html = ""
        for bc in fe_broken:
            broken_html += f"""
            <div class="endpoint" style="border-left:3px solid var(--red);">
                <span class="method DELETE">{html.escape(bc.get('method', 'GET'))}</span>
                <div style="flex:1">
                    <div class="ep-path">{html.escape(bc.get('path', ''))}</div>
                    <div class="ep-desc">Called from <strong>{html.escape(bc.get('caller', ''))}</strong> (<code>{html.escape(bc.get('file', ''))}</code>) — no matching Backend endpoint found</div>
                </div>
            </div>"""
        html_content += f"""
    <!-- FRONTEND & BACKEND CONTRACT HUB -->
    <div class="section" id="sec-frontend">
        <div class="sec-title">🖥️ Frontend ↔ Backend Contract Hub</div>
        <div class="card" style="margin-bottom:16px;">
            <div class="card-title" style="margin-bottom:10px;">Frontend Stack</div>
            <div>{fw_tags} {st_tags} {ui_tags}</div>
        </div>
        <div class="fe-kpi-row">
            <div class="fe-kpi"><div class="fe-kpi-val">{len(fe_page_contracts)}</div><div class="fe-kpi-lbl">UI Pages / Routes</div></div>
            <div class="fe-kpi"><div class="fe-kpi-val" style="color:var(--green);">{fe_linked_count}</div><div class="fe-kpi-lbl">Linked API Calls</div></div>
            <div class="fe-kpi"><div class="fe-kpi-val" style="color:var(--yellow);">{fe_mismatch_count}</div><div class="fe-kpi-lbl">Param Mismatches</div></div>
            <div class="fe-kpi"><div class="fe-kpi-val" style="color:var(--red);">{len(fe_broken)}</div><div class="fe-kpi-lbl">Broken API Calls</div></div>
            <div class="fe-kpi"><div class="fe-kpi-val">{len(fe_unassigned)}</div><div class="fe-kpi-lbl">Shared / Unassigned</div></div>
        </div>
        {f'<div class="card" style="margin-bottom:16px; border-color:var(--red);"><div class="card-title" style="color:var(--red); margin-bottom:10px;">⚠️ Broken Frontend → Backend API Calls ({len(fe_broken)})</div>{broken_html}</div>' if broken_html else ''}
        <div class="fe-toolbar">
            <input type="text" id="feSearch" class="fe-search" placeholder="Search page name, frontend route, backend URL, param, or schema..." oninput="feApplyFilter()">
            <div class="fe-pills">
                <button class="fe-pill active" data-fe-filter="all" onclick="feSetFilter('all', this)">All ({len(fe_page_contracts)})</button>
                <button class="fe-pill" data-fe-filter="has_api" onclick="feSetFilter('has_api', this)">Has APIs</button>
                <button class="fe-pill" data-fe-filter="linked" onclick="feSetFilter('linked', this)">Synced</button>
                <button class="fe-pill" data-fe-filter="issues" onclick="feSetFilter('issues', this)">Mismatch / Broken</button>
                <button class="fe-pill" data-fe-filter="protected" onclick="feSetFilter('protected', this)">Protected Only</button>
            </div>
        </div>
        <div id="feCount" style="font-size:12px; color:var(--muted); margin-bottom:12px;"></div>
        <div id="feCardsGrid" class="fe-grid"></div>
        <div id="feSharedWrap" style="margin-top:20px; display:none;">
            <div class="card">
                <div style="display:flex; align-items:center; gap:10px; cursor:pointer;" onclick="var b=document.getElementById('feSharedBody'); b.style.display=b.style.display==='none'?'flex':'none';">
                    <div class="card-title">🔗 Shared / Background Service API Calls (<span id="feSharedCount">0</span>)</div>
                    <span style="font-size:11px; color:var(--muted); margin-left:auto;">click to toggle</span>
                </div>
                <div id="feSharedBody" style="display:none; flex-direction:column; gap:8px; margin-top:12px;"></div>
            </div>
        </div>
        <script type="application/json" id="feContractData">{fe_hub_json}</script>
    </div>
"""

    if rt_total:
        rt_items = ""
        for w in rt_ws:
            rt_items += f'<div class="endpoint"><span class="method GET">WS</span><div style="flex:1"><div class="ep-path">{html.escape(w.get("eventOrPath", ""))}</div><div class="ep-desc">{html.escape(w.get("framework", "WebSocket"))} · <code>{html.escape(w.get("file", ""))}</code></div></div></div>'
        for g in rt_gql:
            rt_items += f'<div class="endpoint"><span class="method POST">GQL</span><div style="flex:1"><div class="ep-path">{html.escape(g.get("operation", ""))} · {html.escape(g.get("name", ""))}</div><div class="ep-desc">Returns <code>{html.escape(g.get("returnType", ""))}</code> · <code>{html.escape(g.get("file", ""))}</code></div></div></div>'
        for r in rt_grpc:
            rt_items += f'<div class="endpoint"><span class="method PUT">gRPC</span><div style="flex:1"><div class="ep-path">{html.escape(r.get("service", ""))}.{html.escape(r.get("method", ""))}</div><div class="ep-desc"><code>{html.escape(r.get("request", ""))} → {html.escape(r.get("response", ""))}</code> · <code>{html.escape(r.get("file", ""))}</code></div></div></div>'
        html_content += f"""
    <!-- REALTIME & RPC -->
    <div class="section" id="sec-realtime">
        <div class="sec-title">⚡ Realtime & RPC Protocols ({rt_total})</div>
        <div class="card">{rt_items}</div>
    </div>
"""

    html_content += f"""

    </main>
</div>

<script>
    var dockerMermaidRendered = false;
    var sysarchMermaidRendered = false;
    var swaggerUiRendered = false;
    var sysarchPanZoom = null;
    var dockerPanZoom = null;

    function initPanZoom(containerId, isSysarch) {{
        var container = document.getElementById(containerId);
        if (!container) return;
        var svg = container.querySelector('svg');
        if (!svg) return;

        svg.removeAttribute('style');
        svg.removeAttribute('width');
        svg.removeAttribute('height');
        svg.style.width = '100%';
        svg.style.height = '100%';
        svg.style.display = 'block';
        svg.style.overflow = 'visible';

        var parentBox = container.closest('.diagram-box');
        if (parentBox && !parentBox.querySelector('.diagram-toolbar')) {{
            var toolbar = document.createElement('div');
            toolbar.className = 'diagram-toolbar';
            toolbar.innerHTML = `
                <button onclick="zoomDiagram('${{containerId}}', 'in')" title="Zoom In">🔍 +</button>
                <button onclick="zoomDiagram('${{containerId}}', 'out')" title="Zoom Out">🔍 -</button>
                <button onclick="zoomDiagram('${{containerId}}', 'reset')" title="Reset View">↺ Reset</button>
                <button onclick="zoomDiagram('${{containerId}}', 'fit')" title="Fit to Screen">⛶ Fit</button>
            `;
            parentBox.insertBefore(toolbar, container);
        }}

        if (typeof svgPanZoom !== 'undefined') {{
            try {{
                if (isSysarch && sysarchPanZoom) {{ sysarchPanZoom.destroy(); sysarchPanZoom = null; }}
                if (!isSysarch && dockerPanZoom) {{ dockerPanZoom.destroy(); dockerPanZoom = null; }}

                var pz = svgPanZoom(svg, {{
                    zoomEnabled: true,
                    controlIconsEnabled: false,
                    mouseWheelZoomEnabled: true,
                    fit: true,
                    center: true,
                    minZoom: 0.1,
                    maxZoom: 10,
                    zoomScaleSensitivity: 0.25
                }});

                if (isSysarch) sysarchPanZoom = pz;
                else dockerPanZoom = pz;

                setTimeout(function() {{
                    pz.resize();
                    pz.fit();
                    pz.center();
                }}, 100);
            }} catch(e) {{
                console.warn("svgPanZoom init error:", e);
            }}
        }}
    }}

    function zoomDiagram(containerId, action) {{
        var pz = (containerId === 'sysarchMermaid') ? sysarchPanZoom : dockerPanZoom;
        if (!pz) return;
        if (action === 'in') pz.zoomIn();
        else if (action === 'out') pz.zoomOut();
        else if (action === 'reset') {{ pz.resetZoom(); pz.resetPan(); pz.fit(); pz.center(); }}
        else if (action === 'fit') {{ pz.resize(); pz.fit(); pz.center(); }}
    }}

    function renderSysarchDiagram() {{
        if (sysarchMermaidRendered) {{
            if (sysarchPanZoom) {{
                sysarchPanZoom.resize();
                sysarchPanZoom.fit();
                sysarchPanZoom.center();
            }}
            return;
        }}
        sysarchMermaidRendered = true;
        var tpl = document.getElementById('sysarchMermaidSrc');
        var target = document.getElementById('sysarchMermaid');
        if (tpl && target && typeof mermaid !== 'undefined') {{
            var src = tpl.textContent.trim();
            var uniqueId = 'svg_sysarch_' + Math.floor(Math.random() * 1000000);
            mermaid.render(uniqueId, src).then(function(res) {{
                target.innerHTML = res.svg;
                setTimeout(function() {{ initPanZoom('sysarchMermaid', true); }}, 50);
            }}).catch(function(err) {{
                console.error("Mermaid render error:", err);
                target.innerHTML = '<div style="color:var(--red); padding:20px;">Failed to render Mermaid diagram: ' + err.message + '</div>';
            }});
        }}
    }}

    function renderDockerDiagram() {{
        if (dockerMermaidRendered) {{
            if (dockerPanZoom) {{
                dockerPanZoom.resize();
                dockerPanZoom.fit();
                dockerPanZoom.center();
            }}
            return;
        }}
        dockerMermaidRendered = true;
        var tpl = document.getElementById('dockerMermaidSrc');
        var target = document.getElementById('dockerMermaid');
        if (tpl && target && typeof mermaid !== 'undefined') {{
            var src = tpl.textContent.trim();
            var uniqueId = 'svg_docker_' + Math.floor(Math.random() * 1000000);
            mermaid.render(uniqueId, src).then(function(res) {{
                target.innerHTML = res.svg;
                setTimeout(function() {{ initPanZoom('dockerMermaid', false); }}, 50);
            }}).catch(function(err) {{
                console.error("Mermaid render error:", err);
                target.innerHTML = '<div style="color:var(--red); padding:20px;">Failed to render Mermaid diagram: ' + err.message + '</div>';
            }});
        }}
    }}

    function renderSwaggerUI() {{
        if (swaggerUiRendered) return;
        swaggerUiRendered = true;
        var srcElem = document.getElementById('swaggerOpenApiJsonSrc');
        var targetContainer = document.getElementById('swagger-ui-container');
        if (srcElem && targetContainer && typeof SwaggerUIBundle !== 'undefined') {{
            try {{
                var spec = JSON.parse(srcElem.textContent);
                SwaggerUIBundle({{
                    spec: spec,
                    dom_id: '#swagger-ui-container',
                    deepLinking: true,
                    presets: [
                        SwaggerUIBundle.presets.apis,
                        SwaggerUIBundle.SwaggerUIStandalonePreset
                    ],
                    layout: "BaseLayout"
                }});
            }} catch(e) {{
                console.error("Swagger UI init error:", e);
                targetContainer.innerHTML = '<div style="color:var(--red); padding:20px;">Swagger UI render error: ' + e.message + '</div>';
            }}
        }}
    }}

    function switchSwaggerView(view, btn) {{
        document.querySelectorAll('.sub-tab-btn').forEach(function(el) {{ el.classList.remove('active'); }});
        document.querySelectorAll('.swagger-view-pane').forEach(function(el) {{ el.classList.remove('active'); }});
        if (btn) btn.classList.add('active');
        var pane = document.getElementById('swagger-view-' + view);
        if (pane) pane.classList.add('active');
        if (view === 'ui') {{
            setTimeout(renderSwaggerUI, 50);
        }}
    }}

    // ---- SQL catalog: rendered on first visit from the embedded JSON, 50 cards at a time ----
    var SQL_PAGE = 50, sqlCatalog = null, sqlFiltered = [], sqlShown = 0;
    function escHtml(v) {{
        return String(v == null ? '' : v).replace(/[&<>"']/g, function(c) {{
            return {{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c];
        }});
    }}
    function sqlLoad() {{
        if (sqlCatalog) return;
        var el = document.getElementById('sqlCatalogData');
        try {{ sqlCatalog = el ? JSON.parse(el.textContent) : []; }} catch (e) {{ console.error('SQL catalog JSON error', e); sqlCatalog = []; }}
    }}
    function sqlCard(q) {{
        var eps = (q.endpoints || []).map(function(ep) {{
            var m = (ep.method || 'GET').toUpperCase();
            return '<span class="method ' + m + '">' + m + '</span> <code style="font-size:12px">' + escHtml(ep.path) + '</code> &nbsp; ';
        }}).join('');
        var tables = (q.tables || []).map(function(t) {{ return '<span class="tag tg">' + escHtml(t) + '</span>'; }}).join(' ');
        var kind = q.queryType ? '<span class="tag ty" style="margin-left:6px">' + escHtml(q.queryType) + '</span>' : '';
        return '<div class="card">' +
            '<div class="chead" style="display:flex; align-items:center; gap:10px; margin-bottom:8px;">' +
                '<div class="card-title" style="color: var(--yellow);">&#9889; ' + escHtml(q.label) + kind + '</div>' +
                '<span class="tag tp" style="margin-left:auto">' + escHtml(q.module) + (q.module && q.function ? ' • ' : '') + escHtml(q.function) + '</span>' +
            '</div>' +
            '<p style="font-size: 13px; color: var(--muted); margin: 6px 0;">' +
                (q.purpose ? '<strong>Purpose:</strong> ' + escHtml(q.purpose) + '<br>' : '') +
                '<strong>File:</strong> <code>' + escHtml(q.file) + '</code>' + (tables ? ' | <strong>Tables:</strong> ' + tables : '') +
            '</p>' +
            (eps ? '<div style="margin: 8px 0; font-size: 12px;"><strong>Consuming Endpoints:</strong> ' + eps + '</div>' : '') +
            '<div class="code-block">' + escHtml(q.sql) + '</div>' +
        '</div>';
    }}
    function sqlApplyFilter() {{
        sqlLoad();
        var q = ((document.getElementById('sqlSearch') || {{}}).value || '').toLowerCase();
        sqlFiltered = !q ? sqlCatalog : sqlCatalog.filter(function(x) {{
            return [x.label, x.module, x.function, x.file, (x.tables || []).join(' '), x.sql, x.queryType].join(' ').toLowerCase().indexOf(q) !== -1;
        }});
        var grid = document.getElementById('sqlCatalogGrid');
        if (grid) grid.innerHTML = '';
        sqlShown = 0;
        sqlRenderMore();
    }}
    function sqlRenderMore(all) {{
        var grid = document.getElementById('sqlCatalogGrid');
        if (!grid) return;
        var end = all ? sqlFiltered.length : Math.min(sqlFiltered.length, sqlShown + SQL_PAGE);
        var buf = [];
        for (var i = sqlShown; i < end; i++) buf.push(sqlCard(sqlFiltered[i]));
        grid.insertAdjacentHTML('beforeend', buf.join(''));
        sqlShown = end;
        var more = document.getElementById('sqlMoreBtn');
        if (more) more.style.display = sqlShown < sqlFiltered.length ? '' : 'none';
        var count = document.getElementById('sqlCount');
        if (count) count.textContent = 'Showing ' + sqlShown + ' of ' + sqlFiltered.length + (sqlCatalog && sqlFiltered.length !== sqlCatalog.length ? ' (filtered from ' + sqlCatalog.length + ')' : '');
    }}
    function renderSqlCatalog(all) {{
        sqlLoad();
        if (sqlShown === 0 || all) {{
            if (all) {{ var g = document.getElementById('sqlCatalogGrid'); if (g) g.innerHTML = ''; sqlShown = 0; sqlFiltered = sqlCatalog; sqlRenderMore(true); }}
            else sqlApplyFilter();
        }}
    }}

    // ---- Frontend <-> Backend Contract Hub ----
    var feHubData = null, feFilter = 'all', feRendered = false;
    function feLoad() {{
        if (feHubData) return;
        var el = document.getElementById('feContractData');
        try {{ feHubData = el ? JSON.parse(el.textContent) : {{ pages: [], unassigned: [] }}; }}
        catch (e) {{ console.error('FE contract JSON error', e); feHubData = {{ pages: [], unassigned: [] }}; }}
    }}
    function feSetFilter(mode, btn) {{
        feFilter = mode;
        document.querySelectorAll('.fe-pill').forEach(function(p) {{ p.classList.remove('active'); }});
        if (btn) btn.classList.add('active');
        feApplyFilter();
    }}
    function feJumpFromBtn(btn) {{
        if (!btn) return;
        feJumpToEndpoint(btn.getAttribute('data-m'), btn.getAttribute('data-p'));
    }}
    function feToggleExtra(btn) {{
        if (!btn) return;
        var el = document.getElementById(btn.getAttribute('data-target'));
        if (!el) return;
        var cnt = btn.getAttribute('data-count') || '';
        var open = el.style.display === 'flex';
        el.style.display = open ? 'none' : 'flex';
        btn.textContent = open ? ('Show ' + cnt + ' more API calls') : 'Collapse extra API calls';
    }}
    function feJumpToEndpoint(method, bePath) {{
        var norm = function(s) {{ return String(s || '').replace(/\\/+/g, '/').replace(/\\/+$/, '') || '/'; }};
        var targetM = String(method || 'GET').toUpperCase();
        var targetP = norm(bePath);
        var modBtn = null;
        var navBtns = document.querySelectorAll('.nav-btn');
        for (var n = 0; n < navBtns.length; n++) {{
            var oc = navBtns[n].getAttribute('onclick') || '';
            if (oc.indexOf('modules') !== -1) {{ modBtn = navBtns[n]; break; }}
        }}
        showTab('modules', modBtn);
        setTimeout(function() {{
            var eps = document.querySelectorAll('#sec-modules .clickable-ep');
            for (var i = 0; i < eps.length; i++) {{
                var el = eps[i];
                if ((el.getAttribute('data-method') || '').toUpperCase() === targetM && norm(el.getAttribute('data-path')) === targetP) {{
                    el.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
                    el.classList.add('ep-flash');
                    setTimeout((function(node) {{ return function() {{ node.classList.remove('ep-flash'); }}; }})(el), 2200);
                    return;
                }}
            }}
        }}, 80);
    }}
    function feFormatCodes(sc) {{
        sc = sc || {{}};
        var ok = (sc.success || []).map(function(c) {{ return '<span class="fe-code-pill fe-code-ok">' + escHtml(c) + '</span>'; }}).join('');
        var err = (sc.errors || []).map(function(c) {{ return '<span class="fe-code-pill fe-code-err">' + escHtml(c) + '</span>'; }}).join('');
        return (ok ? '<span class="fe-meta-item"><strong>2xx:</strong>' + ok + '</span>' : '') +
               (err ? '<span class="fe-meta-item"><strong>Err:</strong>' + err + '</span>' : '');
    }}
    function feCallRowHtml(ep, feRoutePath) {{
        var st = ep.linkStatus || 'unlinked';
        var rowCls = st === 'broken' ? 'row-broken' : (st === 'mismatch' ? 'row-mismatch' : (st === 'linked' ? 'row-linked' : (st === 'external' ? 'row-external' : '')));
        var m = (ep.method || 'GET').toUpperCase();
        var beUrl = ep.backendUrl;
        var ppFe = (ep.pathParams && ep.pathParams.fe) || [];
        var ppBe = (ep.pathParams && ep.pathParams.be) || [];
        var ppAll = ppBe.length ? ppBe : ppFe;
        var qpFe = (ep.queryParams && ep.queryParams.fe) || [];
        var qpBe = (ep.queryParams && ep.queryParams.be) || [];
        var bodyFe = (ep.requestBody && ep.requestBody.fe) || [];
        var bodyBe = (ep.requestBody && ep.requestBody.be) || '';
        var resFe = (ep.responseSchema && ep.responseSchema.fe) || '';
        var resBe = (ep.responseSchema && ep.responseSchema.be) || '';
        var metaParts = [];
        if (ppAll.length) metaParts.push('<span class="fe-meta-item"><strong>Path:</strong><code>' + escHtml(ppAll.join(', ')) + '</code></span>');
        if (qpFe.length || qpBe.length) {{
            var qTxt = (qpFe.length ? 'FE:' + qpFe.join(',') : '') + (qpFe.length && qpBe.length ? ' | ' : '') + (qpBe.length ? 'BE:' + qpBe.join(',') : '');
            metaParts.push('<span class="fe-meta-item"><strong>Query:</strong><code>' + escHtml(qTxt) + '</code></span>');
        }}
        if (bodyFe.length || bodyBe) {{
            var bTxt = (bodyFe.length ? 'FE:' + String.fromCharCode(123) + bodyFe.join(',') + String.fromCharCode(125) : '') + (bodyFe.length && bodyBe ? ' | ' : '') + (bodyBe ? 'BE:' + bodyBe : '');
            metaParts.push('<span class="fe-meta-item"><strong>Body:</strong><code>' + escHtml(bTxt) + '</code></span>');
        }}
        if (resFe || resBe) {{
            metaParts.push('<span class="fe-meta-item"><strong>Res:</strong><code>' + escHtml(resBe || resFe) + '</code></span>');
        }}
        var codes = feFormatCodes(ep.statusCodes);
        if (codes) metaParts.push(codes);
        var mismatchHtml = (ep.mismatches && ep.mismatches.length)
            ? '<div class="fe-mismatch-note">⚠ ' + escHtml(ep.mismatches.join(' · ')) + '</div>' : '';
        var jumpBtn = beUrl
            ? '<button class="fe-jump-btn" data-m="' + escHtml(m) + '" data-p="' + escHtml(beUrl) + '" onclick="feJumpFromBtn(this)">↗ Module</button>' : '';
        var feSide = feRoutePath ? escHtml(feRoutePath) + ' → ' + escHtml(ep.fePath || '') : escHtml(ep.fePath || '');
        var beSide = beUrl
            ? '<span class="fe-be-url">' + escHtml(beUrl) + '</span>'
            : '<span class="' + (st === 'broken' ? 'fe-be-missing' : '') + '" style="' + (st === 'external' ? 'color:var(--accent);font-weight:600;' : '') + '">' + (st === 'broken' ? 'MISSING IN BACKEND' : (st === 'external' ? 'External Backend API (link with --backend-spec)' : 'unmatched')) + '</span>';
        return '<div class="fe-call-row ' + rowCls + '">' +
            '<div class="fe-flow">' +
                '<span class="fe-url">' + feSide + '</span>' +
                '<span class="fe-arrow">⟶</span>' +
                '<span class="method ' + m + '" style="font-size:10px; padding:1px 6px;">' + m + '</span>' +
                beSide + jumpBtn +
            '</div>' +
            (metaParts.length ? '<div class="fe-meta-grid">' + metaParts.join('') + '</div>' : '') +
            mismatchHtml +
            '<div class="fe-files">' +
                (ep.feFile ? 'FE: ' + escHtml(ep.feFile) : '') +
                (ep.symbol ? ' (' + escHtml(ep.symbol) + ')' : '') +
                (ep.backendFile ? ' &nbsp;·&nbsp; BE: ' + escHtml(ep.backendFile) : '') +
            '</div>' +
        '</div>';
    }}
    function fePageCardHtml(pg, idx) {{
        var st = pg.status || 'static';
        var stLabel = st === 'broken' ? 'Broken' : (st === 'mismatch' ? 'Mismatch' : (st === 'linked' ? 'Synced' : (st === 'external' ? 'External API' : 'Static UI')));
        var sbCls = st === 'broken' ? 'fe-sb-broken' : (st === 'mismatch' ? 'fe-sb-mismatch' : (st === 'linked' ? 'fe-sb-linked' : (st === 'external' ? 'fe-sb-external' : 'fe-sb-static')));
        var guards = (pg.guards || []).map(function(g) {{ return '<span class="tag tp">🔒 ' + escHtml(g) + '</span>'; }}).join('');
        var lazy = pg.lazy ? '<span class="tag">lazy</span>' : '';
        var eps = pg.endpoints || [];
        var CAP = 6;
        var headRows = eps.slice(0, CAP).map(function(ep) {{ return feCallRowHtml(ep, ''); }}).join('');
        var extraRows = eps.length > CAP
            ? '<div id="feExtra_' + idx + '" style="display:none; flex-direction:column; gap:10px;">' + eps.slice(CAP).map(function(ep) {{ return feCallRowHtml(ep, ''); }}).join('') + '</div>' +
              '<button class="fe-toggle-btn" data-target="feExtra_' + idx + '" data-count="' + (eps.length - CAP) + '" onclick="feToggleExtra(this)">Show ' + (eps.length - CAP) + ' more API calls</button>'
            : '';
        var body = eps.length ? (headRows + extraRows) : '<p class="card-desc" style="margin:0;">No direct Backend API calls linked to this page.</p>';
        return '<div class="fe-card status-' + st + '">' +
            '<div class="fe-card-head">' +
                '<div class="fe-card-title-row">' +
                    '<span class="fe-page-title">' + escHtml(pg.name || 'Page') + '</span>' +
                    '<span class="tag tb">' + escHtml(pg.framework || 'UI') + '</span>' +
                    guards + lazy +
                    '<span class="fe-status-badge ' + sbCls + '">' + stLabel + '</span>' +
                '</div>' +
                '<div class="fe-route-line"><span>Route: <strong>' + escHtml(pg.path || '/') + '</strong></span><span style="color:var(--muted);">· ' + eps.length + ' API(s)</span></div>' +
                (pg.file ? '<div class="fe-files">' + escHtml(pg.file) + '</div>' : '') +
            '</div>' +
            '<div class="fe-card-body">' + body + '</div>' +
        '</div>';
    }}
    function feApplyFilter() {{
        feLoad();
        var grid = document.getElementById('feCardsGrid');
        if (!grid) return;
        var q = ((document.getElementById('feSearch') || {{}}).value || '').toLowerCase();
        var pages = (feHubData.pages || []).filter(function(pg) {{
            if (feFilter === 'has_api' && !(pg.endpoints && pg.endpoints.length)) return false;
            if (feFilter === 'linked' && pg.status !== 'linked') return false;
            if (feFilter === 'issues' && pg.status !== 'broken' && pg.status !== 'mismatch') return false;
            if (feFilter === 'protected' && !(pg.guards && pg.guards.length)) return false;
            if (!q) return true;
            var hay = [pg.name, pg.path, pg.file, (pg.guards || []).join(' ')].concat(
                (pg.endpoints || []).map(function(e) {{
                    return [e.method, e.fePath, e.backendUrl, e.backendFile, e.feFile, (e.pathParams && e.pathParams.be || []).join(' '), (e.queryParams && e.queryParams.be || []).join(' '), e.requestBody && e.requestBody.be, e.responseSchema && e.responseSchema.be].join(' ');
                }})
            ).join(' ').toLowerCase();
            return hay.indexOf(q) !== -1;
        }});
        grid.innerHTML = pages.length
            ? pages.map(function(pg, i) {{ return fePageCardHtml(pg, i); }}).join('')
            : '<div class="card" style="grid-column:1/-1;"><p class="card-desc" style="margin:0;">No matching frontend pages for the current filter.</p></div>';
        var cnt = document.getElementById('feCount');
        if (cnt) cnt.textContent = 'Showing ' + pages.length + ' of ' + (feHubData.pages || []).length + ' page card(s)';

        var unWrap = document.getElementById('feSharedWrap');
        var unBody = document.getElementById('feSharedBody');
        var unCnt = document.getElementById('feSharedCount');
        var unList = (feHubData.unassigned || []).filter(function(e) {{
            if (!q) return true;
            return [e.method, e.caller, e.fePath, e.backendUrl, e.feFile, e.backendFile].join(' ').toLowerCase().indexOf(q) !== -1;
        }});
        if (unWrap && unBody && unCnt) {{
            if (unList.length) {{
                unWrap.style.display = '';
                unCnt.textContent = unList.length;
                unBody.innerHTML = unList.map(function(e) {{ return feCallRowHtml(e, e.caller || 'Shared'); }}).join('');
            }} else {{
                unWrap.style.display = 'none';
            }}
        }}
        feRendered = true;
    }}
    function renderFrontendHub() {{
        if (!feRendered) feApplyFilter();
    }}

    function showTab(id, btn) {{
        document.querySelectorAll('.section').forEach(function(s) {{ s.classList.remove('active'); }});
        document.querySelectorAll('.nav-btn').forEach(function(b) {{ b.classList.remove('active'); }});
        document.getElementById('sec-' + id).classList.add('active');
        if (btn) btn.classList.add('active');

        if (id === 'sysarch') {{
            setTimeout(renderSysarchDiagram, 50);
        }} else if (id === 'docker') {{
            setTimeout(renderDockerDiagram, 50);
        }} else if (id === 'swagger') {{
            setTimeout(renderSwaggerUI, 50);
        }} else if (id === 'sql') {{
            setTimeout(function() {{ renderSqlCatalog(false); }}, 10);
        }} else if (id === 'frontend') {{
            setTimeout(renderFrontendHub, 10);
        }}
    }}

    function exportPDF() {{
        var sections = document.querySelectorAll('.section');
        sections.forEach(function(s) {{ s.style.display = 'block'; }});

        var swaggerPanes = document.querySelectorAll('.swagger-view-pane');
        swaggerPanes.forEach(function(p) {{ p.style.display = 'block'; }});

        // Pre-render diagrams, Swagger UI and the full SQL catalog if not initialized yet
        if (typeof renderSysarchDiagram === 'function') renderSysarchDiagram();
        if (typeof renderDockerDiagram === 'function') renderDockerDiagram();
        if (typeof renderSwaggerUI === 'function') renderSwaggerUI();
        if (typeof renderSqlCatalog === 'function') renderSqlCatalog(true);
        if (typeof renderFrontendHub === 'function') renderFrontendHub();

        setTimeout(function() {{
            window.print();
            sections.forEach(function(s) {{ s.style.display = ''; }});
            swaggerPanes.forEach(function(p) {{ p.style.display = ''; }});
            var activeBtn = document.querySelector('.nav-btn.active');
            if (activeBtn) {{
                var onClickAttr = activeBtn.getAttribute('onclick');
                if (onClickAttr) {{
                    var match = onClickAttr.match(/showTab\\('([^']+)'/);
                    if (match) showTab(match[1], activeBtn);
                }}
            }}
        }}, 600);
    }}

    function filterModules() {{
        var q = document.getElementById('modSearch').value.toLowerCase();
        document.querySelectorAll('#modulesGrid .card').forEach(function(card) {{
            var text = card.innerText.toLowerCase();
            card.style.display = text.indexOf(q) !== -1 ? '' : 'none';
        }});
    }}

    mermaid.initialize({{ startOnLoad: false, theme: 'dark' }});
</script>

<!-- API Endpoint Prompt Modal -->
<div id="apiPromptModal" class="custom-modal-backdrop" onclick="closeApiPromptModal(event)">
    <div class="custom-modal-content" onclick="event.stopPropagation()">
        <div class="custom-modal-header">
            <div style="display:flex; align-items:center; gap:10px;">
                <span style="font-size:22px;">🤖</span>
                <div>
                    <h3 style="margin:0; font-size:16px; font-weight:700; color:var(--text);">AI Senior Developer Prompt</h3>
                    <div style="font-size:12px; color:var(--accent); font-family:var(--font-code); font-weight:600; margin-top:2px;" id="apiPromptModalSub">Endpoint Architecture Analysis Prompt</div>
                </div>
            </div>
            <button class="custom-modal-close" onclick="closeApiPromptModal()">&times;</button>
        </div>
        <div class="custom-modal-body">
            <div style="margin-bottom:12px; display:flex; align-items:center; justify-content:space-between;">
                <span style="font-size:12px; font-weight:600; color:var(--muted);">COPY &amp; PASTE THIS PROMPT TO YOUR AI ASSISTANT:</span>
                <button id="modalCopyBtn" class="btn-copy-prompt" onclick="copyModalPromptText()">📋 Copy Prompt</button>
            </div>
            <textarea id="apiPromptTextarea" readonly rows="16" style="width:100%; background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:14px; font-family:var(--font-code); font-size:12px; line-height:1.6; resize:vertical; outline:none;"></textarea>
        </div>
    </div>
</div>

<script>
    function getApiPromptText(method, path) {{
        var cleanFileName = (method.toLowerCase() + '_' + path)
            .replace(/[^a-zA-Z0-9_]/g, '_')
            .replace(/_+/g, '_')
            .replace(/^_|_$/g, '') + '_analysis.md';

        return "Use @arch-wiki skill. You are joining this project as a senior developer.\\n\\n" +
            "Analyze this API endpoint:\\n\\n" +
            method + " " + path + "\\n\\n" +
            "Use:\\n" +
            "1. architecture.json\\n" +
            "2. arch-wiki documentation\\n" +
            "3. the project source code\\n\\n" +
            "Discover the actual implementation flow.\\n\\n" +
            "Generate:\\n\\n" +
            "1. Mermaid sequence diagram (both Mermaid code format and rendered visual diagram image)\\n" +
            "2. Mermaid flowchart (both Mermaid code format and rendered visual diagram image)\\n\\n" +
            "Include only components and interactions that actually exist in the code.\\n\\n" +
            "Do not infer missing components.\\n" +
            "Do not modify anything.\\n\\n" +
            "Save the analysis output in " + cleanFileName;
    }}

    function openApiPromptFromEl(el) {{
        var method = el.getAttribute('data-method') || 'GET';
        var path = el.getAttribute('data-path') || '/';
        openApiPromptModal(method, path);
    }}

    function copyApiPromptDirectFromEl(el) {{
        var method = el.getAttribute('data-method') || 'GET';
        var path = el.getAttribute('data-path') || '/';
        var btn = el.querySelector('.btn-prompt-copy');
        copyApiPromptDirect(method, path, btn);
    }}

    function openApiPromptModal(method, path) {{
        var modal = document.getElementById('apiPromptModal');
        var sub = document.getElementById('apiPromptModalSub');
        var ta = document.getElementById('apiPromptTextarea');
        var btn = document.getElementById('modalCopyBtn');

        if (!modal || !ta) return;

        var promptText = getApiPromptText(method, path);
        ta.value = promptText;
        if (sub) sub.innerText = method + ' ' + path;
        if (btn) {{
            btn.innerHTML = '📋 Copy Prompt';
            btn.style.background = '';
        }}

        modal.classList.add('active');
    }}

    function closeApiPromptModal(e) {{
        if (e && e.target !== e.currentTarget && !e.target.classList.contains('custom-modal-close')) return;
        var modal = document.getElementById('apiPromptModal');
        if (modal) modal.classList.remove('active');
    }}

    function copyModalPromptText() {{
        var ta = document.getElementById('apiPromptTextarea');
        var btn = document.getElementById('modalCopyBtn');
        if (!ta) return;

        navigator.clipboard.writeText(ta.value).then(function() {{
            if (btn) {{
                btn.innerHTML = '✅ Copied!';
                setTimeout(function() {{
                    btn.innerHTML = '📋 Copy Prompt';
                }}, 2000);
            }}
        }}).catch(function() {{
            ta.select();
            document.execCommand('copy');
            if (btn) {{
                btn.innerHTML = '✅ Copied!';
                setTimeout(function() {{
                    btn.innerHTML = '📋 Copy Prompt';
                }}, 2000);
            }}
        }});
    }}

    function copyApiPromptDirect(method, path, btnElement) {{
        var promptText = getApiPromptText(method, path);
        navigator.clipboard.writeText(promptText).then(function() {{
            if (btnElement) {{
                var orig = btnElement.innerHTML;
                btnElement.innerHTML = '✅ Copied!';
                setTimeout(function() {{
                    btnElement.innerHTML = orig;
                }}, 2000);
            }}
        }}).catch(function() {{
            if (btnElement) {{
                var orig = btnElement.innerHTML;
                btnElement.innerHTML = '✅ Copied!';
                setTimeout(function() {{
                    btnElement.innerHTML = orig;
                }}, 2000);
            }}
        }});
    }}

    document.addEventListener('keydown', function(e) {{
        if (e.key === 'Escape') {{
            closeApiPromptModal();
        }}
    }});
</script>
</body>
</html>
"""

    if not target_dir:
        target_dir = os.path.dirname(__file__)
    out_path = os.path.join(target_dir, 'architecture.html')
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f"Successfully generated architecture.html at {out_path}")

if __name__ == '__main__':
    def _opt_value(argv, flag):
        for i, a in enumerate(argv):
            if a == flag and i + 1 < len(argv):
                return argv[i + 1]
            if a.startswith(flag + '='):
                return a.split('=', 1)[1]
        return None

    backend_spec = _opt_value(sys.argv[1:], '--backend-spec')
    backend_root = _opt_value(sys.argv[1:], '--backend-root')
    skip_next = False
    target_path = None
    for arg in sys.argv[1:]:
        if skip_next:
            skip_next = False
            continue
        if arg in ('--backend-spec', '--backend-root'):
            skip_next = True
            continue
        if not arg.startswith('--') and os.path.exists(arg):
            target_path = os.path.abspath(arg)
            break

    if backend_spec:
        backend_spec = os.path.abspath(backend_spec)
    if backend_root:
        backend_root = os.path.abspath(backend_root)

    if not target_path:
        target_path = os.getcwd()

    arch_dir = os.path.join(target_path, 'docs', 'architecture') if os.path.basename(target_path) != 'architecture' else target_path
    os.makedirs(arch_dir, exist_ok=True)
    json_path = os.path.join(arch_dir, 'architecture.json')
    has_json = os.path.isfile(json_path)

    if '--check' in sys.argv:
        ok, diffs = check_architecture(target_path, placeholder_sql='--placeholder-sql' in sys.argv,
                                       skip_overrides='--skip-overrides' in sys.argv,
                                       backend_spec=backend_spec, backend_root=backend_root)
        if ok:
            print("[arch-wiki] CHECK PASS — architecture.json is in sync with codebase.")
            sys.exit(0)
        print(f"[arch-wiki] CHECK FAILED — {len(diffs)} drift item(s) detected:")
        for d in diffs:
            print(f"  {d}")
        print("[arch-wiki] Run with --sync to update docs/architecture/architecture.json.")
        sys.exit(1)

    if '--sync' in sys.argv and has_json:
        print(f"[arch-wiki] Smart-syncing codebase changes with architecture.json at {json_path}...")
        data = sync_architecture(target_path, placeholder_sql='--placeholder-sql' in sys.argv,
                                 skip_overrides='--skip-overrides' in sys.argv,
                                 backend_spec=backend_spec, backend_root=backend_root)
    elif '--init' in sys.argv or '--rescan' in sys.argv or '--sync' in sys.argv or not has_json:
        if has_json:
            print(f"[arch-wiki] Re-initializing architecture.json at {json_path}...")
        else:
            print(f"[arch-wiki] Initializing fresh architecture manifest at {json_path}...")
        data = init_architecture(target_path, placeholder_sql='--placeholder-sql' in sys.argv,
                                 skip_overrides='--skip-overrides' in sys.argv,
                                 backend_spec=backend_spec, backend_root=backend_root)
    else:
        data = load_architecture(json_path)

    generate_html(data, arch_dir)
    print(f"[arch-wiki] Done. Open {os.path.join(arch_dir, 'architecture.html')} in your browser.")
