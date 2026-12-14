#!/usr/bin/env python3
"""Owned TermuxBoot supervision. Staged configuration is disabled by default."""
import argparse
from dataclasses import dataclass
from enum import Enum
import fcntl
import json
import os
from pathlib import Path
import selectors
import signal
import socket
import stat
import subprocess
import sys
import threading
import time


class Activation(str, Enum):
    DISABLED = "disabled"
    ENABLED = "enabled"


class Phase(str, Enum):
    STARTING = "starting"
    WAITING_ADB = "waiting_adb"
    RUNNING = "running"
    BACKOFF = "backoff"
    STOPPING = "stopping"


class ServiceError(RuntimeError):
    pass


STOP_MARKER = "operator-stop.json"


# Match only the existing Guard's exact background RUN_COMMAND. An ordinary
# shell caller keeps the original short, detached ensure contract.
TERMUX_ENROLLED_CONFIG = Path(
    "/data/data/com.termux/files/home/onn-policy-20261110/controller/supervision/service.json")
TERMUX_APP_CMDLINE = b"com.termux"


def is_termux_managed_task():
    """The enrolled Termux app itself must be this task's same-UID parent."""
    pid = os.getppid()
    if pid <= 1:
        return False
    proc = Path("/proc") / str(pid)
    try:
        if proc.stat().st_uid != os.getuid():
            return False
        with (proc / "cmdline").open("rb") as stream:
            parent = stream.read(64).partition(b"\x00")
        # Do not promote an orphan or a caller after its parent has changed.
        return parent[:2] == (TERMUX_APP_CMDLINE, b"\x00") and os.getppid() == pid
    except OSError:
        return False


def mono():
    return time.monotonic()


def backoff(failures):
    return min(60, 5 * 2 ** min(max(0, failures - 1), 4))


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ServiceError("private_state_directory_required")


def private_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ServiceError("private_file_required")


def operator_stopped(directory):
    """An intentional stop is durable; a liveness check cannot undo it."""
    path = directory / STOP_MARKER
    if not path.exists():
        return False
    private_file(path)
    return True


def record_operator_stop(directory):
    private_directory(directory)
    path = directory / STOP_MARKER
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump({"schema": 1, "reason": "operator_stop"}, stream)
        stream.flush()
        os.fsync(stream.fileno())


@dataclass(frozen=True)
class Config:
    activation: Activation
    python: str
    entry: str
    adb: str
    serial: str
    native: str
    controller_state: str
    token_file: str
    supervisor_state: str
    recovery_mode: str
    media_source: str
    voice_power_gate: bool = False

    def command(self):
        return [self.python, "-u", self.entry, "--adb", self.adb, "--serial", self.serial,
                "--state-dir", self.controller_state, "--token-file", self.token_file,
                "run", "--native-path", self.native, "--recovery-mode", self.recovery_mode,
                "--media-source", self.media_source] + (["--voice-power-gate"] if self.voice_power_gate else [])


def load_config(path):
    private_file(path)
    if path.stat().st_size > 8192:
        raise ServiceError("config_too_large")
    value = json.loads(path.read_text())
    if not isinstance(value, dict) or type(value.get("schema")) is not int or value["schema"] != 1:
        raise ServiceError("config_schema_invalid")
    keys = ("python", "entry", "adb", "serial", "native", "controller_state",
            "token_file", "supervisor_state", "recovery_mode", "media_source")
    for key in keys:
        item = value.get(key)
        if not isinstance(item, str) or not item or len(item) > 512 or any(ord(c) < 32 for c in item):
            raise ServiceError("config_field_invalid")
        if key not in ("serial", "recovery_mode", "media_source") and not Path(item).is_absolute():
            raise ServiceError("absolute_paths_required")
    if value["recovery_mode"] not in ("observe", "enabled") or value["media_source"] not in ("auto", "dial", "cdp"):
        raise ServiceError("config_mode_invalid")
    if type(value.get("voice_power_gate", False)) is not bool:
        raise ServiceError("config_voice_gate_invalid")
    return Config(Activation(value.get("activation")), *(value[k] for k in keys),
                  voice_power_gate=value.get("voice_power_gate", False))


