"""Minimal, dependency-free Prometheus metrics (text exposition format 0.0.4).

Why hand-written? The app only needs a counter, a histogram and a few gauges,
and writing them ourselves shows exactly what Prometheus scrapes from /metrics.
"""
import threading

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def _escape(value):
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _labels(pairs):
    return ",".join(f'{k}="{_escape(v)}"' for k, v in pairs)


class Metrics:
    def __init__(self, app_info=None):
        self._lock = threading.Lock()
        self._requests = {}   # (method, endpoint, status) -> count
        self._latency = {}    # (method, endpoint) -> [bucket_counts, sum, count]
        self._gauges = {}     # name -> (help, value)
        self.app_info = app_info or {}

    def observe_request(self, method, endpoint, status, seconds):
        with self._lock:
            key = (method, endpoint, str(status))
            self._requests[key] = self._requests.get(key, 0) + 1
            entry = self._latency.setdefault(
                (method, endpoint), [[0] * (len(BUCKETS) + 1), 0.0, 0]
            )
            idx = len(BUCKETS)  # +Inf bucket
            for i, upper in enumerate(BUCKETS):
                if seconds <= upper:
                    idx = i
                    break
            entry[0][idx] += 1
            entry[1] += seconds
            entry[2] += 1

    def set_gauge(self, name, help_text, value):
        with self._lock:
            self._gauges[name] = (help_text, value)

    def render(self):
        lines = []
        with self._lock:
            lines += ["# HELP http_requests_total Total number of HTTP requests.",
                      "# TYPE http_requests_total counter"]
            for (method, endpoint, status), count in sorted(self._requests.items()):
                lab = _labels([("method", method), ("endpoint", endpoint), ("status", status)])
                lines.append(f"http_requests_total{{{lab}}} {count}")

            lines += ["# HELP http_request_duration_seconds HTTP request latency in seconds.",
                      "# TYPE http_request_duration_seconds histogram"]
            for (method, endpoint), (buckets, total, count) in sorted(self._latency.items()):
                base = [("method", method), ("endpoint", endpoint)]
                cumulative = 0
                for upper, n in zip(BUCKETS, buckets):
                    cumulative += n
                    lines.append(
                        f"http_request_duration_seconds_bucket{{{_labels(base + [('le', upper)])}}} {cumulative}")
                cumulative += buckets[-1]
                lines.append(
                    f"http_request_duration_seconds_bucket{{{_labels(base + [('le', '+Inf')])}}} {cumulative}")
                lines.append(f"http_request_duration_seconds_sum{{{_labels(base)}}} {total}")
                lines.append(f"http_request_duration_seconds_count{{{_labels(base)}}} {count}")

            for name, (help_text, value) in sorted(self._gauges.items()):
                lines += [f"# HELP {name} {help_text}", f"# TYPE {name} gauge", f"{name} {value}"]

            if self.app_info:
                lines += ["# HELP app_info Static information about the running application.",
                          "# TYPE app_info gauge",
                          f"app_info{{{_labels(sorted(self.app_info.items()))}}} 1"]
        return "\n".join(lines) + "\n"
