<script>
  /* TICKET-0137 (B2): a question that takes several answers -- the places
     where someone without a fixed place may be found. The likeliest come
     first, as served; a ticked one stays in sight whatever the filter. */
  import { answerMany, deskState } from './desk.svelte.js';

  let { comment } = $props();
  let ticked = $state([]);
  let filter = $state('');
  const fold = (s) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
  let shown = $derived(comment.question.options.filter((o) => ticked.includes(o.id) || fold(o.label).includes(fold(filter.trim()))));
</script>

<div class="desk-many">
  <input type="search" placeholder="Chercher…" aria-label="Chercher" bind:value={filter} />
  <div class="desk-many-list">
    {#each shown as option (option.id)}
      <label><input type="checkbox" value={option.id} bind:group={ticked} disabled={deskState.busy} /> {option.label}</label>
    {:else}
      <span class="empty">Rien de ce nom.</span>
    {/each}
  </div>
  <button class="btn-send" disabled={deskState.busy || ticked.length === 0} onclick={() => answerMany(comment.id, ticked)}>
    Valider{ticked.length > 0 ? ` (${ticked.length})` : ''}
  </button>
</div>

<style>
  .desk-many { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
  .desk-many input[type='search'] { background: var(--card); color: var(--text); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 4px 8px; font: inherit; }
  .desk-many-list { display: flex; flex-direction: column; gap: 4px; max-height: 260px; overflow-y: auto; width: 100%; }
  .desk-many label { cursor: pointer; }
</style>
