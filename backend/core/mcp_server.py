import json
from fastapi_mcp import FastApiMCP
from fastapi_mcp.openapi.utils import resolve_schema_references

class TwiggyMCP(FastApiMCP):
    """fastapi-mcp 0.4 has no output schemas, so take them from each route's response_model."""

    def setup_server(self):
        super().setup_server()
        spec = self.fastapi.openapi()
        for tool in self.tools:
            route = self.operation_map[tool.name]
            response = spec["paths"][route["path"]][route["method"]]["responses"]["200"]
            schema = resolve_schema_references(response["content"]["application/json"]["schema"], spec)
            # MCP output must be an object, so lists are wrapped in "result"
            if schema["type"] == "array":
                schema = {"type": "object", "properties": {"result": schema}, "required": ["result"]}
            tool.outputSchema = schema
            tool.description = tool.description.split("\n\n### Responses:")[0]

    async def _execute_api_tool(self, *args, **kwargs):
        content = await super()._execute_api_tool(*args, **kwargs)
        data = json.loads(content[0].text)
        return content, {"result": data} if isinstance(data, list) else data
