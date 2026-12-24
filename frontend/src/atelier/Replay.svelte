<script>
  /* TICKET-0134 (A1, C1, E1): « Rejouer la journée » -- what waits for it, what
     it keeps and what it loses, then the two ways: the same plan and dice, or
     everything again from the declaration. Said before the click, never after. */
  import { deskState, replayDay } from './desk.svelte.js';

  let { replay } = $props();
  let open = $state(false);
  let kept = $derived(replay.kept.corrections.length + replay.kept.removals.length);
  let blocked = $derived(replay.refusals.garder && replay.refusals.refaire);
</script>

<div class="desk-replay">
  {#if replay.waiting > 0}
    <p class="desk-replay-waiting">
      {replay.waiting === 1 ? 'Un changement attend' : replay.waiting + ' changements attendent'} que tu rejoues la journée.
    </p>
  {/if}
  {#if blocked}
    <p class="desk-replay-refused">Impossible de rejouer. {replay.refusals.garder}</p>
  {:else if !open}
    <button class="btn-ghost" disabled={deskState.busy} onclick={() => (open = true)}>Rejouer la journée…</button>
  {:else}
    <div class="desk-replay-panel">
      {#if kept > 0}
        <p>Ce qui sera remis :</p>
        <ul>
          {#each replay.kept.corrections as title, i (i)}<li>{title}</li>{/each}
          {#each replay.kept.removals as label, i (i)}<li>Effet retiré : {label}</li>{/each}
        </ul>
      {:else}
        <p>Aucune correction acceptée à remettre.</p>
      {/if}
      {#if replay.lost.passages > 0}
        <p>{replay.lost.passages} passage(s) réécrit(s) ne seront pas refaits : le récit sera nouveau.</p>
      {/if}
      {#if replay.lost.undecided > 0}
        <p>{replay.lost.undecided} correction(s) sans réponse resteront dans l'ancienne version.</p>
      {/if}
      <p class="desk-replay-warning">
        Le bac à sable revient à avant la journée. Tout ce que tu as changé à la main depuis, dans Création, dans Play ou
        dans un autre monde, sera perdu.
      </p>
      <div class="desk-replay-choice">
        <button class="btn-send" disabled={deskState.busy || replay.refusals.garder} onclick={() => replayDay('garder')}>
          Rejouer, mêmes dés
        </button>
        <span>Même plan, mêmes jets. Seuls tes changements modifient la journée.</span>
      </div>
      {#if replay.refusals.garder}<p class="desk-replay-refused">{replay.refusals.garder}</p>{/if}
      <div class="desk-replay-choice">
        <button class="btn-ghost" disabled={deskState.busy || replay.refusals.refaire} onclick={() => replayDay('refaire')}>
          Repartir de la déclaration
        </button>
        <span>Nouveau plan, nouveaux jets. Les actions impossibles et les effets retirés sont oubliés.</span>
      </div>
      {#if replay.refusals.refaire}<p class="desk-replay-refused">{replay.refusals.refaire}</p>{/if}
      <button class="btn-ghost" onclick={() => (open = false)}>Annuler</button>
    </div>
  {/if}
</div>

<style>
  .desk-replay { margin: 12px 0; max-width: 70ch; }
  .desk-replay-waiting { font-weight: 600; margin-bottom: 4px; }
  .desk-replay-panel { border: 1px solid var(--border); border-radius: 6px; padding: 10px 12px; }
  .desk-replay-panel p { margin: 4px 0; }
  .desk-replay-panel ul { padding-left: 1.4em; }
  .desk-replay-warning, .desk-replay-refused { color: #c2410c; }
  .desk-replay-choice { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 8px 0; }
  .desk-replay-choice span { color: var(--muted); font-size: 12px; }
</style>
