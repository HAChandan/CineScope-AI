-- CineScope AI — database setup (Phase B0)
-- Run as the `postgres` superuser with psql, AFTER restoring dvdrental:
--   psql -U postgres -h localhost -f scripts/setup_db.sql
-- Change the 'change_me' passwords and update backend/.env to match.
-- (`\c` only works in psql. In pgAdmin, run the second half while connected to dvdrental.)

-- ---------------------------------------------------------------
-- Read-only user for the AI
-- ---------------------------------------------------------------
CREATE ROLE cinescope_ro LOGIN PASSWORD 'change_me';
GRANT CONNECT ON DATABASE dvdrental TO cinescope_ro;

\c dvdrental
GRANT USAGE ON SCHEMA public TO cinescope_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO cinescope_ro;

-- Hide staff.password and staff.picture: column-level grant only.
-- (So `SELECT * FROM staff` fails for this user — intended.)
REVOKE SELECT ON staff FROM cinescope_ro;
GRANT SELECT (staff_id, first_name, last_name, address_id, email, store_id, active, username, last_update)
  ON staff TO cinescope_ro;

ALTER ROLE cinescope_ro SET default_transaction_read_only = on;
ALTER ROLE cinescope_ro SET statement_timeout = '10s';

-- ---------------------------------------------------------------
-- App database for LangGraph checkpoints and thread metadata
-- ---------------------------------------------------------------
CREATE DATABASE cinescope_app;
CREATE ROLE cinescope_app_user LOGIN PASSWORD 'change_me';
ALTER DATABASE cinescope_app OWNER TO cinescope_app_user;
