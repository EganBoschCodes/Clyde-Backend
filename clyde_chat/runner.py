import asyncio
import os
from collections import deque
from pathlib import Path

from pydantic import BaseModel, ConfigDict

import clyde_chat.cli as cli
import clyde_chat.guard as guard
import clyde_chat.utils as utils
from clyde_chat.auth_cache import AuthCache, AuthState
from clyde_chat.config import KILL_GRACE_SECONDS, MAX_RUNTIME_SECONDS, SMART_HOME_DIR, STDERR_TAIL_LINES, STREAM_LINE_LIMIT
from clyde_chat.errors import BusyError, NotLoggedInError, SessionNotFoundError
from clyde_chat.models import EventData, PendingEvent, SessionMeta, SessionStatus
from clyde_chat.store import SessionStore
from clyde_chat.translate import InitEvent, ResultEvent, StreamEnvelope, translate

SHUTDOWN_WAIT_SECONDS = 10


class LaunchPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    env: dict[str, str]
    settings_path: Path


class ActiveRun:
    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.process: asyncio.subprocess.Process | None = None
        self.task: asyncio.Task[None] | None = None
        self.cancel_requested = False
        self.shutting_down = False
        self.auth_ok = False
        self.violation = False
        self.timed_out = False
        self.result_seen = False
        self.result_is_error = False


