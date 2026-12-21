// A worker that ticks once a second. A page in the background has its own timers slowed to one a minute after a while; a worker's are not, so the floating window keeps up.
setInterval(() => postMessage(0), 1000);
