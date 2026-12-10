const http = require('http');
const zlib = require('zlib');
const crypto = require('crypto');

const PORT = process.env.PORT || 10000;
const SECRET_PATH = process.env.S0828_PATH || '';
const PAGE_GZ_B64 = process.env.S0828_PAGE_GZ_B64 || '';
if (!SECRET_PATH || !PAGE_GZ_B64) throw new Error('missing private delivery env');
const page = zlib.gunzipSync(Buffer.from(PAGE_GZ_B64, 'base64'));
const PAGE_SHA256 = crypto.createHash('sha256').update(page).digest('hex');
console.log(`private-page-ready bytes=${page.length} sha256=${PAGE_SHA256}`);

function harden(res) {
  res.setHeader('Cache-Control','no-store, no-cache, must-revalidate, private');
  res.setHeader('Pragma','no-cache');
  res.setHeader('X-Robots-Tag','noindex, nofollow, noarchive, nosnippet');
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('X-Frame-Options','DENY');
  res.setHeader('Content-Security-Policy',"default-src 'self' data: blob:; img-src 'self' data: blob:; media-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");
}

http.createServer((req,res)=>{
  harden(res);
  const u=new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  if (u.pathname === '/healthz') {
    res.writeHead(200, {'Content-Type':'text/plain; charset=utf-8'});
    return res.end('ok');
  }
  const incoming=u.pathname.replace(/^\//,'');
  const a=Buffer.from(incoming), b=Buffer.from(SECRET_PATH);
  const ok=a.length===b.length && crypto.timingSafeEqual(a,b);
  if (!ok) {
    res.writeHead(404, {'Content-Type':'text/plain; charset=utf-8'});
    return res.end('not found');
  }
  res.writeHead(200, {'Content-Type':'text/html; charset=utf-8','Content-Length':page.length});
  res.end(page);
}).listen(PORT,'0.0.0.0',()=>{
  const opts={hostname:'127.0.0.1',port:PORT,path:'/'+SECRET_PATH,method:'GET'};
  const req=http.request(opts,res=>{
    const chunks=[];
    res.on('data',c=>chunks.push(c));
    res.on('end',()=>{
      const body=Buffer.concat(chunks);
      const sha=crypto.createHash('sha256').update(body).digest('hex');
      console.log(`private-route-selftest status=${res.statusCode} bytes=${body.length} sha256=${sha} cache=${res.headers['cache-control']||''} robots=${res.headers['x-robots-tag']||''}`);
    });
  });
  req.on('error',e=>console.error('private-route-selftest-error',e.message));
  req.end();
});
