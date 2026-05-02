import httpx
from fastapi import HTTPException, Request, Response, status

from app.client import get_client


async def proxy_request(request: Request, target_url: str) -> Response:
    """
    Forward the incoming request to target_url and return the response.
    Preserves method, headers (minus hop-by-hop), body, and query params.
    """
    client: httpx.AsyncClient = await get_client()

    # Strip hop-by-hop headers
    excluded = {"host", "transfer-encoding", "connection"}
    headers = {
        k: v for k, v in request.headers.items()
        if k.lower() not in excluded
    }

    body = await request.body()

    try:
        response = await client.request(
            method=request.method,
            url=target_url,
            headers=headers,
            content=body,
            params=dict(request.query_params),
        )
    except httpx.ConnectError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service unavailable: {target_url}",
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Service timeout",
        )

    # Strip hop-by-hop from response headers too
    resp_headers = {
        k: v for k, v in response.headers.items()
        if k.lower() not in {"transfer-encoding", "connection"}
    }

    return Response(
        content=response.content,
        status_code=response.status_code,
        headers=resp_headers,
    )
