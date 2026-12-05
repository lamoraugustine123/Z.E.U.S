"""ZEUS Python sidecar module for Tauri.

Spawns, monitors, and manages the Python backend process.
Provides health checking, auto-restart on crash, and log forwarding.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional


class PythonSidecar:
    """Manages the ZEUS Python backend as a subprocess sidecar."""

    def __init__(self) -> None:
        self._process: Optional[subprocess.Popen[bytes]] = None
        self._lock = threading.Lock()
        self._restart_count = 0
        self._max_restarts = 5
        self._restart_delay = 2.0  # seconds
        self._monitor_thread: Optional[threading.Thread] = None
        self._running = False
        self._log_callback: Optional[callable] = None

    def spawn(self, app_dir: str, env: dict[str, str] | None = None) -> bool:
        """Spawn the Python backend process."""
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                return True  # Already running

            python_cmd = "python" if sys.platform == "win32" else "python3"
            merged_env = os.environ.copy()
            if env:
                merged_env.update(env)

            try:
                self._process = subprocess.Popen(
                    [python_cmd, "-m", "zeus.main"],
                    cwd=app_dir,
                    env=merged_env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    stdin=subprocess.PIPE,
                )
                self._running = True
                self._restart_count = 0

                # Start log reader threads
                if self._process.stdout:
                    threading.Thread(
                        target=self._read_stream,
                        args=(self._process.stdout, "stdout"),
                        daemon=True,
                    ).start()
                if self._process.stderr:
                    threading.Thread(
                        target=self._read_stream,
                        args=(self._process.stderr, "stderr"),
                        daemon=True,
                    ).start()

                # Start health monitor
                self._monitor_thread = threading.Thread(
                    target=self._monitor, daemon=True
                )
                self._monitor_thread.start()

                return True
            except Exception as exc:
                print(f"[python_sidecar] Failed to spawn: {exc}")
                return False

    def _read_stream(self, stream, stream_name: str) -> None:
        """Read lines from a process stream and forward to log callback."""
        try:
            for line in stream:
                text = line.decode("utf-8", errors="replace").rstrip("\n")
                if self._log_callback:
                    self._log_callback(stream_name, text)
                else:
                    print(f"[python:{stream_name}] {text}")
        except Exception:
            pass

    def _monitor(self) -> None:
        """Monitor the process and restart on crash."""
        while self._running:
            if self._process is not None:
                ret = self._process.poll()
                if ret is not None:
                    # Process has exited
                    if self._running and self._restart_count < self._max_restarts:
                        self._restart_count += 1
                        print(
                            f"[python_sidecar] Process exited (code={ret}), "
                            f"restarting in {self._restart_delay}s "
                            f"({self._restart_count}/{self._max_restarts})"
                        )
                        time.sleep(self._restart_delay)
                        self.spawn(os.getcwd())
                    else:
                        print(f"[python_sidecar] Process exited permanently (code={ret})")
                        self._running = False
            time.sleep(1.0)

    def is_running(self) -> bool:
        """Check if the Python process is running."""
        with self._lock:
            if self._process is None:
                return False
            return self._process.poll() is None

    def stop(self) -> None:
        """Stop the Python process."""
        self._running = False
        with self._lock:
            if self._process is not None:
                try:
                    self._process.terminate()
                    self._process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._process.kill()
                except Exception:
                    pass
                self._process = None

    def set_log_callback(self, callback: callable) -> None:
        """Set a callback for log lines: callback(stream_name, text)."""
        self._log_callback = callback

    def get_status(self) -> dict[str, Any]:
        """Get sidecar status."""
        return {
            "running": self.is_running(),
            "restart_count": self._restart_count,
            "max_restarts": self._max_restarts,
        }


# Global sidecar instance
_sidecar: PythonSidecar | None = None


def get_sidecar() -> PythonSidecar:
    global _sidecar
    if _sidecar is None:
        _sidecar = PythonSidecar()
    return _sidecar
