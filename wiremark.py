"""Sublime Text entry point. Keep imports here small for plugin reloads."""
import importlib
import sys

loaded_helpers = {name: __package__ + '.lib.' + name in sys.modules
                  for name in ('source', 'completions', 'plugin')}
from .lib import source, completions, plugin

# Reload helpers too when developing through the local package link.
for module in (source, completions, plugin):
    if loaded_helpers[module.__name__.rsplit('.', 1)[-1]]:
        importlib.reload(module)

from .lib.plugin import (  # noqa: F401
    WiremarkOpenPreviewCommand, WiremarkClosePreviewCommand, WiremarkPreviewMenuCommand,
    WiremarkRefreshPreviewCommand, WiremarkZoomPreviewCommand, WiremarkSetPreviewThemeCommand,
    WiremarkOpenInEditorCommand, WiremarkCopyEditorLinkCommand,
    WiremarkNewExampleCommand, WiremarkRetryNodeCommand, WiremarkDownloadNodeCommand,
    WiremarkSetNodePathCommand, WiremarkEventListener, unload,
)


def plugin_unloaded():
    unload()
