"""Run-specific logging without configuring unrelated application loggers."""
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def configure_logging(directory: Path, level: str = "INFO") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"validate_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_{uuid4().hex[:10]}.log"
    logger = logging.getLogger("cavi")
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    for handler in [logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler()]:
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return path
