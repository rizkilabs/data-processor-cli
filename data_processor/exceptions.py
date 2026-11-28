"""Custom exceptions for the data processor."""


class DataProcessorError(Exception):
    """Base class for all data processor errors."""


class DataLoadError(DataProcessorError):
    """Raised when a dataset cannot be read or parsed."""