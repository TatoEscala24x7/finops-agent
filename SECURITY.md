# Seguridad

## Descripción General

El AWS FinOps Agent es un gateway MCP (Model Context Protocol) para la Gestión Financiera en la Nube (CFM) que accede a AWS Cost Explorer, Amazon Athena y servicios relacionados. Se despliega en Amazon Bedrock AgentCore. Este documento describe los controles de seguridad, las responsabilidades compartidas y las decisiones de diseño.

Este documento está dirigido a equipos de seguridad, arquitectos y cualquier persona que necesite evaluar los controles de seguridad antes de aprobar el despliegue en su organización. Para una visión general del proyecto, consulte el [README](README.md).

## Modelo de Responsabilidad Compartida

| Responsabilidad | El Proyecto Proporciona | El Implementador Debe Configurar |
|-----------------|------------------------|----------------------------------|
| **Autenticación** | Integración de gateway CUSTOM_JWT | Proveedor de identidad OIDC, credenciales de cliente |
| **Red** | Módulo VPC con subredes privadas, endpoints VPC, grupos de seguridad | Habilitar VPC (`enable_vpc = true`), revisar rangos CIDR |
| **Cifrado** | Soporte de variables KMS para variables de entorno Lambda y CloudWatch Logs | Proporcionar ARN de clave KMS si lo requiere la política |
| **Seguridad S3** | Políticas IAM limitadas al bucket CUR | Habilitar SSE, Block Public Access, versionado y registro de acceso en el bucket CUR |
| **IAM** | Roles de mínimo privilegio (least-privilege) por función Lambda | Revisar las políticas IAM para su entorno |
| **Monitoreo** | CloudWatch Logs (retención de 365 días), trazado X-Ray | Configurar alarmas, paneles y análisis de logs |
| **Parches** | Módulos Terraform con versiones de proveedor fijadas | Mantener Terraform y los proveedores actualizados |

## Autenticación y Autorización

### Autenticación del Gateway

AgentCore Gateway soporta tres modos de autenticación:

- **CUSTOM_JWT** (recomendado): Valida tokens JWT de un proveedor de identidad compatible con OIDC. Configure `jwt_discovery_url` y `jwt_allowed_audiences` en su archivo tfvars.
- **AWS_IAM**: Utiliza firma de solicitudes SigV4. Adecuado para acceso programático desde servicios AWS.
- **NONE**: Sin autenticación. Usar solo para pruebas locales.

### Diseño de Roles IAM

Cada componente tiene un rol IAM dedicado siguiendo principios de mínimo privilegio (least-privilege):


| Componente | Rol | Permisos |
|------------|-----|----------|
| AgentCore Runtime | `{project}-runtime-role` | ReadOnlyAccess (configurable), X-Ray, CloudWatch Logs |
| Lambda Proxy | `{project}-lambda-role` | InvokeAgentRuntime (limitado al ARN del runtime), X-Ray, CloudWatch Logs |
| Cost Explorer MCP | `{project}-cost-explorer-mcp-role` | ce:Get* (4 acciones), CloudWatch Logs |
| Athena MCP | `{project}-athena-mcp-role` | athena:* (12 acciones), s3:* (limitado a buckets CUR + resultados Athena), glue:Get* (6 acciones), CloudWatch Logs |
| CUR Analyst MCP | `{project}-cur-analyst-mcp-role` | ce:Get* (8 acciones), athena:* (4 acciones), s3:* (limitado al bucket CUR), glue:Get* (6 acciones), CloudWatch Logs |
| Pricing MCP | `{project}-pricing-mcp-role` | pricing:* (5 acciones), CloudWatch Logs |
| Billing MCP | `{project}-billing-mcp-role` | freetier:Get*, budgets:View*, ce:Get* (anomalías, RI/SP), sts:GetCallerIdentity, CloudWatch Logs |
| AWS Docs MCP | `{project}-aws-docs-mcp-role` | Sin permisos AWS (solo HTTP), CloudWatch Logs |
| WA Security MCP (opcional) | `{project}-wa-security-mcp-role` | guardduty:List*, securityhub:Describe*/Get*, inspector2:List*, access-analyzer:List*, config:List*/Describe*, CloudWatch Logs |
| Rol de Cuenta de Gestión | `{project}-management-role` | ce:Get*, athena:*, s3:* (solo bucket CUR), glue:Get* |

