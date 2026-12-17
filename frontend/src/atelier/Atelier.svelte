<script>
  /* TICKET-0132 (L1, M1, P1). The Atelier: the one page where the creator
     reads the active player character's day in the sandbox and moves to the
     next -- the declaration, the narrative cut into numbered passages, what
     changed in the world (folded), what still waits for her review, and
     « Satisfaite », which publishes the narrator's text through the day
     worker's publish route (its C1 refusal included). Mounted like Journée:
     always mounted from App.svelte, `active` only toggles this root's
     visibility. The page applies nothing (INV-72 belongs to the worker). */
  import { onMount } from 'svelte';
  import { serverState } from '../lib/serverState.svelte.js';
  import { environmentState } from '../lib/environment.svelte.js';
  import { navigate } from '../lib/router.js';
  import {
    atelierState, loadAtelier, viewDay, declare, satisfied, relaunch, abandon, MAX_DECLARATION_CHARS,
  } from './atelier.svelte.js';

  let { active = false } = $props();

  $effect(() => {
    void serverState.worldId;
    void serverState.playerId;
    if (environmentState.sandbox) loadAtelier();
  });

  onMount(() => {
    const timer = setInterval(() => {
      if (active && atelierState.current?.state === 'en_cours') loadAtelier();
    }, 5000);
    return () => clearInterval(timer);
  });

  function backToCurrent() {
    if (atelierState.current) viewDay(atelierState.current.batch_id);
    else atelierState.viewed = null;
  }
</script>

<div class="app-view" id="atelier-view" style:display={active ? '' : 'none'}>
  {#if !environmentState.sandbox}
    <div class="queue-panel">
      <div class="queue-body">L'Atelier n'existe que dans le bac à sable.</div>
    </div>
  {:else}
    <div class="queue-panel atelier-panel">
      <div class="panel-head">
        <h2>Atelier — {atelierState.character?.name ?? ''}</h2>
      </div>
      <div class="queue-body">
        {#if atelierState.error}
          <div class="r-err">{atelierState.error}</div>
        {/if}

        {#if atelierState.days.length > 0}
          <div class="atelier-days">
            {#each atelierState.days as d (d.batch_id)}
              <button
                class="atelier-day"
                class:atelier-day-current={atelierState.current?.batch_id === d.batch_id}
                class:atelier-day-viewed={atelierState.viewed?.batch_id === d.batch_id}
                onclick={() => viewDay(d.batch_id)}
              >Jour {d.day_number} <span class="atelier-day-state">{d.state_label}</span></button>
            {/each}
          </div>
        {/if}

        {#if atelierState.viewed}
          {@const day = atelierState.viewed}
          <div class="atelier-day-body">
            <h3>Jour {day.day_number} <span class="atelier-day-state">{day.state_label}</span></h3>
            <h4>Déclaration</h4>
            <p class="atelier-declaration">{day.declared_action}</p>
            {#if day.passages.length > 0}
              <h4>Récit</h4>
              <ol class="atelier-passages">
                {#each day.passages as passage, i (i)}<li>{passage}</li>{/each}
              </ol>
            {/if}
            <button onclick={backToCurrent}>Revenir à la journée en cours</button>
          </div>
        {:else if !atelierState.current}
          <div class="atelier-declare">
            <textarea
              bind:value={atelierState.draft}
              maxlength={MAX_DECLARATION_CHARS}
              rows="6"
              placeholder="Que fait {atelierState.character?.name ?? 'ton personnage'} aujourd'hui ?"
              disabled={atelierState.busy}
            ></textarea>
            <div class="atelier-actions">
              <button disabled={atelierState.busy || !atelierState.draft.trim()} onclick={() => declare()}>
                Lancer la journée
              </button>
            </div>
          </div>
        {:else}
          {@const day = atelierState.current}
          <div class="atelier-day-body">
            <h3>Jour {day.day_number} <span class="atelier-day-state">{day.state_label}</span></h3>
            <h4>Déclaration</h4>
            <p class="atelier-declaration">{day.declared_action}</p>

            {#if day.state === 'en_cours'}
              <p class="atelier-waiting">Journée en calcul…</p>
            {:else if day.state === 'en_echec'}
              {#if day.failure}
                <p class="atelier-failure">{day.failure.stage_label} — {day.failure.code_label} : {day.failure.reason}</p>
              {/if}
              <div class="atelier-actions">
                <button disabled={atelierState.busy} onclick={() => relaunch()}>Relancer</button>
                <button disabled={atelierState.busy} onclick={() => abandon()}>Abandonner</button>
              </div>
            {:else if day.state === 'a_lire'}
              <h4>Récit</h4>
              <ol class="atelier-passages">
                {#each day.passages as passage, i (i)}<li>{passage}</li>{/each}
              </ol>
              <details class="atelier-effects">
                <summary>Ce qui a changé dans le monde ({day.effects.length})</summary>
                <ul class="atelier-effect-list">
                  {#each day.effects as effect, i (i)}
                    <li>
                      <strong>{effect.label} — {effect.status_label}</strong>
                      {#if effect.rationale}<div class="atelier-effect-rationale">{effect.rationale}</div>{/if}
                      {#if effect.note}<div class="atelier-effect-note">{effect.note}</div>{/if}
                    </li>
                  {/each}
                </ul>
              </details>
              {#if day.pending > 0}
                <p class="atelier-pending">
                  {day.pending} proposition(s) attendent ta revue — dont {day.pending_creations} création(s) d'entité.
                  <button onclick={() => navigate('creation', 'queue')}>Ouvrir la file</button>
                </p>
              {/if}
              <div class="atelier-actions">
                <button
                  disabled={atelierState.busy || atelierState.current.pending > 0}
                  onclick={() => satisfied()}
                >Satisfaite — journée suivante</button>
              </div>
            {/if}
          </div>
        {/if}
      </div>
    </div>
  {/if}
</div>

<style>
  .atelier-days { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
  .atelier-day { font-size: 12px; }
  .atelier-day-current { border-color: #c2410c; font-weight: 700; }
  .atelier-day-viewed { outline: 2px solid #6ab0ff; }
  .atelier-day-state { color: #888; font-size: 11px; font-weight: 400; }
  .atelier-day-body h4 { margin: 12px 0 4px; }
  .atelier-declaration { white-space: pre-wrap; max-width: 70ch; }
  .atelier-passages { max-width: 70ch; padding-left: 2.2em; line-height: 1.5; }
  .atelier-passages li { margin-bottom: 10px; white-space: pre-wrap; }
  .atelier-passages li::marker { font-weight: 700; color: #c2410c; }
  .atelier-effects { margin: 12px 0; max-width: 70ch; }
  .atelier-effect-list { padding-left: 1.2em; }
  .atelier-effect-rationale { font-size: 12px; color: #888; }
  .atelier-effect-note { font-size: 12px; color: #c2410c; white-space: pre-wrap; }
  .atelier-waiting { font-style: italic; }
  .atelier-failure { color: #c2410c; }
  .atelier-pending { font-weight: 600; }
  .atelier-actions { display: flex; gap: 8px; margin-top: 8px; }
  .atelier-declare textarea { width: 100%; max-width: 70ch; box-sizing: border-box; }
</style>
