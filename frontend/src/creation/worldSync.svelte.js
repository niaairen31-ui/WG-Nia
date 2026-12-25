/* TICKET-0135 (INV-76): « Mettre à jour le monde » -- one click, and prod
   takes the active world as the sandbox holds it. The server decides
   everything; it may ask once, when the world was changed in prod since.
   After an update the page is reloaded: every surface shows the old world,
   the legacy Play frame included. */
import { api } from './sheetRequest.svelte.js';

export const worldSync = $state({ open: false, busy: false, asks: false, done: false, message: '', error: '' });

export async function updateWorld(evenIfMoved = false) {
  if (worldSync.busy) return;
  Object.assign(worldSync, { open: true, busy: true, asks: false, done: false, message: '', error: '' });
  try {
    const answer = await api('/api/monde/mettre-a-jour', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ even_if_moved: evenIfMoved }),
    });
    worldSync.message = answer.message;
    worldSync.asks = answer.ask === true;
    worldSync.done = answer.changed === true;
  } catch (e) {
    worldSync.error = e.message;
  } finally {
    worldSync.busy = false;
  }
}

export function closeWorldSync() {
  if (worldSync.busy) return;
  worldSync.open = false;
  if (worldSync.done) window.location.reload();
}
