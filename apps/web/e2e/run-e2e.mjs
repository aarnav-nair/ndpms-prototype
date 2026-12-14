import { chromium } from "playwright-core";

const BASE_URL = "http://127.0.0.1:5173";

function assert(cond, msg) {
  if (!cond) throw new Error(`E2E Assertion Failed: ${msg}`);
}

async function run() {
  const browser = await chromium.launch({
    channel: "msedge",
    headless: true,
  });

  const consoleErrors = [];
  const pageErrors = [];
  const failedApiResponses = [];
  let allowExpected403 = false;

  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      if (allowExpected403 && msg.text().includes("403")) return;
      consoleErrors.push(msg.text());
    }
  });
  page.on("pageerror", (err) => pageErrors.push(err.message));
  page.on("response", (res) => {
    if (res.url().includes("/api/") && res.status() >= 500) {
      failedApiResponses.push(`${res.status()} ${res.url()}`);
    }
  });

  try {
    // 1. Sign in as Operations
    await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
    await page.getByRole("button", { name: /Operations/i }).click();
    await page.getByRole("button", { name: /Sign in/i }).click();
    await page.waitForURL("**/ops/dashboard");
    await page.getByText("Operations Overview").waitFor();

    // 2. Open seeded client & confirm onboarding/mandate status
    await page.getByRole("link", { name: "Clients", exact: true }).click();
    await page.waitForURL("**/ops/clients");
    await page.getByRole("heading", { name: "Client Directory" }).waitFor();
    await page.getByText("Aarav Mehta", { exact: true }).waitFor();
    await page.getByRole("row", { name: /Aarav Mehta/i }).getByRole("link", { name: "Detail" }).click();
    await page.waitForURL("**/ops/clients/*");
    await page.getByText(/v1 \(PER_ORDER\)/i).waitFor();

    // 3. Verify mobile responsive drawer at 390x844
    await page.setViewportSize({ width: 390, height: 844 });
    const menuBtn = page.getByRole("button", { name: "Open navigation" });
    await menuBtn.waitFor();
    await menuBtn.click();
    await page.getByRole("link", { name: "Portfolio Builder" }).click();
    await page.waitForURL("**/ops/portfolios/new");
    await page.setViewportSize({ width: 1440, height: 900 });

    // 4. Sign out and sign in as Portfolio Manager to build & submit a proposal for Aarav (PORT-2026-0001)
    await page.getByRole("button", { name: /Sign out/i }).click();
    await page.waitForURL("**/login");
    await page.getByRole("button", { name: /Portfolio Mgr/i }).click();
    await page.getByRole("button", { name: /Sign in/i }).click();
    await page.waitForURL("**/ops/dashboard");
    await page.getByRole("link", { name: "Portfolio Builder" }).click();
    await page.waitForURL("**/ops/portfolios/new");

    const portSelect = page.locator("select").nth(1);
    const aaravOption = await portSelect.locator("option", { hasText: "PORT-2026-0001" }).getAttribute("value");
    await portSelect.selectOption(aaravOption);

    await page.locator("input[value*='Initial Deployment Proposal']").fill("E2E Verified MF & ETF Proposal");
    await page.locator("input[value='1000000']").fill("200000");
    await page.getByRole("button", { name: /Create & Submit Proposal to Investor/i }).click();
    await page.waitForURL("**/ops/proposals/*");
    await page.getByText("E2E Verified MF & ETF Proposal").waitFor();
    await page.getByText("SUBMITTED").waitFor();

    const propUrl = page.url();
    const propId = propUrl.split("/").pop();
    assert(propId, "Proposal ID missing in URL");

    // 5. Sign out and sign in as Investor (Aarav)
    await page.getByRole("button", { name: /Sign out/i }).click();
    await page.waitForURL("**/login");
    await page.getByRole("button", { name: /Investor \(Aarav\)/i }).click();
    await page.getByRole("button", { name: /Sign in/i }).click();
    await page.waitForURL("**/portal/dashboard");

    // 6. Review & explicitly approve the exact proposal
    await page.goto(`${BASE_URL}/portal/proposals/${propId}`, { waitUntil: "networkidle" });
    await page.getByText("E2E Verified MF & ETF Proposal").waitFor();
    await page.getByRole("checkbox").check();
    await page.getByRole("button", { name: /Approve Exact Proposal v1/i }).click();
    await page.getByText(/Instruction recorded as APPROVED/i).waitFor();

    // 7. Confirm Priya (another investor) cannot access Aarav's proposal (403 IDOR check)
    await page.getByRole("button", { name: /Sign out/i }).click();
    await page.waitForURL("**/login");
    await page.getByRole("button", { name: /Investor \(Priya\)/i }).click();
    await page.getByRole("button", { name: /Sign in/i }).click();
    await page.waitForURL("**/portal/dashboard");
    allowExpected403 = true;
    await page.goto(`${BASE_URL}/portal/proposals/${propId}`, { waitUntil: "networkidle" });
    await page.getByRole("alert").waitFor();
    allowExpected403 = false;

    // 8. Return to Operations -> Convert approved instruction -> Run mock execution
    await page.getByRole("button", { name: /Sign out/i }).click();
    await page.waitForURL("**/login");
    await page.getByRole("button", { name: /Operations/i }).click();
    await page.getByRole("button", { name: /Sign in/i }).click();
    await page.waitForURL("**/ops/dashboard");

    await page.getByRole("link", { name: "Approval Queue" }).click();
    await page.waitForURL("**/ops/approvals");
    const convertBtn = page.getByRole("button", { name: /Convert to Simulated Orders/i }).first();
    await convertBtn.waitFor();
    await convertBtn.click();
    await page.getByText(/Converted instruction into/i).waitFor();

    await page.getByRole("link", { name: "Orders & Simulator" }).click();
    await page.waitForURL("**/ops/orders");
    const execBtn = page.getByRole("button", { name: "Simulate Execute" }).first();
    await execBtn.waitFor();
    await execBtn.click();
    await page.getByText(/processed as EXECUTED/i).waitFor();

    // 8b. Open Order Detail & Timeline screen
    await page.getByRole("link", { name: /ORD-2026-/i }).first().click();
    await page.waitForURL("**/ops/orders/*");
    await page.getByText("Order Lifecycle Timeline").waitFor();
    await page.getByText("Simulated Execution Fills").waitFor();

    // 9. Confirm Audit Trail contains approval, order conversion, and execution events
    await page.getByRole("link", { name: "Audit Trail" }).click();
    await page.waitForURL("**/ops/audit");
    await page.getByText("ORDER_EXECUTED").first().waitFor();
    await page.getByText("INSTRUCTION_CONVERTED_TO_ORDERS").first().waitFor();
    await page.getByText("CLIENT_INSTRUCTION_APPROVED").first().waitFor();

    assert(consoleErrors.length === 0, `Browser console errors: ${consoleErrors.join(" | ")}`);
    assert(pageErrors.length === 0, `Page uncaught errors: ${pageErrors.join(" | ")}`);
    assert(failedApiResponses.length === 0, `Backend 5xx responses: ${failedApiResponses.join(" | ")}`);
    console.log("E2E_ALL_PASSED: Full ND-PMS workflow, mobile drawer, IDOR block, and audit trail verified.");
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
