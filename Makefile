.PHONY: run
run:
	 uv run python manage.py runserver

.PHONY: makemigrations
makemigrations:
	 uv run python manage.py makemigrations

.PHONY: migrate
migrate:
	uv run python manage.py migrate

.PHONY: superuser
superuser:
	uv run python manage.py createsuperuser

.PHONY: combined
combined: migrations migrate ;

.PHONY: test
tests:
	uv run python manage.py test base.test