"""Network fence for Python test processes; no changes to the tested modules."""
import socket
_connect = socket.socket.connect
_connect_ex = socket.socket.connect_ex
def checked(address):
    if not isinstance(address, tuple) or address[0] not in ('127.0.0.1', 'localhost', '::1'):
        raise PermissionError('HOMOLOGADOR: conexão externa bloqueada')
def connect(self, address):
    checked(address)
    return _connect(self, address)
def connect_ex(self, address):
    checked(address)
    return _connect_ex(self, address)
socket.socket.connect = connect
socket.socket.connect_ex = connect_ex
