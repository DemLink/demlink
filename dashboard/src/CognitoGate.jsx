import { Authenticator } from "@aws-amplify/ui-react";
import "@aws-amplify/ui-react/styles.css";
import { Amplify } from "aws-amplify";

Amplify.configure({
  Auth: {
    Cognito: {
      userPoolId: import.meta.env.VITE_USER_POOL_ID,
      userPoolClientId: import.meta.env.VITE_USER_POOL_CLIENT_ID,
    },
  },
});

/** Shows the sign-in form until staff are signed in. Accounts are made by an administrator. */
export default function CognitoGate({ children }) {
  return <Authenticator hideSignUp>{children}</Authenticator>;
}
