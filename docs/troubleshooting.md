# Solución de Problemas

Esta guía cubre los problemas más frecuentes durante el despliegue y uso del AWS FinOps Agent. Si su problema no aparece aquí, revise los logs de CloudWatch de la función Lambda correspondiente.

## Problemas Comunes

### Error de Suscripción en AWS Marketplace

**Error:**
```
Error creating AgentCore Runtime: ECR repository access denied
```

**Solución:** Suscríbase primero a aws-api-mcp-server en AWS Marketplace:

1. Visite [aws-api-mcp-server en AWS Marketplace](https://aws.amazon.com/marketplace/pp/prodview-lqqkwbcraxsgw)
2. Haga clic en **Continue to Subscribe**
3. Acepte los términos y condiciones
4. Espere a que la suscripción esté activa (generalmente es instantáneo)

### DataUnavailableException

**Error:**
```
DataUnavailableException: The data you are requesting is not available
```

**Causa:** No hay Savings Plans ni Reserved Instances en la cuenta.

**Solución:** Esto es normal para cuentas sin cobertura de SP/RI. La herramienta seguirá devolviendo otros datos de costos.

### Error de Permisos en la API de Pricing

**Error:**
```
AccessDeniedException: User is not authorized to perform: pricing:GetProducts
```

**Causa:** El rol IAM de la Lambda de pricing no tiene los permisos `pricing:*` necesarios, o la política no se aplicó correctamente.

**Solución:**
1. Verifique que el módulo `mcp_pricing` esté desplegado: `make output | grep pricing`
2. Revise que la política IAM incluya las 5 acciones de pricing: `pricing:DescribeServices`, `pricing:GetAttributeValues`, `pricing:GetProducts`, `pricing:ListPriceLists`, `pricing:GetPriceListFileUrl`
3. Ejecute `make plan` para verificar que no hay cambios pendientes

**Nota:** La API de Pricing solo está disponible en `us-east-1` y `ap-south-1`. La Lambda se conecta automáticamente a `us-east-1`. Si despliega en otra región con VPC habilitado, asegúrese de que el VPC endpoint de Pricing esté configurado.

### Respuesta Vacía de get_pricing

**Error:**
```json
{"error": "No results found for given filters"}
```

**Causa:** Los filtros proporcionados no coinciden con ningún producto en el catálogo de precios.

**Solución:**
1. Use `get_pricing_service_codes` para verificar que el código de servicio es correcto (por ejemplo, `AmazonES` para OpenSearch, no `OpenSearch`)
2. Use `get_pricing_attribute_values` para descubrir los valores válidos antes de filtrar
3. Reduzca la cantidad de filtros para aislar cuál está causando el problema
4. Recuerde que los nombres de región en la API de Pricing usan el formato largo (por ejemplo, "US East (N. Virginia)" en lugar de "us-east-1")

## Verificación de Estado

### Registros de Lambda

```bash
# Get log group name
make output | grep lambda_log_group

# View recent logs (replace with your function name)
aws logs tail /aws/lambda/finops-mcp-proxy --follow

# View specific Lambda logs
aws logs tail /aws/lambda/finops-mcp-cost-explorer-mcp --follow
aws logs tail /aws/lambda/finops-mcp-athena-mcp --follow
aws logs tail /aws/lambda/finops-mcp-cur-analyst-mcp --follow
aws logs tail /aws/lambda/finops-mcp-pricing-mcp --follow
aws logs tail /aws/lambda/finops-mcp-billing-mcp --follow
aws logs tail /aws/lambda/finops-mcp-aws-docs-mcp --follow
aws logs tail /aws/lambda/finops-mcp-wa-security-mcp --follow  # if enabled
```

### Estado del Runtime

```bash
aws bedrock-agentcore list-agent-runtimes --region us-east-1
```

### Estado del Gateway

```bash
aws bedrock-agentcore list-gateways --region us-east-1
```

## Pruebas

### Probar Conectividad del Gateway

Usando AWS CLI (requiere firma SigV4):

```bash
aws bedrock-agentcore invoke-gateway \
  --gateway-identifier <gateway_id> \
  --target-name finops-mcp-lambda-target \
  --payload '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

### Probar Funciones Lambda Directamente

```bash
make test-lambdas
```

O pruebe funciones individuales:

```bash
# Test test-mcp
aws lambda invoke \
  --function-name finops-mcp-test-mcp \
  --payload '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' \
  /dev/stdout

# Test cost-explorer-mcp
aws lambda invoke \
  --function-name finops-mcp-cost-explorer-mcp \
  --payload '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_today_date","arguments":{}}}' \
  /dev/stdout

# Test pricing-mcp
aws lambda invoke \
  --function-name finops-mcp-pricing-mcp \
  --payload '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_pricing_service_codes","arguments":{"filter":"EC2"}}}' \
  /dev/stdout
```

## Limpieza

### Destruir Todos los Recursos

```bash
# With confirmation
make destroy

# Auto-approve
make destroy-auto
```

### Limpiar Archivos Locales

```bash
# Remove local Terraform files (keeps config)
make clean

# Remove all including state (with confirmation)
make clean-all
```

## Consideraciones de Seguridad

- **Archivo de estado**: Mantenga `terraform.tfstate` seguro — contiene IDs de recursos y configuración
- **External ID**: El external ID de n8n (`terraform output -raw n8n_external_id`) es sensible — trátelo como un secreto
- **Credenciales**: Nunca haga commit de `.env` o `terraform.tfvars` con credenciales reales al control de versiones
