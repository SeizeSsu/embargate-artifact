"""K7 control messages (test-driver only, never sent by a host): custom JSON-RPC methods
freshgate/reset, freshgate/advance, freshgate/log on the proxy and the synthetic server
processes (README E8-18). Logical time reaches servers in request `_meta[NOW_META]`."""
from typing import Any, Literal

import mcp_types as types

NOW_META = "io.freshgate/now"
CALL_META = "io.freshgate/call"


class CtlParams(types.RequestParams):
    payload: dict[str, Any] = {}


class CtlResult(types.Result):
    payload: dict[str, Any] = {}


class ResetRequest(types.Request[CtlParams, Literal["freshgate/reset"]]):
    method: Literal["freshgate/reset"] = "freshgate/reset"
    params: CtlParams


class AdvanceRequest(types.Request[CtlParams, Literal["freshgate/advance"]]):
    method: Literal["freshgate/advance"] = "freshgate/advance"
    params: CtlParams


class LogRequest(types.Request[CtlParams, Literal["freshgate/log"]]):
    method: Literal["freshgate/log"] = "freshgate/log"
    params: CtlParams


async def ctl(session, req_cls, payload):
    res = await session.send_request(req_cls(params=CtlParams(payload=payload)), CtlResult)
    return res.payload
