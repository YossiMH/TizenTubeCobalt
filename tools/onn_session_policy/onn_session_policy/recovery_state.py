"""Private bounded recovery hold; physical guard authority remains in live policy."""
import json
import os
from pathlib import Path
import re
import secrets
import stat

from .adapters import private_directory
from .policy import RecoveryHold, RECOVERY_SUSPENSION_REASONS


MAX_RECORD_BYTES = 512
_RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


class RecoveryStateError(ValueError):
    pass


def _object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise RecoveryStateError("duplicate_recovery_state_field")
        value[key] = item
    return value


def _decode(data):
    value = json.loads(data, object_pairs_hook=_object)
    if (not isinstance(value, dict) or set(value) != {"schema", "hold"}
            or type(value["schema"]) is not int or value["schema"] != 1):
        raise RecoveryStateError("invalid_recovery_state_schema")
    hold = value["hold"]
    if hold is None:
        return None
    if not isinstance(hold, dict) or set(hold) != {"run_id", "since_wall_ms", "reason"}:
        raise RecoveryStateError("invalid_recovery_hold")
    identity, since, reason = hold["run_id"], hold["since_wall_ms"], hold["reason"]
    if (identity is not None and (not isinstance(identity, str) or not _RUN_ID.fullmatch(identity))
            or type(since) is not int or not 0 <= since <= 2**63 - 1
            or not isinstance(reason, str) or reason not in RECOVERY_SUSPENSION_REASONS):
        raise RecoveryStateError("invalid_recovery_hold")
    return RecoveryHold(identity, since, reason)


class RecoveryStateStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / "recovery-hold.json"

    def read(self):
        try:
            descriptor = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return None
        try:
            info = os.fstat(descriptor)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_size > MAX_RECORD_BYTES):
                raise RecoveryStateError("private_recovery_state_required")
            data = os.read(descriptor, MAX_RECORD_BYTES + 1)
        finally:
            os.close(descriptor)
        if len(data) > MAX_RECORD_BYTES:
            raise RecoveryStateError("recovery_state_too_large")
        return _decode(data)

    def write(self, hold):
        private_directory(self.directory)
        value = {"schema": 1, "hold": None if hold is None else {
            "run_id": hold.run_id, "since_wall_ms": hold.since_wall_ms, "reason": hold.reason}}
        data = json.dumps(value, separators=(",", ":"), allow_nan=False).encode("ascii")
        if len(data) > MAX_RECORD_BYTES or _decode(data) != hold:
            raise RecoveryStateError("invalid_recovery_state_write")
        temporary = self.directory / (".recovery-hold-" + secrets.token_hex(8))
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            directory = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            temporary.unlink(missing_ok=True)
