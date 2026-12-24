/* TICKET-0132 (L1, M1, P1): the Atelier's state -- the active player
   character's days, the current one, a past one viewed, the declaration
   being written. Every request goes through `api` (INV-69); an error shown
   is `e.message`. Actions are the existing routes: the declaration and the
   day worker's publish, relaunch and abandon. */
import { api } from '../creation/sheetRequest.svelte.js';

// Mirrors writes/pipeline.py's MAX_DECLARATION_CHARS -- no shared source
// across the network boundary, so the two are kept in step by hand (as
// Journée's is).
export const MAX_DECLARATION_CHARS = 4000;

export const atelierState = $state({
  character: null,
  days: [],
  current: null,
  viewed: null,
  draft: '',
  busy: false,
  error: '',
});

export async function loadAtelier() {
  try {
    const answer = await api('/api/atelier');
    atelierState.character = answer.character;
    atelierState.days = answer.days;
    atelierState.current = answer.current;
    if (atelierState.viewed && answer.current && atelierState.viewed.batch_id === answer.current.batch_id) {
      atelierState.viewed = null;
    }
    atelierState.error = '';
  } catch (e) {
    atelierState.error = e.message;
  }
}

export async function viewDay(batchId) {
  if (atelierState.current && atelierState.current.batch_id === batchId) {
    atelierState.viewed = null;
    return;
  }
  try {
    atelierState.viewed = await api('/api/atelier/jour/' + batchId);
    atelierState.error = '';
  } catch (e) {
    atelierState.error = e.message;
  }
}

async function act(request) {
  atelierState.busy = true;
  atelierState.error = '';
  try {
    await request();
    return true;
  } catch (e) {
    atelierState.error = e.message;
    return false;
  } finally {
    atelierState.busy = false;
  }
}

function post(path, body) {
  return api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

export async function declare() {
  const text = atelierState.draft.trim();
  if (!text) return;
  const ok = await act(() => post('/api/day/declare', { declared_action: text }));
  if (ok) atelierState.draft = '';
  await loadAtelier();
}

/** Publish the day: `text` is the corrected narrative (TICKET-0133), or
    null for the narrator's as is. */
export async function satisfied(text = null) {
  if (!atelierState.current) return;
  await act(() => post('/api/day-runs/' + atelierState.current.batch_id + '/publier', { text }));
  await loadAtelier();
}

export async function relaunch() {
  if (!atelierState.current) return;
  await act(() => post('/api/day-runs/' + atelierState.current.batch_id + '/relancer', {}));
  await loadAtelier();
}

export async function abandon() {
  if (!atelierState.current) return;
  await act(() => post('/api/day-runs/' + atelierState.current.batch_id + '/abandonner', {}));
  await loadAtelier();
}