### Seguridad entre Cuentas (Cross-Account)

El acceso entre cuentas utiliza STS AssumeRole con:
- **External ID**: Valor aleatorio generado automáticamente almacenado en el estado de Terraform, previniendo ataques de tipo confused deputy
- **Política de Confianza (Trust Policy)**: Restringida únicamente al ID de la cuenta de recopilación de datos
- **Duración de Sesión**: Máximo de 1 hora

## Cifrado

### En Reposo

- **Variables de Entorno Lambda**: Cifradas con claves administradas por AWS de forma predeterminada. Configure `lambda_kms_key_arn` para cifrado con claves KMS administradas por el cliente.
- **CloudWatch Logs**: Opcionalmente cifrado con KMS mediante la variable de módulo `log_group_kms_key_arn`.
- **S3 (Bucket CUR)**: Responsabilidad del implementador. Habilite SSE-S3 o SSE-KMS en su bucket CUR.
- **Estado de Terraform**: Contiene valores sensibles (External ID). Almacene en un backend S3 cifrado con acceso restringido.

### Gestión de Claves

- Las claves KMS administradas por el cliente son opcionales. Si se proporcionan mediante `lambda_kms_key_arn`, el implementador es responsable de la configuración de la política de claves, la rotación y el control de acceso.
- Las claves administradas por AWS (predeterminadas) gestionan la rotación automáticamente.
- Los ARN de claves KMS se pasan a través de variables de Terraform — revise las políticas de claves antes del despliegue para asegurar que otorgan el acceso apropiado.

### En Tránsito

- Todas las llamadas a la API de AWS utilizan TLS 1.2+.
- Cuando el modo VPC está habilitado, el tráfico se enruta a través de endpoints VPC (PrivateLink), sin atravesar la internet pública.

## Seguridad de Red

### Despliegue en VPC (Opcional)

Cuando `enable_vpc = true`:

- Las funciones Lambda se ejecutan en **subredes privadas** sin internet gateway ni NAT gateway
- Los **endpoints VPC** proporcionan conectividad privada a los servicios AWS: S3 (gateway), STS, CloudWatch Logs, Athena, AWS Glue, Cost Explorer, Bedrock AgentCore, Pricing (interface)
- Los **grupos de seguridad** restringen el tráfico solo a HTTPS (puerto 443)
- Los **VPC Flow Logs** capturan el tráfico de red hacia CloudWatch Logs
- El **grupo de seguridad predeterminado** deniega todo el tráfico (según la [guía de seguridad de VPC de AWS](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html))

### Sin VPC

Las funciones Lambda utilizan la red administrada por AWS. Todas las llamadas a la API siguen usando TLS pero se enrutan a través de endpoints públicos de AWS.

## Justificaciones de Recursos Comodín en IAM

Varias políticas IAM utilizan `"*"` como recurso. Estas son limitaciones del servicio AWS, no decisiones de diseño:

