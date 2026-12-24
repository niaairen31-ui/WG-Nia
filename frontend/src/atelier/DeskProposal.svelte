<script>
  /* TICKET-0133 (C1): one correction the agent proposes -- what it was,
     what it becomes -- with ✓ and ✗. Never the payload it would run. */
  import { acceptProposal, deskState, refuseProposal } from './desk.svelte.js';

  let { proposal, editable = false } = $props();
  const STATUS_FR = { accepted: 'Acceptée', refused: 'Refusée', applying: 'En cours…' };
</script>

<div class="desk-proposal desk-proposal-{proposal.status}">
  <div class="desk-proposal-head">
    <span class="desk-kind">{proposal.kind_label}</span>
    <strong>{proposal.title}</strong>
    {#if proposal.status === 'proposed' && editable}
      <span class="desk-choice">
        <button class="btn-approve" disabled={deskState.busy} title="Accepter" aria-label="Accepter"
          onclick={() => acceptProposal(proposal.id)}>✓</button>
        <button class="btn-reject" disabled={deskState.busy} title="Refuser" aria-label="Refuser"
          onclick={() => refuseProposal(proposal.id)}>✗</button>
      </span>
    {:else}
      <span class="desk-status">{STATUS_FR[proposal.status] ?? 'Sans réponse'}</span>
    {/if}
  </div>
  {#if proposal.before}<div class="desk-before">{proposal.before}</div>{/if}
  {#if proposal.after}<div class="desk-after">{proposal.after}</div>{/if}
  {#if proposal.note}<div class="desk-note">{proposal.note}</div>{/if}
  {#if proposal.error}<div class="desk-note">{proposal.error}</div>{/if}
</div>

<style>
  .desk-proposal { border-left: 3px solid #c2410c; padding: 6px 10px; margin: 6px 0; }
  .desk-proposal-accepted { border-left-color: var(--green); }
  .desk-proposal-refused { border-left-color: var(--muted); opacity: 0.6; }
  .desk-proposal-head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .desk-kind { font-size: 11px; color: var(--muted); }
  .desk-choice { margin-left: auto; display: flex; gap: 6px; }
  .desk-choice button { min-width: 34px; font-size: 15px; }
  .desk-status { margin-left: auto; font-size: 11px; color: var(--muted); }
  .desk-before { color: var(--muted); text-decoration: line-through; white-space: pre-wrap; margin-top: 4px; }
  .desk-after { white-space: pre-wrap; margin-top: 4px; }
  .desk-note { color: #c2410c; font-size: 12px; margin-top: 4px; }
</style>
