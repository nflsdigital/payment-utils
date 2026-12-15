"""payment-utils — Brazilian payment data parsing and validation API."""

import base64
import os
from decimal import Decimal
from typing import Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field

from payment_utils import __version__
from payment_utils.boleto import (
    extract_amount,
    extract_due_date,
    identify,
    linha_digitavel_to_barcode,
    validate_check_digit,
)
from payment_utils.currency import format_brl, normalize_barcode, parse, quantize
from payment_utils.scan import MultipleBoletos, PdfPasswordProtected, is_pdf, scan_document
from payment_utils.pix import validate_key

ENVIRONMENT = os.getenv("ENV", "production")


def _operation_id(route: APIRoute) -> str:
    return route.name


app = FastAPI(
    title="payment-utils",
    description=(
        "Brazilian payment data parsing and validation API. "
        "Parse boleto barcodes (bank and convenio), validate PIX keys "
        "(CPF, CNPJ, email, phone, EVP), and parse/format BRL currency values."
    ),
    version=__version__,
    generate_unique_id_function=_operation_id,
    openapi_tags=[
        {"name": "boleto", "description": "Parse and validate Brazilian boleto (bank slip) barcodes."},
        {"name": "currency", "description": "Parse and format Brazilian Real (BRL) currency values."},
        {"name": "pix", "description": "Validate Brazilian PIX key formats and check digits."},
    ],
)



class ErrorResponse(BaseModel):
    """Standard error response body for OpenAPI documentation."""

    detail: str


class HealthResponse(BaseModel):
    """Standard health check response."""

    status: str


@app.get("/", include_in_schema=False)
def home():
    return {"message": f"payment-utils is running in {ENVIRONMENT} mode"}


@app.get("/health", response_model=HealthResponse, include_in_schema=False)
def health_check() -> HealthResponse:
    return HealthResponse(status="healthy")


# ── Boleto models ────────────────────────────────────────────────────────────


class BarcodeRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "barcode": "23791140000000123453333333333333333333333333",
            }
        }
    )

    barcode: str = Field(
        ...,
        description=(
            "Boleto barcode or linha digitável. Accepts 44-digit barcode "
            "(bank or convenio), 47-digit linha digitável (bank), or 48-digit "
            "linha digitável (convenio). Non-digit characters are stripped automatically."
        ),
    )


class BoletoParseResponse(BaseModel):
    barcode_44: Optional[str] = Field(
        None, description="Canonical 44-digit barcode. Null for 48-digit convenio linha digitável."
    )
    type: str = Field(
        ..., description="Boleto type: 'bank' (título bancário), 'convenio' (arrecadação), or 'unknown'."
    )
    bank_code: Optional[str] = Field(
        None, description="3-digit bank code (bank boletos only)."
    )
    bank_name: Optional[str] = Field(
        None, description="Bank name if recognized (e.g., 'Bradesco', 'Itaú')."
    )
    segment: Optional[str] = Field(
        None, description="Billing segment for convenio boletos (e.g., 'Telecomunicações', 'Energia/Gás')."
    )
    amount: Optional[str] = Field(
        None, description="Extracted amount in BRL as a decimal string (e.g., '356.62'). Null if amount is variable or not encoded."
    )
    due_date: Optional[str] = Field(
        None, description="Extracted due date in ISO 8601 format (YYYY-MM-DD). Null for convenio boletos or when not encoded."
    )
    check_digit_valid: Optional[bool] = Field(
        None, description="Whether the barcode check digit is valid. Null for convenio boletos (not yet implemented)."
    )


class BoletoValidateResponse(BaseModel):
    valid: bool = Field(
        ..., description="Whether the barcode has a valid length and check digit."
    )
    check_digit_ok: Optional[bool] = Field(
        None, description="Check digit verification result. Null if not applicable."
    )
    type: str = Field(
        ..., description="Boleto type: 'bank', 'convenio', or 'unknown'."
    )
    length: int = Field(
        ..., description="Number of digits in the normalized barcode."
    )


class BoletoScanBase64Request(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "image_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
            }
        }
    )

    image_base64: str = Field(
        ...,
        description=(
            "Base64-encoded image file containing a boleto barcode. "
            "Accepts PNG, JPEG, or other common image formats."
        ),
    )


# ── Currency models ──────────────────────────────────────────────────────────


class CurrencyParseRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {"value": "1.234,56"}
        }
    )

    value: str = Field(
        ...,
        description=(
            "Currency string to parse. Accepts both Brazilian format (1.234,56) "
            "and US format (1,234.56). Thousands separators are ignored. "
            "Must be a positive value."
        ),
    )


