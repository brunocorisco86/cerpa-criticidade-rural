"""Lightweight in-process telemetry counters (zero extra dependencies, tiny RAM)."""

from dataclasses import dataclass


@dataclass
class RuntimeTelemetry:
    http_requests_total: int = 0
    http_duration_ms_total: float = 0.0
    login_errors_total: int = 0
    outbox_processed_total: int = 0
    outbox_failed_total: int = 0

    def record_request(self, duration_ms: float) -> None:
        self.http_requests_total += 1
        self.http_duration_ms_total += duration_ms

    @property
    def avg_duration_ms(self) -> float:
        if self.http_requests_total == 0:
            return 0.0
        return round(self.http_duration_ms_total / self.http_requests_total, 2)

    def reset(self) -> None:
        self.http_requests_total = 0
        self.http_duration_ms_total = 0.0
        self.login_errors_total = 0
        self.outbox_processed_total = 0
        self.outbox_failed_total = 0


telemetry = RuntimeTelemetry()
