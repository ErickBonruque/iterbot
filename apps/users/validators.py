import re

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

# RA da UTFPR: "a" + 7 números. O "a" é opcional na digitação e pode vir com
# espaço ("a 2576864"); dígito ou letra colados não valem ("a25768641").
_RA_PATTERN = re.compile(r"(?<![a-z0-9])a?\s?(\d{7})(?![a-z0-9])")
_EMAIL_PATTERN = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")


def normalize_ra(text: str | None) -> str | None:
    """RA na forma canônica ``a1234567``, ou None se o texto não traz um RA.

    Aceita o jeito que as pessoas digitam ("RA: A1234567", "1234567"). Texto com
    "@" é e-mail, mesmo que comece com o RA (``a1234567@alunos...``); mais de um
    RA na mesma mensagem é ambíguo. Nos dois casos quem chama pede de novo.
    """
    if not text or "@" in text:
        return None
    found = set(_RA_PATTERN.findall(text.lower()))
    return f"a{found.pop()}" if len(found) == 1 else None


def extract_email(text: str | None) -> str | None:
    """Único e-mail contido no texto ("Meu e-mail: x@y.br" → "x@y.br"), ou None."""
    if not text:
        return None
    found = set(_EMAIL_PATTERN.findall(re.sub(r"\s*@\s*", "@", text.lower())))
    if len(found) != 1:
        return None
    email = found.pop()
    try:
        validate_email(email)
    except ValidationError:
        return None
    return email


def is_utfpr_email(email: str) -> bool:
    return email.endswith("@alunos.utfpr.edu.br")


def validate_utfpr_email(email: str) -> None:
    """
    Valida se o e-mail pertence ao domínio @alunos.utfpr.edu.br.

    Raises:
        ValidationError: Se o e-mail não for do domínio institucional.
    """
    if not is_utfpr_email(email):
        raise ValidationError(
            "Apenas e-mails @alunos.utfpr.edu.br são aceitos.",
            code="invalid_email_domain",
        )
