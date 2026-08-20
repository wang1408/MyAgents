"""Static release checks that run without a local Docker daemon."""

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def _read(relative: str) -> str:
    path = ROOT / relative
    assert path.is_file(), f"missing release file: {relative}"
    return path.read_text(encoding="utf-8")


def _service_block(compose: str, service: str) -> str:
    match = re.search(
        rf"(?ms)^  {re.escape(service)}:\s*\n(?P<body>.*?)(?=^  [a-zA-Z0-9_-]+:\s*\n|^networks:|^volumes:|\Z)",
        compose,
    )
    assert match, f"service {service} is missing"
    return match.group("body")


def _location_blocks(nginx: str) -> list[str]:
    blocks: list[str] = []
    for match in re.finditer(r"\blocation\b[^\{]*\{", nginx):
        depth = 1
        index = match.end()
        while index < len(nginx) and depth:
            depth += nginx[index] == "{"
            depth -= nginx[index] == "}"
            index += 1
        blocks.append(nginx[match.start() : index])
    return blocks


def test_ci_runs_all_required_gates_without_production_secrets() -> None:
    workflow = _read(".github/workflows/ci.yml")
    for command in (
        'python -m compileall -q app tests',
        'python -m pytest',
        'python -m alembic upgrade head',
        'python -m alembic downgrade base',
        'npm ci',
        'npm test',
        'npm run typecheck',
        'npm run build',
    ):
        assert command in workflow
    assert "contents: read" in workflow
    assert "${{ secrets." not in workflow
    assert "MEDIGUIDE_DEEPSEEK_API_KEY: \"\"" in workflow
    assert "MEDIGUIDE_AMAP_API_KEY: \"\"" in workflow


def test_root_dockerignore_excludes_secrets_dependencies_and_runtime_data() -> None:
    ignore = _read(".dockerignore")
    required = (
        ".git",
        ".env",
        "node_modules",
        "dist",
        "__pycache__",
        ".pytest_cache",
        "*.db",
        "*.sqlite3",
    )
    for pattern in required:
        assert pattern in ignore, f".dockerignore does not exclude {pattern}"
    assert "data/private" in ignore or "**/private" in ignore
    assert "!.env.example" in ignore


def test_backend_image_is_nonroot_healthchecked_and_does_not_copy_secrets() -> None:
    dockerfile = _read("deploy/backend/Dockerfile")
    assert re.search(r"(?m)^FROM python:3\.12-slim", dockerfile)
    assert re.search(r"(?m)^USER (?!0|root)[^\n]+", dockerfile)
    assert "HEALTHCHECK" in dockerfile
    assert "127.0.0.1:8000/health" in dockerfile
    assert "--reload" not in dockerfile
    assert not re.search(
        r"chown[^\n]*(?:/app\b|/app/)", dockerfile
    ), "runtime user must not own writable application code"
    assert not re.search(r"(?mi)^\s*(COPY|ADD)\s+.*\.env", dockerfile)
    for secret in (
        "MEDIGUIDE_JWT_SECRET_KEY",
        "MEDIGUIDE_PROFILE_ENCRYPTION_SECRET",
        "MEDIGUIDE_DEEPSEEK_API_KEY",
        "MEDIGUIDE_PADDLEOCR_API_KEY",
    ):
        assert secret not in dockerfile


def test_frontend_runtime_is_nonroot_and_uses_unprivileged_port() -> None:
    dockerfile = _read("frontend/Dockerfile")
    nginx = _read("deploy/frontend/nginx.conf")
    nonroot_image = "nginxinc/nginx-unprivileged" in dockerfile
    explicit_user = bool(re.search(r"(?m)^USER (?!0|root)[^\n]+", dockerfile))
    assert nonroot_image or explicit_user
    assert re.search(r"\blisten\s+8080\b", nginx)
    assert re.search(r"(?m)^EXPOSE 8080\s*$", dockerfile)
    assert "127.0.0.1:8080/healthz" in dockerfile
    assert not re.search(r"(?mi)^\s*(COPY|ADD)\s+.*\.env", dockerfile)