| Servicio | Acciones | Por qué se requiere `"*"` |
|----------|----------|---------------------------|
| AWS Cost Explorer | ce:GetCostAndUsage, ce:GetDimensionValues, ce:GetTags, ce:GetCostForecast, ce:GetSavingsPlansCoverage, ce:GetSavingsPlansUtilization, ce:GetReservationCoverage, ce:GetReservationUtilization | Las APIs de Cost Explorer no soportan permisos a nivel de recurso ([documentación de AWS](https://docs.aws.amazon.com/service-authorization/latest/reference/list_awscostexplorerservice.html)) |
| Amazon Athena | athena:StartQueryExecution, athena:GetQueryExecution, athena:GetQueryResults, etc. | Las APIs de Athena no soportan permisos a nivel de recurso para la mayoría de las operaciones de lectura |
| AWS Glue | glue:GetDatabase, glue:GetDatabases, glue:GetTable, glue:GetTables, glue:GetPartition, glue:GetPartitions | Las APIs de lectura del catálogo de AWS Glue no soportan permisos a nivel de recurso |
| AWS Pricing | pricing:DescribeServices, pricing:GetAttributeValues, pricing:GetProducts, pricing:ListPriceLists, pricing:GetPriceListFileUrl | Las APIs de Pricing no soportan permisos a nivel de recurso ([documentación de AWS](https://docs.aws.amazon.com/service-authorization/latest/reference/list_awspricelist.html)) |
| AWS Billing (Budgets, Free Tier, CE anomalías/RI/SP) | freetier:Get*, budgets:ViewBudget, budgets:DescribeBudget*, ce:GetAnomalies, ce:GetReservationCoverage, ce:GetReservationUtilization, ce:GetSavingsPlansCoverage, ce:GetSavingsPlansUtilization, ce:GetReservationPurchaseRecommendation, ce:GetCostCategories | Las APIs de Billing/CE no soportan permisos a nivel de recurso |
| AWS Security (WA Security MCP) | guardduty:List*, securityhub:Describe*, securityhub:Get*, inspector2:List*, access-analyzer:List*, config:List*, config:Describe* | Las APIs de seguridad de solo lectura no soportan permisos a nivel de recurso para operaciones List/Describe |

Los permisos de S3 para la Lambda de CUR Analyst están limitados al ARN específico del bucket CUR (`arn:aws:s3:::{cur_bucket_name}` y `arn:aws:s3:::{cur_bucket_name}/*`).

## Seguridad de IA e IA Generativa

### Alcance de la Interacción con IA

- El agente proporciona **análisis de datos financieros de solo lectura**. Ninguna acción generada por IA modifica recursos de AWS.
- Las herramientas MCP ejecutan llamadas predefinidas a la API de AWS (Cost Explorer, consultas Athena). No hay ejecución arbitraria de código.
- El CUR Analyst utiliza Amazon Bedrock con plantillas de consultas SQL predefinidas. Los parámetros proporcionados por el usuario (rangos de fechas) se utilizan en patrones seguros de cláusulas LIKE.
- La Lambda de Pricing consulta únicamente datos de precios públicos de AWS a través de la API de Price List. No accede a datos específicos de la cuenta del usuario ni a información de facturación. Todas las llamadas a la API de Pricing son gratuitas y no generan costos.

### Manejo de Entradas

- Las funciones Lambda validan los parámetros requeridos antes de la ejecución.
- Las consultas Athena se ejecutan a través de la API de Athena (no mediante concatenación de cadenas en SQL). La API gestiona el análisis y la ejecución de las consultas.
- La Lambda de Athena MCP valida que las consultas SQL sean de solo lectura (SELECT, SHOW, DESCRIBE) y rechaza operaciones DDL/DML (DROP, DELETE, INSERT, etc.) como defensa en profundidad.
- Los parámetros de Cost Explorer (dimensiones, fechas, granularidad) se validan contra listas permitidas antes de las llamadas a la API.
- Los parámetros de mes del CUR Analyst se validan contra el formato YYYY-MM mediante regex.
- Las variables de entorno para nombres de bases de datos/tablas provienen de la configuración de Terraform, no de la entrada del usuario. Se validan en el arranque en frío (cold start) de Lambda para patrones de identificadores seguros.
- Los parámetros de la Lambda de Pricing (códigos de servicio, nombres de atributos, filtros) se pasan directamente a la API de AWS Pricing, que realiza su propia validación. Los filtros de tipo regex proporcionados por el usuario se compilan con manejo de errores para prevenir patrones maliciosos.

### Manejo de Salidas

- Las funciones Lambda devuelven respuestas JSON estructuradas con campos tipados (montos, fechas, IDs de recursos).
- Las respuestas de error incluyen solo el mensaje de excepción, no trazas de pila ni estado interno.
- Las respuestas de datos de costos contienen solo campos de datos de facturación de AWS — no se incluye contenido del cliente ni PII en las salidas.

### Clasificación de Datos

- **Datos de costos**: Datos financieros sin PII (montos de gasto, nombres de servicios, IDs de recursos). No fluye contenido del cliente ni datos personales a través del agente.
- **Retención de datos**: Los datos procesados por el agente no se utilizan para el entrenamiento de modelos. Amazon Bedrock AgentCore no retiene datos del cliente con fines de entrenamiento.
- **Datos de precios**: Información pública de precios de AWS (tarifas por hora, por GB, por solicitud, etc.). Estos datos son públicos y no contienen información específica de ninguna cuenta o cliente.

### Sesgo y Equidad

El agente CFM agrega y presenta datos factuales de costos de AWS (montos de gasto, conteos de recursos, métricas de uso). No realiza recomendaciones subjetivas, no puntúa entidades ni clasifica individuos. La asignación de costos sigue los datos de facturación de AWS tal cual, sin ponderación ni interpretación impulsada por modelos que pudiera introducir sesgo.

### Componentes de Terceros

| Componente | Fuente | Estado |
|------------|--------|--------|
| aws-api-mcp-server | [AWS Marketplace](https://aws.amazon.com/marketplace/pp/prodview-lqqkwbcraxsgw) | Primera parte de AWS; licencia MIT No Attribution |
| Amazon Bedrock AgentCore | Servicio AWS | Servicio administrado por AWS |
| Funciones Lambda MCP | Este repositorio | Código personalizado; ver [LICENSE](LICENSE) |

## Requisitos de Seguridad de S3

El bucket S3 de CUR es administrado por el implementador. Configuración de seguridad recomendada:

- **Block Public Access**: Habilitar las cuatro configuraciones de Block Public Access
- **Cifrado**: SSE-S3 (predeterminado) o SSE-KMS
- **Versionado**: Habilitar para protección de datos
- **Registro de Acceso**: Habilitar el registro de acceso del servidor hacia un bucket de registro separado
- **Reglas de Ciclo de Vida**: Configurar según sus requisitos de retención de datos
- **Aplicación de TLS**: Agregar una política de bucket que requiera `aws:SecureTransport`

## Registro y Monitoreo

| Control | Configuración | Predeterminado |
|---------|---------------|----------------|
| Retención de CloudWatch Logs | `log_retention_in_days` | 365 días |
| Trazado X-Ray | `xray_tracing_mode` | Active |
| Concurrencia Lambda | `lambda_reserved_concurrent_executions` | 10 |
| VPC Flow Logs | Habilitado cuando `enable_vpc = true` | N/A |

## Justificaciones de Omisión de Escaneo de Seguridad

### Omisiones de Checkov

| Verificación | Recurso | Justificación |
|--------------|---------|---------------|
| CKV_AWS_116 (DLQ) | Todas las funciones Lambda | Invocación síncrona por AgentCore Gateway. DLQ solo aplica a invocaciones asíncronas. |
| CKV_AWS_272 (Code Signing) | Todas las funciones Lambda | Código empaquetado desde fuente local mediante `archive_file`. La firma de código requiere un pipeline CI/CD con un perfil de firma. |
| CKV_AWS_111 (Escritura IAM sin restricciones) | Rol de cuenta de gestión | Las APIs de Cost Explorer, Athena y AWS Glue no soportan permisos a nivel de recurso. Las acciones son de solo lectura (Get*/List*). |
| CKV_AWS_356 (Recurso `"*"` en IAM) | Rol de cuenta de gestión | Igual que lo anterior. Limitación del servicio AWS documentada en los comentarios de la política IAM. |

### Omisiones de Semgrep

| Regla | Archivo | Justificación |
|-------|---------|---------------|
| python.lang.best-practice.arbitrary-sleep | cur_analyst/lambda_function.py | Bucle de sondeo controlado para la finalización de consultas Athena. Intervalo de 5 segundos con máximo de 60 iteraciones (tiempo de espera de 5 minutos). Requerido porque las consultas Athena son asíncronas. |

## Aviso Legal

Este proyecto es código de ejemplo con fines de demostración y educación, licenciado bajo MIT No Attribution (ver [LICENSE](LICENSE)). **No está listo para producción sin revisión**. Antes de desplegar en producción:

1. **IAM**: Revise todas las políticas IAM según sus requisitos de seguridad
2. **Red**: Habilite el modo VPC (`enable_vpc = true`) para aislamiento de red
3. **Cifrado**: Configure el cifrado KMS si lo requieren las políticas de su organización
4. **S3**: Asegúrese de que su bucket S3 de CUR siga las mejores prácticas de seguridad de S3 (ver [Requisitos de Seguridad de S3](#requisitos-de-seguridad-de-s3))
5. **Estado**: Almacene el estado de Terraform en un backend S3 cifrado con control de acceso
6. **Monitoreo**: Implemente alarmas de CloudWatch y análisis de logs para su despliegue
7. **Autenticación**: Configure CUSTOM_JWT con su proveedor de identidad OIDC (nunca despliegue con `NONE` en producción)

## Reporte de Problemas de Seguridad

Si descubre un problema potencial de seguridad, por favor repórtelo a través de GitHub Issues o contacte directamente a los mantenedores del repositorio. No cree issues públicos para vulnerabilidades de seguridad activas.
