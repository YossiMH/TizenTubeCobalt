
const fs=require('fs');
const p='./.temp-final-a867/extract/lib/arm64-v8a/libchrobalt.so';
let b=fs.readFileSync(p);
for (const [a,z] of [['29aea15de','a867a52a3'],['29aea15','a867a52']])  {
  const A=Buffer.from(a), Z=Buffer.from(z);
  let i=0,c=0;
  while ((i=b.indexOf(A,i))>=0) { Z.copy(b,i); i+=A.length; c++; }
  console.log(`${a} -> ${z} count=${c}`);
}
fs.writeFileSync(p,b);
for (const x of ['29aea15de','29aea15','a867a52a3','a867a52']) {
  const n=Buffer.from(x); let i=0,c=0;
  while ((i=b.indexOf(n,i))>=0) { c++; i+=n.length; }
  console.log(`${x}=${c}`);
}
