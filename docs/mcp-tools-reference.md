# Referencia de Herramientas MCP

Este documento describe las 33+ herramientas MCP disponibles en el AWS FinOps Agent, organizadas por destino del Gateway. Cada destino es una función Lambda independiente con su propio rol IAM y permisos específicos.

**¿Cómo elegir la herramienta correcta?**
- Para consultas rápidas de costos actuales → use **Cost Explorer MCP**
- Para análisis profundo con SQL sobre datos de facturación → use **Athena MCP**
- Para informes mensuales completos con un solo comando → use **CUR Analyst MCP**
- Para conocer precios públicos de servicios AWS antes de aprovisionar → use **Pricing MCP**
- Para operaciones AWS no cubiertas por las herramientas especializadas → use **AWS API MCP**
- Para presupuestos, anomalías y análisis de Savings Plans/RI → use **Billing MCP**
- Para consultar documentación oficial de AWS → use **AWS Documentation MCP**
- Para evaluación de seguridad según Well-Architected (opcional) → use **WA Security MCP**

## AWS API MCP Server (vía lambda-proxy)

**Target Name**: `<project_name>-lambda-target`

La Lambda `lambda-proxy` reenvía las solicitudes MCP al **AgentCore Runtime**, que aloja el contenedor `aws-api-mcp-server` del AWS Marketplace.

| Tool | Descripción |
|------|-------------|
| `call_aws` | Ejecutar comandos de AWS CLI |
| `suggest_aws_commands` | Obtener sugerencias de comandos de AWS CLI |

## Cost Explorer MCP

**Target Name**: `cost-explorer-mcp`

Lambda que implementa el protocolo MCP para la API de AWS Cost Explorer.

| Tool | Descripción |
|------|-------------|
| `get_today_date` | Obtener la fecha actual para cálculos de períodos de tiempo |
| `get_dimension_values` | Obtener los valores disponibles para una dimensión (SERVICE, REGION, etc.) |
| `get_tag_values` | Obtener los valores disponibles para una clave de etiqueta |
| `get_cost_and_usage` | Recuperar datos de costos y uso con filtrado/agrupación |
| `get_cost_and_usage_comparisons` | Comparar costos entre dos períodos de tiempo |
| `get_cost_forecast` | Generar pronósticos de costos |

## Athena MCP

**Target Name**: `athena-mcp`

Lambda que implementa el protocolo MCP para consultas de AWS Athena.

| Tool | Descripción |
|------|-------------|
| `start_query_execution` | Iniciar una consulta SQL en Athena |
| `get_query_execution` | Obtener el estado y los detalles de una consulta |
| `get_query_results` | Obtener los resultados de una consulta completada |
| `list_query_executions` | Listar las ejecuciones de consultas recientes |
| `list_databases` | Listar las bases de datos en un catálogo de datos |
| `list_tables` | Listar las tablas en una base de datos |
| `get_table_metadata` | Obtener los metadatos detallados de una tabla |
| `stop_query_execution` | Cancelar una consulta en ejecución |

## CUR Analyst MCP

**Target Name**: `cur-analyst-mcp`

Lambda que implementa el protocolo MCP para análisis integral de costos combinando la API de Cost Explorer y consultas Athena CUR 2.0.

Esta es la herramienta más potente para profesionales FinOps que necesitan generar informes mensuales completos. Con una sola invocación, ejecuta 20 consultas automáticas que cubren tendencias, desglose por servicio/cuenta/región, Savings Plans, Reserved Instances y pronósticos.

| Tool | Descripción |
|------|-------------|
| `analyze_cur` | Ejecutar un análisis integral de costos para informes mensuales |

### Parámetros de analyze_cur

```json
{}
```
Utiliza el mes actual vs. el mes anterior (por defecto).

```json
{"report_month": "2024-12", "compare_month": "2024-11"}
```
Especificar los meses de forma explícita.

### Qué devuelve analyze_cur

**API de Cost Explorer (5 consultas):**
- Tendencias mensuales por cuenta (6 meses)
- Tendencias mensuales por servicio (6 meses)
- Mes actual por cuenta/servicio/región

**API de Savings y RI (5 consultas):**
- Cobertura y utilización de Savings Plans (6 meses)
- Cobertura y utilización de Reserved Instances (6 meses)
- Pronóstico de costos

**Athena CUR 2.0 (10 consultas):**
- Totales mensuales, servicio por cuenta, servicios principales
- Desglose por región/cuenta, tipos de cargo
- Tendencias diarias, tipos de uso, opciones de compra
- Ahorros de RI/SP, tipos de instancia

Los resultados se agregan y optimizan para los límites de tamaño de respuesta del Gateway.

---

## Pricing MCP

**Target Name**: `pricing-mcp`

Lambda que implementa el protocolo MCP para la API de AWS Pricing, proporcionando acceso a datos de precios en tiempo real.

| Tool | Descripción |
|------|-------------|
| `get_pricing_service_codes` | Listar los códigos de servicio AWS disponibles en la API de Price List |
| `get_pricing_service_attributes` | Obtener los atributos filtrables disponibles para un servicio |
| `get_pricing_attribute_values` | Obtener los valores válidos para un atributo de filtro de precios |
| `get_pricing` | Obtener información detallada de precios con filtros opcionales |
| `get_price_list_urls` | Obtener URLs de descarga para archivos de datos de precios en lote |