class ChatRunner:
    def __init__(self, store: SessionStore) -> None:
        self.store = store
        self.active: ActiveRun | None = None
        self.auth = AuthCache()

    async def auth_state(self) -> AuthState:
        return await self.auth.get(os.environ)

    def busy(self) -> bool:
        return self.active is not None

    def check_ready(self) -> utils.Result[None]:
        # Cheap layer-1 check here; preflight runs the full auth check before anything is spawned.
        _, error = guard.find_login(os.environ)
        if error:
            return utils.err(error)
        if self.busy():
            return utils.err(BusyError("a chat session is already running"))
        return utils.ok(None)

    # Public entry points (called from routes)

    def start_session(self, message: str) -> utils.Result[SessionMeta]:
        _, error = self.check_ready()
        if error:
            return utils.err(error)
        meta, error = self.store.create(message)
        if error:
            return utils.err(error)
        self.launch(meta.id, message, None)
        return utils.ok(meta)

    def continue_session(self, session_id: str, message: str) -> utils.Result[None]:
        meta = self.store.get(session_id)
        if meta is None:
            return utils.err(SessionNotFoundError(f"unknown session {session_id}"))
        _, error = self.check_ready()
        if error:
            return utils.err(error)
        self.launch(session_id, message, meta.claude_session_id)
        return utils.ok(None)

    async def cancel(self, session_id: str) -> utils.Result[bool]:
        if self.store.get(session_id) is None:
            return utils.err(SessionNotFoundError(f"unknown session {session_id}"))
        run = self.active
        if run is None or run.session_id != session_id:
            return utils.ok(False)
        run.cancel_requested = True
        if run.process is not None:
            await utils.terminate_group(run.process, KILL_GRACE_SECONDS)
        return utils.ok(True)

    async def shutdown(self) -> None:
        run = self.active
        if run is None:
            return
        run.shutting_down = True
        if run.process is not None:
            await utils.terminate_group(run.process, KILL_GRACE_SECONDS)
        if run.task is not None:
            await asyncio.wait({run.task}, timeout=SHUTDOWN_WAIT_SECONDS)

    # Run lifecycle

    def emit(self, session_id: str, event_type: str, data: EventData) -> None:
        _, error = self.store.append(session_id, PendingEvent(type=event_type, data=data))
        if error:
            print(f"[clyde-chat] failed to persist {event_type} for {session_id}: {error}")

    def launch(self, session_id: str, message: str, resume_id: str | None) -> None:
        # Claimed synchronously so two requests can't both pass check_ready().
        run = ActiveRun(session_id)
        self.active = run
        self.emit(session_id, "user_message", {"text": message})
        self.store.set_status(session_id, "running")
        run.task = asyncio.create_task(self.run(run, message, resume_id))

    async def run(self, run: ActiveRun, message: str, resume_id: str | None) -> None:
        status: SessionStatus = "error"
        try:
            status = await self.execute(run, message, resume_id)
        except Exception as e:
            self.emit(run.session_id, "error", {"message": f"Chat runner crashed: {e!r}"})
        finally:
            if run.process is not None:
                await utils.terminate_group(run.process, KILL_GRACE_SECONDS)
            self.active = None
            if run.shutting_down:
                status = "interrupted"
            self.store.set_status(run.session_id, status)

    async def preflight(self) -> utils.Result[LaunchPlan]:
        # Write the generated settings first so the auth check's settings scan covers them too.
        settings_path, error = cli.write_child_settings()
        if error:
            return utils.err(error, "Failed to build child settings")
        report, error = await self.auth.check(os.environ)
        if error:
            return utils.err(error)
        return utils.ok(LaunchPlan(env=report.child.env, settings_path=settings_path))

    async def execute(self, run: ActiveRun, message: str, resume_id: str | None) -> SessionStatus:
        plan, error = await self.preflight()
        if error:
            label = "not logged in" if isinstance(error, NotLoggedInError) else "Billing guard refused to start"
            self.emit(run.session_id, "error", {"message": f"{label}: {error}"})
            return "error"
        if run.cancel_requested:
            return "cancelled"

        argv = cli.build_command(plan.settings_path, resume_id)
        process, error = await utils.spawn(argv, SMART_HOME_DIR, plan.env, message, STREAM_LINE_LIMIT)
        if error:
            self.emit(run.session_id, "error", {"message": str(error)})
            return "error"
        run.process = process

        stderr_tail: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
        stderr_task = asyncio.create_task(utils.drain_lines(process.stderr, stderr_tail)) if process.stderr else None
        await self.consume(run, process)
        returncode = await process.wait()
        if stderr_task is not None:
            await stderr_task
        return self.final_status(run, returncode, stderr_tail)

    async def consume(self, run: ActiveRun, process: asyncio.subprocess.Process) -> None:
        if process.stdout is None:
            return
        try:
            async with asyncio.timeout(MAX_RUNTIME_SECONDS):
                while line := await process.stdout.readline():
                    self.handle_line(run, line)
                    if run.violation:
                        await utils.terminate_group(process, KILL_GRACE_SECONDS)
                        return
        except TimeoutError:
            run.timed_out = True
            await utils.terminate_group(process, KILL_GRACE_SECONDS)

    def final_status(self, run: ActiveRun, returncode: int, stderr_tail: deque[str]) -> SessionStatus:
        if run.cancel_requested:
            return "cancelled"
        if run.shutting_down:
            return "interrupted"
        if run.violation:
            return "error"
        if run.timed_out:
            self.emit(run.session_id, "error", {"message": f"Session exceeded {MAX_RUNTIME_SECONDS // 60} minutes and was killed."})
            return "error"
        if returncode < 0 and not run.result_seen:
            # Killed by a signal we didn't send, e.g. systemd stopping clyde-chat's whole cgroup.
            self.emit(run.session_id, "error", {"message": f"claude was terminated by signal {-returncode} (the chat runner may be restarting)."})
            return "interrupted"
        if not run.result_seen:
            detail = " | ".join(stderr_tail) or "no output"
            self.emit(run.session_id, "error", {"message": f"claude exited with code {returncode} without a result: {detail[-1000:]}"})
            return "error"
        return "error" if run.result_is_error else "done"

    # stream-json handling

    def handle_line(self, run: ActiveRun, line: bytes) -> None:
        raw, error = utils.parse_json(line.decode("utf-8", "replace"))
        if error:
            return
        envelope, error = utils.safe_validate(StreamEnvelope, raw)
        if error:
            return

        if not run.auth_ok:
            self.handle_pre_auth(run, envelope, raw)
            return

        if envelope.type == "result" and envelope.parent_tool_use_id is None:
            result, error = utils.safe_validate(ResultEvent, raw)
            run.result_seen = True
            run.result_is_error = True if error else result.is_error

        for pending in translate(envelope, raw):
            self.emit(run.session_id, pending.type, pending.data)

    def handle_pre_auth(self, run: ActiveRun, envelope: StreamEnvelope, raw: object) -> None:
        if envelope.type == "system" and envelope.subtype == "init":
            self.handle_init(run, raw)
            return
        if envelope.type in guard.PRE_INIT_OUTPUT_TYPES:
            run.violation = True
            self.emit(run.session_id, "error", {"message": "Billing guard: claude produced output before its init event; session killed."})

    def handle_init(self, run: ActiveRun, raw: object) -> None:
        init, error = utils.safe_validate(InitEvent, raw)
        source = None if error else init.apiKeySource
        ok = guard.is_subscription_source(source)
        self.emit(run.session_id, "auth", {"api_key_source": source if source is not None else "missing", "ok": ok})

        if not ok:
            run.violation = True
            self.emit(run.session_id, "error", {"message": f"Billing guard: apiKeySource={source!r} is not subscription auth; session killed."})
            return

        run.auth_ok = True
        self.store.update(run.session_id, {"claude_session_id": init.session_id})
