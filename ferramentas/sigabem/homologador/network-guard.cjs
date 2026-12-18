// Applied only to child processes launched by HOMOLOGADOR.
const net = require('node:net');
const allowed = host => ['localhost', '127.0.0.1', '::1', '[::1]'].includes(String(host));
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
  let options = args[0];
  if (Array.isArray(options)) options = options[0];
  const host = typeof options === 'object' ? options.host : typeof args[1] === 'string' ? args[1] : 'localhost';
  if (typeof options === 'object' && options.path) throw Error('HOMOLOGADOR: IPC não autorizado');
  if (!allowed(host || 'localhost')) throw Error('HOMOLOGADOR: rede externa bloqueada: ' + host);
  return connect.apply(this, args);
};
if (globalThis.fetch) {
  const original = globalThis.fetch;
  globalThis.fetch = (input, init) => {
    const url = new URL(typeof input === 'string' || input instanceof URL ? input : input.url);
    if (!allowed(url.hostname)) return Promise.reject(Error('HOMOLOGADOR: fetch externo bloqueado'));
    return original(input, init);
  };
}
