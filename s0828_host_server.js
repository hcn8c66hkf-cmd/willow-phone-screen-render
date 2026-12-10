const http = require('http');
const zlib = require('zlib');
const crypto = require('crypto');

const PORT = process.env.PORT || 10000;
const SECRET_PATH = process.env.S0828_PATH || '';
const PAGE_GZ_B64 = process.env.S0828_PAGE_GZ_B64 || '';
const RAW_PARTS = Number(process.env.S0828_PAGE_B64_PARTS || 0);
const EXPECTED_SHA256 = process.env.S0828_PAGE_SHA256 || '';
const EXPECTED_BYTES = Number(process.env.S0828_PAGE_BYTES || 0);
if (!SECRET_PATH) throw new Error('missing private delivery path');
if (!/^[A-Za-z0-9_-]{20,160}$/.test(SECRET_PATH)) throw new Error('invalid private delivery path');

let page;
let pageSource;
if (RAW_PARTS > 0) {
  if (!Number.isInteger(RAW_PARTS) || RAW_PARTS > 16) throw new Error('invalid raw page part count');
  const parts=[];
  for (let i=0;i<RAW_PARTS;i++) {
    const part=process.env[`S0828_PAGE_B64_${i}`] || '';
    if (!part) throw new Error(`missing raw page part ${i}`);
    parts.push(part);
  }
  page=Buffer.from(parts.join(''), 'base64');
  pageSource='raw-b64-parts';
} else {
  if (!PAGE_GZ_B64) throw new Error('missing private delivery page');
  page=zlib.gunzipSync(Buffer.from(PAGE_GZ_B64, 'base64'));
  pageSource='gzip-b64';
}
const PAGE_SHA256 = crypto.createHash('sha256').update(page).digest('hex');
if (EXPECTED_BYTES && page.length !== EXPECTED_BYTES) throw new Error(`page byte mismatch expected=${EXPECTED_BYTES} actual=${page.length}`);
if (EXPECTED_SHA256 && PAGE_SHA256 !== EXPECTED_SHA256) throw new Error(`page sha mismatch expected=${EXPECTED_SHA256} actual=${PAGE_SHA256}`);
console.log(`private-page-ready source=${pageSource} bytes=${page.length} sha256=${PAGE_SHA256}`);

function harden(res) {
  res.setHeader('Cache-Control','no-store, no-cache, must-revalidate, private');
  res.setHeader('Pragma','no-cache');
  res.setHeader('X-Robots-Tag','noindex, nofollow, noarchive, nosnippet');
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('X-Frame-Options','DENY');
  res.setHeader('Strict-Transport-Security','max-age=31536000; includeSubDomains');
  res.setHeader('Permissions-Policy','camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()');
  res.setHeader('Cross-Origin-Resource-Policy','same-origin');
  res.setHeader('Cross-Origin-Opener-Policy','same-origin');
  res.setHeader('Content-Security-Policy',"default-src 'self' data: blob:; img-src 'self' data: blob:; media-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");
}

function pathMatches(pathname) {
  const incoming = pathname.replace(/^\//,'');
  const a = Buffer.from(incoming), b = Buffer.from(SECRET_PATH);
  return a.length === b.length && crypto.timingSafeEqual(a,b);
}

const server = http.createServer((req,res)=>{
  harden(res);
  const u=new URL(req.url, `http://${req.headers.host || 'localhost'}`);

  if (u.pathname === '/healthz') {
    if (req.method !== 'GET' && req.method !== 'HEAD') {
      res.writeHead(405, {'Content-Type':'text/plain; charset=utf-8','Allow':'GET, HEAD'});
      return res.end('method not allowed');
    }
    res.writeHead(200, {'Content-Type':'text/plain; charset=utf-8'});
    return req.method === 'HEAD' ? res.end() : res.end('ok');
  }

  if (!pathMatches(u.pathname)) {
    res.writeHead(404, {'Content-Type':'text/plain; charset=utf-8'});
    return res.end('not found');
  }

  if (req.method !== 'GET' && req.method !== 'HEAD') {
    res.writeHead(405, {'Content-Type':'text/plain; charset=utf-8','Allow':'GET, HEAD'});
    return res.end('method not allowed');
  }

  res.writeHead(200, {'Content-Type':'text/html; charset=utf-8','Content-Length':page.length});
  if (req.method === 'HEAD') return res.end();
  res.end(page);
});

function localRequest(path, method='GET') {
  return new Promise((resolve,reject)=>{
    const opts={hostname:'127.0.0.1',port:PORT,path,method};
    const req=http.request(opts,res=>{
      const chunks=[];
      res.on('data',c=>chunks.push(c));
      res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,body:Buffer.concat(chunks)}));
    });
    req.on('error',reject);
    req.end();
  });
}

server.listen(PORT,'0.0.0.0',async()=>{
  try {
    const good=await localRequest('/'+SECRET_PATH,'GET');
    const sha=crypto.createHash('sha256').update(good.body).digest('hex');
    console.log(`private-route-selftest status=${good.status} bytes=${good.body.length} sha256=${sha} cache=${good.headers['cache-control']||''} robots=${good.headers['x-robots-tag']||''}`);

    const miss=await localRequest('/definitely-not-the-private-path','GET');
    console.log(`private-route-negative-selftest status=${miss.status}`);

    const wrongMethod=await localRequest('/'+SECRET_PATH,'POST');
    console.log(`private-route-method-selftest status=${wrongMethod.status} allow=${wrongMethod.headers['allow']||''}`);
  } catch (e) {
    console.error('private-route-selftest-error',e.message);
  }
});
