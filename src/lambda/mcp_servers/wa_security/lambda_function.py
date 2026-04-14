"""
AWS Well-Architected Security MCP Server - Lambda Implementation for Amazon Bedrock AgentCore Gateway

Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
SPDX-License-Identifier: MIT-0

This is a custom Lambda implementation inspired by the AWSlabs Well-Architected Security MCP Server
(https://awslabs.github.io/mcp/servers/well-architected-security-mcp-server).

OPTIONAL MODULE: This MCP server is an optional add-on for security posture assessment.
It is not required for core FinOps functionality.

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

Future Migration:
This project plans to migrate to AWSlabs-provided MCP servers when they support
multi-tenant Gateway deployments.

Tools:
- check_security_services: Check operational status of AWS security services
- get_security_findings: Get security findings from AWS Security Hub
- explore_aws_resources: Discover AWS resources across services via AWS Config
- get_resource_compliance: Get compliance status from AWS Config

Architecture:
    Client (QuickSight) -> Gateway (OAuth+MCP) -> Lambda (JSON) -> Security APIs

Required IAM Permissions:
- guardduty:ListDetectors
- securityhub:DescribeHub
- securityhub:GetFindings
- inspector2:ListCoverage
- access-analyzer:ListAnalyzers
- config:ListDiscoveredResources
- config:DescribeComplianceByResource
"""

import json
import os

import boto3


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
        "check_security_services": handle_check_security_services,
        "get_security_findings": handle_get_security_findings,
        "explore_aws_resources": handle_explore_aws_resources,
        "get_resource_compliance": handle_get_resource_compliance,
    }

    handler = handlers.get(tool_name)
    if handler:
        return handler(event)
    else:
        return {"error": f"Unknown tool: {tool_name}", "available_tools": list(handlers.keys())}


def handle_check_security_services(event):
    """Check operational status of AWS security services (GuardDuty, Security Hub, Inspector, IAM Access Analyzer)."""
    region = event.get("region", os.environ.get("AWS_REGION", "us-east-1"))
    status = {}

    # Check GuardDuty
    try:
        guardduty = boto3.client("guardduty", region_name=region)
        detectors = guardduty.list_detectors()
        status["guardduty"] = "enabled" if detectors.get("DetectorIds") else "disabled"
    except Exception as e:
        status["guardduty"] = "error"
        print(f"GuardDuty check failed: {e}")

    # Check Security Hub
    try:
        securityhub = boto3.client("securityhub", region_name=region)
        securityhub.describe_hub()
        status["security_hub"] = "enabled"
    except Exception as e:
        if "not subscribed" in str(e).lower() or "InvalidAccessException" in str(type(e).__name__):
            status["security_hub"] = "disabled"
        else:
            status["security_hub"] = "error"
        print(f"Security Hub check failed: {e}")

    # Check Inspector v2
    try:
        inspector2 = boto3.client("inspector2", region_name=region)
        inspector2.list_coverage(maxResults=1)
        status["inspector"] = "enabled"
    except Exception as e:
        if "not enabled" in str(e).lower() or "AccessDeniedException" in str(type(e).__name__):
            status["inspector"] = "disabled"
        else:
            status["inspector"] = "error"
        print(f"Inspector check failed: {e}")

    # Check IAM Access Analyzer
    try:
        analyzer = boto3.client("accessanalyzer", region_name=region)
        analyzers = analyzer.list_analyzers(type="ACCOUNT")
        status["iam_access_analyzer"] = "enabled" if analyzers.get("analyzers") else "disabled"
    except Exception as e:
        status["iam_access_analyzer"] = "error"
        print(f"IAM Access Analyzer check failed: {e}")

    return {"region": region, "services": status}


def handle_get_security_findings(event):
    """Get security findings from AWS Security Hub."""
    severity = event.get("severity")
    max_results = event.get("max_results", 20)

    try:
        securityhub = boto3.client("securityhub")

        filters = {
            "RecordState": [{"Value": "ACTIVE", "Comparison": "EQUALS"}],
            "WorkflowStatus": [{"Value": "NEW", "Comparison": "EQUALS"}],
        }

        if severity:
            filters["SeverityLabel"] = [{"Value": severity.upper(), "Comparison": "EQUALS"}]

        response = securityhub.get_findings(
            Filters=filters,
            MaxResults=min(max_results, 100),
        )

        findings = []
        for finding in response.get("Findings", []):
            resources = finding.get("Resources", [{}])
            findings.append({
                "title": finding.get("Title", ""),
                "severity": finding.get("Severity", {}).get("Label", ""),
                "resource_type": resources[0].get("Type", "") if resources else "",
                "resource_id": resources[0].get("Id", "") if resources else "",
                "description": finding.get("Description", ""),
            })

        return {
            "findings": findings,
            "count": len(findings),
            "severity_filter": severity,
        }
    except Exception as e:
        return {"error": str(e)}


def handle_explore_aws_resources(event):
    """Discover AWS resources across services using AWS Config."""
    resource_type = event.get("resource_type")
    max_results = event.get("max_results", 25)

    if not resource_type:
        return {"error": "resource_type parameter is required (e.g. 'AWS::EC2::Instance', 'AWS::S3::Bucket')"}

    try:
        config = boto3.client("config")

        response = config.list_discovered_resources(
            resourceType=resource_type,
            limit=min(max_results, 100),
        )

        resources = []
        for resource in response.get("resourceIdentifiers", []):
            resources.append({
                "resource_type": resource.get("resourceType", ""),
                "resource_id": resource.get("resourceId", ""),
                "resource_name": resource.get("resourceName", ""),
            })

        return {
            "resource_type": resource_type,
            "resources": resources,
            "count": len(resources),
        }
    except Exception as e:
        return {"error": str(e)}


def handle_get_resource_compliance(event):
    """Get compliance status for AWS resources from AWS Config."""
    resource_type = event.get("resource_type")
    compliance_type = event.get("compliance_type")

    try:
        config = boto3.client("config")

        params = {}
        if resource_type:
            params["ResourceType"] = resource_type
        if compliance_type:
            params["ComplianceTypes"] = [compliance_type.upper()]

        response = config.describe_compliance_by_resource(**params)

        evaluations = []
        for result in response.get("ComplianceByResources", []):
            evaluations.append({
                "resource_type": result.get("ResourceType", ""),
                "resource_id": result.get("ResourceId", ""),
                "compliance_type": result.get("Compliance", {}).get("ComplianceType", ""),
            })

        return {
            "evaluations": evaluations,
            "count": len(evaluations),
            "resource_type_filter": resource_type,
            "compliance_type_filter": compliance_type,
        }
    except Exception as e:
        return {"error": str(e)}
