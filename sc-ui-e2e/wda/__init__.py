"""External WDA client — shared by serve_bridge and recorder."""

from .client import WdaClient, is_wda_ready, detect_wda_port

__all__ = ["WdaClient", "is_wda_ready", "detect_wda_port"]
