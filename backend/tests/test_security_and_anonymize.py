from app.core.audit import sanitize_details
from app.core.security import hash_password, is_valid_cpf, normalize_cpf, verify_password
from scripts.anonymize_coop import anonymize_row, synthetic_valid_cpf


def test_cpf_normalization_and_validation():
    assert normalize_cpf("529.982.247-25") == "52998224725"
    assert is_valid_cpf("529.982.247-25") is True
    assert is_valid_cpf("11111111111") is False
    assert is_valid_cpf("52998224720") is False


def test_password_hash_and_verify():
    hashed = hash_password("SenhaForte123!")
    assert hashed != "SenhaForte123!"
    assert verify_password("SenhaForte123!", hashed) is True
    assert verify_password("Errada123!", hashed) is False


def test_audit_sanitizes_sensitive_keys():
    cleaned = sanitize_details(
        {
            "role": "ADMIN_COOP",
            "password": "secret-password",
            "nested": {"jwt_secret_key": "abc", "ok": 1},
        }
    )
    assert cleaned["role"] == "ADMIN_COOP"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["jwt_secret_key"] == "[REDACTED]"
    assert cleaned["nested"]["ok"] == 1


def test_anonymizer_strips_pii_and_generates_valid_cpf():
    salt = "test-salt-phrase-123"
    cpf_a = synthetic_valid_cpf("EXT-001", salt)
    cpf_b = synthetic_valid_cpf("EXT-001", salt)
    assert cpf_a == cpf_b
    assert is_valid_cpf(cpf_a) is True

    row = {
        "external_id": "EXT-001",
        "cpf": "52998224725",
        "full_name": "João da Silva Real",
        "phone": "44999998888",
        "email": "joao@example.com",
        "endereco": "Linha Rural Km 5",
        "uc_code": "UC-REAL-77",
        "latitude": "-24.281234",
        "longitude": "-53.841567",
        "activity_type": "AVICULTURA",
    }
    anon = anonymize_row(row, salt=salt, hash_uc=True)
    assert "cpf" not in anon
    assert "email" not in anon
    assert "endereco" not in anon
    assert is_valid_cpf(anon["cpf_anon"]) is True
    assert "João" not in anon["full_name"]
    assert anon["phone"] == "00000000000"
    assert anon["uc_code"].startswith("UC-")
    assert anon["uc_code"] != "UC-REAL-77"
    assert anon["latitude"] == "-24.281"
    assert anon["longitude"] == "-53.842"
    assert anon["activity_type"] == "AVICULTURA"
