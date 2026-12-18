#!/usr/bin/env python3
"""vault_cli: lock and unlock files and folders with a password, from the command line.

Makes and opens `.radenc` encrypted containers compatible with the File Manager Vault.

Usage:
  python3 cli_apps/vault_cli.py encrypt <path...> [--level standard|maximum] [--no-compress] [--hide-name] [--out DIR] [--password-file FILE]
  python3 cli_apps/vault_cli.py decrypt <file...> [--out DIR] [--password-file FILE]
  python3 cli_apps/vault_cli.py info <file>

The password comes from a hidden prompt (asked twice when locking), or `--password-file FILE`,
or the RADENC_PASSWORD environment variable. There is deliberately no `--password` option:
anything typed on the command line is visible to other programs and stays in shell history.

Exit codes: 0 done, 1 error, 2 wrong password or damaged file.
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import getpass
import os
import stat
from dataclasses import dataclass

from py_simplegui.cli_engines.vault_engine import (
    EXTENSION,
    LEVELS,
    WRONG_OR_DAMAGED,
    check_password_policy,
    decrypt_file,
    encrypt_item,
    inspect_file,
    vault_error_info,
)
from py_simplegui.filemanager.fm_paths import format_size, protected_reason

USAGE = f"""vault_cli: lock and unlock files and folders with a password (RADENC v1)

Usage:
  vault_cli encrypt <path...> [--level standard|maximum] [--no-compress] [--hide-name] [--out DIR] [--password-file FILE]
  vault_cli decrypt <file...> [--out DIR] [--password-file FILE]
  vault_cli info <file>

Options:
  --level standard|maximum   how hard the password is to guess by brute force (default standard: 256 MB;
                             maximum uses 1 GB)
  --no-compress              don't compress before encrypting
  --hide-name                name the result "Encrypted file 1{EXTENSION}" instead of "<name>{EXTENSION}"
  --out DIR                  put results in DIR (default: next to each original)
  --password-file FILE       read the password from the first line of FILE
  -h, --help                 show this help

The password is asked for with a hidden prompt, or read from --password-file, or from the RADENC_PASSWORD environment
variable. There is no --password option on purpose. If the password is lost, the files can't be recovered.

