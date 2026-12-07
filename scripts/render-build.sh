#!/usr/bin/env bash
set -euo pipefail
python -m pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
if [[ "${VISITA_GRADING_DEMO:-false}" == "true" ]]; then
  python manage.py seed_grading
fi