class CurrencyParseResponse(BaseModel):
    amount: str = Field(
        ..., description="Normalized decimal amount as string (e.g., '1234.56')."
    )
    formatted: str = Field(
        ..., description="Amount formatted as BRL (e.g., 'R$ 1.234,56')."
    )


class CurrencyFormatRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {"amount": "1234.56"}
        }
    )

    amount: str = Field(
        ...,
        description="Numeric amount as a decimal string (e.g., '1234.56'). Will be rounded to 2 decimal places.",
    )


class CurrencyFormatResponse(BaseModel):
    formatted: str = Field(
        ..., description="Amount formatted as BRL with proper grouping (e.g., 'R$ 1.234,56')."
    )


# ── PIX models ───────────────────────────────────────────────────────────────


class PixKeyRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {"key": "529.982.247-25"}
        }
    )

    key: str = Field(
        ...,
        description=(
            "PIX key to validate. Supported formats: CPF (11 digits, with or without "
            "formatting), CNPJ (14 digits, with or without formatting), phone (+55DDDNUMBER), "
            "email, or EVP/UUID random key."
        ),
    )


class PixKeyResponse(BaseModel):
    valid: bool = Field(
        ..., description="Whether the key format is valid. For CPF/CNPJ, also validates check digits."
    )
    type: Optional[str] = Field(
        None, description="Key type: 'cpf', 'cnpj', 'phone', 'email', 'evp', or null if unrecognized."
    )
    normalized: Optional[str] = Field(
        None, description="Key in normalized form (digits only for CPF/CNPJ, lowercase for email/EVP). Null if invalid."
    )


# ── Boleto helpers ──────────────────────────────────────────────────────────


def _build_parse_response(normalized: str) -> BoletoParseResponse:
    """Build a BoletoParseResponse from a normalized barcode string."""
    barcode_44 = linha_digitavel_to_barcode(normalized)
    info = identify(normalized)
    amount = extract_amount(normalized)
    due_date = extract_due_date(normalized)
    check_valid = validate_check_digit(normalized)

    return BoletoParseResponse(
        barcode_44=barcode_44,
        type=info["type"],
        bank_code=info["bank_code"],
        bank_name=info["bank_name"],
        segment=info.get("segment"),
        amount=str(amount) if amount else None,
        due_date=due_date.isoformat() if due_date else None,
        check_digit_valid=check_valid,
    )


def _scan_upload(contents: bytes):
    """Scan a picture or a PDF and answer like /boleto/parse.

    A picture with no barcode keeps the plain 400 it always had. A PDF adds a
    ``code`` next to ``detail`` so a caller can tell the cases apart:
    NO_BARCODE, PDF_PASSWORD, MULTIPLE_BOLETOS.
    """
    pdf = is_pdf(contents)
    try:
        result = scan_document(contents)
    except PdfPasswordProtected:
        return JSONResponse(
            status_code=400,
            content={"detail": "The PDF is password-protected", "code": "PDF_PASSWORD"},
        )
    except MultipleBoletos as exc:
        return JSONResponse(
            status_code=400,
            content={"detail": f"The PDF holds {exc.count} different boletos", "code": "MULTIPLE_BOLETOS"},
        )

    if result is None:
        if pdf:
            return JSONResponse(
                status_code=400,
                content={"detail": "No boleto found in PDF", "code": "NO_BARCODE"},
            )
        raise HTTPException(status_code=400, detail="No barcode found in image")

    return _build_parse_response(result.barcode)


# ── Boleto endpoints ─────────────────────────────────────────────────────────


@app.post(
    "/boleto/parse",
    operation_id="parse_boleto",
    tags=["boleto"],
    summary="Parse a boleto barcode and extract all available data",
    description=(
        "Parse a Brazilian boleto barcode or linha digitável and extract amount, "
        "due date, bank/segment info, and check digit validity. Handles both bank "
        "boletos (títulos bancários) and convenio boletos (arrecadação/utility bills). "
        "Non-digit characters in the input are stripped automatically."
    ),
    response_model=BoletoParseResponse,
    responses={400: {"model": ErrorResponse}},
)
def parse_boleto(req: BarcodeRequest):
    normalized = normalize_barcode(req.barcode)
    if not normalized:
        raise HTTPException(status_code=400, detail="Empty barcode")

    if len(normalized) not in (44, 47, 48):
        raise HTTPException(
            status_code=400,
            detail=f"Barcode must be 44, 47, or 48 digits, got {len(normalized)}",
        )

    return _build_parse_response(normalized)


