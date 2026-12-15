"""E35 proxy launcher (registration 01_B09 4-2, allowed change E35-1: one relay-only flag).

python -B -m e035proxy --servers 5 --relay-only {0,1}

Runs freshgate.proxy.main() unchanged (proxy.py is a byte copy of E19 code/freshgate/proxy.py).
--relay-only 0 (condition PG): nothing is changed; every tools/call goes through gate.submit (P_fix).
--relay-only 1 (condition PT): after each freshgate/reset, the gate's submit is replaced by a function
    that does not evaluate the call and reports ALLOW at once; every other line of the call path
    (call index, 'call' log row, registry flush, submitted counter, upstream forward) is the same code.
The flag is read here, so proxy.py itself stays byte-identical in PT and PG.
"""
import sys

from freshgate import proxy as P
from freshgate.core import ALLOW


def _parse():
    argv = list(sys.argv[1:])
    relay = 0
    if "--relay-only" in argv:
        i = argv.index("--relay-only")
        relay = int(argv[i + 1])
        del argv[i:i + 2]
    sys.argv = [sys.argv[0]] + argv
    return relay


def _install_relay_only():
    orig_reset = P.ProxyState.reset

    def reset(self, p, pk):
        orig_reset(self, p, pk)

        def submit_relay(call):
            call.on_final(ALLOW, "relay")

        self.gate.submit = submit_relay

    P.ProxyState.reset = reset


def main():
    if _parse():
        _install_relay_only()
    P.main()


if __name__ == "__main__":
    main()
