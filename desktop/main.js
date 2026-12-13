const fs = require("node:fs");
const path = require("node:path");

const LOG = path.join(__dirname, "electron-startup.log");
const ICON = path.join(__dirname, "icon.png");

function log(message) {
  const line = `${new Date().toISOString()} ${message}`;
  try {
    fs.appendFileSync(LOG, `${line}\n`);
  } catch {
    // logging must never take the app down
  }
  process.stdout.write(`${line}\n`);
}

log("step 1: main.js entered");

process.on("uncaughtException", (error) => {
  log(`uncaught: ${error && error.stack ? error.stack : error}`);
});
process.on("unhandledRejection", (reason) => {
  log(`unhandled rejection: ${reason}`);
});

log("step 2: handlers installed");

const { app, BrowserWindow, shell } = require("electron");

log("step 3: electron required");

const { boot } = require("./backend");

const USER_DATA = path.join(__dirname, ".userdata");

try {
  fs.mkdirSync(USER_DATA, { recursive: true });
  app.setPath("userData", USER_DATA);
  log(`userData: ${USER_DATA}`);
} catch (error) {
  log(`userData setup failed: ${error.message}`);
}

log("step 4: backend module loaded");

try {
  app.disableHardwareAcceleration();
if (process.platform === "win32") {
  app.setAppUserModelId("top.yupilot.app");
}
  log("step 5: hardware acceleration disabled");
} catch (error) {
  log(`step 5 failed: ${error.message}`);
}

let backendHandle = null;
let mainWindow = null;

function shouldRunOffline() {
  return process.env.YUPILOT_OFFLINE === "1";
}

async function createWindow() {
  log("step 7: boot starting");
  backendHandle = await boot({ offline: shouldRunOffline() });
  log(`step 8: backend at ${backendHandle.url} (${JSON.stringify(backendHandle.health)})`);

  mainWindow = new BrowserWindow({
    width: 1180,
    height: 820,
    minWidth: 720,
    minHeight: 560,
    backgroundColor: "#06202b",
    icon: ICON,
    title: "YuPilot",
    show: false,
    autoHideMenuBar: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  log("step 9: window created");

  mainWindow.once("ready-to-show", () => {
    log("step 10: ready-to-show");
    mainWindow.show();
  });

  mainWindow.webContents.on("did-fail-load", (_event, code, description) => {
    log(`step !: did-fail-load ${code} ${description}`);
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: "deny" };
  });

  await mainWindow.loadURL(backendHandle.url);
  log("step 11: url loaded");

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

log(`step 6: starting electron ${process.versions.electron} node ${process.versions.node}`);

app
  .whenReady()
  .then(() => {
    log("step 7a: app ready");
    return createWindow();
  })
  .catch((error) => {
    log(`startup failed: ${error && error.stack ? error.stack : error}`);
    app.quit();
  });

app.on("activate", () => {
  if (BrowserWindow.getAllWindows().length === 0) {
    createWindow().catch((error) => log(`activate failed: ${error}`));
  }
});

app.on("window-all-closed", () => {
  log("app: window-all-closed");
  if (process.platform !== "darwin") {
    app.quit();
  }
});

app.on("before-quit", () => {
  log("app: before-quit");
  const child = backendHandle?.child;
  if (child && !child.killed) {
    child.kill();
  }
});
