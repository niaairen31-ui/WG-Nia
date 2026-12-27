/* TICKET-0133 (C1, N1, O1, P1): the desk's state -- the day's passages as
   corrected, its comments and their proposals, its people without a fiche,
   the closed list for the page's note, the comment being written, and what
   a replay would do (TICKET-0134: A1, F1, G1).
   Every request goes through `api` (INV-69); an error shown is
   `e.message`. Nothing is applied here: each ✓ is one route. */
import { api } from '../creation/sheetRequest.svelte.js';
import { loadAtelier } from './atelier.svelte.js';

// Mirrors writes/journal.py's MAX_COMMENT_CHARS, kept in step by hand.
export const MAX_COMMENT_CHARS = 2000;

export const deskState = $state({
  day: null,
  replay: null,
  kinds: [],
  target: null,
  draft: '',
  sending: null,
  busy: false,
  error: '',
});

export async function loadDesk(batchId) {
  try {
    const [answer, replay] = await Promise.all([
      api('/api/desk/jour/' + batchId), api('/api/desk/jour/' + batchId + '/rejouer'),
    ]);
    if (deskState.day?.batch_id !== batchId) deskState.target = null;
    deskState.day = answer;
    deskState.replay = replay;
    if (deskState.kinds.length === 0) deskState.kinds = (await api('/api/desk/sortes')).kinds;
    deskState.error = '';
  } catch (e) {
    deskState.day = null;
    deskState.replay = null;
    deskState.error = e.message;
  }
}

async function act(path, body) {
  deskState.busy = true;
  deskState.error = '';
  let message = '';
  try {
    await api('/api/desk/' + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body ?? {}),
    });
  } catch (e) {
    message = e.message;
  }
  if (deskState.day) await loadDesk(deskState.day.batch_id);
  await loadAtelier();
  if (message) deskState.error = message;
  deskState.busy = false;
  return message === '';
}

export async function sendComment() {
  const text = deskState.draft.trim();
  if (!text || !deskState.day) return;
  deskState.sending = { text, passage: deskState.target };
  const ok = await act('commentaires', {
    batch_id: deskState.day.batch_id, text, passage_number: deskState.target,
  });
  deskState.sending = null;
  if (ok) {
    deskState.draft = '';
    deskState.target = null;
  }
}

export const answerQuestion = (id, optionId) => act('commentaires/' + id + '/repondre', { option_id: optionId });
export const answerMany = (id, optionIds) => act('commentaires/' + id + '/repondre', { option_ids: optionIds });
export const retryComment = (id) => act('commentaires/' + id + '/relancer');
export const acceptAll = (id) => act('commentaires/' + id + '/tout-accepter');
export const acceptProposal = (id) => act('propositions/' + id + '/accepter');
export const refuseProposal = (id) => act('propositions/' + id + '/refuser');

const person = (id, verb, body) => act('jour/' + deskState.day.batch_id + '/personnes/' + id + '/' + verb, body);
export const draftPerson = (id) => person(id, 'creer');
export const attachPerson = (id, entityId) => person(id, 'rattacher', { entity_id: entityId });
export const dropPerson = (id) => person(id, 'ecarter');

/** `garder`: same plan and dice; `refaire`: from the declaration. */
export const replayDay = (mode) => act('jour/' + deskState.day.batch_id + '/rejouer', { mode });
const effect = (id, verb) => act('jour/' + deskState.day.batch_id + '/effets/' + id + '/' + verb);
export const withdrawEffect = (id) => effect(id, 'retirer');
export const putBackEffect = (id) => effect(id, 'remettre');
