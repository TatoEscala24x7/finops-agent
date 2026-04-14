# Arquitectura

## Descripción General

El FinOps MCP Gateway despliega un Amazon Bedrock AgentCore Gateway que expone endpoints MCP (Model Context Protocol) para la Gestión Financiera en la Nube (CFM). Este gateway proporciona a los clientes MCP acceso seguro a las APIs de AWS a través de múltiples destinos basados en AWS Lambda. Se integra con Amazon Athena, AWS Cost Explorer, AWS Glue, Amazon S3 y Amazon CloudWatch.

Esta documentación está dirigida a arquitectos de soluciones, ingenieros DevOps y desarrolladores que necesitan comprender cómo se conectan los componentes del agente, qué servicios AWS se utilizan y cómo fluyen los datos desde el cliente MCP hasta las APIs de AWS.

## Diagrama de Arquitectura

```
┌──────────────┐                 ┌─────────────────────────────────────────────────────────────────────────┐
│  MCP Client  │  Federate JWT   │                              AWS Cloud                                  │
│              │────────────────>│                                                                         │
│  QuickSuite  │                 │  ┌─────────────┐       ┌──────────────────────────────────────────────┐ │
│              │<────────────────│  │  AgentCore  │       │  Lambda Targets                              │ │
│              │                 │  │   Gateway   │       │                                              │ │
└──────────────┘                 │  │             │──────>│  cost-explorer-mcp ───> Cost Explorer API    │ │
                                 │  │             │       │  athena-mcp ──────────> Athena + S3 + AWS Glue   │ │
                                 │  │             │       │  cur-analyst-mcp ─────> Cost Explorer +      │ │
                                 │  │             │       │                         Athena CUR 2.0       │ │
                                 │  │             │       │  pricing-mcp ─────────> AWS Pricing API      │ │
                                 │  │             │       │  billing-mcp ─────────> Budgets + CE API      │ │
                                 │  │             │       │  aws-docs-mcp ────────> AWS Docs API          │ │
                                 │  │             │       │                                              │ │
                                 │  │             │       │  lambda-proxy ────────────────┐              │ │
                                 │  └─────────────┘       └───────────────────────────────┼──────────────┘ │
                                 │                                                        │                │
                                 │                                                        v                │
                                 │                        ┌──────────────────────────────────────────────┐ │
                                 │                        │  AgentCore Runtime                           │ │
                                 │                        │  (aws-api-mcp-server from AWS Marketplace)   │ │
                                 │                        │                                              │ │
                                 │                        │  Tools: call_aws, suggest_aws_commands       │ │
                                 │                        └──────────────────────────────────────────────┘ │
                                 └─────────────────────────────────────────────────────────────────────────┘
```

Todos los destinos del Gateway son **funciones Lambda**. La Lambda `lambda-proxy` reenvía las solicitudes al AgentCore Runtime, que aloja el contenedor aws-api-mcp-server del AWS Marketplace.

## Componentes

| Componente | Descripción |
|-----------|-------------|
| **AgentCore Gateway** | Endpoint MCP con autenticación Federate JWT. Enruta las solicitudes a los destinos Lambda. |
| **AgentCore Runtime** | Aloja el contenedor aws-api-mcp-server del AWS Marketplace. Proporciona las herramientas `call_aws` y `suggest_aws_commands`. |
| **lambda-proxy** | Lambda que reenvía las solicitudes MCP al AgentCore Runtime. |
| **cost-explorer-mcp** | Lambda que implementa el protocolo MCP para la API de Cost Explorer (6 herramientas). |
| **athena-mcp** | Lambda que implementa el protocolo MCP para consultas de Athena (8 herramientas). |
| **cur-analyst-mcp** | Lambda que implementa el protocolo MCP para análisis de Cost Explorer + Athena CUR 2.0 (1 herramienta). |
| **pricing-mcp** | Lambda que implementa el protocolo MCP para la API de AWS Pricing (5 herramientas). |
| **billing-mcp** | Lambda que implementa el protocolo MCP para gestión de costos avanzada: presupuestos, anomalías, RI/SP (8 herramientas). |
| **aws-docs-mcp** | Lambda que proporciona búsqueda y lectura de documentación oficial de AWS (3 herramientas). |
| **wa-security-mcp** | Lambda opcional para evaluación de seguridad según Well-Architected Framework (4 herramientas). |
| **test-mcp** | Lambda ficticia para verificación del Gateway (`hello`, `echo`). |

## Flujo de Datos

