from pathlib import Path

from clyde_chat.config import CLAUDE_BIN

from .permissions import ALLOWED_TOOLS, AVAILABLE_TOOLS, DISALLOWED_TOOLS
from .prompt import SYSTEM_PROMPT


# The user's message is sent on stdin, never as an argument, so it can't be parsed as a flag.
def build_command(settings_path: Path, resume_id: str | None) -> list[str]:
    argv = [
        str(CLAUDE_BIN),
        "-p",
        "--output-format", "stream-json",
        "--verbose",
        "--permission-mode", "dontAsk",
        "--permission-prompts", "none",
        "--setting-sources", "user",
        "--settings", str(settings_path),
        "--strict-mcp-config",
        "--tools", ",".join(AVAILABLE_TOOLS),
        "--allowedTools", ",".join(ALLOWED_TOOLS),
        "--disallowedTools", ",".join(DISALLOWED_TOOLS),
        "--append-system-prompt", SYSTEM_PROMPT,
    ]
    if resume_id is not None:
        argv.extend(["--resume", resume_id])
    return argv
