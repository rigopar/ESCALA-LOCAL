"""Crea las tablas en la base de datos a partir de models.py.

Es la alternativa a pegar schema.sql en el SQL Editor de Supabase. Use una de las dos.
Con este script NO se activa RLS; si lo usa, ejecute después las dos líneas
ALTER TABLE ... ENABLE ROW LEVEL SECURITY del final de schema.sql.

Uso (desde la carpeta backend, con DATABASE_URL en .env):
    python crear_tablas.py
"""
import sys

from database import Base, obtener_engine
import models  # noqa: F401  (registra las tablas en Base.metadata)


def main() -> int:
    engine = obtener_engine()
    if engine is None:
        print("Falta DATABASE_URL. Copie .env.example a .env y complete la cadena de Supabase.")
        return 1
    Base.metadata.create_all(engine)   # no borra ni modifica tablas que ya existen
    print("Listo. Tablas:", ", ".join(sorted(Base.metadata.tables)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
