"""Unit tests for E.164 phone normalization, masking, and gateway URL helpers."""

from app.core.phone_utils import (
    mask_phone_number,
    normalize_gateway_base_url,
    normalize_phone_number_e164,
)


def test_normalize_indian_mobile_formats():
    assert normalize_phone_number_e164("9876543210") == "+919876543210"
    assert normalize_phone_number_e164("09876543210") == "+919876543210"
    assert normalize_phone_number_e164("919876543210") == "+919876543210"
    assert normalize_phone_number_e164("+91 98765-43210") == "+919876543210"


def test_normalize_international_and_invalid():
    assert normalize_phone_number_e164("+14155238886") == "+14155238886"
    assert normalize_phone_number_e164("+447911123456") == "+447911123456"
    assert normalize_phone_number_e164("12345") is None
    assert normalize_phone_number_e164("abc") is None
    assert normalize_phone_number_e164("") is None


def test_gateway_url_normalization_and_masking():
    assert normalize_gateway_base_url("192.168.1.50:8080/message") == "http://192.168.1.50:8080"
    assert normalize_gateway_base_url("http://10.0.0.5:8080/") == "http://10.0.0.5:8080"
    assert mask_phone_number("+919876543210") == "+91987****10"
