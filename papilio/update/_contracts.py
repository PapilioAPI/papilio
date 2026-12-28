"""Read the generated application's contracts in its own verification environment."""

import json
import sys
from importlib import import_module
from pathlib import Path
from tomllib import loads
from typing import Any

Contract = dict[str, str]


def commands(command: Any, path: str, items: Contract) -> None:
    from typer.core import TyperGroup

    items[path] = "command"
    for param in command.params:
        for name in (*param.opts, *param.secondary_opts):
            kind = "required" if param.required else "optional"
            items[f"{path} {name}"] = f"{kind} {param.param_type_name} nargs={param.nargs}"
    if isinstance(command, TyperGroup):
        for name, child in command.commands.items():
            commands(child, f"{path} {name}", items)


def fields(schema: dict[str, Any], path: str, items: Contract) -> None:
    required = schema.get("required", [])
    for name, value in schema.get("properties", {}).items():
        key = f"{path}.{name}"
        kind = "required" if name in required else "optional"
        items[key] = f"{kind} {shape(value)}"
        fields(value, key, items)


def shape(schema: dict[str, Any]) -> str:
    if "anyOf" in schema:
        variants = sorted(shape(item) for item in schema["anyOf"])
        return " | ".join(variants)
    if "items" in schema:
        return f"array[{shape(schema['items'])}]"
    kind = schema.get("type", "any")
    return schema.get("$ref", kind)


def api_contract(schema: dict[str, Any]) -> Contract:
    items: Contract = {}
    for route, operations in schema.get("paths", {}).items():
        for method, operation in operations.items():
            if method not in {
                "get",
                "post",
                "delete",
                "put",
                "patch",
                "head",
                "options",
                "trace",
                "query",
            }:
                continue
            key = f"{method.upper()} {route}"
            items[key] = "route"
            for param in [*operations.get("parameters", []), *operation.get("parameters", [])]:
                name = param.get("name") or param.get("$ref")
                kind = "required" if param.get("required") else "optional"
                schema_type = param.get("schema", {})
                items[f"{key} {param.get('in', '')} {name}"] = f"{kind} {shape(schema_type)}"
            body = operation.get("requestBody", {})
            kind = "required" if body.get("required") else "optional"
            for media, spec in body.get("content", {}).items():
                body_schema = spec.get("schema", {})
                items[f"{key} body {media}"] = f"{kind} {shape(body_schema)}"
            for status, response in operation.get("responses", {}).items():
                items[f"{key} {status}"] = "response"
                for media, spec in response.get("content", {}).items():
                    response_schema = spec.get("schema", {})
                    items[f"{key} {status} {media}"] = shape(response_schema)
    for name, spec in schema.get("components", {}).get("schemas", {}).items():
        fields(spec, name, items)
    return items


def snapshot() -> dict[str, Contract]:
    text = Path("pyproject.toml").read_text(encoding="utf-8")
    options = loads(text)["tool"]["papilio"]
    boot = options["package"] + ".boot"
    config = import_module(f"{boot}.config").Config.model_json_schema()
    settings: Contract = {}
    fields(config, "Config", settings)
    for name, section in config.get("$defs", {}).items():
        fields(section, name, settings)
    result = {"config": settings}
    cli = import_module(f"{boot}.cli")
    if "create_cli" in vars(cli):
        from typer.main import get_command

        application = cli.create_cli()
        tree = get_command(application)
        result["cli"] = {}
        commands(tree, options["package"], result["cli"])
    api = options.get("integrations", {}).get("api")
    if api:
        app = import_module(f"{boot}.api").create_app()
        schema = app.openapi() if api["key"] == "api:fastapi" else app.openapi_schema.to_schema()
        result["api"] = api_contract(schema)
    return result


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(snapshot()), encoding="utf-8")
