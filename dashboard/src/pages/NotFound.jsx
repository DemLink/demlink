import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <>
      <h1>Page not found</h1>
      <p>This page does not exist, or your role cannot open it.</p>
      <Link to="/">Go to the requests</Link>
    </>
  );
}
