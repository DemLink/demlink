/** Shows an API error. Renders nothing without one. */
export default function ErrorBanner({ error }) {
  if (!error) return null;
  return (
    <p className="error" role="alert">
      {error.message}
    </p>
  );
}
