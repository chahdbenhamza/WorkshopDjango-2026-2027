def main() -> None:
    import uvicorn

    uvicorn.run("mcp_tp.asgi:application", host="127.0.0.1", port=8000)
