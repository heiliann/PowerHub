import { test, expect, Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
const email = randomUUID() + "@example.com",
  password = randomUUID();
const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
test.beforeAll(async ({ request }) => {
  expect(
    (
      await request.post("/api/register", { data: { email, password } })
    ).status(),
  ).toBe(201);
});
async function login(p: Page, demo = false) {
  await p.goto("/");
  await p
    .getByPlaceholder("邮箱")
    .fill(demo ? "demo@powerhub.localhost.com" : email);
  await p
    .getByPlaceholder("密码")
    .fill(demo ? process.env.DEMO_PASSWORD! : password);
  await button(p, "登录").click();
  await expect(p.getByText("实时连接")).toBeVisible();
}
test.describe.serial("设备生命周期", () => {
  test.beforeEach(async ({ page }) => login(page));
  test("登录后看到总览", async ({ page }) => {
    await expect(page.getByText("能源总览")).toBeVisible();
  });
  test("添加设备", async ({ page: p }) => {
    await button(p, "添加设备").first().click();
    await p.getByPlaceholder("设备名称").fill("测试电源");
    await button(p, "保存").click();
    await expect(p.getByText("测试电源", { exact: true }).last()).toBeVisible();
  });
  test("编辑分组和名称", async ({ page: p }) => {
    await p.locator(".device").first().click();
    await button(p, "编辑设备").click();
    await p.getByPlaceholder("设备名称").fill("桌边电源");
    await p.getByPlaceholder("分组").fill("工作区");
    await button(p, "保存").click();
    await expect(p.locator("h1")).toHaveText("桌边电源");
  });
  test("实时上报和历史", async ({ page: p }) => {
    await expect(p.locator(".device")).toContainText("工作区");
    await p.locator(".device").click();
    const t = p.getByText(/最后上报/);
    await expect(t).toBeVisible();
    await expect(t).not.toHaveText(await t.innerText());
    await p.getByLabel("时间范围").selectOption("168");
    await button(p, "温度").click();
    await expect(p.locator("canvas")).toBeVisible();
  });
  test("离线与重新上线", async ({ page: p }) => {
    await button(p, "模拟器").click();
    const select = p.getByLabel("模拟状态");
    await select.selectOption("offline");
    await expect(p.locator("h3")).toContainText("离线");
    await select.selectOption("normal");
    await expect(p.locator("h3")).toContainText("在线");
  });
  test("功率异常与确认", async ({ page: p }) => {
    await button(p, "模拟器").click();
    await p.getByLabel("模拟状态").selectOption("power");
    await button(p, "告警").click();
    const item = p.locator(".line").filter({ hasText: "功率异常" });
    await item.getByText("确认", { exact: true }).click();
    await expect(item).toContainText("已确认");
  });
  test("本地助手", async ({ page: p }) => {
    await button(p, "AI 助手").click();
    await expect(p.getByText(/Local Demo/)).toBeVisible();
    await button(p, "我有哪些设备？").click();
    await expect(p.locator("article")).toContainText("桌边电源");
  });
  test("删除", async ({ page: p }) => {
    await p.locator(".device").click();
    p.on("dialog", (d) => d.accept());
    await button(p, "删除设备").click();
    await expect(p.getByText(/暂无匹配设备/)).toBeVisible();
  });
});
for (const width of [1440, 1280, 1024, 390, 375])
  test("布局 " + width, async ({ page: p }) => {
    await p.setViewportSize({ width, height: 940 });
    await login(p, true);
    await expect(p.locator("canvas")).toBeVisible();
    if (width === 1280 || width === 390) {
      await button(p, "切换主题").click();
      await expect(p.locator("html")).toHaveClass("dark");
    }
    await p.waitForTimeout(500);
    await p.screenshot({
      path: "../docs/screens/" + width + ".png",
      fullPage: width > 740,
    });
    for (const label of [
      "总览",
      "设备",
      "数据分析",
      "告警",
      "AI 助手",
      "模拟器",
      "设置",
    ]) {
      await button(p, label).click();
      await expect(p.locator("h1")).toBeVisible();
      expect(
        await p.evaluate(() => document.documentElement.scrollWidth),
        label,
      ).toBeLessThanOrEqual(width);
    }
  });
