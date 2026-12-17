from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from mcp.server.mcpserver.exceptions import ToolError
from rest_framework import serializers


def _format_error(value: Any) -> str:
    if isinstance(value, dict):
        return "; ".join(
            f"{field}: {_format_error(messages)}"
            for field, messages in value.items()
        )
    if isinstance(value, (list, tuple)):
        return " ".join(str(message) for message in value)
    return str(value)


def enregistrer(
    serializer: serializers.BaseSerializer,
    **save_kwargs: Any,
) -> Any:
    """Valide et enregistre un serializer DRF en exposant ses erreurs."""
    if not serializer.is_valid():
        raise ToolError(f"Données refusées - {_format_error(serializer.errors)}")

    try:
        serializer.save(**save_kwargs)
    except DjangoValidationError as exc:
        errors = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        raise ToolError(f"Données refusées - {_format_error(errors)}") from exc

    return serializer.data
