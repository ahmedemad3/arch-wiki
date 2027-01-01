"""Deep multi-language conformance tests for NestJS, Fastify, Django, Flask, Go (Gin), ASP.NET Core, and arch-wiki self-exclusion."""
import json

from conftest import endpoint_index, endpoints


def test_nestjs_decorator_routes_and_guards(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'acme-nest',
        'version': '1.0.0',
        'dependencies': {'@nestjs/core': '^10.0.0', '@nestjs/common': '^10.0.0'},
    }))
    src = tmp_path / 'src' / 'users'
    src.mkdir(parents=True)
    (src / 'users.controller.ts').write_text(
        'import { Controller, Get, Post, Delete, UseGuards } from "@nestjs/common";\n'
        '@Controller("api/v1/users")\n'
        '@UseGuards(JwtAuthGuard, RolesGuard)\n'
        'export class UsersController {\n'
        '  @Get()\n'
        '  @Roles("users:read")\n'
        '  findAll() {}\n'
        '  @Post()\n'
        '  @Roles("users:write")\n'
        '  create() {}\n'
        '  @Delete(":id")\n'
        '  @Roles("users:delete")\n'
        '  remove() {}\n'
        '}\n'
    )
    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'nestjs'
    assert sorted(endpoints(data)) == [
        ('DELETE', '/api/v1/users/:id'),
        ('GET', '/api/v1/users'),
        ('POST', '/api/v1/users'),
    ]
    assert endpoint_index(data)[('POST', '/api/v1/users')]['permission'] == 'users:write'


def test_fastify_plugin_prefix_and_routes(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'acme-fastify',
        'version': '1.0.0',
        'dependencies': {'fastify': '^4.26.0'},
    }))
    src = tmp_path / 'src' / 'routes'
    src.mkdir(parents=True)
    (tmp_path / 'src' / 'server.ts').write_text(
        'import Fastify from "fastify";\n'
        'import itemsRoutes from "./routes/items.routes";\n'
        'const fastify = Fastify();\n'
        'fastify.register(itemsRoutes, { prefix: "/api/v1/items" });\n'
    )
    (src / 'items.routes.ts').write_text(
        'export default async function itemsRoutes(fastify) {\n'
        '  fastify.get("/", async () => []);\n'
        '  fastify.post("/", { preHandler: [fastify.authenticate] }, async () => ({}));\n'
        '}\n'
    )
    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'fastify'
    assert sorted(endpoints(data)) == [
        ('GET', '/api/v1/items'),
        ('POST', '/api/v1/items'),
    ]


def test_django_drf_urls_and_viewsets(build_html, tmp_path):
    (tmp_path / 'requirements.txt').write_text('django==5.0\ndjangorestframework==3.15\n')
    app = tmp_path / 'orders'
    app.mkdir()
    (app / 'urls.py').write_text(
        'from django.urls import path\n'
        'from . import views\n'
        'urlpatterns = [\n'
        '    path("api/v1/orders/", views.order_list),\n'
        '    path("api/v1/orders/<int:pk>/", views.order_detail),\n'
        ']\n'
    )
    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'django'
    assert len(endpoints(data)) >= 2


def test_flask_blueprints_and_methods(build_html, tmp_path):
    (tmp_path / 'requirements.txt').write_text('flask==3.0.3\n')
    (tmp_path / 'app.py').write_text(
        'from flask import Flask, Blueprint\n'
        'bp = Blueprint("catalog", __name__, url_prefix="/api/v1/catalog")\n'
        '@bp.route("/products", methods=["GET", "POST"])\n'
        'def products(): return []\n'
        '@bp.delete("/products/<int:pid>")\n'
        'def delete_product(pid): return ""\n'
    )
    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'flask'
    assert sorted(endpoints(data)) == [
        ('DELETE', '/api/v1/catalog/products/<int:pid>'),
        ('GET', '/api/v1/catalog/products'),
        ('POST', '/api/v1/catalog/products'),
    ]


def test_go_gin_router_groups(build_html, tmp_path):
    (tmp_path / 'go.mod').write_text('module github.com/acme/payments\ngo 1.22\nrequire github.com/gin-gonic/gin v1.10.0\n')
    (tmp_path / 'main.go').write_text(
        'package main\n'
        'func main() {\n'
        '  r := gin.Default()\n'
        '  v1 := r.Group("/api/v1/wallets")\n'
        '  v1.GET("/:id", getWallet)\n'
        '  v1.POST("/transfer", authMiddleware(), transferFunds)\n'
        '}\n'
    )
    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'go'
    assert sorted(endpoints(data)) == [
        ('GET', '/api/v1/wallets/:id'),
        ('POST', '/api/v1/wallets/transfer'),
    ]


def test_dotnet_aspnet_controllers(build_html, tmp_path):
    (tmp_path / 'Billing.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk.Web"><PropertyGroup><TargetFramework>net8.0</TargetFramework></PropertyGroup></Project>\n')
    ctrl = tmp_path / 'Controllers'
    ctrl.mkdir()
    (ctrl / 'InvoicesController.cs').write_text(
        '[ApiController]\n'
        '[Route("api/v1/invoices")]\n'
        '[Authorize(Roles = "Finance")]\n'
        'public class InvoicesController : ControllerBase {\n'
        '  [HttpGet("{id}")] public IActionResult GetById(Guid id) => Ok();\n'
        '  [HttpPost] public IActionResult Create() => Ok();\n'
        '}\n'
    )
    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'dotnet'
    assert sorted(endpoints(data)) == [
        ('GET', '/api/v1/invoices/{id}'),
        ('POST', '/api/v1/invoices'),
    ]


def test_arch_wiki_self_directory_is_excluded_from_workspaces(build_html, tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'target-app',
        'dependencies': {'express': '^4.18.0'},
    }))
    (tmp_path / 'arch-wiki').mkdir()
    (tmp_path / 'arch-wiki' / 'package.json').write_text(json.dumps({'name': 'arch-wiki'}))
    data = build_html.init_architecture(str(tmp_path))
    assert not any(w['id'] == 'arch-wiki' for w in data['workspaces'])
