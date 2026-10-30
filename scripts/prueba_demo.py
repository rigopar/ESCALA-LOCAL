#!/usr/bin/env python3
"""Prueba de humo de la API de Escala. Solo usa la biblioteca estándar.

Uso:
    python scripts/prueba_demo.py                       # API local (puerto 8000)
    python scripts/prueba_demo.py https://escala-api.vercel.app

Comprueba: servicio vivo, análisis de una imagen de ejemplo, rechazo de un fruto
inválido y rechazo de un archivo que no es imagen. Termina con código 1 si algo falla.
"""
import json
import math
import random
import struct
import sys
import time
import urllib.error
import urllib.request
import uuid
import zlib


def png_de_ejemplo(ancho=640, alto=480):
    """Fruto verde sobre fondo gris claro con tres manchas oscuras y algo de ruido."""
    rng = random.Random(1)
    manchas = [(260, 210, 22), (380, 270, 28), (330, 170, 16)]
    cx, cy, radio = ancho // 2, alto // 2, 180
    filas = bytearray()
    for y in range(alto):
        filas.append(0)
        for x in range(ancho):
            if any(math.hypot(x - mx, y - my) <= r for mx, my, r in manchas):
                base = (20, 40, 60)
            elif math.hypot(x - cx, y - cy) <= radio:
                base = (40, 170, 60)
            else:
                base = (215, 215, 215)
            filas.extend(min(255, max(0, int(c + rng.gauss(0, 6)))) for c in base)

    def trozo(tipo, datos):
        cuerpo = tipo + datos
        return struct.pack(">I", len(datos)) + cuerpo + struct.pack(">I", zlib.crc32(cuerpo))

    cabecera = struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", cabecera)
            + trozo(b"IDAT", zlib.compress(bytes(filas))) + trozo(b"IEND", b""))


def multipart(campos, archivo):
    frontera = uuid.uuid4().hex
    cuerpo = b""
    for nombre, valor in campos.items():
        cuerpo += (f'--{frontera}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n'
                   f"{valor}\r\n").encode()
    nombre_arch, tipo, datos = archivo
    cuerpo += (f'--{frontera}\r\nContent-Disposition: form-data; name="imagen"; '
               f'filename="{nombre_arch}"\r\nContent-Type: {tipo}\r\n\r\n').encode()
    cuerpo += datos + f"\r\n--{frontera}--\r\n".encode()
    return cuerpo, f"multipart/form-data; boundary={frontera}"


def pedir(url, cuerpo=None, tipo=None, intentos=1):
    for intento in range(intentos):
        req = urllib.request.Request(url, data=cuerpo, headers={"Content-Type": tipo} if tipo else {})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except ValueError:
                return e.code, {}
        except (urllib.error.URLError, TimeoutError) as e:
            if intento + 1 == intentos:
                return 0, {"error": str(e)}
            time.sleep(10)  # una función en frío tarda unos segundos en responder


def main():
    api = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
    fallos = 0

    def verificar(nombre, ok, detalle=""):
        nonlocal fallos
        print(f"[{'OK' if ok else 'FALLO'}] {nombre}" + (f" - {detalle}" if detalle else ""))
        fallos += 0 if ok else 1

    print(f"Probando {api}")
    codigo, salud = pedir(f"{api}/api/salud", intentos=6)
    verificar("GET /api/salud", codigo == 200 and salud.get("estado") == "ok", f"{codigo} {salud}")

    png = png_de_ejemplo()
    cuerpo, tipo = multipart({"fruto": "aguacate", "tipo_tejido": "pulpa"}, ("ejemplo.png", "image/png", png))
    inicio = time.time()
    codigo, res = pedir(f"{api}/api/analizar", cuerpo, tipo)
    segundos = time.time() - inicio
    campos = {"porcentaje", "nivel", "area_total_px", "area_danio_px", "imagen_resaltada", "fruto"}
    ok = codigo == 200 and campos <= set(res) and res["imagen_resaltada"].startswith("data:image/png;base64,")
    verificar("POST /api/analizar con imagen válida", ok,
              f"{codigo}, {res.get('porcentaje')} % ({res.get('nivel')}), método {res.get('metodo')}, {segundos:.1f} s")

    codigo, res = pedir(f"{api}/api/analizar", *multipart({"fruto": "papa", "tipo_tejido": "pulpa"}, ("ejemplo.png", "image/png", png)))
    verificar("Rechaza un fruto inválido (400)", codigo == 400, f"{codigo}")

    codigo, res = pedir(f"{api}/api/analizar", *multipart({"fruto": "aguacate", "tipo_tejido": "pulpa"}, ("texto.png", "image/png", b"no soy una imagen")))
    verificar("Rechaza un archivo que no es imagen (400)", codigo == 400, f"{codigo}")

    print("Resultado:", "todo bien" if fallos == 0 else f"{fallos} prueba(s) fallaron")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
