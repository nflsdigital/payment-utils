# payment-utils

**English** | [Português (Brasil)](https://github.com/nflsdigital/payment-utils/blob/main/README.pt-BR.md)

Brazilian payment data parsing and validation — boleto barcode parsing, BRL currency formatting, PIX key validation.

## Usage

### As a Python library

```bash
pip install payment-utils
```

The library has no dependencies outside the Python standard library.

```python
from payment_utils.boleto import extract_due_date, extract_amount, identify
from payment_utils.currency import parse, format_brl, normalize_barcode
from payment_utils.pix import validate_key

# Parse a boleto barcode
barcode = normalize_barcode("23791140000000123453333333333333333333333333")
info = identify(barcode)        # {'type': 'bank', 'bank_name': 'Bradesco', ...}
amount = extract_amount(barcode) # Decimal('123.45')
due = extract_due_date(barcode)  # date(2026, 3, 29)

# Parse and format BRL currency
amount = parse("1.234,56")      # Decimal('1234.56')
formatted = format_brl(amount)  # 'R$ 1.234,56'

# Validate a PIX key
result = validate_key("529.982.247-25")  # {'valid': True, 'type': 'cpf', ...}
```

### As a standalone API service

```bash
pip install payment-utils[server,image]
uvicorn payment_utils.main:app --host 0.0.0.0 --port 8000
```

OpenAPI docs available at `http://localhost:8000/docs`.

## Modules

| Module | Description |
|--------|-------------|
| `payment_utils.boleto` | Barcode parsing: LD conversion, due date/amount extraction, bank identification, check digit validation. Handles both bank and convenio (utility) boletos. |
| `payment_utils.currency` | BRL currency parsing (`"1.234,56"` → `Decimal`), formatting (`Decimal` → `"R$ 1.234,56"`), barcode normalization. |
| `payment_utils.pix` | PIX key validation: CPF, CNPJ (with check digits), phone, email, EVP/UUID. |
| `payment_utils.scan` | Reads a boleto from an image (pyzbar + OpenCV) or a PDF (pypdfium2: the typed line in the text first, then the barcode on the rendered pages). Requires `pip install payment-utils[image]`. |

## API Endpoints

### Boleto

| Endpoint | Description |
|----------|-------------|
| `POST /boleto/parse` | Parse a barcode string and extract amount, due date, bank info, check digit validity |
| `POST /boleto/scan-base64` | Scan a base64-encoded image or PDF for a boleto and return parsed data (JSON body, MCP-friendly) |
| `POST /boleto/scan` | Same as above but accepts multipart file upload (internal, for direct HTTP clients) |
| `POST /boleto/validate` | Validate barcode format and check digit without full parsing |

### Currency

| Endpoint | Description |
|----------|-------------|
| `POST /currency/parse` | Parse a BRL string (`"1.234,56"` or `"1,234.56"`) to normalized decimal |
| `POST /currency/format` | Format a decimal amount as BRL string (`"R$ 1.234,56"`) |

### PIX

| Endpoint | Description |
|----------|-------------|
| `POST /pix/validate-key` | Validate a PIX key (CPF, CNPJ, phone, email, EVP) and identify its type |

### MCP Agent Tools

The OpenAPI schema is written to be imported by an MCP gateway. Operation names map
to these agent tools (`/boleto/scan` is tagged `internal`, for direct HTTP clients):

| Tool name | Endpoint | Input |
|-----------|----------|-------|
| `scan_boleto_base64` | `/boleto/scan-base64` | `{"image_base64": "<base64 string>"}` |
| `parse_boleto` | `/boleto/parse` | `{"barcode": "<44/47/48 digits>"}` |
| `validate_boleto` | `/boleto/validate` | `{"barcode": "<digits>"}` |

## Development

```bash
pip install -e ".[dev,image]"
pytest
```

The image-scanning tests need the system library `libzbar0` (`apt install libzbar0`, `dnf install zbar`).

## License

MIT. See [LICENSE](https://github.com/nflsdigital/payment-utils/blob/main/LICENSE).
