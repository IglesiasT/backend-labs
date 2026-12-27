import psycopg
from django.core.management.base import BaseCommand
from django.db import connection
from psycopg import sql


class Command(BaseCommand):
    help = "Crea la base del lab si no existe"

    def handle(self, *args, **options):
        db = connection.settings_dict
        # CREATE DATABASE no puede correr dentro de una transacción: por eso autocommit.
        with psycopg.connect(
            dbname="postgres",
            user=db["USER"],
            password=db["PASSWORD"],
            host=db["HOST"],
            port=db["PORT"],
            autocommit=True,
        ) as conn:
            try:
                conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db["NAME"])))
                self.stdout.write(f"Base {db['NAME']} creada")
            except psycopg.errors.DuplicateDatabase:
                self.stdout.write(f"La base {db['NAME']} ya existía")
