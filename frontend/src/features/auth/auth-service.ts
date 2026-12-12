export type LoginCredentials = {
  identifier: string;
  password: string;
};

export const authenticationAvailable = false;

export async function authenticate(credentials: LoginCredentials): Promise<never> {
  void credentials;
  throw new Error("Authentication is not available because the backend has no login endpoint yet.");
}
