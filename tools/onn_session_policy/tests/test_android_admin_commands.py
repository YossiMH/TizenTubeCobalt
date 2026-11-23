"""Exercise the real administrative adapter across its Android shell boundary."""
import json
import unittest

from onn_session_policy.adapters import AdapterError, Android


class AndroidShellBoundary(Android):
    def __init__(self, output):
        super().__init__("/not-used")
        self.output = output
        self.calls = []

    async def shell(self, *arguments, **_):
        self.calls.append(arguments)
        return self.output


def broadcast_output(reply, escaped=False):
    body = json.dumps(reply, separators=(",", ":"))
    if escaped:
        body = body.replace('"', '\\"')
    return ('Broadcasting: Intent { act=dev.yossi.onnkeyguard.POLICY_ADMIN '
            'cmp=dev.yossi.onnkeyguard/.PolicyAdminReceiver (has extras) }\n'
            'Broadcast completed: result=-1, data="' + body + '"\n')


class AndroidAdminCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_morning_recovery_reaches_protected_receiver_and_parses_real_reply(self):
        reply = {"schema": 1, "ok": True, "launched": True}
        for escaped in (False, True):
            with self.subTest(escaped_result_data=escaped):
                android = AndroidShellBoundary(broadcast_output(reply, escaped))
                self.assertEqual(reply, await android.admin("morning_recover"))
                self.assertEqual([("am", "broadcast", "-a", "dev.yossi.onnkeyguard.POLICY_ADMIN",
                    "-n", "dev.yossi.onnkeyguard/.PolicyAdminReceiver", "--es", "command",
                    "morning_recover")], android.calls)

    async def test_guard_rejection_is_returned_without_fabricating_success(self):
        reply = {"schema": 1, "ok": False, "error": "morning_recovery_not_authorized"}
        android = AndroidShellBoundary(broadcast_output(reply))
        self.assertEqual(reply, await android.admin("morning_recover"))
        self.assertEqual(1, len(android.calls))

    async def test_morning_recovery_requires_a_valid_receiver_response(self):
        android = AndroidShellBoundary('Broadcast completed: result=0, data=""\n')
        with self.assertRaisesRegex(AdapterError, "^admin_response_invalid$"):
            await android.admin("morning_recover")
        self.assertEqual(1, len(android.calls))

    async def test_unknown_or_modified_commands_never_reach_android(self):
        android = AndroidShellBoundary(broadcast_output({"schema": 1, "ok": True}))
        for command in ("unknown", "morning_recover ", "morning_recover; input keyevent 3"):
            with self.subTest(command=command):
                with self.assertRaisesRegex(AdapterError, "^unsupported_admin_command$"):
                    await android.admin(command)
        self.assertEqual([], android.calls)


if __name__ == "__main__":
    unittest.main()
