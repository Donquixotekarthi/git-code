"""Metadata-only source discovery for Git Code dataset engineering."""

from .models import (
    DISCOVERY_SCHEMA_VERSION,
    DiscoveryQuery,
    DiscoveryValidationError,
    SourceCandidate,
    SourceProvider,
    SourceReviewStatus,
    SourceType,
)
from .providers import (
    GitHubRepositoryProvider,
    HuggingFaceDatasetProvider,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    SourceProviderError,
)
from .registry import SourceRegistry, SourceRegistryError
from .service import DiscoveryResult, SourceDiscoveryService

__all__ = [
    "DISCOVERY_SCHEMA_VERSION", "DiscoveryQuery", "DiscoveryResult", "DiscoveryValidationError",
    "GitHubRepositoryProvider", "HuggingFaceDatasetProvider", "ProviderRateLimitError",
    "ProviderRequestError", "ProviderResponseError", "SourceCandidate", "SourceDiscoveryService",
    "SourceProvider", "SourceProviderError", "SourceRegistry", "SourceRegistryError",
    "SourceReviewStatus", "SourceType",
]
