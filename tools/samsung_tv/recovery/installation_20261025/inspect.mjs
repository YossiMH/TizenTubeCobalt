import net from 'node:net';
import {writeFile} from 'node:fs/promises';

const target = process.env.SAMSUNG_TV_HOST;
const outputPath = process.env.SAMSUNG_INSPECTION_OUTPUT;
if (!target || !outputPath) throw new Error('Set SAMSUNG_TV_HOST and a private SAMSUNG_INSPECTION_OUTPUT path.');
const handshake = await new Promise(resolve => {
  const socket = net.createConnection({host: target, port: 26101});
  const chunks = [];
  let failure = null;
  const timer = setTimeout(() => socket.destroy(), 4000);
  socket.once('connect', () => {
    const payload = Buffer.from('host::\0');
    const header = Buffer.alloc(24);
    const command = Buffer.from('CNXN').readUInt32LE();
    header.writeUInt32LE(command, 0);
    header.writeUInt32LE(0x01000000, 4);
    header.writeUInt32LE(4096, 8);
    header.writeUInt32LE(payload.length, 12);
    header.writeUInt32LE([...payload].reduce((sum, value) => sum + value, 0), 16);
    header.writeUInt32LE((~command) >>> 0, 20);
    socket.write(Buffer.concat([header, payload]));
  });
  socket.on('data', chunk => {
    chunks.push(chunk);
    const data = Buffer.concat(chunks);
    if (data.length >= 24 && data.length >= 24 + data.readUInt32LE(12)) socket.destroy();
  });
  socket.on('error', error => {failure = String(error);});
  socket.once('close', () => {
    clearTimeout(timer);
    const data = Buffer.concat(chunks);
    resolve({bytes: data.length, command: data.subarray(0, 4).toString(), payload: data.subarray(24).toString(), hex: data.toString('hex'), failure});
  });
});
const urls = [`http://${target}:8001/api/v2/`, `http://${target}:8001/api/v2/applications/111299001912`, `http://${target}:9197/dmr`];
const responses = await Promise.all(urls.map(async url => {
  try {
    const response = await fetch(url, {signal: AbortSignal.timeout(4000)});
    return {url, status: response.status, body: await response.text()};
  } catch (error) {return {url, error: String(error)};}
}));
const result = {timestamp: new Date().toISOString(), handshake, responses};
await writeFile(outputPath, JSON.stringify(result, null, 2));
console.log(JSON.stringify(result, null, 2));
