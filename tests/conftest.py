import os

# API tests must not start the real DGS / Uni-Sign GPU workers during app startup.
os.environ.setdefault("FSBOARD_CONTINUOUS_WARM_ON_START", "0")
