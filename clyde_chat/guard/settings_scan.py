from pathlib import Path

import clyde_chat.utils as utils
from clyde_chat.config import GLOBAL_CLAUDE_CONFIG, MANAGED_SETTINGS_DIR, SETTINGS_FILES_TO_SCAN
from clyde_chat.errors import BillingGuardError

from .forbidden import FORBIDDEN_GLOBAL_CONFIG_KEYS, FORBIDDEN_SETTINGS_KEYS, is_forbidden_env_key


def load_object(path: Path) -> utils.Result[dict[str, object]]:
    raw, error = utils.read_text(path)
    if error:
        return utils.err(BillingGuardError(str(error)))
    data, error = utils.parse_json(raw)
    if error:
        return utils.err(BillingGuardError(f"{path} is not valid JSON ({error}); refusing to guess what it configures"))
    if not isinstance(data, dict):
        return utils.err(BillingGuardError(f"{path} is not a JSON object"))
    return utils.ok({str(key): value for key, value in data.items()})


def find_violations(path: Path, settings: dict[str, object]) -> list[str]:
    problems = [f"{path} sets {key}" for key in FORBIDDEN_SETTINGS_KEYS if key in settings]
    env = settings.get("env")
    if isinstance(env, dict):
        problems.extend(f"{path} env sets {key}" for key in env if is_forbidden_env_key(str(key)))
    return problems


def settings_paths() -> list[Path]:
    managed_drop_ins = sorted((MANAGED_SETTINGS_DIR / "managed-settings.d").glob("*.json"))
    return [*SETTINGS_FILES_TO_SCAN, *managed_drop_ins]


def scan_settings() -> utils.Result[None]:
    problems: list[str] = []
    for path in settings_paths():
        if not path.exists():
            continue
        settings, error = load_object(path)
        if error:
            return utils.err(error)
        problems.extend(find_violations(path, settings))

    if GLOBAL_CLAUDE_CONFIG.exists():
        config, error = load_object(GLOBAL_CLAUDE_CONFIG)
        if error:
            return utils.err(error)
        problems.extend(f"{GLOBAL_CLAUDE_CONFIG} has {key}" for key in FORBIDDEN_GLOBAL_CONFIG_KEYS if key in config)

    if problems:
        return utils.err(BillingGuardError("API-key billing configuration found: " + "; ".join(problems)))
    return utils.ok(None)
