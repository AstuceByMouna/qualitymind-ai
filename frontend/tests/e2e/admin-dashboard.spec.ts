import {test, expect} from "@playwright/test";

test("QA-166 project administrator can inspect members, invite, and update assigned access", async ({browser, baseURL}) => {
  const state = process.env.QM_DASHBOARD_STATE;
  test.skip(!state, "Requires a dedicated synthetic administrator project.");
  const context = await browser.newContext({
    baseURL, storageState:state, ignoreHTTPSErrors:true, viewport:{width:390,height:844}
  });
  try {
    const page = await context.newPage();
    await page.goto("/access");
    await expect(page.getByRole("link", {name:"Open workspace"})).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    const admin = page.getByRole("row", {name:/dashboard-admin@example.invalid/});
    await expect(admin).toContainText("None assigned");
    await expect(admin).toContainText("Reader");
    await expect(page.getByRole("table").getByRole("row")).toHaveCount(3);
    await page.getByLabel("Email", {exact:true}).fill("dashboard-invite@example.invalid");
    await page.getByLabel("Business permission", {exact:true}).selectOption("1");
    await page.getByRole("button",{name:"Issue or replace invitation"}).click();
    await expect(page.getByRole("status")).toBeFocused();
    await expect(page.getByRole("status")).toContainText("Invitation pending for dashboard-invite@example.invalid");
    await expect(page.getByRole("table").getByRole("row")).toHaveCount(3);
    await page.getByRole("button",{name:"Edit access for dashboard-reader@example.invalid"}).click();
    await expect(page.getByLabel("Email",{exact:true})).toBeFocused();
    await page.getByLabel("Business permission",{exact:true}).selectOption("2");
    await page.getByRole("button",{name:"Update access",exact:true}).click();
    await expect(page.getByRole("row",{name:/dashboard-reader@example.invalid/})).toContainText("Contributor");
    await page.getByRole("link",{name:"Open workspace"}).click();
    await expect(page).toHaveURL(new URL("/",baseURL).href);
  } finally {
    await context.close();
  }
});
