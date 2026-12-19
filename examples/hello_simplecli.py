"""Example multi-subcommand SimpleCLI app using strictly Python built-in stdlib."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from simple_cli import (  # noqa: E402
    LRUCache,
    NamespacedRedis,
    SimpleCLI,
    Stdlib,
    Sys,
    create_api_client,
    new_app,
)


def build_cli() -> SimpleCLI:
    app = new_app("hello-simplecli", "1.0.0").set_description(
        "Zero-dependency Python stdlib SimpleCLI showcase (REST, Redis, Pipeline, Crypto)"
    )
    app.handle_errors()

    def setup_demo(sub: SimpleCLI) -> None:
        sub.add_flag_bool("json", "j", False, "Output JSON")

        def run_demo(flags: dict, _args: list[str]) -> None:
            with Sys.serve_json({"/health": {"ok": True, "engine": "stdlib"}}, port=0) as srv:
                api = create_api_client(srv.url)
                health = api.health_check("/health")

            cache = NamespacedRedis("demo", in_memory=True)
            cache.set_json("status", {"healthy": health.healthy, "id": Stdlib.uuid_v7()})
            lru: LRUCache[str, str] = LRUCache(4)
            lru.set("greeting", "hello world")

            summary = {
                "healthy": health.healthy,
                "status_code": health.status_code,
                "cached": cache.get_json("status"),
                "slug": Stdlib.slugify(lru.get("greeting") or ""),
                "sha256_prefix": Stdlib.sha256("simplecli")[:12],
            }
            sub.output(summary, format="json" if flags.get("json") else None, title="SimpleCLI Demo")

        sub.action(run_demo)

    app.command("demo", "Run local HTTP + Redis + Stdlib demo", setup_demo)

    def setup_pipe(sub: SimpleCLI) -> None:
        def run_pipe(_flags: dict, _args: list[str]) -> None:
            pipe = sub.new_pipeline("Stdlib Self-Check")
            pipe.add_step("Hash password (PBKDF2)", lambda: Stdlib.bcrypt_verify("secret", Stdlib.bcrypt_hash("secret", 20_000)))
            pipe.add_step("Gzip round-trip", lambda: Sys.gunzip(Sys.gzip("hello")) == b"hello")
            pipe.add_step("Semver check", lambda: Sys.semver_satisfies("2.4.1", "^2.1.0"))
            pipe.run()

        sub.action(run_pipe)

    app.command("check", "Run a multi-step stdlib pipeline", setup_pipe)
    return app


if __name__ == "__main__":
    ok = build_cli().run()
    raise SystemExit(0 if ok else 1)
