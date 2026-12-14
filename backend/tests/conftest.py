"""Keep test data out of the real data folder. Runs before the app is imported."""
import os
import tempfile

os.environ["RAINAI_DATA_DIR"] = tempfile.mkdtemp(prefix="rainai-test-")
