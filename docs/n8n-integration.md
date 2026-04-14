# Integración con n8n - Invocación de Lambda entre cuentas

Invoca la Lambda `cur-analyst-mcp` desde un flujo de trabajo de n8n que se ejecuta en una cuenta de AWS diferente.

## Arquitectura

```
n8n Account                             Lambda Account (this deployment)
┌──────────────────────────┐           ┌─────────────────────────────────────┐
│ n8n-lambda-invoker       │           │ <project>-n8n-lambda-invoker Role   │
│ (IAM User)               │──────────▶│                                     │
│                          │           │ Policy: lambda:InvokeFunction       │
└──────────────────────────┘           └────────────────┬────────────────────┘
                                                        ▼
                                       ┌─────────────────────────────────────┐
                                       │ <project>-cur-analyst-mcp Lambda    │
                                       └─────────────────────────────────────┘
```

## Configuración

### 1. Configurar .env (Obligatorio)

Agrega el ID de tu cuenta de AWS de n8n a `terraform/config/.env`:

```bash
# n8n Cross-Account Configuration
# AWS Account ID where n8n is deployed (enables cross-account Lambda invocation)
TF_VAR_n8n_cross_account_id=123456789012
```

> **Importante:** Esta variable debe estar configurada en `.env` para que el Makefile la pase a Terraform. Sin ella, el rol IAM de n8n para acceso entre cuentas no se creará (o se destruirá si ya existe).

### 2. Desplegar

```bash
make init && make deploy
```

### 3. Obtener las credenciales de n8n

```bash
cd terraform
terraform output n8n_role_arn
terraform output -raw n8n_external_id
terraform output n8n_cur_analyst_lambda_arn
```

### 4. Crear un usuario IAM en la cuenta de n8n

```bash
AWS_PROFILE=dev aws iam create-user --user-name n8n-lambda-invoker

AWS_PROFILE=dev aws iam put-user-policy \
  --user-name n8n-lambda-invoker \
  --policy-name AssumeN8nLambdaInvokerRole \
  --policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Effect": "Allow",
      "Action": "sts:AssumeRole",
      "Resource": "<n8n_role_arn>"
    }]
  }'

AWS_PROFILE=dev aws iam create-access-key --user-name n8n-lambda-invoker
```

### 5. Configurar n8n

**Credenciales de AWS** (Settings → Credentials → AWS):

| Campo | Valor |
|-------|-------|
| Access Key ID | Del paso 4 |
| Secret Access Key | Del paso 4 |
| Region | `us-east-1` |
| Role ARN | `terraform output n8n_role_arn` |
| External ID | `terraform output -raw n8n_external_id` |

**Nodo AWS Lambda**:

| Campo | Valor |
|-------|-------|
| Function | `terraform output n8n_cur_analyst_lambda_arn` |
| Invocation Type | `Wait for Results` |
| JSON Input | `{}` |

## Entrada JSON

```json
{}
```
Usa el mes actual comparado con el mes anterior.

```json
{"report_month": "2024-12", "compare_month": "2024-11"}
```
Especifica los meses de forma explícita.

## Notas

- Tiempo de espera de Lambda: hasta **5 minutos**
- Los errores `DataUnavailableException` son normales (sin Savings Plans/RIs)
- Archivo de configuración: `terraform/n8n-cross-account.tf`
