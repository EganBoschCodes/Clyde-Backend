# Anything here could route the child to API-key / third-party billing instead of the subscription.
FORBIDDEN_ENV_PREFIXES = (
    "ANTHROPIC_",
    "CLAUDE_CODE_USE_",
    "CLAUDE_CODE_SKIP_",
    "CLAUDE_CODE_API_KEY",
    "AWS_BEARER_TOKEN_BEDROCK",
    "VERTEX_",
)
FORBIDDEN_ENV_KEYS = frozenset({"CLOUD_ML_REGION"})
FORBIDDEN_SETTINGS_KEYS = ("apiKeyHelper", "awsAuthRefresh", "awsCredentialExport", "gcpAuthRefresh")
FORBIDDEN_GLOBAL_CONFIG_KEYS = ("primaryApiKey",)

# Values of the stream-json init event's apiKeySource that mean "no API key in use" (subscription OAuth).
SUBSCRIPTION_API_KEY_SOURCES = frozenset({"none"})


def is_forbidden_env_key(key: str) -> bool:
    return key in FORBIDDEN_ENV_KEYS or key.startswith(FORBIDDEN_ENV_PREFIXES)


def is_subscription_source(api_key_source: str | None) -> bool:
    return api_key_source in SUBSCRIPTION_API_KEY_SOURCES

# stream-json event types that must never arrive before the init event has been checked.
PRE_INIT_OUTPUT_TYPES = ("assistant", "user", "result")
