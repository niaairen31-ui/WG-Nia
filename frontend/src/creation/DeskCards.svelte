<script>
  /* TICKET-0133 (C1, R2): « Demandes du guichet », at the head of « Suivi » --
     each request the Atelier's agent could not do: the creator's words, what
     it understood, why its list does not do it, the kind it imagines; and
     each missing rule (TICKET-0134).
     « Accepté » gives the text to paste in the chat. Nothing when no card. */
  import { untrack } from 'svelte';
  import { answerCard, copyTicket, deskCards, loadDeskCards } from './deskCards.svelte.js';

  $effect(() => {
    untrack(() => loadDeskCards());
  });

  const STATUS_FR = { ouverte: 'à décider', acceptee: 'acceptée', refusee: 'refusée' };
  let open = $derived(deskCards.cards.filter((c) => c.status === 'ouverte'));
  let answered = $derived(deskCards.cards.filter((c) => c.status !== 'ouverte'));
</script>

{#snippet card(c)}
  <div class="desk-card" class:desk-card-open={c.status === 'ouverte'}>
    <div class="desk-card-head">
      <strong>{c.imagined_kind}</strong>
      <span class="badge b-other">{STATUS_FR[c.status] ?? c.status}</span>
      <span class="desk-card-where">{c.world_name}, {c.character_name}, jour {c.day_number}</span>
    </div>
    <blockquote>« {c.request} »</blockquote>
    {#if c.passage_text}
      <details><summary>Le passage commenté</summary><div class="desk-card-passage">{c.passage_text}</div></details>
    {/if}
    <p><strong>Ce que l'agent a compris :</strong> {c.understood}</p>
    <p><strong>{c.nature === 'regle_manquante' ? "Pourquoi c'est impossible" : 'Pourquoi il ne peut pas'} :</strong> {c.reason}</p>
    {#if c.status === 'ouverte'}
      <div class="desk-card-actions">
        <button class="btn-approve" disabled={deskCards.busy} onclick={() => answerCard(c.id, 'accepter')}>Accepté</button>
        <button class="btn-reject" disabled={deskCards.busy} onclick={() => answerCard(c.id, 'refuser')}>Refusé</button>
      </div>
    {:else if c.ticket_text}
      <textarea readonly rows="8" value={c.ticket_text} aria-label="Texte à coller dans Claude"></textarea>
      <button class="btn-ghost" onclick={() => copyTicket(c)}>{deskCards.copied === c.id ? 'Copié' : 'Copier pour Claude'}</button>
    {/if}
  </div>
{/snippet}

{#if deskCards.error}<div class="desk-card-error">{deskCards.error}</div>{/if}
{#if deskCards.cards.length > 0}
  <section class="desk-cards">
    <h3>Demandes du guichet ({open.length} à décider)</h3>
    {#each open as c (c.id)}{@render card(c)}{/each}
    {#if answered.length > 0}
      <details>
        <summary>Déjà décidées ({answered.length})</summary>
        {#each answered as c (c.id)}{@render card(c)}{/each}
      </details>
    {/if}
  </section>
{/if}

<style>
  .desk-cards { margin: 10px 12px 14px; }
  .desk-card { border: 1px solid var(--border); border-radius: 6px; padding: 10px 12px; margin: 8px 0; max-width: 80ch; }
  .desk-card-open { border-left: 4px solid #c2410c; }
  .desk-card-head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .desk-card-where { font-size: 12px; color: var(--muted); }
  .desk-card blockquote { margin: 8px 0; font-style: italic; white-space: pre-wrap; }
  .desk-card p { margin: 4px 0; }
  .desk-card-passage { white-space: pre-wrap; color: var(--muted); }
  .desk-card-actions { display: flex; gap: 8px; margin-top: 8px; }
  .desk-card textarea { width: 100%; box-sizing: border-box; margin-top: 6px; background: var(--bg); color: var(--text);
    border: 1px solid var(--border); border-radius: var(--radius); padding: 8px; }
  .desk-card-error { color: var(--red); }
</style>
