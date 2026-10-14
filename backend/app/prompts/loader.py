"""Load versioned prompts from /prompts.

Active versions come from manifest.yaml. PROMPT_OVERRIDES replaces entries
(`answer=v2`) without a code change. A bad active file raises PromptError.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from jinja2 import Environment, StrictUndefined, Template, TemplateSyntaxError, UndefinedError, meta
from pydantic import ValidationError

from app.core.config import get_settings
from app.llm.types import ChatMessage
from app.prompts.errors import PromptError
from app.prompts.models import PROMPT_ID_PATTERN, PROMPT_VERSION_PATTERN, ModelParams, PromptFile

# keep_trailing_newline preserves the final newline of a user template.
# Jinja otherwise strips one, which would change the migrated messages.
_ENV = Environment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True)
_CACHE: dict[Path, Prompt] = {}


@dataclass(frozen=True)
class RenderedPrompt:
    """Messages and sampling settings for one model call."""

    messages: list[ChatMessage]
    model_params: ModelParams


@dataclass(frozen=True)
class Prompt:
    """One prompt file. `render` fills the Jinja templates."""

    id: str
    version: str
    description: str
    ref: str
    content_hash: str
    model_params: ModelParams
    variables: tuple[str, ...]
    system_template: str
    user_template: str
    _system: Template = field(repr=False, compare=False)
    _user: Template = field(repr=False, compare=False)

    def render(self, **variables: object) -> RenderedPrompt:
        """Return system and user messages. Missing or extra names fail."""
        missing = [name for name in self.variables if name not in variables]
        extra = sorted(name for name in variables if name not in self.variables)
        if missing:
            names = ", ".join(missing)
            raise PromptError(f"{self.ref} is missing variable(s): {names}.")
        if extra:
            names = ", ".join(extra)
            raise PromptError(f"{self.ref} received undeclared variable(s): {names}.")
        try:
            system = self._system.render(**variables)
            user = self._user.render(**variables)
        except UndefinedError as exc:
            raise PromptError(f"{self.ref} render failed: {exc}") from exc
        return RenderedPrompt(
            messages=[
                ChatMessage(role="system", content=system),
                ChatMessage(role="user", content=user),
            ],
            model_params=self.model_params,
        )


def prompts_dir() -> Path:
    """Repo-level /prompts. This file lives at backend/app/prompts/loader.py."""
    return Path(__file__).resolve().parents[3] / "prompts"


def get_prompt(prompt_id: str, version: str | None = None, *, root: Path | None = None) -> Prompt:
    """Load a prompt. `version=None` uses the manifest, then PROMPT_OVERRIDES."""
    directory = root or prompts_dir()
    if version is None:
        selected = resolved_versions(directory)
        if prompt_id not in selected:
            raise PromptError(f"Unknown prompt '{prompt_id}'.")
        version = selected[prompt_id]
    else:
        _check_id(prompt_id)
        _check_version(version)
    path = directory / f"{prompt_id}.{version}.yaml"
    if not path.is_file():
        raise PromptError(f"Prompt {prompt_id}@{version} is missing: {path.name} does not exist.")
    return load_prompt_file(path)


def validate_active_prompts(root: Path | None = None) -> None:
    """Fail if an active prompt is missing, malformed, or has a variable mismatch."""
    directory = root or prompts_dir()
    if not directory.is_dir():
        raise PromptError(f"Prompt directory does not exist: {directory}.")
    for prompt_id, version in resolved_versions(directory).items():
        get_prompt(prompt_id, version, root=directory)


def boot_prompts() -> None:
    """Load the active prompts. A bad file stops the process before it serves."""
    try:
        validate_active_prompts()
    except PromptError as exc:
        raise RuntimeError(f"Refusing to start: {exc}") from exc


def load_prompt_file(path: Path) -> Prompt:
    """Read one YAML file, validate it, and return a renderable prompt."""
    path = path.resolve()
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise PromptError(f"Prompt file could not be read: {path.name}.") from exc
    digest = hashlib.sha256(data).hexdigest()
    cached = _CACHE.get(path)
    if cached is not None and cached.content_hash == digest:
        return cached
    prompt = _build(path, data, digest)
    _CACHE[path] = prompt
    return prompt


def resolved_versions(root: Path | None = None) -> dict[str, str]:
    """Manifest versions with PROMPT_OVERRIDES applied."""
    directory = root or prompts_dir()
    manifest = load_manifest(directory)
    overrides = parse_overrides(get_settings().prompt_overrides)
    unknown = sorted(set(overrides) - set(manifest))
    if unknown:
        names = ", ".join(unknown)
        raise PromptError(f"PROMPT_OVERRIDES names unknown prompt(s): {names}.")
    return {prompt_id: overrides.get(prompt_id, version) for prompt_id, version in manifest.items()}


def load_manifest(directory: Path) -> dict[str, str]:
    path = directory / "manifest.yaml"
    if not path.is_file():
        raise PromptError(f"Prompt manifest is missing: {path.name} does not exist.")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PromptError(f"{path.name} is malformed: {exc}") from exc
    if not isinstance(raw, dict) or not raw:
        raise PromptError(f"{path.name} must map prompt ids to versions.")
    manifest: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise PromptError(f"{path.name} must map prompt ids to versions.")
        _check_id(key)
        _check_version(value)
        manifest[key] = value
    return manifest


def parse_overrides(raw: str) -> dict[str, str]:
    """`answer=v2,query_rewrite=v1`. Empty means the manifest wins."""
    text = raw.strip()
    if not text:
        return {}
    found: dict[str, str] = {}
    for part in text.split(","):
        piece = part.strip()
        if "=" not in piece:
            raise PromptError(f"PROMPT_OVERRIDES entry {piece!r} must look like answer=v2.")
        prompt_id, version = (item.strip() for item in piece.split("=", 1))
        if not prompt_id or not version:
            raise PromptError(f"PROMPT_OVERRIDES entry {piece!r} must look like answer=v2.")
        _check_id(prompt_id)
        _check_version(version)
        if prompt_id in found:
            raise PromptError(f"PROMPT_OVERRIDES repeats '{prompt_id}'.")
        found[prompt_id] = version
    return found


def prompt_path(directory: Path, prompt_id: str, version: str) -> Path:
    _check_id(prompt_id)
    _check_version(version)
    return directory / f"{prompt_id}.{version}.yaml"


def _build(path: Path, data: bytes, digest: str) -> Prompt:
    file_id, file_version = _filename_ids(path)
    try:
        raw = yaml.safe_load(data.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise PromptError(f"{path.name} is not valid UTF-8.") from exc
    except yaml.YAMLError as exc:
        raise PromptError(f"{path.name} is malformed: {exc}") from exc
    if not isinstance(raw, dict):
        raise PromptError(f"{path.name} is malformed: expected a mapping.")
    try:
        spec = PromptFile.model_validate(raw)
    except ValidationError as exc:
        raise PromptError(f"{path.name} is malformed: {exc}") from exc
    if spec.id != file_id or spec.version != file_version:
        raise PromptError(
            f"{path.name} declares {spec.id}@{spec.version}, which does not match the filename."
        )
    _check_templates(path.name, spec)
    try:
        system = _ENV.from_string(spec.templates.system)
        user = _ENV.from_string(spec.templates.user)
    except TemplateSyntaxError as exc:
        raise PromptError(f"{path.name} template is malformed: {exc}") from exc
    return Prompt(
        id=spec.id,
        version=spec.version,
        description=spec.description,
        ref=f"{spec.id}@{spec.version}",
        content_hash=digest,
        model_params=spec.model_params,
        variables=tuple(spec.variables),
        system_template=spec.templates.system,
        user_template=spec.templates.user,
        _system=system,
        _user=user,
    )


def _check_templates(filename: str, spec: PromptFile) -> None:
    used: set[str] = set()
    for label, source in (("system", spec.templates.system), ("user", spec.templates.user)):
        try:
            used |= meta.find_undeclared_variables(_ENV.parse(source))
        except TemplateSyntaxError as exc:
            raise PromptError(f"{filename} {label} template is malformed: {exc}") from exc
    declared = set(spec.variables)
    undeclared = sorted(used - declared)
    if undeclared:
        names = ", ".join(undeclared)
        known = ", ".join(spec.variables) or "(none)"
        raise PromptError(
            f"{filename}: undeclared variable(s) {names}. Declared variables: {known}."
        )
    missing = [name for name in spec.variables if name not in used]
    if missing:
        names = ", ".join(missing)
        raise PromptError(f"{filename}: missing variable(s) {names}. Declared but never used.")


def _filename_ids(path: Path) -> tuple[str, str]:
    if path.suffix != ".yaml":
        raise PromptError(f"{path.name} must be named <id>.<version>.yaml.")
    stem = path.name.removesuffix(".yaml")
    if "." not in stem:
        raise PromptError(f"{path.name} must be named <id>.<version>.yaml.")
    prompt_id, version = stem.rsplit(".", 1)
    _check_id(prompt_id)
    _check_version(version)
    return prompt_id, version


def _check_id(value: str) -> None:
    if re.fullmatch(PROMPT_ID_PATTERN, value) is None:
        raise PromptError(f"Invalid prompt id {value!r}.")


def _check_version(value: str) -> None:
    if re.fullmatch(PROMPT_VERSION_PATTERN, value) is None:
        raise PromptError(f"Invalid prompt version {value!r}.")
