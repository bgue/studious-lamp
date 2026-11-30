// Preloaded by run-smokes.mjs (node --import). Drops Chromium's "GL Driver Message ... Performance" console warnings
// (e.g. "GPU stall due to ReadPixels") before any smoke's console listener sees them: they come from the GL driver of
// the machine, not from the viewer, and made smokes fail on some machines. Other messages pass unchanged.
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const DRIVER_NOISE = /GL Driver Message \([^)]*Performance/;
const patched = new WeakSet();

function quiet(obj) {
  const proto = obj && Object.getPrototypeOf(obj);
  if (!proto || patched.has(proto) || typeof proto.emit !== 'function') return obj;
  const emit = proto.emit;
  proto.emit = function (event, msg, ...rest) {
    if (event === 'console' && msg && typeof msg.text === 'function' && DRIVER_NOISE.test(msg.text())) return false;
    return emit.call(this, event, msg, ...rest);
  };
  patched.add(proto);
  return obj;
}

function wrap(owner, name, after) {
  const fn = owner[name];
  if (typeof fn !== 'function') return;
  owner[name] = async function (...args) {
    return after(await fn.apply(this, args));
  };
}

function onContext(ctx) {
  quiet(ctx);
  wrap(ctx, 'newPage', quiet);
  return ctx;
}

function onBrowser(browser) {
  wrap(browser, 'newContext', onContext);
  wrap(browser, 'newPage', (page) => {
    quiet(page);
    quiet(page.context());
    return page;
  });
  return browser;
}

// The same places the smokes look, in the same order, so this patches the module instance they load.
const root = new URL('../../', import.meta.url).pathname;
let pw = null;
for (const c of [process.env.PLAYWRIGHT_MODULE, `${root}node_modules/playwright`, '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean)) {
  try {
    pw = require(c);
    break;
  } catch {
    /* try the next */
  }
}
if (pw?.chromium) {
  wrap(pw.chromium, 'launch', onBrowser);
  wrap(pw.chromium, 'launchPersistentContext', onContext);
}
