"""Centralized HTTP application exception hierarchy."""

from fastapi import status


class AppException(Exception):
    """Base application exception handled uniformly by FastAPI."""

    def __init__(
        self,
        detail: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        code: str = "APP_ERROR",
    ) -> None:
        self.detail = detail
        self.status_code = status_code
        self.code = code
        super().__init__(detail)


class BadRequestException(AppException):
    """Raised on validation or business-rule input errors."""

    def __init__(self, detail: str, code: str = "BAD_REQUEST") -> None:
        super().__init__(detail=detail, status_code=status.HTTP_400_BAD_REQUEST, code=code)


class UnauthorizedException(AppException):
    """Raised when JWT or API key authentication fails."""

    def __init__(self, detail: str = "Authentication required", code: str = "UNAUTHORIZED") -> None:
        super().__init__(detail=detail, status_code=status.HTTP_401_UNAUTHORIZED, code=code)


class ForbiddenException(AppException):
    """Raised when credentials lack required scope or role."""

    def __init__(self, detail: str = "Insufficient permissions", code: str = "FORBIDDEN") -> None:
        super().__init__(detail=detail, status_code=status.HTTP_403_FORBIDDEN, code=code)


class NotFoundException(AppException):
    """Raised when a requested resource cannot be found."""

    def __init__(self, detail: str = "Resource not found", code: str = "NOT_FOUND") -> None:
        super().__init__(detail=detail, status_code=status.HTTP_404_NOT_FOUND, code=code)


class RateLimitExceededException(AppException):
    """Raised when the sliding-window rate limiter rejects a request."""

    def __init__(
        self,
        detail: str = "SMS rate limit exceeded",
        retry_after_seconds: int = 60,
    ) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__(
            detail=detail,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code="RATE_LIMIT_EXCEEDED",
        )
