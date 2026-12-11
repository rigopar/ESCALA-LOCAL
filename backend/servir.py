"""Arranca Escala para la red local escuchando en IPv4 e IPv6 a la vez (dual stack).

Windows resuelve el nombre del equipo (p. ej. http://RIGO:8000) primero a direcciones IPv6;
con `uvicorn --host 0.0.0.0` solo se atiende IPv4 y el navegador de las laptops cliente se
queda esperando. Aquí se abre un único socket IPv6 con IPV6_V6ONLY=0, que acepta ambos.

Uso:  python servir.py [--puerto 8000]
"""
import argparse
import socket

import uvicorn


def crear_socket(puerto: int) -> socket.socket:
    try:
        sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        sock.bind(("::", puerto))
    except OSError:
        # Equipo sin IPv6: solo IPv4
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("0.0.0.0", puerto))
    sock.set_inheritable(True)
    return sock


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--puerto", type=int, default=8000)
    args = parser.parse_args()

    sock = crear_socket(args.puerto)
    servidor = uvicorn.Server(uvicorn.Config("main:app", proxy_headers=False))
    servidor.run(sockets=[sock])


if __name__ == "__main__":
    main()
