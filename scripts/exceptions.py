"""Custom exception hierarchy for the HR & Education analytics pipeline."""

from __future__ import annotations


class PipelineError(Exception):
    """Base error for all pipeline execution failures."""


class SchemaValidationError(PipelineError):
    """Raised when an input CSV or database table is missing required columns or constraints."""


class DataValidationError(PipelineError):
    """Raised when a record violates domain or format validation rules."""


class VerificationError(PipelineError):
    """Raised when SQL results disagree with independent manual calculations or invariants."""
