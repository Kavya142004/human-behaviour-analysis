import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const password = "correct-horse-battery";

async function register(page: Page, name: string) {
  const email = `${name.toLowerCase()}-${Date.now()}@example.com`;
  await page.goto("/register");
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.waitForURL("**/app");
  return email;
}

/** Calculated motion of a fall: standing, almost no weight in the air, a hit, then lying with another angle. */
function makeFall() {
  const samples: number[][] = [];
  for (let i = 0; i < 200; i++) {
    if (i < 75) samples.push([0, -1, 0, 0, 0, 0]);
    else if (i < 87) {
      const t = (i - 75) / 11;
      samples.push([0, -1 + 0.7 * t, 0, 4 * t, 0, 0]);
    } else if (i === 87) samples.push([0.4, -0.6, 2.8, 0, 0, 0]);
    else if (i < 93)
      samples.push([0, 0, [1.5, 0.6, 1.3, 0.8, 1.1][i - 88], 0, 0, 0]);
    else samples.push([0, 0, 1, 0, 0, 0]);
  }
  const steps = [0.05, 0.05, 0.05, 0.1, 0.1, 0.1];
  return samples.flatMap((s) => s.map((v, k) => Math.round(v / steps[k])));
}

/** The browser has no sensor, so the page gets the motion of a walking person from the test data. */
async function walk(page: Page) {
  const bytes = readFileSync("../backend/app/data/example.bin");
  await move(
    page,
    [...new Int8Array(bytes.buffer, bytes.byteOffset, bytes.length)].slice(
      22 * 150,
      60 * 150,
    ),
  );
}

async function move(page: Page, samples: number[]) {
  await page.evaluate((values) => {
    const begin = performance.now();
    setInterval(() => {
      const sample =
        Math.floor(((performance.now() - begin) / 1000) * 25) %
        (values.length / 6);
      const [x, y, z, a, b, c] = values.slice(sample * 6, sample * 6 + 6);
      const g = 9.81 * 0.05;
      const degrees = (0.1 * 180) / Math.PI;
      window.dispatchEvent(
        new DeviceMotionEvent("devicemotion", {
          accelerationIncludingGravity: { x: x * g, y: y * g, z: z * g },
          rotationRate: {
            alpha: a * degrees,
            beta: b * degrees,
            gamma: c * degrees,
          },
          interval: 16,
        }),
      );
    }, 16);
  }, samples);
}

test("a walk arrives on the server although the network was gone", async ({
  page,
  context,
}) => {
  await register(page, "Walker");
  await page.getByRole("link", { name: "Start measuring" }).click();
  await page.getByRole("button", { name: "Start with this phone" }).click();
  await expect(
    page.getByText("The browser does not allow the motion sensor."),
  ).toBeVisible();
  await context.grantPermissions(["accelerometer", "gyroscope"]);

  await walk(page);
  await page.getByRole("button", { name: "Start with this phone" }).click();
  await expect(page.locator("p", { hasText: /^Walking$/ })).toBeVisible({
    timeout: 15_000,
  });
  await context.setOffline(true);
  await expect(page.getByText("No connection")).toBeVisible({
    timeout: 10_000,
  });
  await page.waitForTimeout(3000);
  await context.setOffline(false);
  await expect(page.getByText("Connected", { exact: true })).toBeVisible({
    timeout: 10_000,
  });
  await page.getByRole("button", { name: "Put it in my pocket" }).click();
  await page.getByText("Hold for one second to open").click({ delay: 1200 });
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(
    page.getByRole("heading", { name: "Your measurement" }),
  ).toBeVisible();
  await expect(
    page.getByRole("img", { name: "What the server recognized" }),
  ).toBeVisible();

  await page.getByRole("link", { name: "Open your days" }).click();
  await expect(
    page.getByRole("img", { name: /in motion on this day/ }),
  ).toBeVisible();
});

test("the example replays, and a day can be shared and closed again", async ({
  page,
  browser,
}) => {
  const daughter = await browser.newPage();
  const email = await register(daughter, "Daughter");
  await register(page, "Father");
  await page.goto("/app/measure");
  await page.getByRole("button", { name: "Replay the example" }).click();
  await page.getByRole("button", { name: "Cut the connection" }).click();
  await expect(page.getByText("No connection")).toBeVisible();
  await page.waitForTimeout(3000);
  await page.getByRole("button", { name: "Connect again" }).click();
  await expect(page.locator("p", { hasText: /^Running$/ })).toBeVisible({
    timeout: 40_000,
  });
  await expect(page.getByText(/^3:00 minutes arrived/)).toBeVisible({
    timeout: 30_000,
  });

  await page.getByRole("link", { name: "Sharing" }).click();
  await page.getByLabel("Email of this person").fill(email);
  await page.getByRole("button", { name: "Share my days" }).click();
  await expect(page.getByText("Daughter", { exact: true })).toBeVisible();
  await daughter.goto("/app/sharing");
  await daughter.getByRole("link", { name: "Open days" }).click();
  await expect(
    daughter.getByRole("heading", { name: "Days of Father" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Stop sharing" }).click();
  await expect(page.getByText("Only you see your days.")).toBeVisible();
  await daughter.reload();
  await expect(daughter.getByText("Person not found.").first()).toBeVisible();
});

test("a fall without a connection reaches the family later", async ({
  page,
  context,
  browser,
}) => {
  test.setTimeout(90_000);
  const daughter = await browser.newPage();
  const email = await register(daughter, "Meera");
  await register(page, "Grandfather");
  await page.goto("/app/sharing");
  await page.getByLabel("Email of this person").fill(email);
  await page.getByRole("button", { name: "Share my days" }).click();
  await expect(page.getByText("Meera", { exact: true })).toBeVisible();

  await context.grantPermissions(["accelerometer", "gyroscope"]);
  await page.goto("/app/measure");
  await move(page, makeFall());
  await page.getByRole("button", { name: "Start with this phone" }).click();
  await expect(page.getByText("This phone", { exact: true })).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByText("Did you fall?")).toBeVisible({
    timeout: 20_000,
  });
  await page.getByRole("button", { name: "I need help" }).click();
  await expect(page.getByText("Sending the alarm…")).toBeVisible();
  await context.setOffline(false);
  await expect(page.getByText("Meera can see it now.")).toBeVisible({
    timeout: 15_000,
  });

  const banner = daughter.getByRole("alert");
  await expect(banner).toContainText("Grandfather fell and asks for help", {
    timeout: 15_000,
  });
  await banner.getByRole("button", { name: "I take care of it" }).click();
  await expect(banner).toBeHidden();
});
