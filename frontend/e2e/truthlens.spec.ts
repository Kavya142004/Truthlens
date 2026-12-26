import { expect, test, type Page } from "@playwright/test";

// Needs the demo data: python -m app.cli seed
const password = process.env.DEMO_PASSWORD ?? "";

async function signIn(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /Hello/ })).toBeVisible();
}

test("check a photo, rate the result, delete it", async ({ page }) => {
  await signIn(page, "user@example.com");
  await page.getByRole("link", { name: "Check a file" }).first().click();
  await page.getByLabel("Photo or video").setInputFiles("public/demo-face.jpg");
  await page.getByText("I am allowed to use this file").click();
  await page.getByRole("button", { name: "Check this file" }).click();
  await expect(page.getByText("Probability of fake:")).toBeVisible();
  await expect(page.getByAltText("Heatmap of the face")).toBeVisible();
  await page.getByRole("button", { name: "The result is wrong" }).click();
  await expect(page.getByText("You rated it as wrong")).toBeVisible();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await page.getByRole("button", { name: "Delete result" }).click();
  await expect(page.getByRole("heading", { name: "My results" })).toBeVisible();
});

test("a normal user cannot open admin pages", async ({ page }) => {
  await signIn(page, "user@example.com");
  await page.goto("/app/system");
  await expect(page).toHaveURL(/\/app$/);
});
