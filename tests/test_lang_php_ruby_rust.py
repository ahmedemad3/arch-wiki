"""Deep stress tests for PHP (Laravel), Ruby (Rails), and Rust (Axum & Actix-web)."""
import json

from conftest import endpoint_index, endpoints


def test_laravel_routes_prefix_middleware_and_api_resource(build_html, tmp_path):
    (tmp_path / 'composer.json').write_text(json.dumps({
        'name': 'acme/shop-api',
        'require': {'php': '^8.2', 'laravel/framework': '^11.0'},
    }))
    routes = tmp_path / 'routes'
    routes.mkdir()
    (routes / 'api.php').write_text(
        '<?php\n'
        'use Illuminate\\Support\\Facades\\Route;\n'
        'Route::post("/auth/login", [AuthController::class, "login"]);\n'
        '// Route::get("/commented-out", [DebugController::class, "index"]);\n'
        'Route::prefix("v1")->middleware(["auth:sanctum", "can:orders.manage"])->group(function () {\n'
        '    Route::apiResource("orders", OrderController::class);\n'
        '    Route::post("/orders/{id}/refund", [OrderController::class, "refund"])->middleware("can:finance.refund");\n'
        '});\n'
    )

    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'laravel'
    assert data['meta']['techStack']['language'] == 'PHP'
    assert data['meta']['techStack']['framework'] == 'Laravel'

    expected = [
        ('POST', '/api/auth/login'),
        ('GET', '/api/v1/orders'),
        ('POST', '/api/v1/orders'),
        ('GET', '/api/v1/orders/{id}'),
        ('PUT', '/api/v1/orders/{id}'),
        ('DELETE', '/api/v1/orders/{id}'),
        ('POST', '/api/v1/orders/{id}/refund'),
    ]
    assert sorted(endpoints(data)) == sorted(expected)
    idx = endpoint_index(data)
    assert idx[('POST', '/api/auth/login')]['auth'] is False
    assert idx[('GET', '/api/v1/orders')]['auth'] is True
    assert idx[('GET', '/api/v1/orders')]['permission'] == 'orders.manage'
    assert idx[('POST', '/api/v1/orders/{id}/refund')]['permission'] == 'orders.manage | finance.refund'


def test_rails_nested_namespaces_resources_and_explicit_routes(build_html, tmp_path):
    (tmp_path / 'Gemfile').write_text('source "https://rubygems.org"\ngem "rails", "~> 7.1"\n')
    cfg = tmp_path / 'config'
    cfg.mkdir()
    (cfg / 'routes.rb').write_text(
        'Rails.application.routes.draw do\n'
        '  # get "/ignored", to: "debug#index"\n'
        '  get "/health", to: "health#show"\n'
        '  namespace :api do\n'
        '    namespace :v1 do\n'
        '      resources :orders, only: [:index, :show, :create]\n'
        '      delete "/sessions/current", to: "sessions#destroy"\n'
        '    end\n'
        '  end\n'
        'end\n'
    )

    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'rails'
    assert data['meta']['techStack']['language'] == 'Ruby'
    assert data['meta']['techStack']['framework'] == 'Ruby on Rails'

    expected = [
        ('GET', '/health'),
        ('GET', '/api/v1/orders'),
        ('GET', '/api/v1/orders/:id'),
        ('POST', '/api/v1/orders'),
        ('DELETE', '/api/v1/sessions/current'),
    ]
    assert sorted(endpoints(data)) == sorted(expected)


def test_rust_axum_and_actix_routes(build_html, tmp_path):
    (tmp_path / 'Cargo.toml').write_text(
        '[package]\nname = "ledger-rs"\nversion = "0.5.0"\n'
        '[dependencies]\naxum = "0.7"\nactix-web = "4"\n'
    )
    src = tmp_path / 'src'
    src.mkdir()
    (src / 'axum_router.rs').write_text(
        'use axum::{Router, routing::{get, post, delete}};\n'
        'pub fn routes() -> Router {\n'
        '  // .route("/commented", get(noop))\n'
        '  Router::new()\n'
        '    .route("/api/v1/users", get(list_users).post(create_user))\n'
        '    .route("/api/v1/users/:id", get(get_user).delete(delete_user))\n'
        '}\n'
    )
    (src / 'actix_items.rs').write_text(
        'use actix_web::{get, post, web};\n'
        '#[get("/items/{id}")]\n'
        'async fn get_item() {}\n'
        '#[post("/items")]\n'
        'async fn create_item() {}\n'
        'pub fn cfg(c: &mut web::ServiceConfig) { c.service(web::scope("/api/v1").service(get_item)); }\n'
    )

    data = build_html.init_architecture(str(tmp_path))
    assert build_html._detect_fw(str(tmp_path)) == 'rust'
    assert data['meta']['techStack']['language'] == 'Rust'
    assert data['meta']['techStack']['framework'] == 'Rust (Axum / Actix-web)'

    expected = [
        ('GET', '/api/v1/users'),
        ('POST', '/api/v1/users'),
        ('GET', '/api/v1/users/:id'),
        ('DELETE', '/api/v1/users/:id'),
        ('GET', '/api/v1/items/{id}'),
        ('POST', '/api/v1/items'),
    ]
    assert sorted(endpoints(data)) == sorted(expected)
