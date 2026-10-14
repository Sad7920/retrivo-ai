"""`python -m app.prompts`: list, show, and diff prompt files."""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

from app.core.config import get_settings
from app.prompts.errors import PromptError
from app.prompts.loader import (
    get_prompt,
    load_manifest,
    parse_overrides,
    prompt_path,
    prompts_dir,
    resolved_versions,
)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            return _list()
        if args.command == "show":
            return _show(args.prompt_id)
        if args.command == "diff":
            return _diff(args.prompt_id, args.left, args.right)
    except PromptError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.prompts")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="Print the active prompt ref, hash, and description")
    show = sub.add_parser("show", help="Print one active prompt")
    show.add_argument("prompt_id")
    diff = sub.add_parser("diff", help="Unified diff of two versions of one prompt")
    diff.add_argument("prompt_id")
    diff.add_argument("left")
    diff.add_argument("right")
    return parser


def _list() -> int:
    directory = prompts_dir()
    versions = resolved_versions(directory)
    overridden = set(parse_overrides(get_settings().prompt_overrides))
    for prompt_id in load_manifest(directory):
        prompt = get_prompt(prompt_id, versions[prompt_id], root=directory)
        suffix = " (override)" if prompt_id in overridden else ""
        print(f"{prompt.ref}{suffix}  {prompt.content_hash}  {prompt.description}")
    return 0


def _show(prompt_id: str) -> int:
    prompt = get_prompt(prompt_id)
    print(f"ref: {prompt.ref}")
    print(f"hash: {prompt.content_hash}")
    print(f"description: {prompt.description}")
    print(f"temperature: {prompt.model_params.temperature}")
    print(f"max_output_tokens: {prompt.model_params.max_output_tokens}")
    print(f"variables: {', '.join(prompt.variables)}")
    print("\n[system]")
    _write_block(prompt.system_template)
    print("\n[user]")
    _write_block(prompt.user_template)
    return 0


def _diff(prompt_id: str, left: str, right: str) -> int:
    directory = prompts_dir()
    left_text = _read(directory, prompt_id, left)
    right_text = _read(directory, prompt_id, right)
    lines = difflib.unified_diff(
        left_text.splitlines(keepends=True),
        right_text.splitlines(keepends=True),
        fromfile=f"{prompt_id}.{left}.yaml",
        tofile=f"{prompt_id}.{right}.yaml",
    )
    sys.stdout.writelines(lines)
    return 0


def _read(directory: Path, prompt_id: str, version: str) -> str:
    path = prompt_path(directory, prompt_id, version)
    if not path.is_file():
        raise PromptError(f"Prompt {prompt_id}@{version} is missing: {path.name} does not exist.")
    return path.read_text(encoding="utf-8")


def _write_block(text: str) -> None:
    print(text, end="" if text.endswith("\n") else "\n")
