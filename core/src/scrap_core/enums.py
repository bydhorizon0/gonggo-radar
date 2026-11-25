from enum import StrEnum


class FetchMode(StrEnum):
    HTML = "html"
    API_GET = "api_get"
    API_POST = "api_post"


class SourceCategory(StrEnum):
    LOCAL_GOV = "지자체"
    CENTRAL_GOV = "중앙부처"
    AGENCY = "유관기관"
    PORTAL = "통합포털"


class AnnouncementKind(StrEnum):
    SUPPORT = "support"
    GENERAL = "general"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class RunTrigger(StrEnum):
    MANUAL = "manual"
    SCHEDULE = "schedule"
    CLI = "cli"


class ResultStatus(StrEnum):
    OK = "ok"
    EMPTY = "empty"
    ERROR = "error"


class ErrorType(StrEnum):
    TIMEOUT = "timeout"
    NETWORK = "network"
    HTTP = "http"
    SELECTOR = "selector"
    PARSE = "parse"
    UNKNOWN = "unknown"
