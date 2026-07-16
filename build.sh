#!/bin/bash

echo "========================================="
echo "🚀 Starting JobScout Application"
echo "========================================="

uv run python manage.py migrate --no-input

# Collect static files
echo "Collecting static files..."
uv run python manage.py collectstatic --no-input --clear

echo "========================================="
echo "Setup complete!"
echo "========================================="

# Start server
echo "Starting web server..."
uv run python manage.py runserver 0.0.0.0:8000