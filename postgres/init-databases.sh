#!/bin/sh
# Executado UMA vez, na criação do volume do PostgreSQL (docker-entrypoint-initdb.d).
# Cria um banco lógico e um usuário dono para cada microsserviço (database-per-service).
# Para recriar: docker compose down -v  (apaga os dados!)
set -eu

create_service_db() {
    db="$1"; user="$2"; password="$3"
    echo "[init] criando banco $db (dono: $user)"
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<EOSQL
CREATE USER $user WITH PASSWORD '$password';
CREATE DATABASE $db OWNER $user;
REVOKE ALL ON DATABASE $db FROM PUBLIC;
EOSQL
}

create_service_db product_db   product_user   "$PRODUCT_DB_PASSWORD"
create_service_db inventory_db inventory_user "$INVENTORY_DB_PASSWORD"
create_service_db order_db     order_user     "$ORDER_DB_PASSWORD"
create_service_db shipment_db  shipment_user  "$SHIPMENT_DB_PASSWORD"
create_service_db audit_db     audit_user     "$AUDIT_DB_PASSWORD"
