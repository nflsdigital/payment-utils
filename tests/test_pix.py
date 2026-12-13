from payment_utils.pix import validate_key


class TestValidateCpf:
    def test_valid_cpf(self):
        result = validate_key("52998224725")
        assert result["valid"] is True
        assert result["type"] == "cpf"
        assert result["normalized"] == "52998224725"

    def test_valid_cpf_formatted(self):
        result = validate_key("529.982.247-25")
        assert result["valid"] is True
        assert result["type"] == "cpf"
        assert result["normalized"] == "52998224725"

    def test_invalid_cpf_check_digit(self):
        result = validate_key("52998224700")
        assert result["valid"] is False
        assert result["type"] == "cpf"

    def test_all_same_digits(self):
        result = validate_key("11111111111")
        assert result["valid"] is False


class TestValidateCnpj:
    def test_valid_cnpj(self):
        result = validate_key("11222333000181")
        assert result["valid"] is True
        assert result["type"] == "cnpj"

    def test_valid_cnpj_formatted(self):
        result = validate_key("11.222.333/0001-81")
        assert result["valid"] is True
        assert result["type"] == "cnpj"
        assert result["normalized"] == "11222333000181"

    def test_invalid_cnpj_check_digit(self):
        result = validate_key("11222333000100")
        assert result["valid"] is False
        assert result["type"] == "cnpj"


class TestValidatePhone:
    def test_valid_phone(self):
        result = validate_key("+5511999887766")
        assert result["valid"] is True
        assert result["type"] == "phone"

    def test_valid_landline(self):
        result = validate_key("+553334561234")
        assert result["valid"] is True
        assert result["type"] == "phone"

    def test_invalid_phone_no_prefix(self):
        result = validate_key("11999887766")
        # 11 digits matches CPF pattern, not phone
        assert result["type"] == "cpf"

    def test_legacy_mobile_missing_ninth_digit(self):
        # 8-digit subscriber starting with 9: pre-2013 mobile format still
        # found in WhatsApp JIDs. Not a valid DICT key (Inter DCT29) — the
        # exact shape that let a fabricated key through on 2026-07-21.
        result = validate_key("+553391649152")
        assert result["valid"] is False

    def test_landline_cannot_start_with_9(self):
        result = validate_key("+551193456789"[:13])  # +55 11 9345-6789
        assert result["valid"] is False

    def test_landline_cannot_start_with_0_or_1(self):
        assert validate_key("+551112345678")["valid"] is False

    def test_mobile_must_start_with_9(self):
        # 9-digit subscriber not starting with 9 is not a mobile
        result = validate_key("+5511812345678")
        assert result["valid"] is False


class TestValidateEmail:
    def test_valid_email(self):
        result = validate_key("user@example.com")
        assert result["valid"] is True
        assert result["type"] == "email"
        assert result["normalized"] == "user@example.com"

    def test_case_normalized(self):
        result = validate_key("User@Example.COM")
        assert result["normalized"] == "user@example.com"


class TestValidateEvp:
    def test_valid_uuid(self):
        result = validate_key("123e4567-e89b-12d3-a456-426614174000")
        assert result["valid"] is True
        assert result["type"] == "evp"

    def test_uppercase_uuid(self):
        result = validate_key("123E4567-E89B-12D3-A456-426614174000")
        assert result["valid"] is True
        assert result["type"] == "evp"


class TestInvalidKeys:
    def test_empty(self):
        result = validate_key("")
        assert result["valid"] is False

    def test_none(self):
        result = validate_key(None)
        assert result["valid"] is False

    def test_random_string(self):
        result = validate_key("not-a-key")
        assert result["valid"] is False
