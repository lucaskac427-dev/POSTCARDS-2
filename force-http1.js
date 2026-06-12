// Forces HTTP/1.1 + fresh sockets for every request through Node's global
// fetch dispatcher (undici).  Loaded before wrangler initializes via
// NODE_OPTIONS='--require ./force-http1.js'.
//
// Rationale: undici 7.x defaults to HTTP/2 when the peer advertises it.
// Cloudflare api.cloudflare.com does.  Wrangler fires 3 parallel uploads
// → multiplexed onto one H2 connection → a single GOAWAY/RST kills all 3
// streams within ~50ms (the EPIPE pattern we keep seeing).  Forcing H1.1
// + keepAlive:false makes each upload its own TCP connection — slower,
// but resilient to mid-flight resets.
try {
    const { setGlobalDispatcher, Agent } = require("undici");
    setGlobalDispatcher(new Agent({
        allowH2: false,
        connect: { keepAlive: false },
        pipelining: 0,
    }));
    console.error("[force-http1.js] undici dispatcher pinned to HTTP/1.1, keepAlive=false");
} catch (e) {
    console.error("[force-http1.js] could not pin undici dispatcher:", e.message);
}
