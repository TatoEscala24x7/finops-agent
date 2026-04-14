"""
AWS Billing & Cost Management MCP Server - Lambda Implementation for Amazon Bedrock AgentCore Gateway

Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
SPDX-License-Identifier: MIT-0

This is a custom Lambda implementation inspired by the AWSlabs Billing & Cost Management
MCP Server (https://awslabs.github.io/mcp/servers/billing-cost-management-mcp-server).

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

Tools (adds value beyond cost_explorer MCP server):
- get_free_tier_usage: Check Free Tier usage and limits
- describe_budgets: List AWS Budgets for the account
- get_anomalies: Detect cost anomalies in a date range
- get_cost_categories: List Cost Categories defined in the account
- get_reservation_coverage: Analyze reservation coverage across services
- get_savings_plans_coverage: Analyze Savings Plans coverage
- get_savings_plans_utilization: Check Savings Plans utilization rates
- get_reservation_purchase_recommendation: Get RI purchase recommendations

Architecture:
    Client (QuickSight) -> Gateway (OAuth+MCP) -> Lambda (JSON) -> AWS Billing APIs

Required IAM Permissions:
- freetier:GetFreeTierUsage
- budgets:ViewBudget
- ce:GetAnomalies
- ce:GetCostCategories
- ce:GetReservationCoverage
- ce:GetSavingsPlansCoverage
- ce:GetSavingsPlansUtilization
- ce:GetReservationPurchaseRecommendation
- sts:GetCallerIdentity
"""

import json
import re
from datetime import datetime, timedelta

import boto3

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

VALID_GRANULARITIES = {"DAILY", "MONTHLY", "HOURLY"}


def validate_date(value, param_name):
    """Validate date is in YYYY-MM-DD format."""
    if value and not DATE_PATTERN.match(value):
        return f"{param_name} must be in YYYY-MM-DD format, got: {value}"
    return None


def default_date_range():
    """Return default last-30-days date range."""
    today = datetime.utcnow()
    end_date = today.strftime("%Y-%m-%d")
    start_date = (today - timedelta(days=30)).strftime("%Y-%m-%d")
    return start_date, end_date


# Cross-account support - shared module is packaged alongside lambda_function.py
try:
    from shared.cross_account import get_aws_client
except ImportError:
    # Fallback for single-account mode (shared module not present)
    def get_aws_client(service_name, region_name=None, **kwargs):
        client_kwargs = {"region_name": region_name} if region_name else {}
        client_kwargs.update(kwargs)
        return boto3.client(service_name, **client_kwargs)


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
        "get_free_tier_usage": handle_get_free_tier_usage,
        "describe_budgets": handle_describe_budgets,
        "get_anomalies": handle_get_anomalies,
        "get_cost_categories": handle_get_cost_categories,
        "get_reservation_coverage": handle_get_reservation_coverage,
        "get_savings_plans_coverage": handle_get_savings_plans_coverage,
        "get_savings_plans_utilization": handle_get_savings_plans_utilization,
        "get_reservation_purchase_recommendation": handle_get_reservation_purchase_recommendation,
    }

    handler = handlers.get(tool_name)
    if handler:
        return handler(event)
    else:
        return {"error": f"Unknown tool: {tool_name}", "available_tools": list(handlers.keys())}


def handle_get_free_tier_usage(event):
    """Check AWS Free Tier usage and limits."""
    try:
        freetier = boto3.client("freetier")
        response = freetier.get_free_tier_usage()

        usage_items = []
        for item in response.get("freeTierUsages", []):
            usage_items.append({
                "service": item.get("service"),
                "operation": item.get("operation"),
                "usage_type": item.get("usageType"),
                "limit": item.get("limit"),
                "actual_usage": item.get("actualUsageAmount"),
                "forecasted_usage": item.get("forecastedUsageAmount"),
                "free_tier_type": item.get("freeTierType"),
                "unit": item.get("unit"),
                "description": item.get("description"),
            })

        return {
            "free_tier_usages": usage_items,
            "count": len(usage_items),
        }
    except Exception as e:
        return {"error": str(e)}


