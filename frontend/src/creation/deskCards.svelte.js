/* TICKET-0133 (C1, R2): the desk's « Suivi » cards -- the requests outside
   the closed list -- and their answer. Apart from dashboard.svelte.js, which
   reads only. Same cards in the sandbox and in prod: one journal. */
import { api } from './sheetRequest.svelte.js';

export const deskCards = $state({ cards: [], busy: false, error: '', copied: '' });

export async function loadDeskCards() {
  try {
    deskCards.cards = (await api('/api/desk/fiches')).cards;
    deskCards.error = '';
  } catch (e) {
    deskCards.error = e.message;
  }
}

export async function answerCard(id, verb) {
  deskCards.busy = true;
  try {
    await api('/api/desk/fiches/' + id + '/' + verb, { method: 'POST' });
    await loadDeskCards();
  } catch (e) {
    deskCards.error = e.message;
  } finally {
    deskCards.busy = false;
  }
}

export async function copyTicket(card) {
  try {
    await navigator.clipboard.writeText(card.ticket_text);
    deskCards.copied = card.id;
  } catch (_e) {
    deskCards.error = 'La copie a échoué : sélectionne le texte à la main.';
  }
}
