import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "msedge",
});
try {
  for (const width of [1440, 375]) {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    const errors = [];
    page.on("pageerror", (e) => {
      errors.push(e.message);
      console.log(e.message);
    });
    const demo = process.env.DESK_DEMO_URL;
    page.setDefaultTimeout(demo ? 15000 : 4000);
    if (demo) {
      page.on("request", (request) => {
        if (["fetch", "xhr", "eventsource"].includes(request.resourceType()))
          errors.push("Unexpected demo API call");
      });
    } else await page.route("**/*", (route) => {
      const path = new URL(route.request().url()).pathname;
      if (["/", "/app.js", "/app.css"].includes(path))
        return route.fulfill({
          path: fileURLToPath(
            new URL(
              "../src/ai_agent/static" + (path === "/" ? "/index.html" : path),
              import.meta.url,
            ),
          ),
        });
      return route.abort();
    });
    const button = (name) => page.getByRole("button", { name, exact: true });
    const click = (name) => button(name).click();
    const key = (k) => page.keyboard.press(k);
    const shot = async (label) => {
      if (process.env.DESK_PREVIEW)
        await page.screenshot({
          path: process.env.DESK_PREVIEW + "/" + label + width + ".png",
        });
    };
    const response = await page.goto(demo || "http://localhost/");
    if (demo) {
      assert.equal(response.status(), 200);
      assert.match(response.headers()["content-security-policy"] || "", /connect-src 'none'/);
      await page.getByText("Public demo", { exact: true }).waitFor();
      assert.equal(await page.locator('a[href="/assistant"]').count(), 0);
    }
    await page.locator("tbody tr").first().waitFor();
    await shot("dashboard");
    assert.equal(
      await page.locator("body").evaluate((el) => el.scrollWidth),
      width,
    );
    await key("j");
    await key("Enter");
    await page.locator(".composer").waitFor();
    await shot("detail");
    await key("n");
    await page
      .getByLabel("Message", { exact: true })
      .fill("only agents can see this");
    await key("Control+Enter");
    await page.getByText("only agents can see this", { exact: true }).waitFor();
    await click("Public Reply");
    await page
      .getByLabel("Message", { exact: true })
      .fill("My public response");
    await click("Send");
    await click("End-User");
    await shot("portal");
    await page.locator("tbody tr").first().click();
    await page.getByText("My public response").waitFor();
    assert.equal(await page.locator(".note,.audit").count(), 0);
    await click("End-User");
    await page.getByPlaceholder(/Describe your issue/).fill("vpn");
    await page.locator(".suggest button").first().waitFor();
    await click("Hardware Issue");
    await click("Create ticket");
    assert.equal(await page.locator("dialog [role=alert]").count(), 3);
    await page.locator("[name=subject]").fill("Broken test device");
    await page.locator("[name=asset_id]").fill("LT-8010");
    await page
      .locator("[name=description]")
      .fill("Screen stopped working yesterday");
    await page
      .locator("input[type=file]")
      .setInputFiles({
        name: "report.txt",
        mimeType: "text/plain",
        buffer: Buffer.from("test"),
      });
    await page.getByText("report.txt").waitFor();
    await click("Create ticket");
    await page.locator("article").getByText("report.txt").waitFor();
    await click("Agent");
    await page.locator("tbody input").first().check();
    await page.getByLabel("Bulk status").selectOption({ label: "Resolved" });
    await click("End-User");
    await page.locator("tbody tr").first().click();
    await click("5 stars");
    await page.getByText("Your rating").waitFor();
    await page.reload();
    await page.getByText("Broken test device").waitFor();
    await key("Control+k");
    await page.getByRole("combobox").fill("INC-1042");
    await key("Enter");
    await page.getByText("only agents can see this", { exact: true }).waitFor();
    await click("Toggle theme");
    await page.waitForTimeout(300);
    await shot("dark");
    await click("Agent");
    await page
      .getByLabel("Search tickets", { exact: true })
      .fill("no match 456");
    await page.getByText(/No matches/).waitFor();
    await click("Show all tickets");
    await key("j");
    await key("n");
    await page.getByPlaceholder(/Add a private note/).waitFor();
    await key("Escape");
    await click("Agent");
    await click("Next page");
    await page
      .locator("footer")
      .getByText(/Showing 9/)
      .waitFor();
    assert.deepEqual(errors, []);
    console.log(width, "passed");
    await page.close();
  }
} finally {
  await browser.close();
}
