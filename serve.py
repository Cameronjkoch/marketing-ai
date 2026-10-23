"""Start the review dashboard from anywhere.

    python marketing-ai/serve.py          real Claude calls
    python marketing-ai/serve.py --mock   fake output, free, for demos and testing
"""
import os
import sys

if "--mock" in sys.argv:
    os.environ["MARKETING_AI_MOCK"] = "1"

from marketing_ai.dashboard import app  # noqa: E402  (import after the env var is set)

if __name__ == "__main__":
    app.run(debug=False, port=5000)