### Flujo de Trabajo Recomendado

La API de Pricing requiere un flujo de descubrimiento progresivo. No es posible consultar precios sin conocer primero los códigos de servicio y los valores válidos de los filtros.

```
1. get_pricing_service_codes          → Descubrir el código del servicio (ej: "AmazonEC2")
2. get_pricing_service_attributes     → Ver dimensiones filtrables (ej: "instanceType", "location")
3. get_pricing_attribute_values       → Obtener valores válidos (ej: "m5.large", "t3.micro")
4. get_pricing                        → Consultar precios con filtros específicos
```

**Ejemplo práctico:** Para conocer el precio On-Demand de una instancia EC2 m5.large en us-east-1:
```json
{
  "service_code": "AmazonEC2",
  "region": "us-east-1",
  "filters": [
    {"Field": "instanceType", "Type": "TERM_MATCH", "Value": "m5.large"},
    {"Field": "tenancy", "Type": "TERM_MATCH", "Value": "Shared"},
    {"Field": "operatingSystem", "Type": "TERM_MATCH", "Value": "Linux"},
    {"Field": "preInstalledSw", "Type": "TERM_MATCH", "Value": "NA"},
    {"Field": "capacitystatus", "Type": "TERM_MATCH", "Value": "Used"}
  ]
}
```

**Nota importante:** La API de Pricing solo está disponible en las regiones `us-east-1` y `ap-south-1`. La Lambda se conecta automáticamente a `us-east-1` independientemente de la región de despliegue. Todas las llamadas a la API de Pricing son gratuitas.

---

## Billing & Cost Management MCP

**Target Name**: `billing-mcp`

Lambda que implementa el protocolo MCP para capacidades avanzadas de gestión de costos y facturación de AWS, complementando las herramientas de Cost Explorer MCP con funcionalidades adicionales como presupuestos, detección de anomalías, y análisis de Savings Plans y Reserved Instances.

| Tool | Descripción |
|------|-------------|
| `get_free_tier_usage` | Verificar el uso y los límites del Free Tier de AWS |
| `describe_budgets` | Listar los presupuestos de AWS configurados en la cuenta |
| `get_anomalies` | Detectar anomalías de costos en un rango de fechas |
| `get_cost_categories` | Listar las categorías de costos definidas en la cuenta |
| `get_reservation_coverage` | Analizar la cobertura de Reserved Instances por servicio |
| `get_savings_plans_coverage` | Analizar la cobertura de Savings Plans |
| `get_savings_plans_utilization` | Verificar las tasas de utilización de Savings Plans |
| `get_reservation_purchase_recommendation` | Obtener recomendaciones de compra de Reserved Instances |

## AWS Documentation MCP

**Target Name**: `aws-docs-mcp`

Lambda que proporciona acceso a la documentación oficial de AWS. No requiere permisos IAM ya que funciona mediante llamadas HTTP a la API de búsqueda de documentación de AWS.

| Tool | Descripción |
|------|-------------|
| `search_documentation` | Buscar en la documentación de AWS usando la API oficial de búsqueda |
| `read_documentation` | Obtener el contenido de una página de documentación de AWS |
| `recommend` | Obtener recomendaciones de contenido relacionado para una página de documentación |

## Well-Architected Security MCP (Opcional)

**Target Name**: `wa-security-mcp`

Lambda opcional para evaluación de postura de seguridad según el pilar de seguridad del AWS Well-Architected Framework. Se habilita con `enable_wa_security = true` en la configuración de Terraform. Requiere que los servicios de seguridad (GuardDuty, Security Hub, Inspector, AWS Config) estén habilitados en la cuenta.

| Tool | Descripción |
|------|-------------|
| `check_security_services` | Verificar el estado operativo de los servicios de seguridad de AWS |
| `get_security_findings` | Obtener hallazgos de seguridad desde AWS Security Hub |
| `explore_aws_resources` | Descubrir recursos de AWS a través de AWS Config |
| `get_resource_compliance` | Obtener el estado de cumplimiento de recursos desde AWS Config |

---

## Test MCP (Dummy)

**Target Name**: `test-mcp`

Lambda de prueba para verificación del Gateway. No está destinada para uso en producción.

| Tool | Descripción |
|------|-------------|
| `hello` | Devuelve un mensaje de saludo |
| `echo` | Devuelve el mensaje proporcionado |

---

## Resumen de Cantidad de Herramientas

| Target | Herramientas |
|--------|-------|
| lambda-proxy (aws-api-mcp-server) | 2 |
| cost-explorer-mcp | 6 |
| athena-mcp | 8 |
| cur-analyst-mcp | 1 |
| pricing-mcp | 5 |
| billing-mcp | 8 |
| aws-docs-mcp | 3 |
| wa-security-mcp (opcional) | 4 |
| **Total** | **33 (+4 opcionales)** |

(Excluye las herramientas dummy de test-mcp)