Exit codes: 0 done, 1 error, 2 wrong password or damaged file."""

WRONG_CODES = frozenset(
    {
        "WRONG_PASSWORD",
        "BAD_PASSWORD",
        "BAD_KEY",
        "DECRYPT_FAILED",
        "WRONG_OR_DAMAGED",
        "NOT_RADENC",
        "UNSUPPORTED",
        "BAD_PARAMS",
        "BAD_CONTAINER",
    }
)


class UsageError(Exception):
    """CLI argument or usage error."""


@dataclass
class VaultCliOptions:
    command: str
    paths: list[str]
    level: str = "standard"
    compress: bool = True
    hide_name: bool = False
    out: str | None = None
    password_file: str | None = None


def parse_args(argv: list[str]) -> VaultCliOptions | str:
    if not argv or "-h" in argv or "--help" in argv:
        return "help"
    command = argv[0]
    rest = argv[1:]
    if command not in ("encrypt", "decrypt", "info"):
        raise UsageError(f'Unknown command "{command}". Use encrypt, decrypt or info.')

    opts = VaultCliOptions(command=command, paths=[])
    i = 0
    while i < len(rest):
        arg = rest[i]
        if arg.startswith("--") and "=" in arg:
            name, inline = arg.split("=", 1)
        else:
            name, inline = arg, None

        def take_val() -> str:
            nonlocal i
            if inline is not None:
                return inline
            if i + 1 >= len(rest) or (rest[i + 1].startswith("--") and len(rest[i + 1]) > 2):
                raise UsageError(f"{name} needs a value.")
            i += 1
            return rest[i]

        if name in ("--password", "-p"):
            raise UsageError(
                "There is no --password option: a password on the command line is visible to other programs. "
                "Use the hidden prompt, --password-file FILE, or the RADENC_PASSWORD environment variable."
            )
        elif name == "--level":
            val = take_val()
            if val not in ("standard", "maximum"):
                raise UsageError('--level must be "standard" or "maximum".')
            opts.level = val
        elif name == "--no-compress":
            opts.compress = False
        elif name == "--hide-name":
            opts.hide_name = True
        elif name == "--out":
            opts.out = take_val()
        elif name == "--password-file":
            opts.password_file = take_val()
        elif name == "--":
            opts.paths.extend(rest[i + 1 :])
            break
        elif arg.startswith("-") and len(arg) > 1:
            raise UsageError(f"Unknown option {arg}. Try --help.")
        else:
            opts.paths.append(arg)
        i += 1

    if not opts.paths:
        if opts.command == "encrypt":
            raise UsageError("Give at least one file or folder to encrypt.")
        if opts.command == "decrypt":
            raise UsageError("Give at least one .radenc file to decrypt.")
        raise UsageError("Give a file to look at.")
    if opts.command == "info" and len(opts.paths) != 1:
        raise UsageError("info takes exactly one file.")
    return opts


def read_password(opts: VaultCliOptions, confirm: bool) -> str:
    if opts.password_file:
        pw_path = Path(opts.password_file)
        try:
            mode = pw_path.stat().st_mode
            if sys.platform != "win32" and (stat.S_IMODE(mode) & 0o077) != 0:
                print(
                    f"Warning: {opts.password_file} can be read by other users. Run: chmod 600 {opts.password_file}",
                    file=sys.stderr,
                )
            text = pw_path.read_text(encoding="utf-8")
            return text.splitlines()[0] if text.splitlines() else ""
        except Exception as exc:
            raise UsageError(f'Can\'t read the password file "{opts.password_file}".') from exc

    from_env = os.environ.get("RADENC_PASSWORD")
    if from_env:
        return from_env

    if not sys.stdin.isatty():
        raise UsageError(
            "No password given and no terminal to ask on. Use --password-file FILE or set RADENC_PASSWORD."
        )

    try:
        first = getpass.getpass("Password: ")
        if confirm:
            second = getpass.getpass("Type it again: ")
            if first != second:
                raise UsageError("The two passwords are not the same.")
        return first
    except (EOFError, KeyboardInterrupt) as exc:
        raise UsageError("Cancelled.") from exc


def resolve_out(out: str | None) -> str | None:
    if not out:
        return None
    resolved = str(Path(out).expanduser().resolve())
    reason = protected_reason(resolved, home=str(Path.home()), kind="create")
    if reason:
        raise UsageError(reason)
    return resolved


def main(argv: list[str] | None = None) -> int:
    raw = list(argv) if argv is not None else sys.argv[1:]
    try:
        parsed = parse_args(raw)
        if parsed == "help":
            print(USAGE)
            return 0
        opts = parsed
        assert isinstance(opts, VaultCliOptions)

        if opts.command == "info":
            target = str(Path(opts.paths[0]).expanduser().resolve())
            info = inspect_file(target)
            if not info.get("ok"):
                print(f"{target}: {info.get('detail', 'Invalid file')}")
                return 2
            print(
                f"{target}\n"
                f"  RADENC version 1\n"
                f"  kdf: {info['kdf']}\n"
                f"  compressed: {'yes' if info['compressed'] else 'no'}\n"
                f"  directory archive: {'yes' if info['isDirectoryArchive'] else 'no'}\n"
                f"  size: {format_size(info['sizeBytes'])}\n"
                f"  block size: {format_size(info['chunkSize'])}"
            )
            print("The name and contents are inside, and need the password.")
            return 0

        out_dir = resolve_out(opts.out)
        if out_dir:
            Path(out_dir).mkdir(parents=True, exist_ok=True)

        sources = [str(Path(p).expanduser().resolve()) for p in opts.paths]
        failed = 0
        damaged = 0

        if opts.command == "encrypt":
            password = read_password(opts, confirm=True)
            policy = check_password_policy(password)
            if not policy.get("ok"):
                raise UsageError(str(policy.get("message") or "Invalid password."))

            for source in sources:
                name = Path(source).name
                try:
                    res = encrypt_item(
                        {
                            "path": source,
                            "outDir": out_dir or str(Path(source).parent),
                            "password": password,
                            "level": opts.level,
                            "compress": opts.compress,
                            "hideName": opts.hide_name,
                        }
                    )
                    print(f"Created {res['outputPath']}")
                except KeyboardInterrupt:
                    return 130
                except Exception as exc:
                    info = vault_error_info(exc)
                    print(f"{name}: {info['message']}", file=sys.stderr)
                    failed += 1

            if failed == 0:
                print(
                    "Done. If you lose the password, these files can't be opened by anyone, including us.",
                    file=sys.stderr,
                )
        else:
            password = read_password(opts, confirm=False)
            for source in sources:
                name = Path(source).name
                try:
                    res = decrypt_file(
                        {
                            "path": source,
                            "outDir": out_dir or str(Path(source).parent),
                            "password": password,
                        }
                    )
                    print(f"Created {res['outputPath']}")
                except KeyboardInterrupt:
                    return 130
                except Exception as exc:
                    info = vault_error_info(exc)
                    print(f"{name}: {info['message']}", file=sys.stderr)
                    if info.get("exitCode") == 2 or info.get("code") in WRONG_CODES or info.get("message") == WRONG_OR_DAMAGED:
                        damaged += 1
                    else:
                        failed += 1

        return 2 if damaged > 0 else (1 if failed > 0 else 0)
    except UsageError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        info = vault_error_info(exc)
        print(str(info["message"]), file=sys.stderr)
        return int(info.get("exitCode") or 1)


if __name__ == "__main__":
    raise SystemExit(main())
