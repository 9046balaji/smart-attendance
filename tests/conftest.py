import os
import sys

# Set OpenMP duplicate library permission to prevent crashes on Windows/macOS
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

# Add the src directory to path to ensure modules are importable
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
)
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services"))
)
