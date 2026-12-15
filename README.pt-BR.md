# payment-utils

[English](https://github.com/nflsdigital/payment-utils/blob/main/README.md) | **Português (Brasil)**

Leitura e validação de dados de pagamento brasileiros: código de barras de boleto, valores em reais e chaves PIX.

## Uso

### Como biblioteca Python

```bash
pip install payment-utils
```

A biblioteca não tem dependências além da biblioteca padrão do Python.

```python
from payment_utils.boleto import extract_due_date, extract_amount, identify
from payment_utils.currency import parse, format_brl, normalize_barcode
from payment_utils.pix import validate_key

# Ler o código de barras de um boleto
barcode = normalize_barcode("23791140000000123453333333333333333333333333")
info = identify(barcode)        # {'type': 'bank', 'bank_name': 'Bradesco', ...}
amount = extract_amount(barcode) # Decimal('123.45')
due = extract_due_date(barcode)  # date(2026, 3, 29)

# Ler e formatar valores em reais
amount = parse("1.234,56")      # Decimal('1234.56')
formatted = format_brl(amount)  # 'R$ 1.234,56'

# Validar uma chave PIX
result = validate_key("529.982.247-25")  # {'valid': True, 'type': 'cpf', ...}
```

### Como serviço de API

```bash
pip install payment-utils[server,image]
uvicorn payment_utils.main:app --host 0.0.0.0 --port 8000
```

Documentação OpenAPI em `http://localhost:8000/docs`.

## Módulos

| Módulo | Descrição |
|--------|-----------|
| `payment_utils.boleto` | Código de barras: conversão da linha digitável, extração de vencimento e valor, identificação do banco e validação do dígito verificador. Aceita boletos bancários e de convênio (concessionárias e tributos). |
| `payment_utils.currency` | Leitura de valores em reais (`"1.234,56"` → `Decimal`), formatação (`Decimal` → `"R$ 1.234,56"`) e normalização do código de barras. |
| `payment_utils.pix` | Validação de chave PIX: CPF e CNPJ (com dígitos verificadores), telefone, e-mail e chave aleatória (EVP/UUID). |
| `payment_utils.scan` | Leitura de boleto a partir de imagem (pyzbar e OpenCV) ou de PDF (pypdfium2: primeiro a linha digitável no texto, depois o código de barras nas páginas renderizadas). Requer `pip install payment-utils[image]`. |

## Endpoints da API

### Boleto

| Endpoint | Descrição |
|----------|-----------|
| `POST /boleto/parse` | Lê um código de barras e devolve valor, vencimento, banco e validade do dígito verificador |
| `POST /boleto/scan-base64` | Procura um boleto numa imagem ou num PDF em base64 e devolve os dados lidos (corpo JSON, adequado a MCP) |
| `POST /boleto/scan` | O mesmo, mas recebendo o arquivo por upload multipart (interno, para clientes HTTP diretos) |
| `POST /boleto/validate` | Valida o formato e o dígito verificador, sem a leitura completa |

### Moeda

| Endpoint | Descrição |
|----------|-----------|
| `POST /currency/parse` | Converte um texto em reais (`"1.234,56"` ou `"1,234.56"`) em decimal normalizado |
| `POST /currency/format` | Formata um valor decimal em reais (`"R$ 1.234,56"`) |

### PIX

| Endpoint | Descrição |
|----------|-----------|
| `POST /pix/validate-key` | Valida uma chave PIX (CPF, CNPJ, telefone, e-mail, EVP) e identifica o tipo |

### Ferramentas para agentes (MCP)

O schema OpenAPI foi escrito para ser importado por um gateway MCP. Os nomes das operações
correspondem a estas ferramentas (`/boleto/scan` é marcado como `internal`, para clientes HTTP diretos):

| Ferramenta | Endpoint | Entrada |
|------------|----------|---------|
| `scan_boleto_base64` | `/boleto/scan-base64` | `{"image_base64": "<texto em base64>"}` |
| `parse_boleto` | `/boleto/parse` | `{"barcode": "<44/47/48 dígitos>"}` |
| `validate_boleto` | `/boleto/validate` | `{"barcode": "<dígitos>"}` |

## Desenvolvimento

```bash
pip install -e ".[dev,image]"
pytest
```

Os testes de leitura por imagem precisam da biblioteca de sistema `libzbar0` (`apt install libzbar0`, `dnf install zbar`).

## Licença

MIT. Veja [LICENSE](https://github.com/nflsdigital/payment-utils/blob/main/LICENSE).
