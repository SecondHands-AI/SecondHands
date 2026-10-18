(function () {
  'use strict';
  const DB = 'secondhands-5xsts-prototype-v1';
  function open() {
    return new Promise((resolve, reject) => {
      const r = indexedDB.open(DB, 1);
      r.onupgradeneeded = () => r.result.createObjectStore('packages');
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(new Error('Local storage is unavailable. Keep this tab open or download your files.'));
    });
  }
  async function transact(mode, action) {
    const db = await open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('packages', mode);
      const r = action(tx.objectStore('packages'));
      tx.oncomplete = () => { const value = r.result; db.close(); resolve(value); };
      tx.onerror = () => { db.close(); reject(new Error('Could not update this browser’s local review storage.')); };
      tx.onabort = tx.onerror;
    });
  }
  window.SHStore = {
    save: data => transact('readwrite', store => store.put(data, 'latest')),
    load: () => transact('readonly', store => store.get('latest')),
    clear: () => transact('readwrite', store => store.clear()),
    download(value, filename, type = 'application/json') {
      const blob = value instanceof Blob ? value : new Blob([JSON.stringify(value, null, 2)], { type });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a'); a.href = url; a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
    }
  };
})();
