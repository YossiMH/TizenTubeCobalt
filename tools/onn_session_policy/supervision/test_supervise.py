import importlib.util
import json
import os
from pathlib import Path
import subprocess
import socket
import shutil
import signal
import sys
import tempfile
import time
import unittest


MODULE = Path(__file__).with_name("supervise.py")
spec = importlib.util.spec_from_file_location("onn_owned_supervision", MODULE)
service = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = service
spec.loader.exec_module(service)


def configuration(directory):
    root = Path(directory)
    return {"schema":1, "activation":"disabled", "python":sys.executable,
            "entry":"/not-installed/controller.py", "adb":"/not-installed/adb",
            "serial":"emulator-5554", "native":"/data/local/tmp/not-installed",
            "controller_state":str(root/"controller-state"), "token_file":str(root/"token"),
            "supervisor_state":str(root/"supervisor-state"), "recovery_mode":"observe", "media_source":"auto"}


class SupervisionTests(unittest.TestCase):

    def test_actual_termux_parent_is_required(self):
        from unittest.mock import patch
        from io import BytesIO
        from types import SimpleNamespace

        for uid, cmdline, parents, expected in [
            (444, b"com.termux\0", [501, 501], True),
            (445, b"com.termux\0", [501], False),
            (444, b"com.termux:other\0", [501], False),
            (444, b"com.termux", [501], False),
            (444, b"com.termux\0", [501, 1], False),
        ]:
            with self.subTest(uid=uid, cmdline=cmdline, parents=parents):
                with patch.object(service.os, "getppid", side_effect=parents), \
                     patch.object(service.os, "getuid", return_value=444, create=True), \
                     patch.object(service, "Path") as paths:
                    (paths.return_value / "501").stat.return_value = SimpleNamespace(st_uid=uid)
                    (paths.return_value / "501" / "cmdline").open.return_value = BytesIO(cmdline)
                    self.assertEqual(expected, service.is_termux_managed_task())
        with patch.object(service.os, "getppid", return_value=1):
            self.assertFalse(service.is_termux_managed_task())
        with patch.object(service.os, "getppid", return_value=501), \
             patch.object(service, "Path") as paths:
            (paths.return_value / "501").stat.side_effect = PermissionError
            self.assertFalse(service.is_termux_managed_task())

    def test_ingress_holds_the_original_termux_task_only(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        base = [str(MODULE), "--config", str(service.TERMUX_ENROLLED_CONFIG)]
        cfg = SimpleNamespace(python=sys.executable)
        for command, path, parent, result, run_managed, is_start in [
            ("ensure", base[2], True, "run_managed", True, False),
            ("ensure", base[2], True, "operator_stopped", False, False),
            ("ensure", base[2], False, "started", False, False),
            ("ensure", "/isolated/config.json", True, "started", False, False),
            ("start", base[2], True, "started", False, True),
        ]:
            with self.subTest(command=command, path=path, parent=parent, result=result), \
                 patch.object(service.sys, "argv", [base[0], "--config", path, command]), \
                 patch.object(service, "load_config", return_value=cfg), \
                 patch.object(service, "is_termux_managed_task", return_value=parent), \
                 patch.object(service, "ensure", return_value={"result":result}) as ensure, \
                 patch.object(service.os, "execv") as enter, \
                 patch("builtins.print") as printed:
                service.main()
                mode = command == "ensure" and path == base[2] and parent
                ensure.assert_called_once_with(cfg, Path(path),
                    explicit_start=is_start, termux_managed=mode)
                if run_managed:
                    enter.assert_called_once_with(sys.executable,
                        [sys.executable, "-u", str(MODULE.resolve()), "--config",
                         str(Path(path).resolve()), "run"])
                    printed.assert_not_called()
                else:
                    enter.assert_not_called()

    def test_managed_request_uses_existing_ownership_and_does_not_fork(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        cfg = SimpleNamespace(activation=service.Activation.ENABLED, token_file="/fixture/token",
                              supervisor_state="/fixture/supervision")
        for case, result in [
            ("fresh", "run_managed"), ("existing", "already_running"),
            ("unresponsive", "owner_unresponsive"), ("operator_stop", "operator_stopped"),
            ("locked", "start_in_progress"),
        ]:
            with self.subTest(case=case), \
                 patch.object(service, "private_file"), \
                 patch.object(service, "private_directory"), \
                 patch.object(service, "operator_stopped", return_value=case == "operator_stop"), \
                 patch.object(service, "recover_local_offline_transport"), \
                 patch.object(service, "query_control") as query, \
                 patch.object(service.os, "O_NOFOLLOW", 0, create=True), \
                 patch.object(service.os, "open", side_effect=[7, 8]), \
                 patch.object(service.os, "close"), \
                 patch.object(service.fcntl, "flock") as flock, \
                 patch.object(service.subprocess, "Popen") as fork:
                if case != "existing":
                    query.side_effect = FileNotFoundError
                if case == "unresponsive":
                    flock.side_effect = [None, BlockingIOError()]
                if case == "locked":
                    flock.side_effect = BlockingIOError
                self.assertEqual(result, service.ensure(cfg, Path("/fixture/config"),
                    termux_managed=True)["result"])
                fork.assert_not_called()


    def test_operator_stop_during_readiness_never_spawns_controller(self):
        from unittest.mock import patch
        self.require_unix_socket()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            value = configuration(directory)
            token = root / "token"
            token.write_text("test-only"); token.chmod(0o600)
            value["activation"] = "enabled"
            path = root / "config.json"
            path.write_text(json.dumps(value)); path.chmod(0o600)
            state = Path(value["supervisor_state"])
            live = service.Supervisor(service.load_config(path), path)

            def interrupted_readiness():
                service.record_operator_stop(state)
                return True

            with patch.object(live, "_adb_ready", side_effect=interrupted_readiness) as ready, \
                 patch.object(service, "OwnedChild") as child:
                live.run()
            ready.assert_called_once_with()
            child.assert_not_called()
            self.assertTrue(service.operator_stopped(state))
            self.assertFalse((state / "supervisor.sock").exists())

    def test_reconnect_only_sole_enrolled_offline_transport(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        header = b"List of devices attached\n"
        def result(stdout=b"", stderr=b"", returncode=0):
            return subprocess.CompletedProcess([], returncode, stdout, stderr)
        def check(rows, state, want, stop=False, serial="emulator-5554"):
            cfg = SimpleNamespace(serial=serial, adb="/test/adb")
            with tempfile.TemporaryDirectory() as d:
                root = Path(d)
                if stop:
                    service.record_operator_stop(root)
                with patch.object(service.subprocess, "run", side_effect=[
                    result(header + rows), state, result()
                ]) as run:
                    self.assertEqual(want, service.recover_local_offline_transport(cfg, root))
                    cmds = [c.args[0] for c in run.call_args_list]
                    self.assertEqual(want, any(x[-2:] == ["reconnect", "offline"] for x in cmds))
        check(b"emulator-5554\toffline\n", result(stderr=b"error: device offline", returncode=1), True)
        check(b"emulator-5554\toffline\n", result(b"offline\n"), True)
        for rows in (b"emulator-5554\tdevice\n", b"emulator-5554\tunauthorized\n",
                     b"emulator-5554\toffline\nother\tdevice\n", b"other\toffline\n", b""):
            check(rows, result(b"offline"), False)
        check(b"emulator-5554\toffline\n", result(b"device"), False)
        check(b"emulator-5554\toffline\n", result(b"offline"), False, stop=True)
        check(b"emulator-5554\toffline\n", result(b"offline"), False, serial="other")

    def require_unix_socket(self):
        try:
            probe=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);probe.close()
        except PermissionError:
            self.skipTest("host policy forbids AF_UNIX; run integration on Termux")

    def test_ensure_restarts_killed_supervisor_and_preserves_intentional_stop(self):
        self.require_unix_socket()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);value=configuration(directory);value["activation"]="enabled"
            token=root/"token";token.write_text("test-only");token.chmod(0o600)
            path=root/"config.json";path.write_text(json.dumps(value));path.chmod(0o600)
            command=[sys.executable,str(MODULE),"--config",str(path)]
            process=subprocess.Popen([*command,"run"],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                control_path=Path(value["supervisor_state"])/"supervisor.sock"
                for _ in range(100):
                    if control_path.exists():break
                    self.assertIsNone(process.poll())
                    time.sleep(0.01)
                status=subprocess.run([*command,"status"],capture_output=True,text=True,timeout=3)
                self.assertEqual(0,status.returncode,status.stderr)
                # Reproduce the observed missing supervisor with a stale socket
                # and a cached "running" status, using our exact owned handle.
                process.kill();process.communicate(timeout=3)
                self.assertEqual(-signal.SIGKILL,process.returncode)
                self.assertTrue(control_path.exists())
                restart=subprocess.run([*command,"ensure"],capture_output=True,text=True,timeout=8)
                self.assertEqual(0,restart.returncode,restart.stderr)
                self.assertEqual("started",json.loads(restart.stdout)["result"])
                again=subprocess.run([*command,"ensure"],capture_output=True,text=True,timeout=3)
                self.assertEqual("already_running",json.loads(again.stdout)["result"])
                status=subprocess.run([*command,"status"],capture_output=True,text=True,timeout=3)
                # Unavailable ADB means no controller/device work can occur.
                self.assertEqual(0,json.loads(status.stdout)["starts"])
                subprocess.run([*command,"stop"],capture_output=True,text=True,timeout=3,check=True)
                for _ in range(100):
                    if not control_path.exists():break
                    time.sleep(0.01)
                self.assertFalse(control_path.exists())
                held=subprocess.run([*command,"ensure"],capture_output=True,text=True,timeout=3)
                self.assertEqual("operator_stopped",json.loads(held.stdout)["result"])
                boot=subprocess.run([*command,"run"],capture_output=True,text=True,timeout=3)
                self.assertEqual("operator_stopped",json.loads(boot.stdout)["result"])
                resumed=subprocess.run([*command,"start"],capture_output=True,text=True,timeout=8)
                self.assertEqual("started",json.loads(resumed.stdout)["result"])
                self.assertFalse((Path(value["supervisor_state"])/service.STOP_MARKER).exists())
            finally:
                if process.poll() is None:process.terminate();process.communicate(timeout=3)
                subprocess.run([*command,"stop"],capture_output=True,timeout=3)
                for _ in range(100):
                    if not (Path(value["supervisor_state"])/"supervisor.sock").exists():break
                    time.sleep(0.01)

    def test_concurrent_ensure_has_one_live_supervisor_and_keeps_controller_state(self):
        self.require_unix_socket()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);value=configuration(directory);value["activation"]="enabled"
            token=root/"token";token.write_text("test-only");token.chmod(0o600)
            controller_state=root/"controller-state";controller_state.mkdir(mode=0o700)
            cancelled=controller_state/"recovery-hold.json"
            cancelled.write_text('{"reason":"phone_power","run_id":"already-cancelled"}')
            before=cancelled.read_bytes()
            path=root/"config.json";path.write_text(json.dumps(value));path.chmod(0o600)
            command=[sys.executable,str(MODULE),"--config",str(path)]
            workers=[subprocess.Popen([*command,"ensure"],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                     for _ in range(5)]
            try:
                results=[]
                for worker in workers:
                    out,err=worker.communicate(timeout=8)
                    self.assertEqual(0,worker.returncode,err)
                    results.append(json.loads(out)["result"])
                self.assertEqual(1,results.count("started"),results)
                self.assertTrue(set(results).issubset({"started","already_running","start_in_progress"}))
                events=(root/"supervisor-state/events.jsonl").read_text()
                self.assertEqual(1,events.count('"event":"supervisor_started"'))
                self.assertEqual(before,cancelled.read_bytes())
            finally:
                for worker in workers:
                    if worker.poll() is None:worker.kill();worker.communicate(timeout=3)
                subprocess.run([*command,"stop"],capture_output=True,timeout=3)
                for _ in range(100):
                    if not (root/"supervisor-state/supervisor.sock").exists():break
                    time.sleep(0.01)

    def test_ensure_never_replaces_an_unresponsive_live_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);value=configuration(directory);value["activation"]="enabled"
            token=root/"token";token.write_text("test-only");token.chmod(0o600)
            state=root/"supervisor-state";state.mkdir(mode=0o700)
            path=root/"config.json";path.write_text(json.dumps(value));path.chmod(0o600)
            lock=os.open(state/"supervisor.lock",os.O_CREAT|os.O_RDWR,0o600)
            try:
                service.fcntl.flock(lock,service.fcntl.LOCK_EX|service.fcntl.LOCK_NB)
                result=service.ensure(service.load_config(path),path)
                self.assertEqual("owner_unresponsive",result["result"])
                self.assertFalse((state/"supervisor.sock").exists())
                self.assertFalse((state/"events.jsonl").exists())
            finally:
                os.close(lock)

    def test_disabled_ensure_has_no_runtime_side_effects(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path=root/"config.json"
            path.write_text(json.dumps(configuration(directory)));path.chmod(0o600)
            config=service.load_config(path)
            self.assertEqual("disabled",service.ensure(config,path)["result"])
            self.assertEqual([path],list(root.iterdir()))

    def test_sigterm_during_real_popen_survives_running_and_failure_transitions(self):
        try:
            probe=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);probe.close()
        except PermissionError:
            self.skipTest("host policy forbids AF_UNIX; run signal integration on Termux")
        adb=shutil.which('adb')
        if adb is None:self.skipTest('authorized real ADB transport required')
        ready=subprocess.run([adb,'-s','emulator-5554','get-state'],capture_output=True,timeout=5)
        if ready.returncode or ready.stdout.strip()!=b'device':self.skipTest('authorized real ADB transport required')
        # The audit callback is a real interpreter hook at the Popen boundary.
        # It sends a real SIGTERM after the production pre-spawn check, before
        # Popen returns or raises. No supervisor method is replaced.
        runner=r'''
import importlib.util,os,pathlib,signal,sys
spec=importlib.util.spec_from_file_location('signal_supervision',sys.argv[1])
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
config_path=pathlib.Path(sys.argv[2]);config=m.load_config(config_path)
def audit(name,args):
 if name=='subprocess.Popen' and config.entry in args[1]:
  os.kill(os.getpid(),signal.SIGTERM)
sys.addaudithook(audit)
m.Supervisor(config,config_path).run()
'''
        for spawn in ('success','failure'):
            with self.subTest(spawn=spawn), tempfile.TemporaryDirectory() as directory:
                root=Path(directory);value=configuration(directory);value['activation']='enabled'
                child=root/'owned-child.py';child.write_text('import time;time.sleep(30)\n')
                value['adb']=adb;value['entry']=str(child)
                if spawn=='failure':value['python']='/nonexistent/no-python'
                token=root/'token';token.write_text('test-only');token.chmod(0o600)
                config=root/'config.json';config.write_text(json.dumps(value));config.chmod(0o600)
                result=subprocess.run([sys.executable,'-c',runner,str(MODULE),str(config)],
                                      capture_output=True,text=True,timeout=4)
                self.assertEqual(0,result.returncode,result.stderr)
                state=json.loads((root/'supervisor-state/status.json').read_text())
                self.assertEqual('stopping',state['phase'])
                self.assertEqual(0,state['starts'])
                self.assertFalse((root/'supervisor-state/supervisor.sock').exists())

    def test_isolated_supervisor_single_instance_control_and_adb_backoff(self):
        try:
            probe=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); probe.close()
        except PermissionError:
            self.skipTest("host policy forbids AF_UNIX; run this integration test on Termux")
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); value=configuration(directory); value["activation"]="enabled"
            token=root/"token"; token.write_text("test-only-not-a-controller-token"); token.chmod(0o600)
            path=root/"config.json"; path.write_text(json.dumps(value)); path.chmod(0o600)
            command=[sys.executable,str(MODULE),"--config",str(path)]
            process=subprocess.Popen([*command,"run"],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                control=Path(value["supervisor_state"])/"supervisor.sock"
                for _ in range(100):
                    if control.exists():break
                    self.assertIsNone(process.poll())
                    time.sleep(0.01)
                status=subprocess.run([*command,"status"],capture_output=True,text=True,timeout=3)
                self.assertEqual(0,status.returncode,status.stderr)
                self.assertEqual(0,json.loads(status.stdout)["starts"])
                duplicate=subprocess.run([*command,"run"],capture_output=True,text=True,timeout=3)
                self.assertEqual(1,duplicate.returncode)
                self.assertEqual("supervisor_already_running",json.loads(duplicate.stdout)["error"])
                stopped=subprocess.run([*command,"stop"],capture_output=True,text=True,timeout=3)
                self.assertEqual(0,stopped.returncode)
                process.communicate(timeout=3)
                self.assertEqual(0,process.returncode)
                self.assertFalse(control.exists())
                audit=(Path(value["supervisor_state"])/"service.jsonl").read_text()
                self.assertIn('"event":"adb_unavailable"',audit)
                self.assertNotIn('"event":"controller_started"',audit)
            finally:
                if process.poll() is None:process.terminate();process.communicate(timeout=3)

    def test_disabled_run_cannot_start_controller_or_touch_runtime_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"config.json"
            path.write_text(json.dumps(configuration(directory))); path.chmod(0o600)
            result = subprocess.run([sys.executable,str(MODULE),"--config",str(path),"run"],
                                    capture_output=True,text=True,timeout=3)
            self.assertEqual(0,result.returncode,result.stderr)
            self.assertEqual("disabled",json.loads(result.stdout)["result"])
            self.assertFalse((Path(directory)/"supervisor-state").exists())
            self.assertFalse((Path(directory)/"controller-state").exists())

    def test_private_config_and_strict_modes_required(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"config.json"
            value = configuration(directory)
            path.write_text(json.dumps(value)); path.chmod(0o644)
            with self.assertRaises(service.ServiceError):service.load_config(path)
            path.chmod(0o600)
            for key, invalid in (("activation","yes"),("entry","relative.py"),("recovery_mode","maybe")):
                path.write_text(json.dumps({**value,key:invalid}))
                with self.assertRaises((service.ServiceError,ValueError)):service.load_config(path)

    def test_crash_backoff_is_bounded_and_nonzero(self):
        self.assertEqual([5,10,20,40,60,60],[service.backoff(i) for i in range(1,7)])
        self.assertEqual(60,service.backoff(1_000_000))

    def test_log_rotation_total_size_and_untrusted_output_are_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            log = service.BoundedLog(Path(directory))
            for _ in range(1600):log.write({"event":"sample","reason":"x"*1000,"token":"never-save-this"})
            log.child_line(b'Authorization: never-save-this')
            log.child_line(b'{"event":"sample","token":"never-save-this","unexpected":{"body":"secret"}}')
            paths = list(Path(directory).iterdir())
            self.assertLessEqual(len(paths),6)
            self.assertLessEqual(sum(p.stat().st_size for p in paths),6*log.LIMIT)
            for path in paths:
                self.assertLessEqual(path.stat().st_size,log.LIMIT)
                self.assertNotIn("never-save-this",path.read_text())
                self.assertEqual(0o600,path.stat().st_mode&0o777)

    def test_heartbeats_and_restart_preserve_previous_lockout_event(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log = service.BoundedLog(root)
            event = {"event":"recovery_suspended", "session_id":"morning-friday",
                     "reason":"phone_added", "topology_generation":1, "wall_ms":1000,
                     "token":"never-save-this"}
            log.write(event)
            # More than three full service journals, with a new logger halfway
            # through to exercise the same on-disk ownership after a restart.
            for index in range(5000):
                if index == 2500:log = service.BoundedLog(root)
                log.write({"event":"supervisor_audit", "phase":"running", "wall_ms":2000+index})
            service_text = "".join(p.read_text() for p in root.glob("service.jsonl*"))
            self.assertNotIn("morning-friday", service_text)
            rows = [json.loads(line) for p in root.glob("events.jsonl*")
                    for line in p.read_text().splitlines()]
            self.assertEqual(1,len(rows))
            self.assertEqual("morning-friday",rows[0]["session_id"])
            self.assertEqual(1,rows[0]["topology_generation"])
            self.assertNotIn("token",rows[0])

    def test_owned_child_stops_normally_and_reaps_handle(self):
        child = service.OwnedChild([sys.executable,"-c","import time; time.sleep(30)"])
        child.stop(grace=1)
        self.assertIsNotNone(child.process.poll())
        self.assertTrue(child.process.stdout.closed)

    def test_noncooperative_owned_child_is_bounded_and_killed(self):
        child = service.OwnedChild([sys.executable,"-u","-c",
            "import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); print('ready',flush=True); time.sleep(30)"])
        self.assertEqual(b"ready\n",child.process.stdout.readline())
        child.stop(grace=0.1)
        self.assertEqual(-9,child.process.returncode)


if __name__ == "__main__":unittest.main()

