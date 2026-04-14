"""
AWS Pricing MCP Server - Lambda Implementation for Amazon Bedrock AgentCore Gateway

Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
SPDX-License-Identifier: MIT-0

This is a custom Lambda implementation inspired by the AWSlabs AWS Pricing MCP Server
(https://awslabs.github.io/mcp/servers/aws-pricing-mcp-server).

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

Tools (5 tools from AWSlabs aws-pricing-mcp-server):
- get_pricing_service_codes: List AWS service codes available in the Price List API
- get_pricing_service_attributes: Get filterable attributes for a service
- get_pricing_attribute_values: Get valid values for pricing filter attributes
- get_pricing: Get detailed pricing information with optional filters
- get_price_list_urls: Get download URLs for bulk pricing data files

Architecture:
    Client (QuickSuite) -> Gateway (OAuth+MCP) -> Lambda (JSON) -> AWS Pricing API

Required IAM Permissions:
- pricing:DescribeServices
- pricing:GetAttributeValues
- pricing:GetProducts
- pricing:ListPriceLists
- pricing:GetPriceListFileUrl
"""

import json
import re
from datetime import datetime, timezone

import boto3


# Region to location name mapping for the Pricing API
REGION_TO_LOCATION = {
    "us-east-1": "US East (N. Virginia)",
    "us-east-2": "US East (Ohio)",
    "us-west-1": "US West (N. California)",
    "us-west-2": "US West (Oregon)",
    "eu-west-1": "EU (Ireland)",
    "eu-west-2": "EU (London)",
    "eu-west-3": "EU (Paris)",
    "eu-central-1": "EU (Frankfurt)",
    "eu-north-1": "EU (Stockholm)",
    "eu-south-1": "EU (Milan)",
    "ap-southeast-1": "Asia Pacific (Singapore)",
    "ap-southeast-2": "Asia Pacific (Sydney)",
    "ap-northeast-1": "Asia Pacific (Tokyo)",
    "ap-northeast-2": "Asia Pacific (Seoul)",
    "ap-northeast-3": "Asia Pacific (Osaka)",
    "ap-south-1": "Asia Pacific (Mumbai)",
    "sa-east-1": "South America (Sao Paulo)",
    "ca-central-1": "Canada (Central)",
    "me-south-1": "Middle East (Bahrain)",
    "af-south-1": "Africa (Cape Town)",
}

# Currency mapping by region
REGION_CURRENCY = {
    "ap-south-1": "INR",
    "sa-east-1": "BRL",
}
DEFAULT_CURRENCY = "USD"


def get_pricing_client():
    """Create a boto3 Pricing API client.

    The Pricing API is only available in us-east-1 and ap-south-1.
    """
    return boto3.client("pricing", region_name="us-east-1")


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
        "get_pricing_service_codes": handle_get_pricing_service_codes,
        "get_pricing_service_attributes": handle_get_pricing_service_attributes,
        "get_pricing_attribute_values": handle_get_pricing_attribute_values,
        "get_pricing": handle_get_pricing,
        "get_price_list_urls": handle_get_price_list_urls,
    }

    handler = handlers.get(tool_name)
    if handler:
        return handler(event)
    else:
        return {"error": f"Unknown tool: {tool_name}", "available_tools": list(handlers.keys())}


def handle_get_pricing_service_codes(event):
    """List AWS service codes available in the Price List API."""
    filter_pattern = event.get("filter")

    client = get_pricing_client()

    try:
        service_codes = []
        next_token = None

        while True:
            params = {}
            if next_token:
                params["NextToken"] = next_token
            response = client.describe_services(**params)
            service_codes.extend(svc["ServiceCode"] for svc in response.get("Services", []))
            next_token = response.get("NextToken")
            if not next_token:
                break

        # Apply regex filter if provided
        if filter_pattern:
            try:
                regex = re.compile(filter_pattern, re.IGNORECASE)
                service_codes = [c for c in service_codes if regex.search(c)]
            except re.error as e:
                return {"error": f"Invalid regex pattern '{filter_pattern}': {e}"}

        return {
            "service_codes": sorted(service_codes),
            "count": len(service_codes),
        }
    except Exception as e:
        return {"error": str(e)}


def handle_get_pricing_service_attributes(event):
    """Get filterable attributes available for an AWS service."""
    service_code = event.get("service_code")
    filter_pattern = event.get("filter")

    if not service_code:
        return {"error": "service_code parameter is required"}

    client = get_pricing_client()

    try:
        response = client.describe_services(ServiceCode=service_code)
        services = response.get("Services", [])
        if not services:
            return {"error": f"Service '{service_code}' not found"}

        attributes = sorted(services[0].get("AttributeNames", []))

        # Apply regex filter if provided
        if filter_pattern:
            try:
                regex = re.compile(filter_pattern, re.IGNORECASE)
                attributes = [a for a in attributes if regex.search(a)]
            except re.error as e:
                return {"error": f"Invalid regex pattern '{filter_pattern}': {e}"}

        return {
            "service_code": service_code,
            "attributes": attributes,
            "count": len(attributes),
        }
    except Exception as e:
        return {"error": str(e), "service_code": service_code}