class BoundedLog:
    """Two three-file journals; routine heartbeats cannot evict event evidence."""
    LIMIT = 65_536
    KEYS = frozenset(("event", "wall_ms", "reason", "result", "phase", "state_source",
                      "recovery_mode", "source", "exit_code", "delay_seconds", "child_pid",
                      "uptime_seconds", "bytes"))
    KEYS = KEYS | frozenset(("operation", "failure_type", "output_status"))
    KEYS = KEYS | frozenset(("session_id", "run_id", "topology_generation"))

    def __init__(self, directory):
        self.directory = directory
        self.path = directory / "service.jsonl"
        self.event_path = directory / "events.jsonl"

    def write(self, value):
        safe = {key: item[:160] if isinstance(item, str) else item for key, item in value.items()
                if key in self.KEYS and type(item) in (str, int, float)}
        safe.setdefault("wall_ms", time.time_ns() // 1_000_000)
        data = (json.dumps(safe, separators=(",", ":"), allow_nan=False) + "\n").encode()
        self._append(self.path, data)
        if safe.get("event") != "supervisor_audit":
            self._append(self.event_path, data)

    def _append(self, path, data):
        if path.exists() and path.stat().st_size + len(data) > self.LIMIT:
            oldest = path.with_name(path.name + ".2")
            oldest.unlink(missing_ok=True)
            previous = path.with_name(path.name + ".1")
            if previous.exists():
                previous.replace(oldest)
            path.replace(previous)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "ab") as stream:
            stream.write(data)

    def child_line(self, data):
        try:
            value = json.loads(data)
            if not isinstance(value, dict):
                raise ValueError("not_object")
            self.write(value)
        except (ValueError, UnicodeError):
            self.write({"event": "controller_output_omitted", "bytes": len(data)})


class OwnedChild:
    def __init__(self, command):
        self.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, start_new_session=True, bufsize=0)
        self.started_at = mono()

    def stop(self, grace=8):
        process = self.process
        if process.poll() is None:
            process.terminate()  # Exact child handle; controller releases its helper.
            try:
                process.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                # This process group was created by this Popen, never discovered
                # by name, adopted, or read from a stale PID file.
                if process.poll() is None and os.getpgid(process.pid) == process.pid:
                    os.killpg(process.pid, signal.SIGKILL)
                elif process.poll() is None:
                    process.kill()
                process.wait(timeout=2)
        else:
            process.wait()
        process.stdout.close()


