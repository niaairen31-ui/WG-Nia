<script>
  /* TICKET-0133 (C1, O1): one comment of the creator, what the agent read
     in it, the question it asks on a doubt, and its proposals under it. A
     request outside the closed list leaves one discreet line. */
  import DeskMany from './DeskMany.svelte';
  import DeskProposal from './DeskProposal.svelte';
  import { acceptAll, answerQuestion, deskState, retryComment } from './desk.svelte.js';

  let { comment, editable = false } = $props();
  const SHOWN = 3;
  let allOptions = $state(false);
  let open = $derived(comment.proposals.filter((p) => p.status === 'proposed').length);
</script>

<li class="desk-comment">
  <div class="desk-body">
    <span class="desk-target">{comment.passage_number ? 'Passage ' + comment.passage_number : 'Toute la journée'}</span>
    {comment.body}
  </div>

  {#if comment.status === 'thinking'}
    <p class="desk-wait">L'agent réfléchit…</p>
  {:else if comment.question && editable}
    <div class="desk-question">
      <p>{comment.question.text}</p>
      {#if comment.question.multiple}<DeskMany {comment} />{:else}
      <div class="desk-options">
        {#each allOptions ? comment.question.options : comment.question.options.slice(0, SHOWN) as option (option.id)}
          <button class="btn-ghost" disabled={deskState.busy} onclick={() => answerQuestion(comment.id, option.id)}>{option.label}</button>
        {/each}
        {#if !allOptions && comment.question.options.length > SHOWN}
          <button class="btn-ghost" onclick={() => (allOptions = true)}>Voir les autres choix</button>
        {/if}
      </div>
      {/if}
    </div>
  {:else if comment.status === 'failed'}
    <p class="desk-error">
      {comment.error}
      {#if editable}<button class="btn-ghost" disabled={deskState.busy} onclick={() => retryComment(comment.id)}>Relancer</button>{/if}
    </p>
  {/if}

  {#each comment.proposals as proposal (proposal.id)}
    <DeskProposal {proposal} {editable} />
  {/each}
  {#if editable && comment.status === 'ready' && open > 1}
    <button class="btn-ghost" disabled={deskState.busy} onclick={() => acceptAll(comment.id)}>Tout accepter</button>
  {/if}
  {#if comment.sent_to_suivi}
    <p class="desk-suivi">
      Envoyé dans Suivi : {comment.card_nature === 'regle_manquante' ? 'la règle qui manque.' : "l'agent ne sait pas encore faire cela."}
    </p>
  {/if}

  {#if comment.understood.length > 0}
    <details class="desk-understood">
      <summary>Ce que l'agent a compris</summary>
      <ul>
        {#each comment.understood as step, i (i)}
          <li>{step.step} : {step.label}{step.by === 'nia' ? ' (ta réponse)' : ''}</li>
        {/each}
      </ul>
    </details>
  {/if}
</li>

<style>
  .desk-comment { list-style: none; margin: 0 0 14px; padding: 10px; border: 1px solid var(--border); border-radius: 6px; }
  .desk-body { white-space: pre-wrap; }
  .desk-target { font-size: 11px; color: #c2410c; font-weight: 700; margin-right: 6px; }
  .desk-wait { font-style: italic; }
  .desk-options { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
  .desk-options button { text-align: left; }
  .desk-error { color: #c2410c; }
  .desk-understood ul { padding-left: 1.4em; }
  .desk-suivi, .desk-understood { color: var(--muted); font-size: 12px; }
</style>
