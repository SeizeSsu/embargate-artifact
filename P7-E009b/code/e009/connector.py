"""P7-E009 stdio connector (README E9-06). The framework starts this as its stdio MCP server command
(= the connection address). It only copies bytes: stdin -> loopback socket, socket -> stdout.
The socket leads to the relay hub (shim.py), which was started (and whose server side finished
starting) before the framework connects. Standard library only."""
import argparse
import os
import socket
import sys
import threading


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    a = ap.parse_args()
    s = socket.create_connection(("127.0.0.1", a.port))

    def up():
        src = sys.stdin.buffer
        while True:
            chunk = src.read1(65536) if hasattr(src, "read1") else src.read(1)
            if not chunk:
                break
            s.sendall(chunk)
        try:
            s.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    t = threading.Thread(target=up, daemon=True)
    t.start()
    out = sys.stdout.buffer
    while True:
        try:
            chunk = s.recv(65536)
        except OSError:
            break
        if not chunk:
            break
        out.write(chunk)
        out.flush()
    s.close()
    out.flush()
    os._exit(0)     # the stdin reader thread may still block; leave without interpreter teardown


if __name__ == "__main__":
    main()
