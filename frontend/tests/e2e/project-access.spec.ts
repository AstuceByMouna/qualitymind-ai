import {expect, test} from "@playwright/test";

test("QA-136 signed-out access navigation", async ({page, context}) => {
  await context.clearCookies();
  await page.goto("/access");
  await expect(page.getByRole("button", {name:"Sign in"})).toBeVisible();
  await expect(page.getByRole("link", {name:/sign out/i})).toHaveCount(0);
  await expect(page.getByRole("button", {name:"Sign out"})).toHaveCount(0);
});
