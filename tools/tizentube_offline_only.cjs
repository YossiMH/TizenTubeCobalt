'use strict';
// Offline-only transport for one test process: no DNS or internet, and
// only local test servers opened by this process on a random loopback port.
// Tests can still supply explicit in-memory fetch mocks for synthetic fixtures.
const net = require('node:net');
const ports = new Set();
const listen = net.Server.prototype.listen;
const connect = net.Socket.prototype.connect;
const fetch = globalThis.fetch;
net.Server.prototype.listen = function (port,host,...rest) {
  if (port !== 0 || host !== '127.0.0.1') throw Error('Only a loopback fixture may listen');
  this.prependOnceListener('listening',function () {
    const a = this.address();
    if (!a || a.address !== '127.0.0.1') throw Error('Unexpected listener');
    ports.add(a.port);
    this.once('close',()=>ports.delete(a.port));
  });
  return listen.call(this,port,host,...rest);
};
function local(host,port) {
  return host === '127.0.0.1' && ports.has(Number(port));
}
net.Socket.prototype.connect = function (...args) {
  const list = Array.isArray(args[0]) ? args[0] : args;
  const [first,second] = list;
  const dest = first && typeof first === 'object' ? first : {host:second,port:first};
  if (dest.path || !local(dest.host,dest.port)) throw Error('Non-fixture socket disabled');
  return connect.apply(this,args);
};
if (fetch) globalThis.fetch = async function (input,init) {
  const u = new URL(input&&input.url||input);
  if (u.protocol !== 'http:' || !local(u.hostname,u.port)) throw Error('Non-fixture fetch disabled');
  return fetch(input,{...init,redirect:'error'});
};
globalThis.WebSocket=undefined;
