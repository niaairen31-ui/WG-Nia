/* TICKET-0132 (K1): which environment this cockpit runs in. In the sandbox
   the header wears « BAC À SABLE » and shows the « Atelier » tab; anywhere
   else neither exists. Read once at mount through `api` (INV-69); a
   failure leaves `sandbox` false, so prod never shows sandbox chrome. */
import { api } from '../creation/sheetRequest.svelte.js';

export const environmentState = $state({ sandbox: false, loaded: false });

export async function loadEnvironment() {
  try {
    const answer = await api('/api/environment');
    environmentState.sandbox = answer.sandbox === true;
  } catch (_e) {
    environmentState.sandbox = false;
  } finally {
    environmentState.loaded = true;
  }
}