def handle_get_pricing_attribute_values(event):
    """Get valid values for pricing filter attributes."""
    service_code = event.get("service_code")
    attribute_name = event.get("attribute_name")
    filter_pattern = event.get("filter")

    if not service_code:
        return {"error": "service_code parameter is required"}
    if not attribute_name:
        return {"error": "attribute_name parameter is required"}

    client = get_pricing_client()

    try:
        values = []
        next_token = None

        while True:
            params = {
                "ServiceCode": service_code,
                "AttributeName": attribute_name,
                "MaxResults": 100,
            }
            if next_token:
                params["NextToken"] = next_token
            response = client.get_attribute_values(**params)
            values.extend(v["Value"] for v in response.get("AttributeValues", []) if "Value" in v)
            next_token = response.get("NextToken")
            if not next_token:
                break

        # Apply regex filter if provided
        if filter_pattern:
            try:
                regex = re.compile(filter_pattern, re.IGNORECASE)
                values = [v for v in values if regex.search(v)]
            except re.error as e:
                return {"error": f"Invalid regex pattern '{filter_pattern}': {e}"}

        return {
            "service_code": service_code,
            "attribute_name": attribute_name,
            "values": sorted(values),
            "count": len(values),
        }
    except Exception as e:
        return {"error": str(e), "service_code": service_code, "attribute_name": attribute_name}


def handle_get_pricing(event):
    """Get detailed pricing information from AWS Price List API with optional filters."""
    service_code = event.get("service_code")
    region = event.get("region")
    filters = event.get("filters", [])
    max_results = event.get("max_results", 100)
    next_token = event.get("next_token")

    if not service_code:
        return {"error": "service_code parameter is required"}

    # Clamp max_results
    max_results = max(1, min(100, max_results))

    client = get_pricing_client()

    try:
        # Build API filters
        api_filters = []

        # Add region filter if provided
        if region:
            if isinstance(region, list):
                api_filters.append({
                    "Field": "regionCode",
                    "Type": "TERM_MATCH",
                    "Value": region[0],  # Pricing API only supports single value per filter
                })
            else:
                api_filters.append({
                    "Field": "regionCode",
                    "Type": "TERM_MATCH",
                    "Value": region,
                })

        # Add user-provided filters
        for f in filters:
            field = f.get("Field", f.get("field", ""))
            value = f.get("Value", f.get("value", ""))
            filter_type = f.get("Type", f.get("type", "TERM_MATCH"))
            if field and value:
                api_filters.append({
                    "Field": field,
                    "Type": filter_type,
                    "Value": str(value) if not isinstance(value, str) else value,
                })

        params = {
            "ServiceCode": service_code,
            "MaxResults": max_results,
        }
        if api_filters:
            params["Filters"] = api_filters
        if next_token:
            params["NextToken"] = next_token

        response = client.get_products(**params)

        # Parse price list items (they come as JSON strings)
        price_list = []
        for item in response.get("PriceList", []):
            if isinstance(item, str):
                price_list.append(json.loads(item))
            else:
                price_list.append(item)

        result = {
            "service_code": service_code,
            "region": region,
            "data": price_list,
            "count": len(price_list),
        }

        if "NextToken" in response:
            result["next_token"] = response["NextToken"]

        return result
    except Exception as e:
        return {"error": str(e), "service_code": service_code, "region": region}


def handle_get_price_list_urls(event):
    """Get download URLs for bulk pricing data files."""
    service_code = event.get("service_code")
    region = event.get("region")
    effective_date = event.get("effective_date")

    if not service_code:
        return {"error": "service_code parameter is required"}
    if not region:
        return {"error": "region parameter is required"}

    # Default effective date to now
    if not effective_date:
        effective_date = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")

    # Determine currency
    currency = REGION_CURRENCY.get(region, DEFAULT_CURRENCY)

    client = get_pricing_client()

    try:
        # List price lists
        list_response = client.list_price_lists(
            ServiceCode=service_code,
            EffectiveDate=effective_date,
            RegionCode=region,
            CurrencyCode=currency,
        )

        price_lists = list_response.get("PriceLists", [])
        if not price_lists:
            return {
                "error": f"No price lists found for {service_code} in {region}",
                "service_code": service_code,
                "region": region,
            }

        price_list = price_lists[0]
        price_list_arn = price_list["PriceListArn"]
        supported_formats = price_list.get("FileFormats", [])

        # Get URLs for each format
        urls = {}
        for file_format in supported_formats:
            url_response = client.get_price_list_file_url(
                PriceListArn=price_list_arn,
                FileFormat=file_format.upper(),
            )
            download_url = url_response.get("Url")
            if download_url:
                urls[file_format.lower()] = download_url

        return {
            "service_code": service_code,
            "region": region,
            "price_list_arn": price_list_arn,
            "urls": urls,
        }
    except Exception as e:
        return {"error": str(e), "service_code": service_code, "region": region}