def test_nginx_api_spa_upload_proxy_and_security_headers() -> None:
    nginx = _read("deploy/frontend/nginx.conf")
    security_headers = _read("deploy/frontend/security-headers.conf")
    assert "server_tokens off" in nginx
    assert "client_max_body_size 11m" in nginx
    assert re.search(r"location\s+\^~\s+/api/", nginx)
    assert "proxy_pass http://backend:8000" in nginx
    for header in (
        "Host $host",
        "X-Real-IP $remote_addr",
        "X-Forwarded-For $proxy_add_x_forwarded_for",
        "X-Forwarded-Proto $scheme",
    ):
        assert f"proxy_set_header {header}" in nginx
    assert "try_files $uri $uri/ /index.html" in nginx
    assert "Cache-Control \"public, max-age=31536000, immutable\"" in nginx
    assert "Cache-Control \"no-cache, no-store, must-revalidate\"" in nginx
    for header in (
        "X-Content-Type-Options",
        "X-Frame-Options",
        "Referrer-Policy",
        "Permissions-Policy",
        "Content-Security-Policy",
    ):
        assert header in security_headers
    assert re.search(r"location\s+~\*?\s+[^\{]*\\\.", nginx), (
        "hidden-file deny location is missing"
    )
    assert "deny all" in nginx

    security_names = (
        "X-Content-Type-Options",
        "X-Frame-Options",
        "Referrer-Policy",
        "Permissions-Policy",
        "Content-Security-Policy",
    )
    for block in _location_blocks(nginx):
        if "add_header" in block:
            has_security_include = (
                "include /etc/nginx/security-headers.conf" in block
            )
            assert has_security_include or all(name in block for name in security_names), (
                "a location with add_header overrides inherited security headers"
            )


def test_compose_build_context_ports_networks_health_and_private_volume() -> None:
    compose = _read("docker-compose.yml")
    mysql = _service_block(compose, "mysql")
    qdrant = _service_block(compose, "qdrant")
    backend = _service_block(compose, "backend")
    frontend = _service_block(compose, "frontend")

    for block in (mysql, qdrant, backend):
        assert "ports:" not in block
        assert "mediguide_internal" in block
    assert "ports:" in frontend
    assert "${APP_PORT:-8080}:8080" in frontend
    assert "mediguide_internal" in frontend

    assert re.search(
        r"(?s)build:\s*\n\s+context:\s*\.\s*\n\s+dockerfile:\s*deploy/backend/Dockerfile",
        backend,
    )
    assert re.search(
        r"(?s)build:\s*\n\s+context:\s*\.\s*\n\s+dockerfile:\s*frontend/Dockerfile",
        frontend,
    )
    assert "condition: service_healthy" in backend
    assert "condition: service_healthy" in frontend
    assert "healthcheck:" in mysql and "healthcheck:" in qdrant
    assert "HEALTHCHECK" in _read("deploy/backend/Dockerfile")
    assert "HEALTHCHECK" in _read("frontend/Dockerfile")

    assert "MEDIGUIDE_REPORT_STORAGE_PATH: /data/private/reports" in backend
    assert "report_data:/data/private/reports" in backend
    assert "report_data" not in frontend
    assert "MEDIGUIDE_SEED_DEMO_DATA:" in backend
    assert "MEDIGUIDE_SEED_DEMO:" not in backend
    assert "./backend:" not in backend and "./frontend:" not in frontend


def test_compose_requires_core_secrets_and_uses_versioned_images() -> None:
    compose = _read("docker-compose.yml")
    for variable in (
        "MYSQL_PASSWORD",
        "MYSQL_ROOT_PASSWORD",
        "MEDIGUIDE_JWT_SECRET_KEY",
        "MEDIGUIDE_PROFILE_ENCRYPTION_SECRET",
    ):
        assert f"${{{variable}:?" in compose
    assert not re.search(r"(?m)^\s*image:\s*[^\s]+:latest\s*$", compose)
    assert "MYSQL_PASSWORD: change-me" not in compose
    assert "MEDIGUIDE_JWT_SECRET_KEY: replace" not in compose


def test_release_examples_do_not_contain_key_shaped_credentials() -> None:
    text = "\n".join(
        [
            _read("backend/.env.example"),
            _read("frontend/.env.example"),
            _read("docker-compose.yml"),
        ]
    )
    key_patterns = (
        r"sk-[A-Za-z0-9_-]{20,}",
        r"Bearer\s+[A-Za-z0-9._-]{20,}",
        r"AKIA[0-9A-Z]{16}",
    )
    assert not any(re.search(pattern, text) for pattern in key_patterns)
