import shlex
from pathlib import Path

from pydantic import BaseModel, ConfigDict

import clyde_chat.utils as utils
from clyde_chat.config import CHILD_SETTINGS_PATH, EDITABLE_REPOS


class HookSpec(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str = "command"
    command: str | None = None


class HookGroup(BaseModel):
    model_config = ConfigDict(extra="allow")

    matcher: str | None = None
    hooks: list[HookSpec] = []


class RepoSettings(BaseModel):
    enabledPlugins: dict[str, bool] = {}
    hooks: dict[str, list[HookGroup]] = {}


class ChildSettings(BaseModel):
    enabledPlugins: dict[str, bool]
    hooks: dict[str, list[HookGroup]]


PROJECT_DIR_TOKENS = ("${CLAUDE_PROJECT_DIR}", "$CLAUDE_PROJECT_DIR")


def pin_command(command: str, repo: Path) -> str:
    # The session cwd is the parent folder, so point each repo's hooks back at their own repo.
    pinned = command
    for token in PROJECT_DIR_TOKENS:
        pinned = pinned.replace(token, str(repo))
    return f"CLAUDE_PROJECT_DIR={shlex.quote(str(repo))} {pinned}"


def pin_hook(hook: HookSpec, repo: Path) -> HookSpec:
    if hook.command is None:
        return hook
    return hook.model_copy(update={"command": pin_command(hook.command, repo)})


def pin_group(group: HookGroup, repo: Path) -> HookGroup:
    return group.model_copy(update={"hooks": [pin_hook(hook, repo) for hook in group.hooks]})


def load_repo_settings(repo: Path) -> utils.Result[RepoSettings]:
    path = repo / ".claude" / "settings.json"
    if not path.exists():
        return utils.ok(RepoSettings())
    raw, error = utils.read_text(path)
    if error:
        return utils.err(error)
    settings, error = utils.safe_validate_json(RepoSettings, raw)
    if error:
        return utils.err(error, f"Invalid {path}")
    return utils.ok(settings)


def write_child_settings() -> utils.Result[Path]:
    plugins: dict[str, bool] = {}
    hooks: dict[str, list[HookGroup]] = {}

    for repo in EDITABLE_REPOS:
        settings, error = load_repo_settings(repo)
        if error:
            return utils.err(error)
        plugins.update(settings.enabledPlugins)
        for event, groups in settings.hooks.items():
            hooks.setdefault(event, []).extend(pin_group(group, repo) for group in groups)

    child = ChildSettings(enabledPlugins=plugins, hooks=hooks)
    _, error = utils.ensure_dir(CHILD_SETTINGS_PATH.parent)
    if error:
        return utils.err(error)
    _, error = utils.write_text_atomic(CHILD_SETTINGS_PATH, child.model_dump_json(indent=2, exclude_none=True))
    if error:
        return utils.err(error)
    return utils.ok(CHILD_SETTINGS_PATH)