def handle_describe_budgets(event):
    """List AWS Budgets for the account."""
    try:
        sts = boto3.client("sts")
        account_id = sts.get_caller_identity()["Account"]

        budgets_client = boto3.client("budgets")
        response = budgets_client.describe_budgets(AccountId=account_id)

        budgets = []
        for budget in response.get("Budgets", []):
            budget_limit = budget.get("BudgetLimit", {})
            actual_spend = budget.get("CalculatedSpend", {}).get("ActualSpend", {})
            forecasted_spend = budget.get("CalculatedSpend", {}).get("ForecastedSpend", {})
            budgets.append({
                "name": budget.get("BudgetName"),
                "type": budget.get("BudgetType"),
                "limit_amount": budget_limit.get("Amount"),
                "limit_unit": budget_limit.get("Unit"),
                "actual_spend_amount": actual_spend.get("Amount"),
                "actual_spend_unit": actual_spend.get("Unit"),
                "forecasted_spend_amount": forecasted_spend.get("Amount"),
                "forecasted_spend_unit": forecasted_spend.get("Unit"),
                "time_unit": budget.get("TimeUnit"),
                "time_period": {
                    "start": str(budget.get("TimePeriod", {}).get("Start", "")),
                    "end": str(budget.get("TimePeriod", {}).get("End", "")),
                },
            })

        return {
            "account_id": account_id,
            "budgets": budgets,
            "count": len(budgets),
        }
    except Exception as e:
        return {"error": str(e)}


def handle_get_anomalies(event):
    """Detect cost anomalies in a date range."""
    start_date = event.get("start_date")
    end_date = event.get("end_date")

    for name, val in [("start_date", start_date), ("end_date", end_date)]:
        err = validate_date(val, name)
        if err:
            return {"error": err}

    # Default to last 30 days if not specified
    if not start_date or not end_date:
        start_date, end_date = default_date_range()

    ce = get_aws_client("ce")

    try:
        response = ce.get_anomalies(
            DateInterval={"StartDate": start_date, "EndDate": end_date},
            MaxResults=20,
        )

        anomalies = []
        for anomaly in response.get("Anomalies", []):
            impact = anomaly.get("Impact", {})
            root_causes = []
            for cause in anomaly.get("RootCauses", []):
                root_causes.append({
                    "service": cause.get("Service"),
                    "region": cause.get("Region"),
                    "linked_account": cause.get("LinkedAccount"),
                    "usage_type": cause.get("UsageType"),
                })
            anomalies.append({
                "anomaly_id": anomaly.get("AnomalyId"),
                "start_date": anomaly.get("AnomalyStartDate"),
                "end_date": anomaly.get("AnomalyEndDate"),
                "max_impact": impact.get("MaxImpact"),
                "total_actual_spend": impact.get("TotalActualSpend"),
                "total_expected_spend": impact.get("TotalExpectedSpend"),
                "total_impact": impact.get("TotalImpact"),
                "total_impact_percentage": impact.get("TotalImpactPercentage"),
                "root_causes": root_causes,
                "feedback": anomaly.get("Feedback"),
            })

        return {
            "date_interval": {"start": start_date, "end": end_date},
            "anomalies": anomalies,
            "count": len(anomalies),
        }
    except Exception as e:
        return {"error": str(e)}


def handle_get_cost_categories(event):
    """List Cost Categories defined in the account."""
    start_date = event.get("start_date")
    end_date = event.get("end_date")

    for name, val in [("start_date", start_date), ("end_date", end_date)]:
        err = validate_date(val, name)
        if err:
            return {"error": err}

    # Default to last 30 days if not specified
    if not start_date or not end_date:
        start_date, end_date = default_date_range()

    ce = get_aws_client("ce")

    try:
        response = ce.get_cost_categories(
            TimePeriod={"Start": start_date, "End": end_date},
        )

        categories = response.get("CostCategoryNames", [])
        return {
            "time_period": {"start": start_date, "end": end_date},
            "cost_categories": categories,
            "count": len(categories),
            "total_size": response.get("TotalSize", 0),
        }
    except Exception as e:
        return {"error": str(e)}


