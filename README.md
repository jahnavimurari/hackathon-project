# The Lost & Found Detective

An AI-assisted campus lost and found starter application. The Flask API uses PostgreSQL when `DATABASE_URL` is configured and SQLite for local demos. Matching always labels the scoring method; optional model integrations can be added through the agent service boundary.

## Run locally

1. Create a Python virtual environment and install `backend/requirements.txt`.
2. Copy `.env.example` to `.env` and set `JWT_SECRET_KEY` before deployment.
3. Start the API with `python backend/run.py`.
4. In another terminal run `npm install && npm run dev` in `frontend`.

The demo seeds no credentials. Register an account at the UI; to create an administrator, set `ADMIN_EMAIL` to the account email before registration. Use a production PostgreSQL URL, HTTPS, secure upload storage, SMTP, and secret manager before public deployment.

## Architecture

React + TypeScript frontend; Flask REST API with SQLAlchemy persistence; matching pipeline composed of image, description, location/time, decision, verification, and notification agents. The initial implementation uses transparent rule-based scoring and makes no claim of model-generated vision predictions. Image URLs are accepted as metadata; configure a private object-storage provider before enabling uploads.
