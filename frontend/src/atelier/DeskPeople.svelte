<script>
  /* TICKET-0133 (P1): the people the day met who have no fiche. « Satisfaite »
     waits until each is created, tied to an existing fiche, or dropped. */
  import DeskProposal from './DeskProposal.svelte';
  import { attachPerson, deskState, draftPerson, dropPerson } from './desk.svelte.js';

  let { people } = $props();
  let chosen = $state({});
</script>

<h4>Personnes sans fiche ({people.length})</h4>
<ul class="desk-people">
  {#each people as person (person.mutation_id)}
    <li>
      <strong>{person.name}</strong>
      {#if person.sentence}<div class="desk-sentence">« {person.sentence} »</div>{/if}
      {#if person.proposal}
        <DeskProposal proposal={person.proposal} editable={true} />
      {/if}
      <div class="desk-person-actions">
        <button class="btn-ghost" disabled={deskState.busy} onclick={() => draftPerson(person.mutation_id)}>
          {person.proposal ? 'Écrire une autre fiche' : 'Créer sa fiche'}
        </button>
        {#if person.candidates.length > 0}
          <select bind:value={chosen[person.mutation_id]} aria-label="Fiche existante">
            <option value={undefined}>C'est quelqu'un qui existe…</option>
            {#each person.candidates as c (c.entity_id)}
              <option value={c.entity_id}>{c.name} ({c.reason})</option>
            {/each}
          </select>
          <button class="btn-ghost"
            disabled={deskState.busy || !chosen[person.mutation_id]}
            onclick={() => attachPerson(person.mutation_id, chosen[person.mutation_id])}
          >Rattacher</button>
        {/if}
        <button class="btn-ghost" disabled={deskState.busy} onclick={() => dropPerson(person.mutation_id)}>Pas de fiche</button>
      </div>
    </li>
  {/each}
</ul>

<style>
  .desk-people { padding: 0; max-width: 70ch; }
  .desk-people li { list-style: none; margin-bottom: 12px; }
  .desk-sentence { color: var(--muted); font-size: 12px; }
  .desk-person-actions select { background: var(--card); color: var(--text); border: 1px solid var(--border);
    border-radius: var(--radius); }
  .desk-person-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
</style>
