"""Finite, reversible Assistant package gate for the protected TV session.

The Android TV paired-remote service is deliberately outside this gate. This
blocks the verified Katniss direct HDMI standby path; other Cast/cloud paths
still require separate end-to-end acceptance.
"""
import asyncio
import json
import os
from pathlib import Path
import re
import stat
import time

PACKAGE = "com.google.android.katniss"
USER = "0"


class VoiceGateError(RuntimeError):
    pass


def package_state(text):
    # Updated system apps have a second disabled factory-image record. Its
    # state is not the installed application's state and must never win.
    active = re.search(r"(?m)^Packages:\s*$", text)
    if active is not None:
        text = text[active.end():]
        ending = re.search(r"(?m)^\S[^\n]*:\s*$", text)
        if ending is not None:
            text = text[:ending.start()]
    matches = re.findall(r"(?m)^\s*User 0:([^\n]*\binstalled=[^\n]*)", text)
    if len(matches) != 1 or not re.search(r"\binstalled=true\b", matches[0]):
        raise VoiceGateError("assistant_user_state_unavailable")
    enabled = re.findall(r"\benabled=(\d+)\b", matches[0])
    if len(enabled) != 1 or enabled[0] not in ("0", "1", "2", "3", "4"):
        raise VoiceGateError("assistant_enabled_state_unavailable")
    return int(enabled[0])


class VoicePowerGate:
    def __init__(self, directory, android):
        self.path = Path(directory) / "voice-power-gate.json"
        self.android = android
        self.lock = asyncio.Lock()
        self.record = None
        self.phase = "uninitialized"
        self.last_check = 0.0
        self._read()

    def _read(self):
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            self.phase = "idle"
            return
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_size > 1024):
            raise VoiceGateError("assistant_journal_not_private")
        record = json.loads(self.path.read_text())
        if (not isinstance(record, dict) or record.get("schema") != 1
                or record.get("package") != PACKAGE or record.get("user") != USER
                or type(record.get("enabled_before")) is not int
                or record["enabled_before"] not in (0, 1)
                or not isinstance(record.get("run_id"), str)
                or type(record.get("expires_at_ms")) is not int):
            raise VoiceGateError("assistant_journal_invalid")
        self.record = record
        self.phase = "restore_pending"

    def _write(self, record):
        temporary = self.path.with_suffix(".tmp")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as output:
            json.dump(record, output, separators=(",", ":"))
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, self.path)
        fd = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        self.record = record

    async def _state(self):
        return package_state(await self.android.shell("dumpsys", "package", PACKAGE))

    async def protect(self, run_id, expires_at_ms):
        """Called only with fresh canonical finite session and observer proof."""
        now = time.time_ns() // 1_000_000
        if (not isinstance(run_id, str) or not run_id or len(run_id) > 128
                or type(expires_at_ms) is not int
                or not now < expires_at_ms <= now + 21_600_000):
            raise VoiceGateError("assistant_session_invalid")
        async with self.lock:
            if self.record is None and self.phase == "already_disabled" and time.monotonic() - self.last_check < 30:
                return
            if self.record is not None and self.record["run_id"] != run_id:
                await self._release()
            if self.record is not None and self.record["expires_at_ms"] != expires_at_ms:
                self._write({**self.record, "expires_at_ms": expires_at_ms})
            if self.record is not None and self.phase == "protected" and time.monotonic() - self.last_check < 30:
                return
            current = await self._state()
            if self.record is None:
                if current not in (0, 1):
                    self.phase = "already_disabled"
                    self.last_check = time.monotonic()
                    return
                # Persist original state BEFORE changing it. A process death or
                # uncertain command outcome can then be reconciled on restart.
                self._write({"schema": 1, "package": PACKAGE, "user": USER,
                             "enabled_before": current, "run_id": run_id,
                             "expires_at_ms": expires_at_ms})
            if current in (0, 1):
                await self.android.shell("pm", "disable-user", "--user", USER, PACKAGE)
                current = await self._state()
            if current in (0, 1):
                raise VoiceGateError("assistant_disable_unconfirmed")
            if current != 3:
                self.phase = "external_disabled"
                return
            self.phase = "protected"
            self.last_check = time.monotonic()

    async def _release(self):
        if self.record is None:
            self.phase = "idle"
            return
        current = await self._state()
        wanted = self.record["enabled_before"]
        if current == 3:
            operation = "default-state" if wanted == 0 else "enable"
            await self.android.shell("pm", operation, "--user", USER, PACKAGE)
            if await self._state() != wanted:
                raise VoiceGateError("assistant_restore_unconfirmed")
        elif current not in (wanted, 0, 1):
            # An independently imposed disabled state must not be lifted.
            self.phase = "external_disabled"
        self.path.unlink(missing_ok=True)
        self.record = None
        self.phase = "idle"

    async def release(self):
        async with self.lock:
            await self._release()

    async def expire(self):
        """An unavailable app status cannot extend the stored finite deadline."""
        if self.record is not None and time.time_ns() // 1_000_000 >= self.record["expires_at_ms"]:
            await self.release()

