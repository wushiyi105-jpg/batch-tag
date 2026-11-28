import os
import tempfile
from pathlib import Path

os.environ.setdefault("BATCH_TAG_DB", str(Path(tempfile.mkdtemp()) / "test.db"))
