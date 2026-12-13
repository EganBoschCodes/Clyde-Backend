import clyde_chat.utils as utils
from clyde_chat.config import CLAUDE_BIN, DATA_DIR, KEEPALIVE_DOCTOR_TIMEOUT_SECONDS


# `claude doctor` loads the account's remote settings and org policy, refreshing an expired access token
# on the way. Verified empirically on 2.1.346: no model call, and expiresAt moved forward by 8h.
async def run_doctor(env: dict[str, str]) -> utils.Result[None]:
    output, error = await utils.run_command([str(CLAUDE_BIN), "doctor"], DATA_DIR, env, KEEPALIVE_DOCTOR_TIMEOUT_SECONDS)
    if error:
        return utils.err(error, "`claude doctor` failed to run")
    if output.returncode != 0:
        tail = (output.stdout + output.stderr).strip()[-500:]
        return utils.err(RuntimeError(f"`claude doctor` exited {output.returncode}: {tail}"))
    return utils.ok(None)
