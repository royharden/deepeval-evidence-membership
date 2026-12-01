"""Run offline in an isolated process environment before importing DeepEval."""

import os
from contextlib import ExitStack
from pathlib import Path
import platform
import socket
import sys
import tempfile
import unittest


ATTEMPTS = []


def audit(event, args):
    if event in {
        "socket.connect", "socket.getaddrinfo", "socket.gethostbyname",
        "socket.gethostbyaddr", "socket.getnameinfo", "socket.sendto",
        "socket.sendmsg", "socket.bind", "subprocess.Popen", "os.system",
    }:
        ATTEMPTS.append(event)
        raise PermissionError("offline test: network forbidden")


def blocked(*args, **kwargs):
    ATTEMPTS.append("socket.create_connection")
    raise PermissionError("offline test: network forbidden")


def main():
    root = Path(__file__).resolve().parent
    with ExitStack() as stack:
        temporary = stack.enter_context(tempfile.TemporaryDirectory(prefix="osi15-"))
        stack.callback(os.chdir, root)
        # Allowlist avoids retaining provider keys, tokens, proxy/auth settings,
        # inherited DeepEval settings, or arbitrary credential variable names.
        keep = {k: v for k, v in os.environ.items() if k.upper() in {
            "SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC",
        }}
        os.environ.clear()
        os.environ.update(keep)
        for name in (
            "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME",
            "XDG_DATA_HOME", "XDG_CACHE_HOME", "TEMP", "TMP", "DEEPEVAL_HOME",
            "ENV_DIR_PATH",
        ):
            os.environ[name] = temporary
        os.environ.update(
            DEEPEVAL_TELEMETRY_OPT_OUT="1", DEEPEVAL_DISABLE_DOTENV="1",
            OTEL_SDK_DISABLED="true", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        )
        os.chdir(temporary)
        sys.dont_write_bytecode = True
        # Resolve stdlib OS metadata before the guarded import phase (Windows
        # platform.system may run `ver`). It neither imports DeepEval nor uses
        # networking. Disable urllib3's optional IPv6 loopback bind probe.
        platform.system()
        socket.has_ipv6 = False
        sys.addaudithook(audit)
        socket.create_connection = blocked
        suite = unittest.defaultTestLoader.discover(str(root / "tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        # Tests explicitly probe the guard and clear their own expected attempt.
        if ATTEMPTS:
            print("Unexpected network attempts:", ATTEMPTS, file=sys.stderr)
        return 0 if result.wasSuccessful() and not ATTEMPTS else 1


if __name__ == "__main__":
    sys.exit(main())
