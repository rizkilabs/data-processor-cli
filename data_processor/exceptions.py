"""Custom exceptions for the data processor."""


class DataProcessorError(Exception):
    """Base class for all data processor errors."""


class DataLoadError(DataProcessorError):
    """Raised when a dataset cannot be read or parsed."""


class ValidationError(DataProcessorError):
    """Raised when validation cannot run, e.g. a rule points to a missing column."""

    
class RuleConfigError(DataProcessorError):
    """Raised when a validation rules file is missing or invalid."""

    
class TransformError(DataProcessorError):
    """Raised when a transformation cannot be applied, e.g. a bad filter or column."""


class DataWriteError(DataProcessorError):
    """Raised when a result cannot be written to disk."""


class CleaningError(DataProcessorError):
    """Raised when cleaning options are invalid, e.g. an unknown column or fill strategy."""


class LogSetupError(DataProcessorError):
    """Raised when logging cannot be configured, e.g. the log file is not writable."""