import { expect, test } from "@playwright/test";

test("landing page renders", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: /Answers grounded in your documents/ })
  ).toBeVisible();
});

test("unauthenticated visit to /app redirects to sign-in", async ({ page }) => {
  await page.goto("/app");
  await expect(page).toHaveURL(/sign-in/);
});
