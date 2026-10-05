from .mcp_server import build

if __name__ == "__main__":
    build().run(transport="stdio")
