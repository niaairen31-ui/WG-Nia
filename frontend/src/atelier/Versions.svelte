<script>
  /* TICKET-0134 (C1, G1): what the last replay put back, with the reason of
     what did not pass, and the versions it replaced, folded and read-only. */
  import DeskComment from './DeskComment.svelte';
  import DeskProposal from './DeskProposal.svelte';

  let { replay } = $props();
</script>

{#if replay.carried.length > 0}
  <details class="desk-carried" open={replay.carried.some((p) => p.error)}>
    <summary>Corrections remises en rejouant ({replay.carried.length})</summary>
    {#each replay.carried as proposal (proposal.id)}
      <DeskProposal {proposal} editable={replay.editable} />
    {/each}
  </details>
{/if}
{#each replay.versions as version (version.generation)}
  <details class="desk-version">
    <summary>Ancienne version {version.generation}</summary>
    {#each version.passages as text, i (i)}<p class="desk-version-text">{text}</p>{/each}
    {#if version.comments.length > 0}
      <ul>
        {#each version.comments as comment (comment.id)}<DeskComment {comment} editable={false} />{/each}
      </ul>
    {/if}
  </details>
{/each}

<style>
  .desk-carried, .desk-version { margin: 10px 0; max-width: 70ch; }
  .desk-version-text { white-space: pre-wrap; color: var(--muted); margin: 6px 0; }
  .desk-version ul { padding: 0; }
</style>
