"""
win_conpty.py — Windows Pseudo Console wrapper using pywinpty.

Wraps pywinpty's PtyProcess so Claude Code runs in interactive mode
(isatty() returns True), with the same API as the ctypes ConPTY version.

Usage:
    from win_conpty import ConPtyProcess

    pty = ConPtyProcess()
    pty.spawn("claude", cwd="D:/OpenClaw/JobsOfAndy")

    pty.write("hello\n")
    output = pty.read()                         # non-blocking
    output = pty.read_until_stable(stable_time=2.0)  # blocking with timeout

    pty.close()
"""

import re
import time
from typing import Optional

from winpty import PtyProcess


ANSI_RE = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


class ConPtyProcess:
    """
    Wraps pywinpty's PtyProcess to provide a familiar ConPTY-like interface.

    The child process sees a real terminal, so CLI apps like Claude Code
    will enter interactive mode instead of one-shot pipe mode.
    """

    def __init__(self, cols: int = 200, rows: int = 40):
        self.cols = cols
        self.rows = rows
        self._proc: Optional[PtyProcess] = None

    def spawn(self, app: str | list[str], cwd: Optional[str] = None,
              env: Optional[dict] = None) -> int:
        """
        Spawn a process under a pseudo console.

        Args:
            app: Executable name/path, or list of args (e.g. "claude" or ["claude", "--flag"])
            cwd: Working directory (None = parent's)
            env: Environment dict (None = inherit parent)

        Returns:
            PID of the spawned process
        """
        final_env = dict(env) if env is not None else None

        # Ensure TERM is set for terminal-aware applications
        if final_env is not None and "TERM" not in final_env:
            final_env["TERM"] = "xterm-256color"

        argv = [app] if isinstance(app, str) else list(app)
        self._proc = PtyProcess.spawn(
            argv,
            cwd=cwd or None,
            env=final_env,
            dimensions=(self.rows, self.cols),
        )
        # Set socket timeout so read() returns promptly when no data
        self._proc.fileobj.settimeout(0.1)
        return self._proc.pid

    # ── I/O methods ──────────────────────────────────────────────────

    def write(self, text: str) -> int:
        """Write text to the child process's stdin."""
        if self._proc is None:
            raise RuntimeError("ConPTY not spawned")
        return self._proc.write(text)

    def read(self, size: int = 65536) -> str:
        """Read all available output (non-blocking)."""
        if self._proc is None:
            raise RuntimeError("ConPTY not spawned")
        try:
            data = self._proc.read(size)
            return data
        except EOFError:
            return ""
        except OSError:
            # socket timeout when no data available
            return ""

    def read_until_stable(self, stable_time: float = 2.0,
                          max_wait: float = 120.0,
                          strip_ansi_codes: bool = True) -> str:
        """
        Read output until no new data for `stable_time` seconds.

        Returns the accumulated output.
        """
        output = ""
        last_data = time.time()
        deadline = time.time() + max_wait

        while time.time() < deadline:
            chunk = self.read()
            if chunk:
                output += chunk
                last_data = time.time()
            else:
                if time.time() - last_data >= stable_time:
                    break
                time.sleep(0.05)

        if strip_ansi_codes:
            return strip_ansi(output)
        return output

    # ── Process status ───────────────────────────────────────────────

    def is_running(self) -> bool:
        """Check if the process is still running."""
        if self._proc is None:
            return False
        return self._proc.isalive()

    def poll(self) -> Optional[int]:
        """Return exit code or None if still running."""
        if self._proc is None:
            return None
        if not self._proc.isalive():
            return self._proc.exitstatus
        return None

    def wait(self, timeout: Optional[float] = None) -> int:
        """Wait for process to exit and return exit code."""
        if self._proc is None:
            return -1
        deadline = time.time() + (timeout or 999999)
        while time.time() < deadline and self._proc.isalive():
            time.sleep(0.1)
        return self._proc.exitstatus if not self._proc.isalive() else -1

    # ── Cleanup ──────────────────────────────────────────────────────

    def close(self):
        """Close the pseudo console."""
        if self._proc is not None:
            try:
                self._proc.close(force=True)
            except Exception:
                pass
            self._proc = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


# ── Quick test ───────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1)

    print("Testing pywinpty with claude...")
    with ConPtyProcess() as pty:
        pid = pty.spawn("claude")
        print(f"Spawned PID: {pid}")

        # Wait for initial prompt
        out = pty.read_until_stable(stable_time=2.0, max_wait=10.0)
        print(f"Initial ({len(out)} chars):", repr(out[:300]))

        # Send a command
        print("\nSending command...")
        pty.write("hello\n")
        out = pty.read_until_stable(stable_time=2.0, max_wait=15.0)
        print(f"Response ({len(out)} chars):", repr(out[:300]))

        if out.strip():
            print("\nSUCCESS: pywinpty is working!")
        else:
            print("\nWARNING: No response received")

    print("Test complete.")