def handle_get_reservation_coverage(event):
    """Analyze reservation coverage across services."""
    start_date = event.get("start_date")
    end_date = event.get("end_date")
    granularity = event.get("granularity", "MONTHLY")
    group_by = event.get("group_by", ["SERVICE"])

    if granularity not in VALID_GRANULARITIES:
        return {"error": f"Invalid granularity: {granularity}. Valid values: {sorted(VALID_GRANULARITIES)}"}
    for name, val in [("start_date", start_date), ("end_date", end_date)]:
        err = validate_date(val, name)
        if err:
            return {"error": err}

    # Default to last 30 days if not specified
    if not start_date or not end_date:
        start_date, end_date = default_date_range()

    if isinstance(group_by, str):
        group_by = [group_by]

    ce = get_aws_client("ce")

    try:
        response = ce.get_reservation_coverage(
            TimePeriod={"Start": start_date, "End": end_date},
            Granularity=granularity,
            GroupBy=[{"Type": "DIMENSION", "Key": dim} for dim in group_by],
        )

        coverage_by_time = []
        for period in response.get("CoveragesByTime", []):
            groups = []
            for group in period.get("Groups", []):
                coverage = group.get("Coverage", {})
                groups.append({
                    "attributes": group.get("Attributes", {}),
                    "coverage_hours": coverage.get("CoverageHours", {}),
                    "coverage_normalized_units": coverage.get("CoverageNormalizedUnits", {}),
                    "coverage_cost": coverage.get("CoverageCost", {}),
                })
            coverage_by_time.append({
                "time_period": period.get("TimePeriod"),
                "total": period.get("Total", {}),
                "groups": groups,
            })

        return {
            "time_period": {"start": start_date, "end": end_date},
            "granularity": granularity,
            "coverage_by_time": coverage_by_time,
            "total": response.get("Total", {}),
        }
    except Exception as e:
        return {"error": str(e)}


def handle_get_savings_plans_coverage(event):
    """Analyze Savings Plans coverage."""
    start_date = event.get("start_date")
    end_date = event.get("end_date")
    granularity = event.get("granularity", "MONTHLY")
    group_by = event.get("group_by", ["SERVICE"])

    if granularity not in VALID_GRANULARITIES:
        return {"error": f"Invalid granularity: {granularity}. Valid values: {sorted(VALID_GRANULARITIES)}"}
    for name, val in [("start_date", start_date), ("end_date", end_date)]:
        err = validate_date(val, name)
        if err:
            return {"error": err}

    # Default to last 30 days if not specified
    if not start_date or not end_date:
        start_date, end_date = default_date_range()

    if isinstance(group_by, str):
        group_by = [group_by]

    ce = get_aws_client("ce")

    try:
        response = ce.get_savings_plans_coverage(
            TimePeriod={"Start": start_date, "End": end_date},
            Granularity=granularity,
            GroupBy=[{"Type": "DIMENSION", "Key": dim} for dim in group_by],
        )

        coverage_by_time = []
        for period in response.get("SavingsPlansCoverages", []):
            coverage = period.get("Coverage", {})
            coverage_by_time.append({
                "time_period": period.get("TimePeriod"),
                "attributes": period.get("Attributes", {}),
                "spend_covered_by_savings_plans": coverage.get("SpendCoveredBySavingsPlans"),
                "on_demand_cost": coverage.get("OnDemandCost"),
                "total_cost": coverage.get("TotalCost"),
                "coverage_percentage": coverage.get("CoveragePercentage"),
            })

        return {
            "time_period": {"start": start_date, "end": end_date},
            "granularity": granularity,
            "savings_plans_coverages": coverage_by_time,
        }
    except Exception as e:
        return {"error": str(e)}


def handle_get_savings_plans_utilization(event):
    """Check Savings Plans utilization rates."""
    start_date = event.get("start_date")
    end_date = event.get("end_date")
    granularity = event.get("granularity", "MONTHLY")

    if granularity not in VALID_GRANULARITIES:
        return {"error": f"Invalid granularity: {granularity}. Valid values: {sorted(VALID_GRANULARITIES)}"}
    for name, val in [("start_date", start_date), ("end_date", end_date)]:
        err = validate_date(val, name)
        if err:
            return {"error": err}

    # Default to last 30 days if not specified
    if not start_date or not end_date:
        start_date, end_date = default_date_range()

    ce = get_aws_client("ce")

    try:
        response = ce.get_savings_plans_utilization(
            TimePeriod={"Start": start_date, "End": end_date},
            Granularity=granularity,
        )

        utilization_by_time = []
        for period in response.get("SavingsPlansUtilizationsByTime", []):
            utilization = period.get("Utilization", {})
            savings = period.get("Savings", {})
            amortized = period.get("AmortizedCommitment", {})
            utilization_by_time.append({
                "time_period": period.get("TimePeriod"),
                "utilization_percentage": utilization.get("UtilizationPercentage"),
                "total_commitment": utilization.get("TotalCommitment"),
                "used_commitment": utilization.get("UsedCommitment"),
                "unused_commitment": utilization.get("UnusedCommitment"),
                "net_savings": savings.get("NetSavings"),
                "on_demand_cost_equivalent": savings.get("OnDemandCostEquivalent"),
                "total_amortized_commitment": amortized.get("TotalAmortizedCommitment"),
            })

        total = response.get("Total", {})
        total_utilization = total.get("Utilization", {})
        total_savings = total.get("Savings", {})

        return {
            "time_period": {"start": start_date, "end": end_date},
            "granularity": granularity,
            "utilization_by_time": utilization_by_time,
            "total": {
                "utilization_percentage": total_utilization.get("UtilizationPercentage"),
                "total_commitment": total_utilization.get("TotalCommitment"),
                "used_commitment": total_utilization.get("UsedCommitment"),
                "unused_commitment": total_utilization.get("UnusedCommitment"),
                "net_savings": total_savings.get("NetSavings"),
                "on_demand_cost_equivalent": total_savings.get("OnDemandCostEquivalent"),
            },
        }
    except Exception as e:
        return {"error": str(e)}


