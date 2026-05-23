const { app, BrowserWindow, Menu, dialog, ipcMain, shell } = require('electron');
const childProcess = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const net = require('node:net');
const path = require('node:path');

let mainWindow = null;
let backendProcess = null;
let backendLogs = [];
let backendUrl = '';

function appRoot() {
  return app.isPackaged ? app.getAppPath() : path.resolve(__dirname, '..');
}

function runtimeKey() {
  if (process.platform === 'darwin') {
    return process.arch === 'x64' ? 'macos-x64' : 'macos-arm64';
  }
  if (process.platform === 'win32') {
    return 'win-x64';
  }
  return `${process.platform}-${process.arch}`;
}

function bundledRuntime(root) {
  const runtimeRoot = app.isPackaged ? path.join(process.resourcesPath, 'runtime') : path.join(root, 'runtime');
  const runtimeDir = path.join(runtimeRoot, runtimeKey());
  const pythonPaths = process.platform === 'win32'
    ? [path.join(runtimeDir, 'python', 'python.exe')]
    : [
        path.join(runtimeDir, 'python', 'bin', 'python3'),
        path.join(runtimeDir, 'python', 'bin', 'python3.11'),
        path.join(runtimeDir, 'python', 'bin', 'python'),
      ];
  const python = pythonPaths.find((candidate) => fs.existsSync(candidate)) || pythonPaths[0];
  return {
    runtimeDir,
    python,
    pythonPaths,
    binDir: path.join(runtimeDir, 'bin'),
    browsersDir: path.join(runtimeDir, 'ms-playwright'),
  };
}

function playwrightHostPlatformOverride() {
  if (process.platform !== 'darwin') return '';
  return runtimeKey() === 'macos-x64' ? 'mac15' : 'mac15-arm64';
}

function rememberLog(chunk) {
  const text = Buffer.isBuffer(chunk) ? chunk.toString('utf8') : String(chunk || '');
  if (!text) return;
  backendLogs.push(text);
  backendLogs = backendLogs.join('').slice(-12000).split(/(?<=\n)/);
}

function pythonCandidates(root) {
  const candidates = [];
  const runtime = bundledRuntime(root);
  if (fs.existsSync(runtime.python)) {
    candidates.push({ command: runtime.python, args: [], label: runtime.python });
  }

  if (app.isPackaged) {
    return candidates;
  }

  const envPython = process.env.SHORTVIET_PYTHON || process.env.PYTHON;
  if (envPython) candidates.push({ command: envPython, args: [], label: envPython });

  const venvPython = process.platform === 'win32'
    ? path.join(root, '.venv', 'Scripts', 'python.exe')
    : path.join(root, '.venv', 'bin', 'python');
  if (fs.existsSync(venvPython)) {
    candidates.push({ command: venvPython, args: [], label: venvPython });
  }

  if (process.platform === 'win32') {
    candidates.push({ command: 'py', args: ['-3'], label: 'py -3' });
    candidates.push({ command: 'python', args: [], label: 'python' });
  } else {
    candidates.push({ command: 'python3', args: [], label: 'python3' });
    candidates.push({ command: 'python', args: [], label: 'python' });
  }

  return candidates;
}

function reservePort(preferredPort = 8765) {
  return new Promise((resolve) => {
    const preferred = net.createServer();
    preferred.once('error', () => {
      const fallback = net.createServer();
      fallback.listen(0, '127.0.0.1', () => {
        const address = fallback.address();
        fallback.close(() => resolve(address.port));
      });
    });
    preferred.listen(preferredPort, '127.0.0.1', () => {
      preferred.close(() => resolve(preferredPort));
    });
  });
}

function waitForHealth(port, timeoutMs = 25000) {
  const startedAt = Date.now();

  return new Promise((resolve, reject) => {
    function tick() {
      const req = http.get(`http://127.0.0.1:${port}/api/health`, (res) => {
        res.resume();
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve();
          return;
        }
        retry();
      });
      req.on('error', retry);
      req.setTimeout(900, () => {
        req.destroy();
        retry();
      });
    }

    function retry() {
      if (Date.now() - startedAt > timeoutMs) {
        reject(new Error('Timed out while starting the local render server.'));
        return;
      }
      setTimeout(tick, 350);
    }

    tick();
  });
}

function stopBackend() {
  if (!backendProcess || backendProcess.killed) return;
  if (process.platform === 'win32') {
    childProcess.spawn('taskkill', ['/pid', String(backendProcess.pid), '/f', '/t'], { windowsHide: true });
  } else {
    backendProcess.kill('SIGTERM');
  }
  backendProcess = null;
}

