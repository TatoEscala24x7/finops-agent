"""
AWS Documentation MCP Server - Lambda Implementation for Amazon Bedrock AgentCore Gateway

Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
SPDX-License-Identifier: MIT-0

This is a custom Lambda implementation inspired by the AWSlabs AWS Documentation MCP Server
(https://awslabs.github.io/mcp/servers/aws-documentation-mcp-server).

Why Custom Implementation vs AWSlabs MCP Server:

The AWSlabs MCP servers are not yet ready for multi-tenant MCP setups like AgentCore
Gateway. Current limitations include:
- Container-based MCP servers on AgentCore Runtime have long cold starts (30+ seconds)
- No native support for Gateway's Lambda target pattern
- Tool schema format differences (Gateway doesn't support 'enum' in JSON Schema)

This Lambda-based approach is a workaround that provides:
1. **Gateway Integration**: Lambda returns plain JSON; Gateway handles MCP protocol
2. **Simplified Deployment**: No container registry, no Dockerfile, just Python code
3. **Direct Tool Invocation**: Gateway invokes Lambda per tool call, no MCP session needed

Tools (3 tools from AWSlabs aws-documentation-mcp-server):
- search_documentation: Search AWS documentation using the official search API
- read_documentation: Fetch and return content from an AWS documentation page
- recommend: Get content recommendations for an AWS documentation page

Architecture:
    Client (QuickSuite) -> Gateway (OAuth+MCP) -> Lambda (JSON) -> AWS Docs (HTTP)

Required IAM Permissions:
- None (purely HTTP-based, no AWS API calls)
"""

import json
import urllib.request
import urllib.parse


# Standard browser User-Agent to avoid request blocking
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)

ALLOWED_URL_PREFIX = "https://docs.aws.amazon.com/"
SEARCH_API_URL = "https://docs.aws.amazon.com/search/doc-search.html"


def lambda_handler(event, context):
    """
    Main Lambda handler for Gateway MCP tools.

    Gateway passes tool name via context.client_context.custom["bedrockAgentCoreToolName"]
    in format: <target_name>___<tool_name>
    """
    print(f"Event: {json.dumps(event)}")

    # Get tool name from Gateway context
    extended_tool_name = context.client_context.custom["bedrockAgentCoreToolName"]
    tool_name = extended_tool_name.split("___")[1]

    print(f"Tool name: {tool_name}")

    # Route to appropriate tool handler
    handlers = {
        "search_documentation": handle_search_documentation,
        "read_documentation": handle_read_documentation,
        "recommend": handle_recommend,
    }

    handler = handlers.get(tool_name)
    if handler:
        return handler(event)
    else:
        return {"error": f"Unknown tool: {tool_name}", "available_tools": list(handlers.keys())}


def _make_request(url):
    """Make an HTTP GET request with standard headers and return the response."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req) as response:
        return response.read().decode("utf-8")


def _validate_docs_url(url):
    """Validate that a URL points to AWS documentation to prevent SSRF."""
    if not url or not isinstance(url, str):
        return False, "url parameter is required"
    if not url.startswith(ALLOWED_URL_PREFIX):
        return False, f"URL must start with {ALLOWED_URL_PREFIX}"
    return True, None


def handle_search_documentation(event):
    """Search AWS documentation using the official search API."""
    search_phrase = event.get("search_phrase")
    limit = event.get("limit", 10)

    if not search_phrase:
        return {"error": "search_phrase parameter is required"}

    try:
        params = urllib.parse.urlencode({
            "searchQuery": search_phrase,
            "this_doc_guide": "",
            "this_doc_product": "",
            "doc_locale": "en_us",
            "size": limit,
        })
        url = f"{SEARCH_API_URL}?{params}"
        response_text = _make_request(url)
        return json.loads(response_text)
    except Exception as e:
        return {"error": str(e)}


def handle_read_documentation(event):
    """Fetch an AWS documentation page and return its content."""
    url = event.get("url")

    valid, error = _validate_docs_url(url)
    if not valid:
        return {"error": error}

    try:
        content = _make_request(url)
        # Truncate to stay within Lambda response limits
        return {"content": content[:50000], "url": url, "truncated": len(content) > 50000}
    except Exception as e:
        return {"error": str(e)}


def handle_recommend(event):
    """Get content recommendations for an AWS documentation page."""
    url = event.get("url")

    valid, error = _validate_docs_url(url)
    if not valid:
        return {"error": error}

    try:
        params = urllib.parse.urlencode({
            "searchQuery": "",
            "this_doc_guide": "",
            "this_doc_product": "",
            "doc_locale": "en_us",
            "rec_enabled": "true",
            "rec_url": url,
        })
        request_url = f"{SEARCH_API_URL}?{params}"
        response_text = _make_request(request_url)
        return json.loads(response_text)
    except Exception as e:
        return {"error": str(e)}
