# AWS FinOps Agent

Un agente habilitado con MCP (Model Context Protocol) para la Gestión Financiera en la Nube (CFM) que proporciona acceso seguro a AWS Cost Explorer, Amazon Athena CUR 2.0 y las APIs de AWS. Se despliega en Amazon Bedrock AgentCore con funciones AWS Lambda y se integra con clientes MCP como QuickSuite y Claude Code.

## Arquitectura

![Diagrama de Arquitectura](docs/images/architecture-diagram.png)

Todos los destinos del Gateway son **funciones Lambda**. La Lambda `lambda-proxy` reenvía las solicitudes al Runtime de Bedrock AgentCore que aloja el contenedor aws-api-mcp-server.

## Modos de Despliegue

El gateway admite dos modos de despliegue, configurados mediante `terraform/config/.env`:

- **Multi-cuenta** (recomendado): Gateway en una cuenta de recopilación de datos, datos CUR en la cuenta de administración/pagador. Configure tanto `TF_VAR_aws_profile` como `TF_VAR_management_account_profile`. Práctica recomendada para configuraciones de AWS Organizations.
- **Cuenta única**: Gateway y datos CUR en la misma cuenta. Configure solo `AWS_PROFILE`. Adecuado para cuentas independientes o pruebas.

El modo multi-cuenta sigue el [enfoque recomendado por AWS](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_best-practices_mgmt-acct.html) de mantener las cargas de trabajo fuera de la cuenta de administración. Es el patrón estándar para los [Paneles de Inteligencia en la Nube de AWS](https://docs.aws.amazon.com/guidance/latest/cloud-intelligence-dashboards/cudos-cid-kpi.html) (CUDOS, CID, KPI):

```
Data Collection Account              Management/Payer Account
┌─────────────────────────┐         ┌─────────────────────────┐
│  CUDOS Dashboard        │         │  IAM Role               │
│  CID Dashboard          │         │  (auto-created)         │
│  KPI Dashboard          │         │                         │
│                         │         │  Cost Explorer API      │
│  AWS FinOps Agent       │────────>│  CUR S3 Bucket          │
│  - cost-explorer-mcp    │ Assume  │  Athena/AWS Glue        │
│  - cur-analyst-mcp      │  Role   │                         │
│  - athena-mcp           │         │                         │
│  - pricing-mcp          │         │                         │
│  - billing-mcp          │         │                         │
│  - aws-docs-mcp         │         │                         │
└─────────────────────────┘         └─────────────────────────┘
```

Un solo `make deploy` crea recursos en ambas cuentas. Para multi-cuenta, Terraform genera automáticamente un [External ID](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-user_externalid.html) para asegurar el rol asumido (almacenado en el estado de Terraform).

## Requisitos Previos

1. **Suscripción en AWS Marketplace** - [Suscríbase a aws-api-mcp-server](https://aws.amazon.com/marketplace/pp/prodview-lqqkwbcraxsgw) (gratuito, acepte los términos). Para despliegues multi-cuenta, suscríbase desde la **cuenta de recopilación de datos**.
2. **Exportación CUR 2.0** - [Cree un Cost and Usage Report 2.0](https://docs.aws.amazon.com/cur/latest/userguide/cur-create.html) exportado a Amazon S3 con la integración de Athena habilitada. Asegúrese de que el bucket S3 tenga habilitado el Bloqueo de Acceso Público y el cifrado del lado del servidor configurado.
3. **Proveedor de Identidad (IdP)** - IdP compatible con OIDC para autenticación JWT (consulte [Configuración del Proveedor de Identidad](#configuración-del-proveedor-de-identidad))
4. **Perfiles de AWS CLI** - [Perfiles con nombre](https://docs.aws.amazon.com/cli/v1/userguide/cli-configure-files.html) configurados para la(s) cuenta(s) de destino
5. **Herramientas** - Terraform >= 1.5.0, [uv](https://docs.astral.sh/uv/), tflint (opcional)


## Inicio Rápido

Esto despliega la infraestructura del AWS FinOps Agent:
- AgentCore Gateway con autenticación JWT
- Funciones AWS Lambda (cost-explorer-mcp, athena-mcp, cur-analyst-mcp, pricing-mcp, billing-mcp, aws-docs-mcp, lambda-proxy)
- Roles y políticas IAM (incluyendo rol multi-cuenta si está configurado)
- AgentCore Runtime (contenedor aws-api-mcp-server)

**No incluido:** QuickSuite requiere configuración manual después del despliegue. Consulte [Configuración del Agente en QuickSuite](docs/quicksuite-agent-setup.md).

```bash
# 1. Initial setup (creates config files from examples)
make setup

# 2. Edit configuration files (see Configuration Files section below)
#    - terraform/config/.env: AWS credentials and cross-account settings
#    - terraform/config/terraform.tfvars: CUR database/table names (REQUIRED)

# 3. Initialize and deploy
make init
make deploy   # Runs: apply-auto + update-schemas

# 4. Get gateway endpoint
make output
```

## ¿Qué Puede Hacer Este Agente?

El AWS FinOps Agent centraliza el acceso a datos financieros de la nube a través de un único gateway MCP. Dependiendo de su rol, estas son las capacidades más relevantes:

**Para profesionales FinOps y analistas de costos:**
- Consultar gastos por servicio, cuenta, región o etiqueta en tiempo real mediante Cost Explorer
- Generar informes mensuales comparativos de costos con un solo comando (`analyze_cur`)
- Analizar datos detallados de CUR 2.0 mediante consultas SQL en Athena
- Consultar precios públicos de cualquier servicio AWS para planificación y estimación de costos
- Monitorear presupuestos de AWS y detectar anomalías de costos automáticamente

**Para arquitectos de soluciones:**
- Evaluar el costo de diferentes configuraciones de infraestructura consultando precios en tiempo real
- Comparar precios entre regiones para decisiones de ubicación de cargas de trabajo
- Acceder a datos de precios en lote (CSV/JSON) para modelado de costos offline
- Consultar documentación oficial de AWS directamente desde el agente para validar decisiones de arquitectura

**Para ingenieros DevOps y plataforma:**
- Despliegue automatizado con Terraform y un solo `make deploy`
- Autenticación JWT integrada con cualquier proveedor OIDC (Okta, Azure AD, Auth0)
- Opción de aislamiento de red mediante VPC con 8 endpoints privados (sin NAT Gateway)
- Integración con n8n para flujos de trabajo automatizados de FinOps
- Evaluación opcional de postura de seguridad según el Well-Architected Framework

**Para desarrolladores que integran clientes MCP:**
- 33+ herramientas MCP disponibles a través de un único endpoint de gateway
- Protocolo MCP estándar compatible con QuickSuite, Claude Code y otros clientes
- Esquemas JSON documentados para cada herramienta en `terraform/tool-schemas/`

## Archivos de Configuración

### terraform/config/.env

Variables de entorno para el Makefile y Terraform. Creado a partir de `.env.example` mediante `make setup`.

**Modo cuenta única** (gateway y datos CUR en la misma cuenta):

```bash
AWS_PROFILE=default
AWS_REGION=us-east-1
```

**Modo multi-cuenta** (recomendado):

```bash
AWS_REGION=us-east-1
AWS_PROFILE=data_collection                    # For Makefile scripts
TF_VAR_aws_profile=data_collection             # Terraform: data collection account
TF_VAR_management_account_profile=root         # Terraform: management/payer account
```

| Variable                            | Descripción                                                                    |
| ----------------------------------- | ------------------------------------------------------------------------------ |
| `AWS_PROFILE`                       | Perfil de AWS CLI para scripts del Makefile (update-schemas, test-lambdas)      |
| `AWS_REGION`                        | Región de AWS para el despliegue                                               |
| `TF_VAR_aws_profile`                | Perfil del proveedor Terraform para la cuenta de recopilación de datos         |
| `TF_VAR_management_account_profile` | Perfil del proveedor Terraform para la cuenta de administración (habilita multi-cuenta) |
| `TF_VAR_n8n_cross_account_id`       | ID de la cuenta AWS donde se ejecuta n8n (opcional)                            |

### terraform/config/terraform.tfvars

Variables de Terraform para la configuración del proyecto. Creado a partir de `terraform.tfvars.example` mediante `make setup`.

**Requerido: Configuración CUR**

Debe configurar estas variables para que coincidan con la configuración de su exportación CUR 2.0. Encuentre estos valores en la consola de AWS Cost and Usage Reports o en su configuración de Athena/AWS Glue:

```hcl
# CUR (Cost and Usage Report) Configuration - REQUIRED
cur_bucket_name            = "your-cur-bucket"      # S3 bucket with CUR 2.0 data
cur_database_name          = "your_cur_database"    # AWS Glue database name (check Athena)
cur_table_name             = "your_cur_table"       # AWS Glue table name (check Athena)
cur_athena_output_location = ""                     # Optional: S3 path for Athena results
                                                    # Defaults to s3://{cur_bucket}/athena-results/
```

> **Importante: Verifique que su tabla de Athena cubra todos los períodos de facturación.** Las exportaciones CUR 2.0 almacenan datos en carpetas particionadas estilo Hive (por ejemplo, `s3://{bucket}/.../data/BILLING_PERIOD=2025-12/`). Algunos AWS Glue Crawlers configuran la ubicación de la tabla a un período de facturación específico en lugar del directorio padre `data/`, lo que hace que Athena solo devuelva ese único mes. Verifique ejecutando:
> ```sql
> SELECT DISTINCT billing_period FROM your_database.your_table ORDER BY billing_period;
> ```
> Si solo aparece un mes, actualice la ubicación de la tabla a la ruta padre:
> ```sql
> ALTER TABLE your_database.your_table SET LOCATION 's3://your-cur-bucket/.../data/';
> ```

**Otras configuraciones:**

```hcl
project_name      = "finops-mcp"           # Prefix for all resources (optional)

# VPC: places Lambdas in a VPC with private subnets and 8 VPC endpoints
# (S3, STS, Logs, Athena, AWS Glue, Cost Explorer, Bedrock AgentCore, Pricing)
# No NAT Gateway needed — all AWS API traffic goes through VPC endpoints
enable_vpc        = true                   # Default: false
# vpc_cidr        = "10.0.0.0/24"         # Default: "10.0.0.0/24"

# Lambda concurrency and log retention
# lambda_reserved_concurrent_executions = 10   # Default: 10
# log_retention_in_days                 = 365  # Default: 365
```

Consulte [Configuración](docs/configuration.md) para todas las opciones.

## Configuración del Proveedor de Identidad

AgentCore Gateway admite tres modos de autenticación: `CUSTOM_JWT`, `AWS_IAM` o `NONE`. Para clientes MCP como QuickSuite, necesitará `CUSTOM_JWT` con un proveedor de identidad compatible con OIDC.

### Requisitos de OAuth para QuickSuite

QuickSuite se conecta a AgentCore Gateway usando OAuth. Necesitará estas credenciales de su IdP:

| Campo             | Descripción                                            |
| ----------------- | ------------------------------------------------------ |
| Client ID         | Identificador de la aplicación OAuth                   |
| Client Secret     | Secreto de la aplicación OAuth                         |
| Token URL         | Endpoint para intercambiar credenciales por tokens     |
| Authorization URL | Endpoint para la autorización del usuario              |

### Ejemplo de Proveedor OIDC

1. Registre una aplicación OAuth en su proveedor de identidad compatible con OIDC
2. Configure el tipo de concesión OAuth (por ejemplo, Client Credentials)
3. Anote el Client ID, Client Secret y la URL de descubrimiento
4. Actualice `terraform/config/terraform.tfvars`:
   ```hcl
   gateway_auth_type     = "CUSTOM_JWT"
   jwt_discovery_url     = "https://your-idp.example.com/.well-known/openid-configuration"
   jwt_allowed_audiences = ["your-audience-id"]
   ```

### Proveedores de Identidad Compatibles

Cualquier IdP compatible con OIDC funciona. Actualice `jwt_discovery_url` y `jwt_allowed_audiences` según corresponda:

- **Okta**: `https://{domain}.okta.com/.well-known/openid-configuration`
- **Azure AD**: `https://login.microsoftonline.com/{tenant-id}/v2.0/.well-known/openid-configuration`
- **Auth0**: `https://{domain}.auth0.com/.well-known/openid-configuration`

## Configuración del Cliente MCP

Después del despliegue, configure su cliente MCP (QuickSuite) para conectarse al gateway. Consulte [Configuración del Agente en QuickSuite](docs/quicksuite-agent-setup.md) para instrucciones detalladas.

## Destinos Disponibles

| Target                         | Herramientas | Descripción                                                  |
| ------------------------------ | ------------ | ------------------------------------------------------------ |
| `<project_name>-lambda-target` | 2            | Ejecución de comandos AWS CLI a través del AgentCore Runtime (aws-api-mcp-server) |
| `cost-explorer-mcp`            | 6            | Consultas de costos y uso en tiempo real: gastos por servicio, comparaciones entre períodos, pronósticos |
| `athena-mcp`                   | 8            | Consultas SQL sobre datos CUR 2.0 en Amazon Athena para análisis detallado de facturación |
| `cur-analyst-mcp`              | 1            | Informes mensuales automatizados que combinan 20 consultas de Cost Explorer y Athena CUR 2.0 |
| `pricing-mcp`                  | 5            | Precios públicos de servicios AWS en tiempo real: catálogo de servicios, filtros por atributo, comparación entre regiones |
| `billing-mcp`                  | 8            | Presupuestos, anomalías de costos, cobertura y utilización de RI/SP, recomendaciones de compra, Free Tier |
| `aws-docs-mcp`                 | 3            | Búsqueda y lectura de documentación oficial de AWS en tiempo real |
| `wa-security-mcp` (opcional)   | 4            | Evaluación de postura de seguridad según Well-Architected Framework (GuardDuty, Security Hub, Inspector, Config) |

## Documentación

| Guía                                                     | Descripción                                                  |
| -------------------------------------------------------- | ------------------------------------------------------------ |
| [Seguridad](SECURITY.md)                                | Controles de seguridad, modelo de responsabilidad compartida, diseño IAM, seguridad de IA (escaneado con Checkov, Semgrep) |
| [Arquitectura](docs/architecture.md)                     | Arquitectura detallada, componentes, estructura del proyecto |
| [Referencia de Herramientas MCP](docs/mcp-tools-reference.md) | Las 33+ herramientas MCP por destino                    |
| [Configuración](docs/configuration.md)                   | tfvars, permisos, comandos make                              |
| [Solución de Problemas](docs/troubleshooting.md)         | Depuración, registros, problemas comunes                     |
| [Integración con n8n](docs/n8n-integration.md)           | Lambda multi-cuenta para flujos de trabajo CFM               |
| [Configuración del Agente en QuickSuite](docs/quicksuite-agent-setup.md) | Configurar el agente CFM en QuickSuite        |

## Pruebas

El proyecto incluye un conjunto de evaluación agéntica construido sobre [RAGAS](https://docs.ragas.io/) que valida las herramientas MCP de extremo a extremo a través del AgentCore Gateway con autenticación JWT. Las pruebas comparan las respuestas de las herramientas contra llamadas directas a la API de AWS (ground truth) y evalúan la corrección de las llamadas a herramientas, la calidad del esquema y la precisión de los datos FinOps.

### Configuración de Pruebas

```bash
# 1. Deploy the stack first
make deploy

# 2. Configure test credentials (GATEWAY_ID, OAuth creds → .env)
make test-setup

# 3. Authenticate and cache a JWT token (opens browser)
make test-token
```

### Ejecución de Pruebas

| Command                              | Descripción                                              |
| ------------------------------------ | -------------------------------------------------------- |
| `make test-evals`                    | Evaluaciones agénticas RAGAS (precisión de herramientas, F1, calidad de esquema) |
| `make test-ground-truth`             | Pruebas diferenciales (MCP vs API directa)               |
| `make test-all-evals`                | Todas las pruebas                                        |
| `make test-all-evals VERBOSE=1`      | Todas las pruebas con salida completa de respuestas MCP  |

Agregue `PYTEST_ARGS=` para opciones adicionales de pytest:

```bash
# Run a single test
make test-evals PYTEST_ARGS="-k test_ce11_today_date"

# Verbose output for ground truth only
make test-ground-truth VERBOSE=1
```

### Estructura de Pruebas

```
tests/
├── conftest.py                  # Fixtures: gateway client, ground truth client, LLM judge
├── helpers/
│   ├── gateway_client.py        # MCP client → AgentCore Gateway (HTTP + JWT)
│   ├── ground_truth.py          # Direct boto3 calls to Cost Explorer / Athena
│   ├── oauth_token.py           # OAuth2 PKCE flow for JWT token
│   ├── comparators.py          # Differential comparison (MCP vs API response formats)
│   └── finops_metrics.py        # Custom RAGAS metrics (AspectCritic, RubricsScore)
├── scenarios/
│   ├── cost_explorer.py         # 12 eval scenarios (CE-1 to CE-12)
│   └── athena.py                # 8 eval scenarios (ATH-1 to ATH-8)
├── test_tool_call_accuracy.py   # Deterministic: correct tool + args
├── test_tool_call_f1.py         # Precision/recall: flexible tool ordering
├── test_agent_goal.py           # LLM-as-judge: semantic correctness
├── test_finops_quality.py       # Schema correctness: date formats, metrics, group_by
└── test_ground_truth.py         # Differential: MCP result == direct API result
```

### Niveles de Evaluación

1. **Determinístico** — Precisión de llamadas a herramientas y F1 (no requiere LLM). Valida la selección correcta de herramientas, formatos de parámetros y cumplimiento del esquema.
2. **LLM como juez** — `AgentGoalAccuracy` + métricas personalizadas `AspectCritic` mediante Bedrock Claude. Evalúa el manejo de errores, rechazo de DDL y calidad específica de FinOps.
3. **Ground truth** — Ejecuta la misma consulta tanto a través del MCP Gateway como mediante boto3 directo, y luego compara los resultados. Detecta discrepancias en datos, diferencias de formato y problemas de acceso multi-cuenta.

## Comandos Make

| Command               | Descripción                                                          |
| --------------------- | -------------------------------------------------------------------- |
| `make setup`          | Configuración inicial - crea archivos de configuración desde ejemplos |
| `make init`           | Inicializar Terraform                                                |
| `make plan`           | Mostrar plan de ejecución (verificar cambios)                        |
| `make apply`          | Aplicar cambios (con confirmación)                                   |
| `make deploy`         | Despliegue completo: `apply-auto` + `update-schemas`                 |
| `make update-schemas` | Actualizar esquemas de herramientas del gateway (detecta automáticamente el ID del gateway) |
| `make output`         | Mostrar salidas (endpoint del gateway, etc.)                         |
| `make test-setup`     | Escribir configuración de pruebas en `.env` y solicitar credenciales OAuth |
| `make test-token`     | Autenticar y almacenar en caché el token JWT (abre el navegador)     |
| `make test-all-evals` | Ejecutar suite completa de evaluaciones (`VERBOSE=1` para salida de respuestas) |
| `make destroy`        | Destruir todos los recursos                                          |

> **Nota:** Después de `make apply`, ejecute `make update-schemas` para actualizar los destinos del gateway con las definiciones completas de herramientas. O use `make deploy` que realiza ambas acciones.

## Limpieza

```bash
make destroy
```
