# Guía de Configuración

Esta guía detalla todas las opciones de configuración del AWS FinOps Agent. Está dirigida a ingenieros DevOps y administradores de plataforma que necesitan desplegar y mantener la infraestructura. Para una visión general del proyecto, consulte el [README](../README.md). Para la arquitectura técnica, consulte [Arquitectura](architecture.md).

## Archivos de Configuración

### terraform/config/.env

Credenciales de AWS y región para los comandos del Makefile.

```bash
AWS_PROFILE=default
AWS_REGION=us-east-1
```

### terraform/config/terraform.tfvars

Configuración principal de Terraform. Se crea a partir de `terraform.tfvars.example` mediante `make setup`.

#### Configuración de CUR (Obligatoria)

**Debe** configurar estas variables para que coincidan con su exportación de CUR 2.0. Encuentre estos valores en el [AWS Glue Data Catalog](https://docs.aws.amazon.com/glue/latest/dg/catalog-and-crawler.html) o en la consola de Athena.

> **Seguridad de S3**: Su bucket de S3 para CUR debe tener habilitado el Bloqueo de Acceso Público, cifrado del lado del servidor (SSE-S3 o SSE-KMS), versionado y una política de bucket que requiera TLS (`aws:SecureTransport`). Consulte [SECURITY.md](../SECURITY.md#s3-security-requirements) para más detalles.

```hcl
# CUR (Cost and Usage Report) Configuration
cur_bucket_name            = "your-cur-bucket"      # S3 bucket containing CUR data
cur_database_name          = "your_cur_database"    # AWS Glue/Athena database name
cur_table_name             = "your_cur_table"       # AWS Glue/Athena table name
cur_athena_output_location = ""                     # Optional: custom S3 path for Athena results
                                                    # Defaults to s3://{cur_bucket}/athena-results/
```

Para encontrar los nombres de su base de datos y tabla de CUR:
1. Vaya a la Consola de AWS → Athena → Editor de Consultas
2. En el panel izquierdo, busque en "Data" → "AwsDataCatalog"
3. Encuentre la base de datos (generalmente con un nombre como `athenacurcfn_your_report_name`)
4. La tabla normalmente lleva el nombre de su exportación de CUR

#### Otras Configuraciones

```hcl
# Project settings
project_name = "finops-mcp"
aws_region   = "us-east-1"

# MCP Server version from AWS Marketplace
mcp_server_image_version = "1.2.0"

# Lambda settings
lambda_timeout     = 30
lambda_memory_size = 256

# Gateway authentication: CUSTOM_JWT (Federate), AWS_IAM, or NONE
gateway_auth_type = "CUSTOM_JWT"

# JWT Configuration (required when gateway_auth_type = CUSTOM_JWT)
jwt_discovery_url     = "https://your-idp.example.com/.well-known/openid-configuration"
jwt_allowed_audiences = ["your-audience-id"]
jwt_allowed_clients   = []  # Empty = allow all clients

# Runtime permissions (what AWS APIs the MCP server can access)
runtime_aws_policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"

# Resource tags
tags = {
  Owner       = "your-alias"
  CostCenter  = "your-cost-center"
  auto-delete = "no"
}
```

## Opciones de Autenticación

### CUSTOM_JWT - Recomendado

Utiliza un proveedor de identidad compatible con OIDC para autenticación basada en JWT.

```hcl
gateway_auth_type     = "CUSTOM_JWT"
jwt_discovery_url     = "https://your-idp.example.com/.well-known/openid-configuration"
jwt_allowed_audiences = ["your-audience-id"]
```

### AWS_IAM

Utiliza AWS IAM para autenticación (firma SigV4).

```hcl
gateway_auth_type = "AWS_IAM"
```

### NONE

Sin autenticación. **No usar en producción** — esto expone el gateway a acceso no autenticado.

```hcl
gateway_auth_type = "NONE"
```

## Permisos del Runtime

Por defecto, el servidor MCP tiene `ReadOnlyAccess` más permisos de escritura para servicios específicos.

### Permisos Predeterminados

| Servicio | Permisos | Propósito |
|----------|----------|-----------|
| AWS APIs | ReadOnlyAccess | Acceso de lectura a la mayoría de los servicios de AWS |
| Athena | StartQueryExecution, StopQueryExecution | Ejecutar consultas de Athena |
| S3 | PutObject, GetBucketLocation | Escribir resultados de consultas de Athena |

Los permisos de escritura en S3 están limitados a buckets que coincidan con los patrones `*-athena-results` y `*-cur-*`.

### Permisos de la Lambda de Pricing

La Lambda `pricing-mcp` tiene un rol IAM independiente con permisos específicos para la API de AWS Pricing:

| Acción | Propósito |
|--------|-----------|
| `pricing:DescribeServices` | Listar servicios disponibles en el catálogo de precios |
| `pricing:GetAttributeValues` | Obtener valores válidos para filtros de precios |
| `pricing:GetProducts` | Consultar precios con filtros específicos |
| `pricing:ListPriceLists` | Listar archivos de precios disponibles para descarga |
| `pricing:GetPriceListFileUrl` | Obtener URLs de descarga de datos de precios en lote |

Estas acciones son de solo lectura y no generan costos adicionales. La API de Pricing no soporta permisos a nivel de recurso, por lo que el recurso es `"*"`.

### Personalización de Permisos

```hcl
# More permissions (use with caution)
runtime_aws_policy_arn = "arn:aws:iam::aws:policy/PowerUserAccess"

# Custom policy
runtime_aws_policy_arn = "arn:aws:iam::123456789012:policy/MyCustomPolicy"
```

## Módulos Opcionales

### Well-Architected Security Assessment

Habilita la evaluación de postura de seguridad según el pilar de seguridad del AWS Well-Architected Framework. Requiere que los servicios de seguridad (GuardDuty, Security Hub, Inspector, AWS Config) estén habilitados en la cuenta.

```hcl
# Well-Architected Security Assessment (requires GuardDuty, Security Hub, Inspector, Config)
# enable_wa_security = false
```

## Comandos Make

| Comando | Descripción |
|---------|-------------|
| `make help` | Mostrar todos los comandos disponibles |
| `make setup` | Copiar configuraciones de ejemplo e inicializar |
| `make init` | Inicializar Terraform |
| `make plan` | Mostrar el plan de ejecución |
| `make apply` | Aplicar cambios (con confirmación) |
| `make apply-auto` | Aplicar cambios (aprobación automática) |
| `make deploy` | Despliegue completo (apply + actualizar esquemas de herramientas) |
| `make update-schemas` | Actualizar esquemas de herramientas del Gateway (ejecutar después de apply) |
| `make test-lambdas` | Probar todas las funciones Lambda de MCP |
| `make destroy` | Destruir todos los recursos |
| `make output` | Mostrar salidas (endpoint del gateway, etc.) |
| `make fmt` | Formatear archivos de Terraform |
| `make validate` | Validar la configuración |
| `make lint` | Ejecutar verificaciones de tflint |
| `make check` | Ejecutar formateo, validación y linting |

## Salidas

Después del despliegue, ejecute `make output` para obtener:

| Salida | Descripción |
|--------|-------------|
| `gateway_endpoint` | URL del endpoint MCP para configuración de clientes |
| `gateway_id` | Identificador del AgentCore Gateway |
| `runtime_arn` | ARN del AgentCore Runtime |
| `lambda_function_arn` | ARN de la función Lambda proxy |
| `mcp_pricing_lambda_arn` | ARN de la función Lambda de Pricing MCP |
| `mcp_client_config` | Configuración de ejemplo para clientes MCP |

Ejemplo:

```
gateway_endpoint = "https://your-gateway-id.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"
gateway_id = "your-gateway-id"
mcp_client_config = {
  "auth_type" = "CUSTOM_JWT"
  "gateway_endpoint" = "https://your-gateway-id.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"
  "target_name" = "finops-mcp-lambda-target"
}
```

## Configuración de n8n entre Cuentas

Para permitir que los flujos de trabajo de n8n desde otra cuenta de AWS invoquen la Lambda cur-analyst:

Agregue a `terraform/config/.env`:

```bash
TF_VAR_n8n_cross_account_id=123456789012
```

Consulte la [Guía de Integración con n8n](n8n-integration.md) para instrucciones completas de configuración.
