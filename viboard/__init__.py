
def main(argv: list[str] | None = None) -> int:
    from .platform.desktop import prepare_process_environment

    prepare_process_environment()
    from .app import main as app_main

    return app_main(argv)


__all__ = ["main"]