def handle_get_reservation_purchase_recommendation(event):
    """Get Reserved Instance purchase recommendations for a service."""
    service = event.get("service")
    lookback_period = event.get("lookback_period_in_days", "SIXTY_DAYS")
    term_in_years = event.get("term_in_years", "ONE_YEAR")
    payment_option = event.get("payment_option", "NO_UPFRONT")

    if not service:
        return {"error": "service parameter is required (e.g., 'Amazon Elastic Compute Cloud - Compute')"}

    valid_lookback = {"SEVEN_DAYS", "THIRTY_DAYS", "SIXTY_DAYS"}
    valid_terms = {"ONE_YEAR", "THREE_YEARS"}
    valid_payment = {"NO_UPFRONT", "PARTIAL_UPFRONT", "ALL_UPFRONT", "LIGHT_UTILIZATION", "MEDIUM_UTILIZATION", "HEAVY_UTILIZATION"}

    if lookback_period not in valid_lookback:
        return {"error": f"Invalid lookback_period_in_days: {lookback_period}. Valid values: {sorted(valid_lookback)}"}
    if term_in_years not in valid_terms:
        return {"error": f"Invalid term_in_years: {term_in_years}. Valid values: {sorted(valid_terms)}"}
    if payment_option not in valid_payment:
        return {"error": f"Invalid payment_option: {payment_option}. Valid values: {sorted(valid_payment)}"}

    ce = get_aws_client("ce")

    try:
        response = ce.get_reservation_purchase_recommendation(
            Service=service,
            LookbackPeriodInDays=lookback_period,
            TermInYears=term_in_years,
            PaymentOption=payment_option,
        )

        recommendations = []
        for rec in response.get("Recommendations", []):
            details = []
            for detail in rec.get("RecommendationDetails", []):
                instance_details = detail.get("InstanceDetails", {})
                details.append({
                    "instance_details": instance_details,
                    "recommended_number_of_instances": detail.get("RecommendedNumberOfInstancesToPurchase"),
                    "recommended_normalized_units": detail.get("RecommendedNormalizedUnitsToPurchase"),
                    "minimum_number_of_instances": detail.get("MinimumNumberOfInstancesUsedPerHour"),
                    "maximum_number_of_instances": detail.get("MaximumNumberOfInstancesUsedPerHour"),
                    "average_number_of_instances": detail.get("AverageNumberOfInstancesUsedPerHour"),
                    "average_utilization": detail.get("AverageUtilization"),
                    "estimated_monthly_savings_amount": detail.get("EstimatedMonthlySavingsAmount"),
                    "estimated_monthly_savings_percentage": detail.get("EstimatedMonthlySavingsPercentage"),
                    "estimated_monthly_on_demand_cost": detail.get("EstimatedMonthlyOnDemandCost"),
                    "estimated_reservation_cost": detail.get("EstimatedReservationCostForLookbackPeriod"),
                    "upfront_cost": detail.get("UpfrontCost"),
                    "recurring_standard_monthly_cost": detail.get("RecurringStandardMonthlyCost"),
                })
            summary = rec.get("RecommendationSummary", {})
            recommendations.append({
                "account_scope": rec.get("AccountScope"),
                "lookback_period": rec.get("LookbackPeriodInDays"),
                "term_in_years": rec.get("TermInYears"),
                "payment_option": rec.get("PaymentOption"),
                "service_specification": rec.get("ServiceSpecification"),
                "details": details,
                "summary": {
                    "total_estimated_monthly_savings": summary.get("TotalEstimatedMonthlySavingsAmount"),
                    "total_estimated_monthly_savings_percentage": summary.get("TotalEstimatedMonthlySavingsPercentage"),
                    "currency_code": summary.get("CurrencyCode"),
                },
            })

        return {
            "service": service,
            "lookback_period": lookback_period,
            "term_in_years": term_in_years,
            "payment_option": payment_option,
            "recommendations": recommendations,
        }
    except Exception as e:
        return {"error": str(e)}
