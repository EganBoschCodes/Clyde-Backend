from pathlib import Path

# Repo layout: <smart-home>/Clyde (this repo) and <smart-home>/Clyde-Frontend
BACKEND_DIR = Path(__file__).resolve().parents[1]
SMART_HOME_DIR = BACKEND_DIR.parent
FRONTEND_DIR = SMART_HOME_DIR / "Clyde-Frontend"
EDITABLE_REPOS = (BACKEND_DIR, FRONTEND_DIR)
CHAT_PACKAGE_DIR = BACKEND_DIR / "clyde_chat"

HOME_DIR = Path.home()
CLAUDE_BIN = HOME_DIR / ".local" / "bin" / "claude"
DATA_DIR = HOME_DIR / ".local" / "share" / "clyde-chat"
CHILD_SETTINGS_PATH = DATA_DIR / "child-settings.json"

# Settings files the child could load (plus some it shouldn't, scanned anyway to fail closed)
USER_CLAUDE_DIR = HOME_DIR / ".claude"
GLOBAL_CLAUDE_CONFIG = HOME_DIR / ".claude.json"
MANAGED_SETTINGS_DIR = Path("/etc/claude-code")
SETTINGS_FILES_TO_SCAN = (
    USER_CLAUDE_DIR / "settings.json",
    USER_CLAUDE_DIR / "settings.local.json",
    USER_CLAUDE_DIR / "remote-settings.json",
    MANAGED_SETTINGS_DIR / "managed-settings.json",
    SMART_HOME_DIR / ".claude" / "settings.json",
    SMART_HOME_DIR / ".claude" / "settings.local.json",
    BACKEND_DIR / ".claude" / "settings.json",
    BACKEND_DIR / ".claude" / "settings.local.json",
    FRONTEND_DIR / ".claude" / "settings.json",
    FRONTEND_DIR / ".claude" / "settings.local.json",
    CHILD_SETTINGS_PATH,
)

TOKEN_ENV_VAR = "CLAUDE_CODE_OAUTH_TOKEN"
# The interactive `claude` login (claude.ai subscription OAuth). Only metadata is ever read from it.
CREDENTIALS_PATH = USER_CLAUDE_DIR / ".credentials.json"
KEEPALIVE_STATUS_PATH = DATA_DIR / "keepalive.json"
AUTH_CACHE_SECONDS = 30
LOGIN_EXPIRY_WARNING_DAYS = 5
KEEPALIVE_DOCTOR_TIMEOUT_SECONDS = 120
KEEPALIVE_PING_TIMEOUT_SECONDS = 180
KEEPALIVE_PING_MODEL = "haiku"

MAX_RUNTIME_SECONDS = 45 * 60
KILL_GRACE_SECONDS = 5
AUTH_STATUS_TIMEOUT_SECONDS = 30
PING_INTERVAL_SECONDS = 15
STREAM_LINE_LIMIT = 32 * 1024 * 1024
STDERR_TAIL_LINES = 40

TITLE_MAX_CHARS = 60
SUMMARY_MAX_CHARS = 500
MESSAGE_MAX_CHARS = 20_000
