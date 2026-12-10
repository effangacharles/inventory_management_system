#!/usr/bin/env bash
set -o errexit


python manage.py migrate && gunicorn inventory_system.wsgi:application
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python manage.py check --deploy
python manage.py collectstatic --noinput
