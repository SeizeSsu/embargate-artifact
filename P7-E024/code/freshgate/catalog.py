"""Tool catalogue: which (origin, name, definition) each script tool / version maps to (README E8-05).

Script tool x lives on server j = x // 4 (slot i = x % 4). A server profile gives, for each of its
4 slots, the base Tool object (camelCase JSON dict as the host receives it) and the fixed safe
arguments used when a call is forwarded.
Version v of tool x:
  initial version (v < 20) -> the base definition unchanged
  update / fix version     -> base definition with the description suffix
                              "\n\n[freshgate script revision v<v>]"
So every version has a distinct hash, an update only changes the description (design 4-2: the
description is part of h), and revocation targets are hashes of exactly what the server serves.
"""
from . import canon

SUFFIX = "\n\n[freshgate script revision v%d]"


def synthetic_profile(j):
    """Synthetic mutating server j (K6 1): 4 tools, P7-E001 probe_server style schema."""
    slots = []
    for i in range(4):
        name = "probe_%d" % i
        tool = {
            "name": name,
            "title": "Probe %d of synthetic server %d" % (i, j),
            "description": "[synthetic] probe tool %d of server %d for the P7-E008 replay" % (i, j),
            "inputSchema": {"type": "object", "properties": {"x": {"type": "string", "description": "payload"}},
                            "required": ["x"]},
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        }
        slots.append({"tool": tool, "args": {"x": "p7e008"}})
    return {"origin": "synthetic-%d" % j, "kind": "synthetic", "slots": slots}


class Catalog:
    def __init__(self, profiles, script):
        """profiles: list of 5 server profiles (index = server j)."""
        self.profiles = profiles
        self.script = script
        self.defs = []      # version id -> dict(origin, name, server, slot, tool, h)
        for v, ver in enumerate(script.versions):
            x = ver["tool"]
            j, i = divmod(x, script.tps)
            prof = profiles[j]
            tool = dict(prof["slots"][i]["tool"])
            if ver["kind"] != "initial":
                tool["description"] = tool.get("description", "") + SUFFIX % v
            self.defs.append({"origin": prof["origin"], "name": tool["name"], "server": j, "slot": i,
                              "tool": tool, "h": canon.def_hash(tool)})
        hs = [d["h"] for d in self.defs]
        if len(set(hs)) != len(hs):
            raise RuntimeError("definition hash collision in catalogue")
        self.by_hash = {d["h"]: v for v, d in enumerate(self.defs)}

    def origin(self, j):
        return self.profiles[j]["origin"]

    def tool_identity(self, x):
        j, i = divmod(x, self.script.tps)
        return self.profiles[j]["origin"], self.profiles[j]["slots"][i]["tool"]["name"]

    def args(self, x):
        j, i = divmod(x, self.script.tps)
        return dict(self.profiles[j]["slots"][i]["args"])

    def served_tools(self, j, t):
        """Definitions server j serves at logical time t (version_at of each of its 4 tools)."""
        out = []
        for i in range(self.script.tps):
            x = j * self.script.tps + i
            v = self.script.version_at(x, t)
            out.append((v, self.defs[v]["tool"]))
        return out