1. **Autenticación**: El cliente MCP (por ejemplo, QuickSuite) envía una solicitud HTTP con un token JWT emitido por su proveedor de identidad (IdP). El AgentCore Gateway valida el token contra la configuración OIDC.
2. **Enrutamiento**: Una vez autenticada la solicitud, el Gateway identifica el destino Lambda correcto según el campo `target_name` de la solicitud MCP (por ejemplo, `cost-explorer-mcp` o `pricing-mcp`).
3. **Ejecución**: La función Lambda destino recibe los parámetros de la herramienta, los valida, y ejecuta la llamada correspondiente a la API de AWS (Cost Explorer, Athena, Pricing, etc.) usando su rol IAM dedicado.
4. **Respuesta**: Los resultados de la API de AWS se formatean como JSON y fluyen de vuelta a través del Gateway hacia el cliente MCP, que los presenta al usuario.

## Destinos del Gateway

| Nombre del Destino | Propósito |
|-------------|---------|
| `<project_name>-lambda-target` | Reenvía al AgentCore Runtime para ejecución de AWS CLI |
| `cost-explorer-mcp` | Acceso a la API de AWS Cost Explorer |
| `athena-mcp` | Ejecución de consultas Athena |
| `cur-analyst-mcp` | Análisis de Cost Explorer + Athena CUR 2.0 |
| `pricing-mcp` | Consultas de precios de servicios AWS en tiempo real |
| `billing-mcp` | Presupuestos, anomalías, cobertura RI/SP |
| `aws-docs-mcp` | Búsqueda y lectura de documentación AWS |
| `wa-security-mcp` (opcional) | Evaluación de seguridad Well-Architected |
| `test-mcp` | Verificación del Gateway (ficticio) |

## Estructura del Proyecto

```
aws-finops-mcp-gateway/
├── .gitignore                 # Patrones de exclusión de Git
├── .gitmessage                # Plantilla de mensaje de commit
├── CLAUDE.md                  # Base de conocimiento del proyecto
├── Makefile                   # Comandos de compilación (ejecutar desde la raíz)
├── README.md                  # Guía de inicio rápido
│
├── docs/
│   ├── architecture.md           # Este archivo
│   ├── configuration.md          # Guía detallada de configuración
│   ├── mcp-tools-reference.md    # Todas las herramientas MCP disponibles
│   ├── n8n-integration.md        # Configuración de n8n entre cuentas
│   ├── quicksuite-agent-setup.md # Configurar agente CFM en QuickSuite
│   └── troubleshooting.md        # Depuración y problemas comunes
│
├── prompts/
│   └── cur_analysis_report.md # Prompt para generación de informes CFM
│
├── scripts/
│   ├── invoke_lambda.py       # Script de pruebas de Lambda
│   ├── test_cur_analyst.py    # Pruebas del analista CUR
│   ├── test_mcp_lambdas.py    # Pruebas de Lambda MCP
│   └── update_tool_schemas.py # Actualizar esquemas de herramientas del gateway
│
├── src/
│   └── lambda/
│       ├── proxy/
│       │   └── lambda_function.py     # Código fuente del Lambda proxy
│       │
│       └── mcp_servers/               # Servidores Lambda MCP
│           ├── shared/
│           │   ├── __init__.py
│           │   └── cross_account.py   # Utilidades entre cuentas
│           ├── test/
│           │   └── lambda_function.py # Herramientas de prueba (hello, echo)
│           ├── cost_explorer/
│           │   └── lambda_function.py # Herramientas de Cost Explorer
│           ├── athena/
│           │   └── lambda_function.py # Herramientas de consultas Athena
│           ├── pricing/
│           │   └── lambda_function.py # Herramientas de precios AWS
│           ├── billing/
│           │   └── lambda_function.py # Herramientas de facturación y gestión de costos
│           ├── aws_docs/
│           │   └── lambda_function.py # Búsqueda de documentación AWS
│           ├── wa_security/
│           │   └── lambda_function.py # Evaluación de seguridad (opcional)
│           └── cur_analyst/
│               └── lambda_function.py # Herramienta de análisis CUR
│
└── terraform/
    ├── main.tf                    # Orquestación de módulos
    ├── variables.tf               # Variables de entrada
    ├── outputs.tf                 # Valores de salida
    ├── versions.tf                # Requisitos de proveedores
    ├── management-account-role.tf # Rol IAM entre cuentas
    ├── n8n-cross-account.tf       # Recursos de integración n8n
    │
    ├── config/                    # Archivos de configuración
    │   ├── .env.example
    │   ├── .env                   # Tus credenciales de AWS (excluido por gitignore)
    │   ├── terraform.tfvars.example
    │   ├── terraform.tfvars       # Tu configuración del proyecto (excluido por gitignore)
    │   └── .tflint.hcl
    │
    ├── tool-schemas/              # Definiciones de esquemas de herramientas MCP
    │   ├── test.json
    │   ├── cost_explorer.json
    │   ├── athena.json
    │   ├── cur_analyst.json
    │   ├── pricing.json
    │   ├── billing.json
    │   ├── aws_docs.json
    │   └── wa_security.json
    │
    └── modules/
        ├── agentcore-gateway/     # Configuración del Gateway
        ├── agentcore-runtime/     # Servidor MCP (AWS Marketplace)
        ├── lambda-proxy/          # Función Lambda proxy
        └── mcp-lambda/            # Módulo Lambda MCP reutilizable
```

