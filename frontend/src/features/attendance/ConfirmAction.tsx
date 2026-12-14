import { useEffect, useRef } from 'react';

export function ConfirmAction({ title, description, confirmLabel, pending, error, onConfirm, onCancel }: {
  title: string; description: string; confirmLabel: string; pending: boolean;
  error?: Error | null;
  onConfirm: () => void; onCancel: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<Element | null>(null);
  const cancel = useRef(onCancel);
  cancel.current = onCancel;
  useEffect(() => {
    const element = dialog.current;
    opener.current = document.activeElement;
    if (element?.showModal) element.showModal();
    else element?.setAttribute('open', '');
    const close = () => { cancel.current(); if (opener.current instanceof HTMLElement) opener.current.focus(); };
    element?.addEventListener('close', close);
    return () => { element?.removeEventListener('close', close); if (element?.close) element.close(); else element?.removeAttribute('open'); };
  }, []);
  return <dialog ref={dialog} className="attendance-confirm" aria-labelledby="attendance-confirm-title" aria-describedby="attendance-confirm-description">
    <h2 id="attendance-confirm-title">{title}</h2>
    <p id="attendance-confirm-description">{description}</p>
    {error && <p role="alert" className="error">{error.message}</p>}
    <div className="actions">
      <button type="button" onClick={onCancel} disabled={pending}>Annuler</button>
      <button type="button" className="primary" onClick={onConfirm} disabled={pending}>{pending ? 'Traitement en cours…' : confirmLabel}</button>
    </div>
  </dialog>;
}
