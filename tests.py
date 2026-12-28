from pathlib import Path


def load_tests(loader, tests, pattern):
    """Запускает поиск тестов в каталоге Django-приложений из корня проекта."""
    backend = str(Path(__file__).resolve().parent / "backend")
    return loader.discover(backend, pattern=pattern, top_level_dir=backend)
