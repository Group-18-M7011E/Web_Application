-- Runs once, when the PostgreSQL data directory is empty.
-- One database per service (each service owns its data) plus one for Keycloak.
CREATE DATABASE users;
CREATE DATABASE challenges;
CREATE DATABASE keycloak;
