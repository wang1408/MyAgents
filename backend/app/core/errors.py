from fastapi import HTTPException, status


def api_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


def unauthorized(message: str = "认证信息无效或已过期") -> HTTPException:
    error = api_error(status.HTTP_401_UNAUTHORIZED, "AUTH_UNAUTHORIZED", message)
    error.headers = {"WWW-Authenticate": "Bearer"}
    return error

