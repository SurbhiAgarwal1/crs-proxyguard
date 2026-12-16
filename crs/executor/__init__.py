"""Target environment management and protocol execution engine."""

from crs.executor.nginx_target import NginxTargetManager
from crs.executor.runner import HTTP2_CLIENT_PREFACE, TcpFrameRunner, parse_http2_frames

__all__ = [
    "HTTP2_CLIENT_PREFACE",
    "NginxTargetManager",
    "TcpFrameRunner",
    "parse_http2_frames",
]
