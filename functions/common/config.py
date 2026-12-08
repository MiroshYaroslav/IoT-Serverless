from __future__ import annotations

import os


def aws_region() -> str:
    return os.getenv("AWS_REGION", "eu-central-1")
