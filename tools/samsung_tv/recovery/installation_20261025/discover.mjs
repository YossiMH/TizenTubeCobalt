import net from 'node:net';
import dgram from 'node:dgram';
import {writeFile} from 'node:fs/promises';

const subnet = process.env.SAMSUNG_SUBNET;
const bindHost = process.env.SAMSUNG_BIND_HOST;
const skipHost = process.env.SAMSUNG_SKIP_HOST;
const outputPath = process.env.SAMSUNG_DISCOVERY_OUTPUT;
if (!subnet || !bindHost || !outputPath) throw new Error('Set SAMSUNG_SUBNET, SAMSUNG_BIND_HOST, and a private SAMSUNG_DISCOVERY_OUTPUT path.');
const started = new Date().toISOString();
const ports = [8001, 8002, 26101];
const queue = Array.from({length: 253}, (_, i) => i + 1)
  .filter(i => `${subnet}.${i}` !== skipHost)
  .flatMap(i => ports.map(port => ({host: `${subnet}.${i}`, port})));
const open = [];
const errors = new Map();
async function probe(target) {
  await new Promise(resolve => {
    const socket = net.createConnection(target);
    socket.setTimeout(650);
    socket.once('connect', () => {open.push(target); socket.destroy();});
    socket.once('timeout', () => socket.destroy());
    socket.once('error', error => errors.set(error.code, (errors.get(error.code) || 0) + 1));
    socket.once('close', resolve);
  });
}
const ssdp = [];
const multicast = new Promise(resolve => {
  const socket = dgram.createSocket('udp4');
  const timer = setTimeout(() => {socket.close(); resolve();}, 4500);
  socket.on('message', (message, remote) => ssdp.push({host: remote.address, response: message.toString()}));
  socket.once('error', error => {
    errors.set(`SSDP:${error.code}`, 1);
    clearTimeout(timer);
    socket.close();
    resolve();
  });
  socket.bind(0, bindHost, () => {
    const request = Buffer.from('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: ssdp:all\r\n\r\n');
    socket.send(request, 1900, '239.255.255.250');
  });
});
await Promise.all([
  multicast,
  ...Array.from({length: 48}, async () => {
    for (let target = queue.shift(); target; target = queue.shift()) await probe(target);
  })
]);
const devices = await Promise.all(open.filter(t => t.port === 8001).map(async target => {
  try {
    const response = await fetch(`http://${target.host}:8001/api/v2/`, {signal: AbortSignal.timeout(3500)});
    return {host: target.host, status: response.status, body: await response.text()};
  } catch (error) {return {host: target.host, error: String(error)};}
}));
const result = {started, finished: new Date().toISOString(), open, errors: Object.fromEntries(errors), ssdp, devices};
await writeFile(outputPath, JSON.stringify(result, null, 2));
console.log(JSON.stringify(result, null, 2));
