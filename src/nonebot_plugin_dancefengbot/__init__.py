"""DanceFengBot shared package and original NoneBot entry point."""

try:
    import nonebot  # noqa: F401
except ImportError:
    # AstrBot imports this package as a framework-neutral business library.
    pass
else:
    from .nonebot_entry import *  # noqa: F403
    from .nonebot_entry import __plugin_meta__, __version__
