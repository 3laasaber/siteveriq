import { test as setup } from "@playwright/test";
import { AUTH_FILE, register, uniqueEmail } from "./helpers";

// One real account (and organization) for the suite, created through the public sign-up API.
setup("sign up the e2e account", async ({ request }) => {
  await register(request, uniqueEmail("owner"), "E2E Workspace");
  await request.storageState({ path: AUTH_FILE });
});
