"""Framework-independent errors raised by services; main.py maps them to HTTP codes."""
from __future__ import annotations


class AppError(Exception):
    status_code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    status_code = 404


class ConflictError(AppError):
    status_code = 409


class BadRequestError(AppError):
    status_code = 400


class ServiceUnavailableError(AppError):
    status_code = 503
