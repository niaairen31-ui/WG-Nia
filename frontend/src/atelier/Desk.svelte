<script>
  /* TICKET-0133 (C1, N1, P1): the desk under a day -- its passages, each one
     a button that attaches the next comment to it; the people without a
     fiche; « Tes commentaires » and their proposals; the note that lists
     what the agent can do. A published day reads the same, without actions. */
  import DeskComment from './DeskComment.svelte';
  import DeskPeople from './DeskPeople.svelte';
  import { deskState, MAX_COMMENT_CHARS, sendComment } from './desk.svelte.js';

  let { day } = $props();
  let shown = $state({});
  let box = $state(null);

  function pick(number) {
    deskState.target = deskState.target === number ? null : number;
    box?.focus();
  }
</script>

{#if day.passages.length > 0}
  <h4>Récit</h4>
  <ol class="desk-passages">
    {#each day.passages as p (p.number)}
      <li class:desk-picked={day.editable && deskState.target === p.number}>
        {#if day.editable}
          <button class="desk-passage" title="Commenter ce passage" aria-pressed={deskState.target === p.number}
            onclick={() => pick(p.number)}>{p.text}</button>
        {:else}
          <span class="desk-passage-text">{p.text}</span>
        {/if}
        {#if p.original}
          <button class="btn-ghost desk-original-toggle" onclick={() => (shown[p.number] = !shown[p.number])}>
            {shown[p.number] ? "Cacher l'original" : "Corrigé — voir l'original"}
          </button>
          {#if shown[p.number]}<div class="desk-original">{p.original}</div>{/if}
        {/if}
      </li>
    {/each}
  </ol>
{/if}

{#if day.germs.length > 0}<DeskPeople people={day.germs} />{/if}

{#if day.editable || day.comments.length > 0}
  <h4>Tes commentaires</h4>
  <ul class="desk-thread">
    {#each day.comments as comment (comment.id)}
      <DeskComment {comment} editable={day.editable} />
    {/each}
    {#if deskState.sending}
      <li class="desk-sending">{deskState.sending.text}<p>L'agent réfléchit…</p></li>
    {/if}
  </ul>
{/if}

{#if day.editable}
  <div class="desk-write">
    <div class="desk-aim">
      {deskState.target ? 'Sur le passage ' + deskState.target : 'Sur toute la journée (clique un passage pour le viser)'}
    </div>
    <textarea bind:this={box} bind:value={deskState.draft} maxlength={MAX_COMMENT_CHARS} rows="3"
      placeholder="Qu'est-ce que tu veux changer ?" disabled={deskState.busy}></textarea>
    <button class="btn-send" disabled={deskState.busy || !deskState.draft.trim()} onclick={() => sendComment()}>Envoyer</button>
  </div>
  <details class="desk-kinds">
    <summary>Ce que l'agent sait corriger ({deskState.kinds.length})</summary>
    <ul>
      {#each deskState.kinds as kind (kind.key)}
        <li><strong>{kind.label}</strong> — « {kind.example} »</li>
      {/each}
    </ul>
    <p>Toute autre demande devient une fiche dans Suivi.</p>
  </details>
{/if}

{#if deskState.error}<div class="r-err">{deskState.error}</div>{/if}

<style>
  h4 { margin: 12px 0 4px; }
  .desk-passages { max-width: 70ch; padding-left: 2.2em; line-height: 1.5; }
  .desk-passages li { margin-bottom: 10px; }
  .desk-passages li::marker { font-weight: 700; color: #c2410c; }
  .desk-passage { display: block; width: 100%; text-align: left; white-space: pre-wrap; font: inherit; line-height: inherit;
    color: inherit; background: none; border: 1px solid transparent; border-radius: 4px; padding: 2px 6px; cursor: pointer; }
  .desk-passage:hover { border-color: var(--muted); }
  .desk-picked .desk-passage { border-color: #c2410c; }
  .desk-passage-text { white-space: pre-wrap; }
  .desk-original-toggle { font-size: 11px; margin: 2px 6px; }
  .desk-original { color: var(--muted); white-space: pre-wrap; padding: 2px 6px; }
  .desk-thread { padding: 0; max-width: 70ch; }
  .desk-sending { list-style: none; padding: 10px; opacity: 0.7; }
  .desk-write { max-width: 70ch; }
  .desk-write textarea { width: 100%; box-sizing: border-box; margin: 4px 0; background: var(--card); color: var(--text);
    border: 1px solid var(--border); border-radius: var(--radius); padding: 8px; font: inherit; }
  .desk-aim { font-size: 12px; color: #c2410c; }
  .desk-kinds { margin: 10px 0; max-width: 70ch; font-size: 13px; }
  .desk-kinds ul { padding-left: 1.4em; }
</style>