class Supervisor:
    def __init__(self, config, config_path):
        self.config, self.config_path = config, config_path
        self.phase = Phase.STARTING
        self.stop_requested = threading.Event()
        self.child = None
        self.failures = 0
        self.next_start = 0.0
        self.last_exit = None
        self.started_count = 0
        self.buffer = b""
        self.selector = selectors.DefaultSelector()

    def status(self):
        return {"schema": 1, "phase": Phase.STOPPING.value if self.stop_requested.is_set() else self.phase.value,
                "child_pid": self.child.process.pid if self.child else None,
                "starts": self.started_count, "last_exit_code": self.last_exit,
                "restart_in_seconds": round(max(0, self.next_start - mono()), 1)}

    def _snapshot(self, directory):
        temporary = directory / "status.json.tmp"
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "w") as stream:
            json.dump({**self.status(), "state_source":"cache", "sample_wall_ms":time.time_ns() // 1_000_000}, stream)
        temporary.replace(directory / "status.json")

    def _adb_ready(self):
        try:
            result = subprocess.run([self.config.adb, "-s", self.config.serial, "get-state"],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=4)
            return result.returncode == 0 and result.stdout.strip() == b"device"
        except (OSError, subprocess.TimeoutExpired):
            return False

    def _wait_to_restart(self, log):
        if self.stop_requested.is_set():
            return
        self.failures += 1
        delay = backoff(self.failures)
        self.next_start = mono() + delay
        self.phase = Phase.BACKOFF
        log.write({"event": "restart_backoff", "delay_seconds": delay})

    def _control(self, listener):
        connection, _ = listener.accept()
        try:
            connection.settimeout(1)
            command = connection.recv(128).decode("ascii").strip()
            if command == "stop":
                record_operator_stop(Path(self.config.supervisor_state))
                self.stop_requested.set()
                self.phase = Phase.STOPPING
            elif command != "status":
                raise ServiceError("unknown_control_command")
            connection.sendall((json.dumps(self.status()) + "\n").encode())
        finally:
            connection.close()

    def _output(self, stream, log):
        data = os.read(stream.fileno(), 4096)
        if not data:
            self.selector.unregister(stream)
            return
        self.buffer += data
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            log.child_line(line) if len(line) <= 4096 else log.write({"event":"controller_output_omitted", "bytes":len(line)})
        if len(self.buffer) > 8192:
            log.write({"event":"controller_output_omitted", "bytes":len(self.buffer)})
            self.buffer = b""

    def run(self):
        if self.config.activation != Activation.ENABLED:
            print(json.dumps({"schema":1, "result":"disabled"}))
            return
        private_file(Path(self.config.token_file))  # Stat only; never copy or log token.
        directory = Path(self.config.supervisor_state)
        private_directory(directory)
        if operator_stopped(directory):
            print(json.dumps({"schema": 1, "result": "operator_stopped"}))
            return
        lock = os.open(directory / "supervisor.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        listener = None
        path = directory / "supervisor.sock"
        previous_handlers = {}
        try:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ServiceError("supervisor_already_running") from exc
            if path.exists():
                info = path.lstat()
                if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
                    raise ServiceError("unsafe_control_path")
                path.unlink()
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(str(path)); path.chmod(0o600)
            listener.listen(4); listener.setblocking(False)
            self.selector.register(listener, selectors.EVENT_READ, "control")
            for number in (signal.SIGINT, signal.SIGTERM):
                previous_handlers[number] = signal.signal(number, lambda *_: self.stop_requested.set())
            log = BoundedLog(directory)
            log.write({"event":"supervisor_started"})
            last_config = last_audit = 0.0
            while not self.stop_requested.is_set():
                now = mono()
                if now - last_config >= 5:
                    if operator_stopped(directory) or load_config(self.config_path) != self.config:
                        self.stop_requested.set()
                        self.phase = Phase.STOPPING  # Disable/edit requires clean restart.
                        break
                    last_config = now
                if self.child and self.child.process.poll() is not None:
                    self.last_exit = self.child.process.returncode
                    uptime = now - self.child.started_at
                    log.write({"event":"controller_exited", "exit_code":self.last_exit, "uptime_seconds":round(uptime, 1)})
                    try:
                        self.selector.unregister(self.child.process.stdout)
                    except KeyError:
                        pass
                    self.child.stop(); self.child = None; self.buffer = b""
                    if uptime >= 120:
                        self.failures = 0
                    self._wait_to_restart(log)
                if self.child is None and now >= self.next_start:
                    self.phase = Phase.WAITING_ADB
                    ready = self._adb_ready()
                    # A remote stop can create the durable marker while the
                    # bounded readiness call holds this loop away from IPC.
                    if self.stop_requested.is_set() or operator_stopped(directory):
                        self.stop_requested.set()
                        break
                    if ready:
                        try:
                            self.child = OwnedChild(self.config.command())
                            if self.stop_requested.is_set() or operator_stopped(directory):
                                self.stop_requested.set()
                                self.child.stop(); self.child = None
                                break
                            os.set_blocking(self.child.process.stdout.fileno(), False)
                            self.selector.register(self.child.process.stdout, selectors.EVENT_READ, "child")
                            self.started_count += 1; self.phase = Phase.RUNNING
                            log.write({"event":"controller_started", "child_pid":self.child.process.pid})
                        except OSError:
                            log.write({"event":"controller_spawn_failed"})
                            self._wait_to_restart(log)
                    else:
                        log.write({"event":"adb_unavailable"})
                        self._wait_to_restart(log)
                if now - last_audit >= 60:
                    self._snapshot(directory)
                    log.write({"event":"supervisor_audit", "phase":self.phase.value})
                    last_audit = now
                for key, _ in self.selector.select(0.5):
                    try:
                        self._control(listener) if key.data == "control" else self._output(key.fileobj, log)
                    except (OSError, UnicodeError, ServiceError):
                        log.write({"event":"control_or_output_rejected"})
        finally:
            self.stop_requested.set()
            self.phase = Phase.STOPPING
            if self.child:
                self.child.stop(); self.child = None
            if listener:
                self._snapshot(directory)
                BoundedLog(directory).write({"event":"supervisor_stopped"})
                listener.close(); path.unlink(missing_ok=True)
            self.selector.close()
            for number, previous in previous_handlers.items():
                signal.signal(number, previous)
            os.close(lock)


def query_control(config, command, timeout=2):
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connection.settimeout(timeout)
        connection.connect(str(Path(config.supervisor_state) / "supervisor.sock"))
        connection.sendall((command + "\n").encode())
        response = json.loads(connection.recv(4096).decode().strip())
        if not isinstance(response, dict) or response.get("schema") != 1:
            raise ServiceError("invalid_supervisor_response")
        return response
    finally:
        connection.close()


def recover_local_offline_transport(config, directory):
    """Recover only the enrolled local, sole, already-offline ADB transport.

    The Android keeper calls ensure once per minute. A running controller
    can otherwise remain unable to attach its native observer indefinitely.
    Never reset the server, touch an online/unauthorized transport, or launch
    a session. The ensure ownership lock serializes these attempts.
    """
    if config.serial != "emulator-5554" or operator_stopped(directory):
        return False
    def adb(*args):
        return subprocess.run([config.adb, *args], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=4)
    try:
        devices = adb("devices")
        if devices.returncode != 0:
            return False
        rows = [line.split() for line in devices.stdout.splitlines()
                if line.strip()]
        if rows != [[b"List", b"of", b"devices", b"attached"],
                    [b"emulator-5554", b"offline"]]:
            return False
        state = adb("-s", config.serial, "get-state")
        if state.stdout.strip() != b"offline" and b"device offline" not in state.stderr:
            return False
        if operator_stopped(directory):
            return False
        result = adb("reconnect", "offline")
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def supervisor_argv(config, config_path):
    return [config.python, "-u", str(Path(__file__).resolve()),
            "--config", str(config_path.resolve()), "run"]


def ensure(config, config_path, *, explicit_start=False, termux_managed=False):
    """Restart missing supervision only; never launch or override a TV session.

    Safe for a separate Android liveness trigger or the boot hook. A live but
    unresponsive owner is reported, never killed or adopted from a cached PID.
    A directly managed Termux task must remain alive, not fork and exit.
    """
    if config.activation != Activation.ENABLED:
        return {"schema": 1, "result": "disabled"}
    private_file(Path(config.token_file))
    directory = Path(config.supervisor_state)
    private_directory(directory)
    lock = os.open(directory / "ensure.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"schema": 1, "result": "start_in_progress"}
        if explicit_start:
            if operator_stopped(directory):
                (directory / STOP_MARKER).unlink()
        elif operator_stopped(directory):
            return {"schema": 1, "result": "operator_stopped"}
        recover_local_offline_transport(config, directory)
        try:
            status = query_control(config, "status", timeout=0.5)
            return {"schema": 1, "result": "already_running", "status": status}
        except (OSError, ValueError, ServiceError):
            pass
        # Stale sockets/status files do not prove liveness or establish process
        # ownership. An existing owner may be starting or responding slowly.
        owner_lock = os.open(directory / "supervisor.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(owner_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"schema": 1, "result": "owner_unresponsive"}
        finally:
            os.close(owner_lock)
        if operator_stopped(directory):
            return {"schema": 1, "result": "operator_stopped"}
        if termux_managed and not explicit_start:
            # Release ensure.lock before entering run(). Its own exclusive
            # supervisor.lock still decides which request owns the controller.
            return {"schema": 1, "result": "run_managed"}
        child = subprocess.Popen(
            supervisor_argv(config, config_path),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, close_fds=True)
        deadline = mono() + 6
        while mono() < deadline:
            if child.poll() is not None:
                # A concurrent explicit run may have won the supervisor lock.
                try:
                    status = query_control(config, "status", timeout=0.5)
                    return {"schema": 1, "result": "already_running", "status": status}
                except (OSError, ValueError, ServiceError):
                    return {"schema": 1, "result": "start_failed", "exit_code": child.returncode}
            try:
                status = query_control(config, "status", timeout=0.5)
                return {"schema": 1, "result": "started", "status": status}
            except (OSError, ValueError, ServiceError):
                time.sleep(0.05)
        # The owned process may still be waiting on a bounded ADB readiness call.
        # Do not kill it or spawn another copy because a response was delayed.
        return {"schema": 1, "result": "start_pending"}
    finally:
        os.close(lock)


def control(config, command):
    if command == "stop":
        record_operator_stop(Path(config.supervisor_state))
        try:
            return query_control(config, command)
        except OSError:
            # The run loop also checks this durable marker. A keeper cannot
            # resurrect a deliberately stopped owner, including after a crash.
            return {"schema": 1, "result": "stop_requested"}
    return query_control(config, command)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("command", choices=("run", "ensure", "start", "status", "stop", "validate"))
    args = parser.parse_args()
    config = load_config(args.config)
    if args.command == "validate":
        print(json.dumps({"schema":1, "result":"valid", "activation":config.activation.value}))
    elif args.command == "run":
        Supervisor(config, args.config).run()
    elif args.command in ("ensure", "start"):
        manual_start = args.command == "start"
        in_termux_task = (not manual_start and args.config == TERMUX_ENROLLED_CONFIG
                          and is_termux_managed_task())
        result = ensure(config, args.config, explicit_start=manual_start,
                        termux_managed=in_termux_task)
        if result["result"] == "run_managed":
            # Keep the Termux-tracked PID but also keep the canonical run
            # argv used by the device's stable process ownership verifier.
            os.execv(config.python, supervisor_argv(config, args.config))
        else:
            print(json.dumps(result))
            if result["result"] in ("start_failed", "owner_unresponsive"):
                sys.exit(1)
    else:
        print(json.dumps(control(config, args.command)))


if __name__ == "__main__":
    try:
        main()
    except (ServiceError, OSError, ValueError) as exc:
        print(json.dumps({"schema":1, "error":str(exc) if isinstance(exc, ServiceError) else type(exc).__name__}))
        sys.exit(1)