async function spawnBackend() {
  const root = appRoot();
  const port = await reservePort();
  const serverPath = path.join(root, 'web_server.py');
  const runtime = bundledRuntime(root);
  const defaultStorageRoot = path.join(app.getPath('documents'), 'Avrothix Studio Projects');
  const candidates = pythonCandidates(root);
  const errors = [];
  if (app.isPackaged && candidates.length === 0) {
    throw new Error(
      [
        'Cannot start Avrothix Studio backend.',
        `Bundled Python was not found in: ${runtime.runtimeDir}`,
        'Please reinstall Avrothix Studio or contact support.',
      ].join('\n')
    );
  }
  const runtimePathParts = [runtime.binDir];
  if (process.platform === 'win32') runtimePathParts.push(path.dirname(runtime.python));
  const runtimePath = runtimePathParts.filter((part) => fs.existsSync(part)).join(path.delimiter);
  const envPath = runtimePath ? `${runtimePath}${path.delimiter}${process.env.PATH || ''}` : process.env.PATH;
  const playwrightPlatform = playwrightHostPlatformOverride();

  for (const candidate of candidates) {
    backendLogs = [];
    const args = [
      ...candidate.args,
      '-u',
      serverPath,
      '--host',
      '127.0.0.1',
      '--port',
      String(port),
    ];

    try {
      const proc = childProcess.spawn(candidate.command, args, {
        cwd: root,
        env: {
          ...process.env,
          SHORTVIET_CONFIG_DIR: app.getPath('userData'),
          SHORTVIET_DEFAULT_STORAGE_ROOT: defaultStorageRoot,
          SHORTVIET_RUNTIME_DIR: runtime.runtimeDir,
          SHORTVIET_DESKTOP: '1',
          PLAYWRIGHT_BROWSERS_PATH: runtime.browsersDir,
          ...(playwrightPlatform ? { PLAYWRIGHT_HOST_PLATFORM_OVERRIDE: playwrightPlatform } : {}),
          HF_HOME: path.join(app.getPath('userData'), 'hf-cache'),
          PYTHONNOUSERSITE: '1',
          PYTHONUNBUFFERED: '1',
          PATH: envPath,
        },
        windowsHide: true,
      });

      backendProcess = proc;
      proc.stdout.on('data', rememberLog);
      proc.stderr.on('data', rememberLog);

      const failedEarly = new Promise((_, reject) => {
        proc.once('error', reject);
        proc.once('exit', (code) => {
          reject(new Error(`Server exited early with code ${code}.`));
        });
      });
      failedEarly.catch(() => {});

      await Promise.race([waitForHealth(port), failedEarly]);
      backendUrl = `http://127.0.0.1:${port}`;
      return backendUrl;
    } catch (error) {
      errors.push(`${candidate.label}: ${error.message || error}`);
      stopBackend();
    }
  }

  throw new Error(
    [
      'Cannot start Avrothix Studio backend.',
      'The bundled runtime could not start. Please reinstall Avrothix Studio or contact support with the log below.',
      '',
      ...errors,
      '',
      backendLogs.join('').trim(),
    ].join('\n')
  );
}

function createWindow(url) {
  const root = appRoot();
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 940,
    minWidth: 1120,
    minHeight: 760,
    title: 'Avrothix Studio',
    icon: path.join(root, 'web', 'avrothix.png'),
    backgroundColor: '#090b0e',
    show: false,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      preload: path.join(__dirname, 'preload.js'),
    },
  });

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });

  mainWindow.webContents.setWindowOpenHandler(({ url: targetUrl }) => {
    shell.openExternal(targetUrl);
    return { action: 'deny' };
  });

  mainWindow.loadURL(url);
}

app.setName('Avrothix Studio');

ipcMain.handle('choose-storage-folder', async (_event, currentPath) => {
  const result = await dialog.showOpenDialog(mainWindow, {
    title: 'Chọn thư mục lưu project Avrothix',
    defaultPath: currentPath || app.getPath('documents'),
    properties: ['openDirectory', 'createDirectory'],
  });
  if (result.canceled || !result.filePaths.length) {
    return { canceled: true, path: '' };
  }
  return { canceled: false, path: result.filePaths[0] };
});

app.whenReady().then(async () => {
  Menu.setApplicationMenu(null);
  try {
    const url = await spawnBackend();
    createWindow(`${url}/?desktop=1`);
  } catch (error) {
    dialog.showErrorBox('Avrothix Studio', error.message || String(error));
    app.quit();
  }
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0 && backendUrl) {
    createWindow(`${backendUrl}/?desktop=1`);
  }
});

app.on('before-quit', stopBackend);
