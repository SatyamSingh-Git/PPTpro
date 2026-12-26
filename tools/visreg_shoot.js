// Screenshot every page in tools/visreg/work/manifest.json through ONE headless
// Chrome (already running with --remote-debugging-port=9777). No npm deps — raw
// CDP over a minimal WebSocket client.
const http = require("http"), crypto = require("crypto"), net = require("net"),
      fs = require("fs"), path = require("path");
const WORK = path.join(__dirname, "visreg", "work");

function getJSON(u){return new Promise((res,rej)=>{http.get(u,r=>{let d="";r.on("data",c=>d+=c);r.on("end",()=>res(JSON.parse(d)))}).on("error",rej)})}
function ws(wsUrl){return new Promise((resolve,reject)=>{const u=new URL(wsUrl),key=crypto.randomBytes(16).toString("base64");
 const s=net.connect(Number(u.port),u.hostname,()=>s.write(`GET ${u.pathname}${u.search} HTTP/1.1\r\nHost: ${u.host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: ${key}\r\nSec-WebSocket-Version: 13\r\n\r\n`));
 let buf=Buffer.alloc(0),hs=false,frag=Buffer.alloc(0);const h={};let id=1;
 const api={send(m,p){const i=id++;s.write(enc(JSON.stringify({id:i,method:m,params:p||{}})));return new Promise(r=>h[i]=r)},close(){try{s.end()}catch{}}};
 s.on("data",ch=>{buf=Buffer.concat([buf,ch]);if(!hs){const i=buf.indexOf("\r\n\r\n");if(i<0)return;buf=buf.slice(i+4);hs=true;resolve(api)}
  while(buf.length>=2){const fin=(buf[0]&0x80)!==0;let len=buf[1]&0x7f,off=2;if(len===126){if(buf.length<4)return;len=buf.readUInt16BE(2);off=4}else if(len===127){if(buf.length<10)return;len=Number(buf.readBigUInt64BE(2));off=10}
   if(buf.length<off+len)return;const pl=buf.slice(off,off+len);buf=buf.slice(off+len);frag=Buffer.concat([frag,pl]);
   if(fin){const t=frag.toString("utf8");frag=Buffer.alloc(0);try{const m=JSON.parse(t);if(m.id&&h[m.id]){h[m.id](m);delete h[m.id]}}catch{}}}});
 s.on("error",reject)})}
function enc(str){const p=Buffer.from(str,"utf8"),mask=crypto.randomBytes(4);let hd;
 if(p.length<126)hd=Buffer.from([0x81,0x80|p.length]);else if(p.length<65536){hd=Buffer.alloc(4);hd[0]=0x81;hd[1]=0xfe;hd.writeUInt16BE(p.length,2)}else{hd=Buffer.alloc(10);hd[0]=0x81;hd[1]=0xff;hd.writeBigUInt64BE(BigInt(p.length),2)}
 const m=Buffer.alloc(p.length);for(let i=0;i<p.length;i++)m[i]=p[i]^mask[i%4];return Buffer.concat([hd,mask,m])}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));

(async()=>{
  const manifest = JSON.parse(fs.readFileSync(path.join(WORK, "manifest.json"), "utf8"));
  const tg = await getJSON("http://127.0.0.1:9777/json");
  const page = tg.find(t => t.type === "page");
  const cdp = await ws(page.webSocketDebuggerUrl);
  await cdp.send("Page.enable");
  let n = 0;
  for(const m of manifest){
    const url = "file:///" + m.file.replace(/\\/g, "/");
    await cdp.send("Page.navigate", { url });
    await sleep(420);                       // fonts + fit JS settle
    const r = await cdp.send("Page.captureScreenshot", { format: "png" });
    fs.writeFileSync(path.join(WORK, m.name + ".png"), Buffer.from(r.result.data, "base64"));
    n++;
  }
  cdp.close();
  console.log(`shot ${n} pages`);
  process.exit(0);
})().catch(e => { console.error("ERR", e); process.exit(1); });
