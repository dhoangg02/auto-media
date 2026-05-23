const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('shortvietDesktop', {
  chooseStorageFolder(currentPath) {
    return ipcRenderer.invoke('choose-storage-folder', currentPath || '');
  },
});

window.addEventListener('DOMContentLoaded', () => {
  document.documentElement.dataset.shortvietDesktop = 'true';
});
