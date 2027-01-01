import pytest

from app.guardrails.guardrail import check_output_guardrail


@pytest.mark.parametrize(
    "email, expected",
    [
        ("security@finsolve.com", "security@finsolve.com"),
        ("SECURITY@FINSOLVE.COM", "SECURITY@FINSOLVE.COM"),
        ("alice@finsolve.com", "[REDACTED]"),
        ("alice@company.com", "[REDACTED]"),
        ("security@company.example", "[REDACTED]"),
        ("person@example.org", "[REDACTED]"),
    ],
)
def test_output_guardrail_only_allows_exact_security_mailbox(email, expected):
    assert check_output_guardrail(f"Contact {email}") == f"Contact {expected}"
