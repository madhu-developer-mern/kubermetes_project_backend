-- Logical PostgreSQL databases for each stateful microservice.
-- Run as a PostgreSQL superuser:
--   psql -U postgres -f infrastructure/postgres/init-databases.sql

CREATE DATABASE auth_db;
CREATE DATABASE product_db;
CREATE DATABASE order_db;
CREATE DATABASE inventory_db;
CREATE DATABASE payment_db;
CREATE DATABASE notification_db;
CREATE DATABASE user_db;
