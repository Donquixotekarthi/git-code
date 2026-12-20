class ModelProviderError(Exception):
    """Base class for model provider failures."""


class UnknownProviderError(ModelProviderError, ValueError):
    """GITCODE_PROVIDER names a provider that does not exist."""


class ModelUnavailableError(ModelProviderError):
    """The selected model cannot run (for example, no trained weights).

    The message is returned to API clients, so it must stay generic and
    must never contain filesystem paths or other local details.
    """


class ModelGenerationError(ModelProviderError):
    """The model answered, but reported that it did not succeed."""

    def __init__(self, task_id: str):
        super().__init__("The model could not complete the request.")
        self.task_id = task_id
