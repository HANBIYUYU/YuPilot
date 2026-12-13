const { spawn } = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const path = require("node:path");

const ROOT = path.resolve(__dirname, "..");
const BACKEND = path.join(ROOT, "backend");
const INDEX = path.join(ROOT, ".index", "index.db");

function pythonCommand() {
  if (process.env.PYTHON) {
    return process.env.PYTHON;
  }
  return process.platform === "win32" ? "python" : "python3";
}

function childEnv() {
  return { ...process.env, PYTHONPATH: BACKEND, PYTHONDONTWRITEBYTECODE: "1" };
}

function runOnce(args, timeoutMs) {
  return new Promise((resolve, reject) => {
    const child = spawn(pythonCommand(), args, { cwd: ROOT, env: childEnv(), windowsHide: true });
    let stdout = "";
    let stderr = "";
    const timer = setTimeout(() => {
      child.kill();
      reject(new Error(`${args.join(" ")} timed out after ${timeoutMs}ms`));
    }, timeoutMs);

    child.stdout.on("data", (chunk) => {
      stdout += chunk;
    });
    child.stderr.on("data", (chunk) => {
      stderr += chunk;
    });
    child.on("error", (error) => {
      clearTimeout(timer);
      reject(new Error(`cannot run ${pythonCommand()}: ${error.message}`));
    });
    child.on("close", (code) => {
      clearTimeout(timer);
      if (code === 0) {
        resolve({ stdout, stderr });
        return;
      }
      reject(new Error(stderr.trim() || stdout.trim() || `exited with code ${code}`));
    });
  });
}

function isPortFree(port) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once("error", () => resolve(false));
    server.once("listening", () => server.close(() => resolve(true)));
    server.listen(port, "127.0.0.1");
  });
}

async function findFreePort(start) {
  for (let port = start; port < start + 10; port += 1) {
    if (await isPortFree(port)) {
      return port;
    }
  }
  throw new Error(`no free port between ${start} and ${start + 9}`);
}

async function ensureIndex(offline) {
  if (fs.existsSync(INDEX)) {
    return false;
  }
  const args = ["-m", "app.cli", "index", "--db", INDEX];
  if (offline) {
    args.push("--offline");
  }
  await runOnce(args, 120000);
  return true;
}

async function waitForHealth(url, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  let lastError = "no response";
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${url}/api/health`);
      if (response.ok) {
        return await response.json();
      }
      lastError = `HTTP ${response.status}`;
    } catch (error) {
      lastError = error.message;
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error(`backend did not become healthy: ${lastError}`);
}

async function boot(options) {
  const offline = options && options.offline !== undefined ? options.offline : true;
  const startPort = (options && options.port) || 8787;

  const indexed = await ensureIndex(offline);
  const port = await findFreePort(startPort);

  const args = ["-m", "app.server", "--port", String(port), "--db", INDEX];
  if (offline) {
    args.push("--offline");
  }

  const child = spawn(pythonCommand(), args, { cwd: ROOT, env: childEnv(), windowsHide: true });
  let output = "";
  child.stdout.on("data", (chunk) => {
    output += chunk;
    process.stdout.write(chunk);
  });
  child.stderr.on("data", (chunk) => {
    output += chunk;
    process.stderr.write(chunk);
  });
  child.on("error", (error) => {
    process.stderr.write(`cannot start backend: ${error.message}\n`);
  });

  const url = `http://127.0.0.1:${port}`;
  try {
    const health = await waitForHealth(url, 20000);
    return { child, url, health, indexed, port };
  } catch (error) {
    child.kill();
    throw new Error(`${error.message}\nbackend output:\n${output}`);
  }
}

async function selfTest() {
  process.stdout.write("starting backend...\n");
  const handle = await boot({ offline: true });
  process.stdout.write(`backend up at ${handle.url} (${JSON.stringify(handle.health)})\n`);

  const page = await fetch(`${handle.url}/`);
  process.stdout.write(`index.html: ${page.status} ${page.headers.get("content-type")}\n`);

  const ask = await fetch(`${handle.url}/api/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question: "docker MODEL_API_KEY missing" }),
  });
  const data = await ask.json();
  process.stdout.write(
    `ask: mode=${data.mode} refused=${data.refused} sources=${data.sources.length} top=${data.sources[0] ? data.sources[0].source : "none"}\n`
  );

  handle.child.kill();
  process.stdout.write("backend stopped\n");
}

if (require.main === module && process.argv.includes("--self-test")) {
  selfTest().catch((error) => {
    process.stderr.write(`${error.stack || error.message}\n`);
    process.exit(1);
  });
}

module.exports = { boot, ensureIndex, findFreePort, pythonCommand, waitForHealth };
