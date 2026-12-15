"""Export the OpenAPI spec to docs/api.md (T-510, milestone M2).

Renders the FastAPI-generated spec into reviewable markdown: every endpoint
gets its method, path, required permission codes (computed from the actual
dependency tree, so they cannot drift), parameters, request/response shapes
and the schema fields. Also prints a review warning for any operation
missing a description — the point of M2 is a documented API, not just a
generated one.

Usage (inside the backend container, with the target path mounted):

    docker compose run --rm -v "$PWD/docs:/out" backend python -m app.docs_export /out/api.md
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi.routing import APIRoute

from app.main import create_app

MEDIA_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Health probes and the auth self-service routes intentionally have no
# permission code (see tests/unit/test_route_permissions.py, T-208).
AUTH_ONLY_EXEMPT = {
    "/api/v1/health",
    "/api/v1/health/ready",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
    "/api/v1/auth/me",
    "/api/v1/auth/change-password",
}

TYPE_NAMES = {
    "string": "string",
    "integer": "int",
    "number": "number",
    "boolean": "bool",
    "object": "object",
    "array": "array",
}


def _route_entries(routes, prefix: str = ""):
    """Flatten lazily-included routers (same walk as the T-208 test)."""
    for r in routes:
        incl = getattr(r, "original_router", None)
        if incl is not None:
            ctx = getattr(r, "include_context", None)
            yield from _route_entries(incl.routes, prefix + (getattr(ctx, "prefix", "") or ""))
        elif isinstance(r, APIRoute):
            yield prefix + r.path, r


def _permissions_of(route: APIRoute) -> set[str]:
    found: set[str] = set()

    def walk(dependant) -> None:
        codes = getattr(getattr(dependant, "call", None), "permission_codes", None)
        if codes:
            found.update(codes)
        for sub in getattr(dependant, "dependencies", []):
            walk(sub)

    walk(route.dependant)
    return found


def _type_of(schema: dict, depth: int = 0) -> str:
    if not schema:
        return "any"
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    t = schema.get("type") or ("anyOf" if "anyOf" in schema else "")
    if t == "array":
        return f"array[{_type_of(schema.get('items', {}), depth)}]"
    if "anyOf" in schema:
        parts = [_type_of(s, depth) for s in schema["anyOf"]]
        return " | ".join(p for p in parts if p != "null") or "null"
    fmt = schema.get("format")
    base = TYPE_NAMES.get(str(t), str(t))
    return f"{base}({fmt})" if fmt and fmt not in ("int64",) else base


def _field_table(schema: dict, components: dict) -> list[str]:
    props = schema.get("properties", {})
    if not props:
        return []
    required = set(schema.get("required", []))
    lines = ["", "| Field | Type | Notes |", "|---|---|---|"]
    for name, spec in props.items():
        notes = []
        if name in required:
            notes.append("required")
        if spec.get("default") not in (None, ...):
            notes.append(f"default `{spec['default']}`")
        if spec.get("description"):
            notes.append(spec["description"])
        lines.append(f"| `{name}` | `{_type_of(spec)}` | {', '.join(notes) or '—'} |")
    return lines


def render() -> tuple[str, list[str]]:
    app = create_app()
    spec: dict[str, Any] = app.openapi()
    components = spec.get("components", {"schemas": {}})

    # inject permission codes computed from the live dependency tree
    missing_desc: list[str] = []
    for path, route in _route_entries(app.routes):
        codes = sorted(_permissions_of(route))
        for method in route.methods - {"HEAD", "OPTIONS"}:
            op = spec["paths"].get(path, {}).get(method.lower())
            if op is not None:
                if codes:
                    op["x-permissions"] = codes
                elif path.startswith("/api/v1") and path not in AUTH_ONLY_EXEMPT:
                    missing_desc.append(f"NO PERMISSION DECLARED: {method} {path}")
                if not (op.get("description") or "").strip():
                    missing_desc.append(f"missing description: {method.upper()} {path}")

    md: list[str] = [
        "# API Reference — Inventory Management System",
        "",
        f"Version `{spec['info'].get('version')}`. Generated from the live OpenAPI spec",
        "(`app.openapi()`) by `make docs-api` — do not edit by hand.",
        "",
        "Base path: `/api/v1` behind nginx on the same origin as the SPA.",
        "",
        "## Authentication",
        "",
        "- `POST /auth/login` returns a 15-minute JWT access token (send it as",
        "  `Authorization: Bearer <token>`) and sets a rotating HttpOnly refresh",
        "  cookie scoped to `/api/v1/auth`.",
        "- `POST /auth/refresh` rotates the cookie; `POST /auth/logout` revokes it.",
        "- Every other endpoint requires the bearer header and the permission",
        "  codes listed per endpoint (`x-permissions` in the OpenAPI JSON).",
        "  Deny by default; `must_change_password` blocks everything except the",
        "  auth self-service routes.",
        "",
        "## Error envelope",
        "",
        "```json",
        '{ "error": { "code": "NOT_FOUND", "message": "…",',
        '  "details": [], "request_id": "uuid" } }',
        "```",
        "",
        "Status codes: 400 validation/business, 401 unauthenticated, 403 forbidden,",
        "404 not found, 409 conflict (`CONFLICT`, `INSUFFICIENT_STOCK`,",
        "`IDEMPOTENCY_REPLAY` never — replays return the original 200), 429 rate limit.",
        "",
        "## Conventions",
        "",
        "- Lists accept `page`, `page_size` (≤ 100), `sort` (allow-listed, `-` prefix",
        "  = DESC) and return `{items, page, page_size, total}`.",
        '- Quantities serialise as fixed-point strings (`"12.500").',
        "- Timestamps are RFC 3339 UTC; dates are `YYYY-MM-DD`.",
        "- Stock In/Out accept an `Idempotency-Key` header (UUID).",
        "- Exports return an `.xlsx` attachment",
        f"  (`{MEDIA_XLSX}`) capped at `EXPORT_MAX_ROWS` rows.",
        "",
    ]

    by_tag: dict[str, list[tuple[str, str, dict]]] = {}
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            if method in ("get", "post", "patch", "put", "delete"):
                tag = (op.get("tags") or ["misc"])[0]
                by_tag.setdefault(tag, []).append((method.upper(), path, op))

    order = [
        "health",
        "auth",
        "users",
        "roles",
        "categories",
        "warehouses",
        "items",
        "transactions",
        "stock",
        "dashboard",
        "exports",
        "audit",
        "misc",
    ]
    for tag in [t for t in order if t in by_tag] + [t for t in by_tag if t not in order]:
        md.append(f"## {tag.title()}")
        md.append("")
        for method, path, op in sorted(by_tag[tag], key=lambda x: (x[1], x[0])):
            summary = op.get("summary") or ""
            md.append(f"### `{method} {path}` — {summary}")
            md.append("")
            perms = op.get("x-permissions")
            if perms:
                md.append("Permission: " + " AND ".join(f"`{c}`" for c in perms))
                md.append("")
            desc = (op.get("description") or "").strip()
            if desc:
                md.append(desc)
                md.append("")
            params = op.get("parameters", [])
            if params:
                md.append("| Param | In | Type | Required | Default |")
                md.append("|---|---|---|---|---|")
                for p in params:
                    sch = p.get("schema", {})
                    req = "yes" if p.get("required") else "no"
                    dflt = sch.get("default", "—")
                    md.append(f"| `{p['name']}` | {p['in']} | `{_type_of(sch)}` | {req} | {dflt} |")
                md.append("")
            body = op.get("requestBody", {}).get("content", {}).get("application/json", {})
            if body:
                ref = body.get("schema", {})
                md.append(f"Request body: `{_type_of(ref)}`")
                resolved = _resolve(ref, components)
                md.extend(_field_table(resolved, components))
                md.append("")
            for status_code, resp in sorted(op.get("responses", {}).items()):
                content = resp.get("content", {})
                if content:
                    kind = next(iter(content))
                    sch = content[kind].get("schema", {})
                    label = "xlsx attachment" if kind == MEDIA_XLSX else _type_of(sch)
                    md.append(f"Response `{status_code}` ({kind}): `{label}`")
                    if status_code == "200" and kind == "application/json":
                        md.extend(_field_table(_resolve(sch, components), components))
                else:
                    md.append(f"Response `{status_code}`: {resp.get('description', '')}")
            md.append("")

    md.append("## Schemas")
    md.append("")
    for name, schema in sorted(components.get("schemas", {}).items()):
        md.append(f"### `{name}`")
        md.extend(_field_table(schema, components))
        md.append("")
    return "\n".join(md), missing_desc


def _resolve(schema: dict, components: dict) -> dict:
    if "$ref" in schema:
        return components.get("schemas", {}).get(schema["$ref"].rsplit("/", 1)[-1], {})
    return schema


def main() -> None:
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/api.md")
    markdown, warnings = render()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(markdown, encoding="utf-8")
    print(f"wrote {target} ({len(markdown.splitlines())} lines)")
    if warnings:
        print("REVIEW WARNINGS:")
        for w in warnings:
            print(" -", w)
        sys.exit(1)


if __name__ == "__main__":
    main()
