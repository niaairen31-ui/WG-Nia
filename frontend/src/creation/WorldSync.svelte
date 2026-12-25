<script>
  /* TICKET-0135: the one dialog of « Mettre à jour le monde ». It opens on
     the click with the work already started; it only reports, or asks once. */
  import Modal from './Modal.svelte';
  import { closeWorldSync, updateWorld, worldSync } from './worldSync.svelte.js';
</script>

<Modal title="Mettre à jour le monde" open={worldSync.open} dismissOnBackdrop={false} onClose={closeWorldSync}>
  {#snippet body()}
    {#if worldSync.busy}
      <p>Mise à jour en cours…</p>
    {:else if worldSync.error}
      <p class="world-sync-error">{worldSync.error}</p>
      <button class="btn-send" onclick={closeWorldSync}>Fermer</button>
    {:else}
      <p>{worldSync.message}</p>
      {#if worldSync.asks}
        <button class="btn-reject" onclick={() => updateWorld(true)}>Mettre à jour quand même</button>
        <button class="btn-send" onclick={closeWorldSync}>Annuler</button>
      {:else}
        <button class="btn-send" onclick={closeWorldSync}>Fermer</button>
      {/if}
    {/if}
  {/snippet}
</Modal>

<style>
  .world-sync-error { color: var(--red); }
</style>