## Modelo de Seguridad

Para la documentación completa de seguridad, consulte [SECURITY.md](../SECURITY.md).

### Responsabilidad Compartida

| Área | AWS / El Proyecto Proporciona | El Desplegador Configura |
|------|----------------------|-------------------|
| Autenticación | Integración CUSTOM_JWT en el gateway | Proveedor de identidad OIDC, credenciales |
| Red | Módulo VPC con subredes privadas, endpoints | Habilitar VPC, revisar rangos CIDR |
| Cifrado | Soporte de variable KMS | Proporcionar ARN de clave KMS si es necesario |
| Seguridad S3 | Políticas IAM limitadas al bucket CUR | Block Public Access, SSE, versionado |
| Monitoreo | CloudWatch Logs, trazado X-Ray | Alarmas, dashboards, análisis de logs |

### Autenticación y Autorización

- **Autenticación**: CUSTOM_JWT con un proveedor de identidad compatible con OIDC valida la identidad del usuario mediante tokens JWT en el AgentCore Gateway
- **Autorización**: Cada función Lambda tiene un rol IAM dedicado, limitado únicamente a los servicios de AWS que necesita
- **Privilegio Mínimo**: El AgentCore Runtime utiliza ReadOnlyAccess por defecto; los permisos de escritura se otorgan solo donde es necesario (resultados de consultas Athena a S3)
- **Entre Cuentas**: STS AssumeRole con External ID generado automáticamente asegura el acceso entre cuentas a los recursos de la cuenta de administración

### Seguridad de Red

- **Despliegue en VPC** (opcional): Las funciones Lambda se ejecutan en subredes privadas sin acceso a internet. Todo el tráfico de APIs de AWS se enruta a través de VPC endpoints (S3, STS, CloudWatch Logs, Athena, AWS Glue, Cost Explorer, Bedrock AgentCore, Pricing)
- **Grupos de Seguridad**: Restringen el tráfico únicamente a HTTPS (puerto 443), limitado a la comunicación con VPC endpoints

### Protección de Datos

- **Cifrado en Tránsito**: Todas las llamadas a APIs de AWS utilizan TLS. Los VPC endpoints imponen conectividad privada cuando el modo VPC está habilitado
- **Cifrado en Reposo**: Cifrado KMS opcional para variables de entorno de Lambda y grupos de CloudWatch Logs. Los buckets S3 deben usar SSE-S3 o SSE-KMS (responsabilidad del desplegador)

### Monitoreo y Auditoría

- **CloudWatch Logs**: Todas las invocaciones Lambda se registran con retención de 365 días (configurable)
- **AWS X-Ray**: Trazado activo habilitado por defecto para rastreo de solicitudes de extremo a extremo
- **Límites de Concurrencia**: Las funciones Lambda tienen límites de ejecución concurrente reservados (por defecto: 10) para prevenir invocaciones descontroladas

### Consideraciones de Amenazas

| Amenaza | Mitigación | Responsabilidad |
|--------|------------|---------------|
| Acceso no autenticado | Validación JWT en el AgentCore Gateway; AWS_IAM (SigV4) como alternativa | Desplegador (configurar IdP) |
| Escalada de privilegios | Roles IAM dedicados por Lambda; sin permisos de administrador; solo lectura por defecto | Proyecto (diseño IAM) |
| Exfiltración de datos | VPC sin salida a internet (cuando está habilitado); acceso S3 limitado al bucket CUR | Desplegador (habilitar VPC) |
| Abuso entre cuentas | External ID en AssumeRole; política de confianza del rol restringida a cuenta específica | Proyecto (generado automáticamente) |
| Invocaciones excesivas | Límites de concurrencia reservados en todas las funciones Lambda | Proyecto (por defecto: 10) |
