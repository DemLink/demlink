import { useEffect, useRef } from "react";

/** Asks before an important action. `children` can hold more text or inputs. */
export default function ConfirmDialog({ title, confirmText, busy, onConfirm, onClose, children }) {
  const dialog = useRef(null);

  useEffect(() => {
    dialog.current.showModal();
  }, []);

  return (
    <dialog ref={dialog} onClose={onClose} aria-labelledby="dialog-title">
      <form
        method="dialog"
        onSubmit={(event) => {
          event.preventDefault();
          onConfirm();
        }}
      >
        <h2 id="dialog-title">{title}</h2>
        {children}
        <div className="actions">
          <button className="primary" disabled={busy}>
            {confirmText}
          </button>
          <button type="button" className="quiet" onClick={onClose} disabled={busy}>
            Go back
          </button>
        </div>
      </form>
    </dialog>
  );
}