@app.post(
    "/boleto/validate",
    operation_id="validate_boleto",
    tags=["boleto"],
    summary="Validate a boleto barcode format and check digit",
    description=(
        "Check whether a boleto barcode has a valid length (44, 47, or 48 digits) "
        "and verify its check digit. Returns the boleto type and digit count."
    ),
    response_model=BoletoValidateResponse,
    responses={400: {"model": ErrorResponse}},
)
def validate_boleto(req: BarcodeRequest):
    normalized = normalize_barcode(req.barcode)
    length = len(normalized)
    is_valid_length = length in (44, 47, 48)
    info = identify(normalized) if is_valid_length else {"type": "unknown"}
    check_valid = validate_check_digit(normalized) if is_valid_length else None

    return BoletoValidateResponse(
        valid=is_valid_length and (check_valid is not False),
        check_digit_ok=check_valid,
        type=info["type"],
        length=length,
    )


@app.post(
    "/boleto/scan",
    operation_id="scan_boleto",
    tags=["boleto", "internal"],
    summary="Scan a boleto from an image or a PDF",
    description=(
        "Upload an image or a PDF containing a boleto. A PDF is searched for "
        "the typed line (linha digitável) in its text, with check digits "
        "verified, and falls back to decoding the barcode from the rendered "
        "pages; a password-protected PDF or one with several different "
        "boletos is refused with a `code`. The image is scanned "
        "for ITF (Interleaved 2 of 5) barcodes. If the barcode is not found "
        "in the original orientation, a 90-degree rotation is attempted. "
        "Returns the same parsed data as /boleto/parse."
    ),
    response_model=BoletoParseResponse,
    responses={400: {"model": ErrorResponse}},
)
async def scan_boleto(image: UploadFile = File(..., description="Image file containing a boleto barcode")):
    contents = await image.read()
    return _scan_upload(contents)


@app.post(
    "/boleto/scan-base64",
    operation_id="scan_boleto_base64",
    tags=["boleto"],
    summary="Scan a boleto barcode from a base64-encoded image",
    description=(
        "Decode a base64-encoded image and scan it for a boleto barcode. "
        "Accepts PNG, JPEG, or other common image formats encoded as a "
        "base64 string. If the barcode is not found in the original "
        "orientation, a 90-degree rotation is attempted. "
        "Returns the same parsed data as /boleto/parse."
    ),
    response_model=BoletoParseResponse,
    responses={400: {"model": ErrorResponse}},
)
def scan_boleto_base64(req: BoletoScanBase64Request):
    try:
        image_bytes = base64.b64decode(req.image_base64)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 encoding")

    return _scan_upload(image_bytes)


# ── Currency endpoints ───────────────────────────────────────────────────────


@app.post(
    "/currency/parse",
    operation_id="parse_currency",
    tags=["currency"],
    summary="Parse a Brazilian currency string into a normalized amount",
    description=(
        "Parse a BRL currency string accepting Brazilian (1.234,56) or US (1,234.56) "
        "format. Returns the normalized decimal amount and the BRL-formatted string."
    ),
    response_model=CurrencyParseResponse,
    responses={400: {"model": ErrorResponse}},
)
def parse_currency(req: CurrencyParseRequest):
    try:
        amount = parse(req.value)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return CurrencyParseResponse(
        amount=str(amount),
        formatted=format_brl(amount),
    )


@app.post(
    "/currency/format",
    operation_id="format_currency",
    tags=["currency"],
    summary="Format a numeric amount as Brazilian currency",
    description=(
        "Format a decimal amount as a BRL currency string with proper thousands "
        "separators and decimal comma (e.g., 1234.56 → 'R$ 1.234,56')."
    ),
    response_model=CurrencyFormatResponse,
    responses={400: {"model": ErrorResponse}},
)
def format_currency(req: CurrencyFormatRequest):
    try:
        amount = Decimal(req.amount)
        amount = quantize(amount)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid amount")

    return CurrencyFormatResponse(formatted=format_brl(amount))


# ── PIX endpoints ────────────────────────────────────────────────────────────


@app.post(
    "/pix/validate-key",
    operation_id="validate_pix_key",
    tags=["pix"],
    summary="Validate a PIX key and identify its type",
    description=(
        "Validate a Brazilian PIX key format. Supports CPF (with check digit "
        "verification), CNPJ (with check digit verification), phone (+55...), "
        "email, and EVP/UUID random keys. Returns the key type and normalized form."
    ),
    response_model=PixKeyResponse,
    responses={400: {"model": ErrorResponse}},
)
def validate_pix_key(req: PixKeyRequest):
    result = validate_key(req.key)
    return PixKeyResponse(**result)
