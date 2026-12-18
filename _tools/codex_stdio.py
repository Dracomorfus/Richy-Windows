"""Short-lived Codex app-server connection. Opening a session does not create a chat."""

import json
import queue
import subprocess
import threading
import time

from providers import locate


class CodexSession:
    timeout = 8
    experimental = False

    def __enter__(self):
        self.process = subprocess.Popen(
            [locate("codex") or "codex", "app-server"],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self.incoming = queue.Queue()

        def pump():
            for line in self.process.stdout:
                self.incoming.put(line)
            self.incoming.put(None)

        threading.Thread(target=pump, daemon=True).start()
        self.request_id = 0
        try:
            self.request(
                "initialize",
                {"clientInfo": {"name": "richy", "version": "1"}, "capabilities": {"experimentalApi": self.experimental}},
            )
            self.send({"method": "initialized"})
            return self
        except BaseException:
            self.close()
            raise

    def __exit__(self, *exc):
        self.close()

    def close(self):
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        finally:
            self.process.stdout.close()

    def send(self, message):
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        self.process.stdin.flush()

    def request(self, method, params):
        """JSON-RPC over stdio. Notifications can interleave with the reply."""
        self.request_id += 1
        self.send({"id": self.request_id, "method": method, "params": params})
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                line = self.incoming.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise RuntimeError(f"Codex timed out during {method}.")
            if not line:
                raise RuntimeError(f"Codex exited before answering {method}.")
            packet = json.loads(line)
            if "method" in packet and "id" in packet:
                raise RuntimeError("Codex needs interactive input.")
            if packet.get("id") == self.request_id:
                if "error" in packet:
                    raise RuntimeError(f"Codex {method} failed: {packet['error'].get('message')}")
                return packet["result"]
