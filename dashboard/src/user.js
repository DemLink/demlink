import { createContext, useContext } from "react";

export const UserContext = createContext(null);

/** The signed-in staff member: { id, isBank }. */
export const useUser = () => useContext(UserContext);
