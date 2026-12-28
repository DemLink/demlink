import { NavLink, Route, Routes } from "react-router-dom";

import { AUTH_MODE, DEV_USERS, getDevUser, setDevUser, signOut } from "./auth.js";
import ErrorBanner from "./components/ErrorBanner.jsx";
import { useApi } from "./hooks.js";
import ApproveWave from "./pages/ApproveWave.jsx";
import Campaigns from "./pages/Campaigns.jsx";
import Model from "./pages/Model.jsx";
import NewRequest from "./pages/NewRequest.jsx";
import NotFound from "./pages/NotFound.jsx";
import RecordOutcomes from "./pages/RecordOutcomes.jsx";
import RequestDetail from "./pages/RequestDetail.jsx";
import RequestsList from "./pages/RequestsList.jsx";
import UnclearReplies from "./pages/UnclearReplies.jsx";
import { UserContext } from "./user.js";

export default function App() {
  const { data: me, error, reload } = useApi("/me");
  const user = me && { id: me.user_id, isBank: me.groups.includes("bank_staff") };

  return (
    <UserContext.Provider value={user}>
      <Header user={user} />
      <main className="page">
        {user ? <Pages isBank={user.isBank} /> : null}
        {!user && !error ? <p>Loading…</p> : null}
        {!user && error ? (
          <>
            <ErrorBanner error={error} />
            <button onClick={reload}>Try again</button>
          </>
        ) : null}
      </main>
    </UserContext.Provider>
  );
}

function Pages({ isBank }) {
  return (
    <Routes>
      <Route path="/" element={<RequestsList />} />
      <Route path="/requests/new" element={<NewRequest />} />
      <Route path="/requests/:id" element={<RequestDetail />} />
      {isBank ? (
        <>
          <Route path="/requests/:id/approve" element={<ApproveWave />} />
          <Route path="/requests/:id/outcomes" element={<RecordOutcomes />} />
          <Route path="/unclear" element={<UnclearReplies />} />
          <Route path="/campaigns" element={<Campaigns />} />
          <Route path="/model" element={<Model />} />
        </>
      ) : null}
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}

function Header({ user }) {
  return (
    <header className="header">
      <NavLink to="/" className="brand">
        DemLink
      </NavLink>
      {user ? (
        <nav aria-label="Main">
          <NavLink to="/" end>
            Requests
          </NavLink>
          {user.isBank ? (
            <>
              <NavLink to="/unclear">Unclear replies</NavLink>
              <NavLink to="/campaigns">Campaigns</NavLink>
              <NavLink to="/model">Model</NavLink>
            </>
          ) : null}
        </nav>
      ) : null}
      <div className="account">
        {AUTH_MODE === "cognito" ? (
          user ? (
            <>
              <span>{user.isBank ? "Blood bank" : "Hospital"}</span>
              <button className="quiet" onClick={signOut}>
                Sign out
              </button>
            </>
          ) : null
        ) : (
          <DevUserSelect />
        )}
      </div>
    </header>
  );
}

function DevUserSelect() {
  const current = getDevUser();
  const options = [...new Set([current, ...DEV_USERS])];
  return (
    <label>
      Test user{" "}
      <select value={current} onChange={(event) => setDevUser(event.target.value)}>
        {options.map((option) => (
          <option key={option} value={option}>
            {option.replace(":", ", ").replace("_", " ")}
          </option>
        ))}
      </select>
    </label>
  );
}
