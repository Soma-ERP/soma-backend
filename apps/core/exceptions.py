from rest_framework.views import exception_handler


def soma_exception_handler(exc, context):
    """Contract error shape: {message, code?, fieldErrors?}.

    DRF validation errors → fieldErrors + generic message.
    Other API errors → message from exc.detail (+ code when provided).
    """
    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    out = {"message": "Une erreur est survenue."}

    if isinstance(data, dict):
        field_errors = {
            key: "; ".join(str(v) for v in (value if isinstance(value, list) else [value]))
            for key, value in data.items()
            if key not in ("detail", "message", "code")
        }
        if field_errors:
            out["fieldErrors"] = field_errors
            out["message"] = "Erreur de validation."
        if "detail" in data:
            out["message"] = str(data["detail"])
        elif "message" in data:
            out["message"] = str(data["message"])
        if "code" in data:
            out["code"] = data["code"]
    elif isinstance(data, list) and data:
        out["message"] = str(data[0])

    code = getattr(exc, "default_code", None)
    if code and "code" not in out:
        out["code"] = code

    response.data = out
    return response
