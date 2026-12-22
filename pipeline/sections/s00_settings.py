# Settings (the notebook's settings cell, GitHub version).
# The USGS key comes from the repository secret USGS_API_KEY. It is never written in this repository or printed.
# ArcGIS Online settings (folder, group, sharing, daily task) are gone: GitHub Actions runs the schedule
# (.github/workflows/refresh.yml) and GitHub Pages publishes the site.
import os

USGS_API_KEY = os.environ.get("USGS_API_KEY", "")   # free key from https://api.waterdata.usgs.gov/signup/ (strongly recommended)
DASHBOARD_TITLE = "Missouri Drought Dashboard"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SITE_DATA_DIR = os.environ.get("SITE_DATA_DIR") or os.path.join(REPO_ROOT, "site", "data")
