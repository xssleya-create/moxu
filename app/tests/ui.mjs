import { chromium } from "playwright-core";
import { spawn } from "node:child_process";
import { mkdir, mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
const appDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const root = await mkdtemp(tmpdir() + "/moxu-");
const outDir = path.resolve(
  appDir,
  process.env.MOXU_TEST_OUTPUT || "test-results/ui",
);
await mkdir(outDir, { recursive: true });
const host = "http://127.0.0.1:18736";
const srv = spawn(process.env.PYTHON || "python3.13", ["server.py"], {
  cwd: appDir,
  env: {
    ...process.env,
    MOXU_DATA: root,
    MOXU_DEMO_DELAY: "0.06",
    PORT: "18736",
  },
});
srv.stderr.pipe(process.stderr);
const browser = await chromium.launch({
  channel: process.env.PLAYWRIGHT_CHANNEL || "chrome",
  headless: true,
});
try {
  const p = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  p.on("pageerror", (e) => {
    errors.push(e.message);
    console.log(e.message);
  });
  await p.route("**/api/model-profile-models", async (route) => {
    const payload = JSON.parse(route.request().postData() || "{}");
    const models =
      payload.format === "anthropic"
        ? ["claude-sonnet-demo", "claude-demo"]
        : ["gpt-demo", "gpt-mini-demo"];
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ models, count: models.length, format: payload.format }),
    });
  });
  p.setDefaultTimeout(12000);
  const snap = (name) =>
    p.screenshot({ path: path.join(outDir, name + ".png") });
  const click = (t) => p.getByText(t, { exact: true }).first().click();
  await p.goto(host);
  await p.getByText("适合这本书的 Skill").first().waitFor();
  await p.waitForSelector(".skill-option.picked");
  await p.getByRole("button", { name: /模型设置/ }).click();
  await p.getByRole("heading", { name: /模型与角色路由/ }).waitFor();
  await p.getByLabel("名称", { exact: true }).fill("OpenAI 主备");
  await p.getByLabel("Base URL", { exact: true }).fill("https://api.openai.example/v1");
  await p.getByLabel("API Key", { exact: true }).fill("ui-secret-openai");
  await p.getByLabel("从接口获取模型列表").click();
  await p.getByRole("option", { name: "gpt-demo" }).click();
  assert.equal(
    await p.getByLabel("模型名称", { exact: true }).inputValue(),
    "gpt-demo",
  );
  await p.locator(".model-editor-panel button[type=submit]").click();
  await p.locator(".model-profile-card").filter({ hasText: "OpenAI 主备" }).waitFor();
  await p.getByLabel("名称", { exact: true }).fill("Claude 审稿");
  await p.getByLabel("接口格式", { exact: true }).selectOption("anthropic");
  await p.getByLabel("API Key", { exact: true }).fill("ui-secret-claude");
  await p.getByLabel("从接口获取模型列表").click();
  await p.getByRole("option", { name: "claude-demo" }).click();
  assert.equal(
    await p.getByLabel("模型名称", { exact: true }).inputValue(),
    "claude-demo",
  );
  await p.locator(".model-editor-panel button[type=submit]").click();
  await p.locator(".model-profile-card").filter({ hasText: "Claude 审稿" }).waitFor();
  const writerRoute = p.locator(".role-route-grid label").filter({ hasText: "主笔作家" });
  await writerRoute.locator("select").selectOption({ label: "Claude 审稿" });
  await p.waitForFunction(
    () =>
      [...document.querySelectorAll(".role-route-grid label")]
        .find((node) => node.textContent.includes("主笔作家"))
        ?.querySelector("select")?.value,
  );
  assert.equal(
    await p.locator(".model-settings-card select").count(),
    await p.locator(".model-select-wrap > svg").count(),
  );
  const optionHeights = await p
    .locator(".model-option-card")
    .evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().height));
  assert.equal(optionHeights.length, 2);
  assert(Math.abs(optionHeights[0] - optionHeights[1]) <= 1);
  await snap("model-settings");
  await p.getByRole("button", { name: "完成", exact: true }).click();
  await p.waitForSelector(".model-settings-modal", { state: "detached" });
  assert((await p.getByRole("button", { name: /模型设置/ }).innerText()).includes("已配置"));
  const recommendedSkills = await p.locator(".skill-option").count();
  assert(recommendedSkills >= 2 && recommendedSkills <= 4);
  const firstSkill = p.locator(".skill-option input").first();
  assert(await firstSkill.isChecked());
  await firstSkill.click();
  assert(!(await firstSkill.isChecked()));
  await firstSkill.click();
  assert(await firstSkill.isChecked());
  await p.getByText(/查看全部 \d+ 个/).click();
  await p.waitForSelector(".skill-catalog");
  assert((await p.locator(".skill-catalog .skill-pick").count()) >= 10);
  await click("收起全部");
  await click("易读优先");
  assert(
    (await p.getByRole("button", { name: "易读优先", exact: true }).getAttribute("class")).includes(
      "chosen",
    ),
  );
  await p.waitForFunction(
    () =>
      [...document.querySelectorAll(".skill-option b")].some((node) =>
        node.textContent.includes("试读读者面板"),
      ) &&
      [...document.querySelectorAll(".skill-option b")].some((node) =>
        node.textContent.includes("开篇经纪人冷读"),
      ),
    null,
    { timeout: 5000 },
  );
  await snap("create");
  const castCard = p
    .locator(".planning-material-card")
    .filter({
      has: p.locator(".planning-material-title b", { hasText: "人物设定" }),
    });
  const outlineCard = p
    .locator(".planning-material-card")
    .filter({
      has: p.locator(".planning-material-title b", { hasText: "故事大纲" }),
    });
  assert.equal(await p.getByText("AI 自动生成", { exact: true }).count(), 0);
  assert.equal(
    await p.getByRole("button", { name: "AI 一起生成人物与大纲" }).count(),
    0,
  );
  const startDemo = p.getByRole("button", { name: "开始离线演示" });
  assert(!(await startDemo.isDisabled()));
  assert.equal(
    await castCard.getByLabel("人物设定", { exact: true }).inputValue(),
    "",
  );
  assert.equal(
    await outlineCard.getByLabel("故事大纲", { exact: true }).inputValue(),
    "",
  );
  await castCard
    .getByLabel("人物设定", { exact: true })
    .fill("主角：顾青\n身份：铸剑师\n动机：查清矿案\n\n陆沉：旧友，现为矿监");
  assert(!(await startDemo.isDisabled()));
  await outlineCard
    .getByLabel("故事大纲", { exact: true })
    .fill(
      "书名：《潮汐来信》\n开篇：顾青雪夜回城。\n卷中：旧友反目，矿案升级。\n终局：公开旧案并重铸山门。",
    );
  assert(
    (await castCard.getByLabel("人物设定", { exact: true }).inputValue()).includes(
      "顾青",
    ),
  );
  assert(
    (await outlineCard.getByLabel("故事大纲", { exact: true }).inputValue()).includes(
      "重铸山门",
    ),
  );
  await p
    .locator(".plan li")
    .filter({ hasText: "人工故事大纲" })
    .waitFor();
  await snap("create-manual-planning");
  await click("玄幻");
  await p.waitForFunction(
    () =>
      [...document.querySelectorAll(".skill-core em")].some((node) =>
        node.textContent.includes("玄幻主场文风"),
      ),
    null,
    { timeout: 5000 },
  );
  await snap("create-xuanhuan-style");
  await click("克苏鲁");
  await click("现代");
  await click("科幻");
  await click("随机灵感");
  await p.locator("input[type=number]").first().fill("3");
  assert.deepEqual(
    await p.locator(".lengths input").evaluateAll((nodes) =>
      nodes.map((node) => node.value),
    ),
    ["3", "3", "3000"],
  );
  await startDemo.click();
  await p.waitForSelector(".task");
  await p.waitForSelector(".prose");
  await p.waitForSelector(".usage-card");
  assert((await p.locator(".usage-card").innerText()).includes("本地演示"));
  const first = await p.locator(".prose").innerText();
  await p.waitForTimeout(450);
  assert((await p.locator(".prose").innerText()).length > first.length);
  await snap("stream");
  await p.getByRole("button", { name: "暂停", exact: true }).click();
  await p.getByText("继续", { exact: true }).waitFor();
  await p.reload();
  await p.getByRole("button", { name: "继续", exact: true }).click();
  await click("编排图谱");
  await p.waitForSelector(".node");
  await snap("restart");
  await p.locator(".node").first().evaluate((node) => node.click());
  const backToLatest = p.getByText("回到最新", { exact: true }).first();
  await backToLatest.waitFor();
  await backToLatest.evaluate((node) => node.click());
  await p.locator("em").getByText("已完结").waitFor({ timeout: 30000 });
  await click("图谱");
  assert(!(await p.locator("article").isVisible()));
  await p.waitForTimeout(350);
  await snap("canvas")
  await p.locator(".node").filter({hasText:"事实依据"}).first().click({ force: true })
  await p.locator(".highlight").waitFor()
  await click("图谱")
  await p.getByLabel("放大").click();
  await p.getByTitle("适应画布").click();
  await p.getByText("详情", { exact: true }).first().click({ force: true });
  assert(!(await p.locator(".list").isVisible()));
  await click("分屏");
  await p.getByTitle("恢复原始大小").click();
  await p.waitForTimeout(400)
  await snap("graph");
  await click("状态与伏笔");
  await p.waitForSelector(".ledger-view");
  await p.getByText("长线记忆", { exact: true }).waitFor();
  await p.getByText("当前故事状态", {exact:true}).waitFor();
  await p.getByRole("button", {name:"全部", exact:true}).click();
  await p.getByText("已回收", {exact:true}).first().waitFor();
  await snap("ledger");
  await click("编排图谱");
  await click("故事关系");
  await p.waitForSelector(".edge");
  await snap("relations");
  await p.locator(".edge").first().click();
  await p.waitForSelector(".chapter");
  await p.locator(".chapter").first().click();
  await p.getByText("第1次潮汐", { exact: false }).first().waitFor();
  await snap("read");
  await click("导出");
  const download = p.waitForEvent("download");
  await click("TXT");
  assert((await (await download).suggestedFilename()).endsWith(".txt"));
  await click("执行会话");
  await snap("work");
  await p.getByLabel("筛选角色").selectOption({ label: "主笔作家" });
  assert((await p.locator(".task").count()) > 0);

  const row=p.locator(".event").filter({has:p.locator("summary b",{hasText:"世界观"})}).first()
  await row.locator("summary").click()
  await row.locator("pre").waitFor()
  assert((await row.locator("pre").innerText()).includes("沿用作者人工设定"))
  await snap("details")

  await p.getByRole("button", { name: "人物档案", exact: true }).click();
  await p.waitForSelector(".character-profiles-page");
  await p.locator(".character-list-item").filter({ hasText: "顾青" }).waitFor();
  await p.locator(".character-list-item").filter({ hasText: "陆沉" }).waitFor();
  assert((await p.locator(".character-list-item").count()) >= 2);
  await snap("character-profiles");
  await p.getByRole("button", { name: "新增人物", exact: true }).click();
  await p.getByLabel("人物姓名", { exact: true }).fill("苏晚");
  await p.getByLabel("身份与职业", { exact: true }).fill("药师");
  await p.getByLabel("性格与内在矛盾", { exact: true }).fill("谨慎、嘴硬，越担心越报药性");
  await p.getByLabel("常用词", { exact: true }).fill("药草、脉象、苦味");
  await p.getByLabel("场景示例台词", { exact: true }).fill("药苦不苦，看火。");
  await p.locator(".character-queue-next input").check();
  await p.getByRole("button", { name: "保存人物档案", exact: true }).click();
  await p.getByText(/已保存，将从第 \d+ 章开始使用/).waitFor();
  await p.locator(".character-list-item").filter({ hasText: "苏晚" }).waitFor();
  assert((await p.getByLabel("常用词", { exact: true }).inputValue()).includes("药草"));
  await snap("character-editor");

  await p.locator(".character-mode-buttons").getByRole("button", { name: "固定活跃", exact: true }).click();
  await p.getByText("作者固定活跃", { exact: true }).first().waitFor();
  await p.locator(".character-mode-buttons").getByRole("button", { name: "暂停使用", exact: true }).click();
  await p.getByText("作者暂停使用", { exact: true }).first().waitFor();
  await p.locator(".character-mode-buttons").getByRole("button", { name: "自动", exact: true }).click();
  await p.getByRole("button", { name: "归档人物", exact: true }).click();
  await p.getByRole("button", { name: "恢复档案", exact: true }).waitFor();
  assert((await p.locator(".character-editor-title").innerText()).includes("已归档"));
  await p.getByRole("button", { name: "恢复档案", exact: true }).click();
  await p.getByRole("button", { name: "归档人物", exact: true }).waitFor();

  await p.locator(".character-section > summary").filter({ hasText: "人物关系" }).click();
  await p.locator(".character-relation-form").waitFor();
  await p.locator(".character-relation-form select").selectOption({ label: "顾青" });
  const relationInputs = p.locator(".character-relation-form input");
  await relationInputs.nth(1).fill("师徒");
  await relationInputs.nth(2).fill("阿青");
  await p.getByRole("button", { name: "添加关系", exact: true }).click();
  await p.locator(".character-relations").getByText("师徒", { exact: true }).waitFor();

  await click("全部作品");
  await p.getByPlaceholder("搜索书名").fill("潮汐");
  await p.locator(".bookline-main").first().click();
  await p.waitForSelector(".task");
  await click("设定");
  await p.locator(".modal button").first().click();
  await p.setViewportSize({ width: 390, height: 844 });
  await p.reload();
  await p.waitForSelector(".task");
  await snap("mobile");
  assert(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  );
  await click("编排图谱");
  await p.waitForSelector(".node");
  await p.getByText("详情", { exact: true }).first().click({ force: true });
  await p.getByText("分屏", { exact: true }).first().click({ force: true });
  assert(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  );
  await p.getByRole("button", { name: "人物档案", exact: true }).click();
  await p.waitForSelector(".character-profiles-page");
  assert(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  );
  await p.locator(".character-list-item").first().click();
  await p.getByRole("button", { name: "返回人物列表", exact: true }).waitFor();
  assert(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  );
  await snap("character-profiles-mobile");
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.goto(host + "/#shelf");
  await p.waitForSelector(".bookline-main");
  await p.waitForSelector(".book-preview:not([disabled])");
  assert.equal(
    await p.locator(".book-cover.cover-thumb").count(),
    await p.locator(".bookline").count(),
  );
  assert((await p.locator(".bookline-synopsis").first().innerText()).length > 10);
  await snap("shelf-covers");
  const readerCatalogResponse = p.waitForResponse(
    (response) =>
      response.url().includes("/api/reader-catalog?") &&
      response.request().method() === "GET",
  );
  await p.locator(".book-preview:not([disabled])").first().click();
  const readerCatalog = await (await readerCatalogResponse).json();
  assert.equal(readerCatalog.chapters.length, 3);
  assert(!("tasks" in readerCatalog));
  await p.waitForSelector(".book-reader");
  await p.waitForSelector(".reader-overview");
  assert((await p.locator("#reader-book-title").innerText()).includes("潮汐"));
  assert.equal(await p.locator(".reader-toc-item").count(), 3);
  assert(readerCatalog.synopsis.length > 10);
  assert(readerCatalog.cover.motif);
  assert((await p.locator(".reader-overview .book-cover.cover-hero").count()) === 1);
  assert((await p.locator(".reader-synopsis").innerText()).length > 20);
  assert((await p.locator(".reader-body").count()) === 0);
  assert((await p.locator(".reader-fullscreen").count()) === 1);
  assert(
    (await p.locator(".reader-export").getAttribute("href")).includes(
      "/api/export?",
    ),
  );
  await p.setViewportSize({ width: 2400, height: 900 });
  await p.waitForTimeout(80);
  const wideToolbar = await p.evaluate(() => {
    const title = document.querySelector(".reader-title").getBoundingClientRect();
    const actions = document.querySelector(".reader-actions").getBoundingClientRect();
    return {
      centerError: Math.abs((title.left + title.right) / 2 - innerWidth / 2),
      actionsRight: actions.right,
      expectedRight: (innerWidth + 1680) / 2,
    };
  });
  assert(wideToolbar.centerError < 1.5);
  assert(wideToolbar.actionsRight <= wideToolbar.expectedRight + 1);
  const toolbarMetrics = await p.locator(".reader-actions").evaluate((root) =>
    [...root.children].map((tool) => {
      const icon = tool.querySelector("svg")?.getBoundingClientRect();
      const label = tool.querySelector("span")?.getBoundingClientRect();
      const rect = tool.getBoundingClientRect();
      return {
        label: tool.getAttribute("aria-label"),
        display: getComputedStyle(tool).display,
        height: Math.round(rect.height),
        iconCenter: icon ? icon.top + icon.height / 2 : rect.top + rect.height / 2,
        textCenter: label ? label.top + label.height / 2 : rect.top + rect.height / 2,
      };
    }),
  );
  assert(
    toolbarMetrics.every((tool) =>
      ["flex", "inline-flex"].includes(tool.display),
    ),
  );
  assert(toolbarMetrics.every((tool) => Math.abs(tool.height - 30) <= 1));
  assert(
    toolbarMetrics.every(
      (tool) => Math.abs(tool.iconCenter - tool.textCenter) <= 1.5,
    ),
  );
  await snap("book-reader-wide");
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.waitForTimeout(80);
  await snap("book-reader");
  await p.locator(".reader-read-button").click();
  await p.locator(".reader-body p").first().waitFor();
  assert((await p.locator(".reader-body").innerText()).length > 200);
  const firstReaderTitle = await p
    .locator(".reader-chapter-head h1")
    .innerText();
  const firstReaderBody = await p.locator(".reader-body").innerText();
  await snap("book-reader-chapter");
  await p.evaluate(() => {
    const nodes = [
      ...document.querySelectorAll(
        '.book-reader a[href], .book-reader button:not([disabled]), .book-reader input:not([disabled]), .book-reader [tabindex]:not([tabindex="-1"])',
      ),
    ].filter((node) => node.getClientRects().length > 0);
    nodes[nodes.length - 1].focus({ preventScroll: true });
  });
  await p.keyboard.press("Tab");
  assert(
    await p.evaluate(() =>
      document.querySelector(".book-reader").contains(document.activeElement),
    ),
  );

  await p.getByPlaceholder("搜索章节").fill("第1章");
  assert.equal(await p.locator(".reader-toc-item").count(), 1);
  await p.keyboard.press("Escape");
  assert.equal(await p.getByPlaceholder("搜索章节").inputValue(), "");
  assert.equal(await p.locator(".reader-toc-item").count(), 3);
  assert((await p.locator(".book-reader").count()) === 1);
  await p.getByPlaceholder("搜索章节").fill("第1章");
  await p.getByRole("button", { name: "清空章节搜索", exact: true }).click();
  assert.equal(await p.locator(".reader-toc-item").count(), 3);
  await p.locator(".reader-next").click();
  await p.waitForFunction(
    (previous) =>
      document.querySelector(".reader-chapter-head h1")?.textContent !== previous,
    firstReaderTitle,
  );
  const secondReaderTitle = await p
    .locator(".reader-chapter-head h1")
    .innerText();
  assert.notEqual(secondReaderTitle, firstReaderTitle);
  assert.notEqual(await p.locator(".reader-body").innerText(), firstReaderBody);

  await p.getByRole("button", { name: "阅读设置", exact: true }).click();
  await p.waitForSelector(".reader-settings-panel");
  const defaultReaderFont = await p
    .locator(".reader-body")
    .evaluate((node) => parseFloat(getComputedStyle(node).fontSize));
  await snap("book-reader-settings");
  await p.locator(".reader-scroll").evaluate((node) => {
    const available = node.scrollHeight - node.clientHeight;
    node.scrollTop = available * 0.36;
    node.dispatchEvent(new Event("scroll"));
  });
  await p.waitForTimeout(220);
  const secondReaderRatio = await p.locator(".reader-scroll").evaluate((node) => {
    const available = node.scrollHeight - node.clientHeight;
    return available ? node.scrollTop / available : 0;
  });
  assert(secondReaderRatio > 0.3 && secondReaderRatio < 0.42);
  await p.getByRole("button", { name: "夜间", exact: true }).click();
  await p.getByRole("button", { name: "增大字号", exact: true }).click();
  assert(
    (await p.locator(".book-reader").getAttribute("class")).includes(
      "reader-theme-night",
    ),
  );
  await p.waitForFunction(
    (previous) =>
      parseFloat(
        getComputedStyle(document.querySelector(".reader-body")).fontSize,
      ) > previous,
    defaultReaderFont,
  );
  await p.waitForFunction(
    (expected) => {
      const node = document.querySelector(".reader-scroll");
      const available = node.scrollHeight - node.clientHeight;
      return available && Math.abs(node.scrollTop / available - expected) < 0.025;
    },
    secondReaderRatio,
  );
  await p.getByRole("button", { name: "关闭阅读设置", exact: true }).click();
  await p.getByRole("button", { name: "返回全部作品", exact: true }).click();
  await p.waitForSelector(".book-reader", { state: "detached" });
  await p.waitForFunction(() =>
    document.activeElement?.classList.contains("book-preview"),
  );

  await p.locator(".book-preview:not([disabled])").first().click();
  await p.waitForSelector(".reader-overview");
  await p.waitForFunction(
    (expected) =>
      document.querySelector(".reader-resume-card")?.textContent.includes(expected),
    secondReaderTitle,
  );
  assert((await p.locator(".reader-read-button").innerText()).includes("继续阅读"));
  assert(
    (await p.locator(".book-reader").getAttribute("class")).includes(
      "reader-theme-night",
    ),
  );
  await p.locator(".reader-read-button").click();
  await p.waitForFunction(
    (expected) =>
      document.querySelector(".reader-chapter-head h1")?.textContent === expected,
    secondReaderTitle,
  );
  await p.waitForFunction(
    (expected) => {
      const node = document.querySelector(".reader-scroll");
      const available = node && node.scrollHeight - node.clientHeight;
      return available && Math.abs(node.scrollTop / available - expected) < 0.025;
    },
    secondReaderRatio,
  );
  await p.getByRole("button", { name: "阅读设置", exact: true }).click();
  await p.getByRole("button", { name: "恢复默认设置", exact: true }).click();
  await p.getByRole("button", { name: "关闭阅读设置", exact: true }).click();
  await p.keyboard.press("ArrowLeft");
  await p.waitForFunction(
    (expected) =>
      document.querySelector(".reader-chapter-head h1")?.textContent === expected,
    firstReaderTitle,
  );
  await p.getByRole("button", { name: "返回全部作品", exact: true }).click();
  await p.waitForSelector(".book-reader", { state: "detached" });

  await p.setViewportSize({ width: 390, height: 844 });
  await p.locator(".book-preview:not([disabled])").first().click();
  await p.waitForSelector(".reader-overview");
  assert.equal(await p.locator(".reader-toc").count(), 0);
  assert(
    await p.evaluate(
      () =>
        document.documentElement.scrollWidth <= innerWidth &&
        document.querySelector(".book-reader").scrollWidth <= innerWidth &&
        document.querySelector(".reader-overview").scrollWidth <= innerWidth,
    ),
  );
  assert((await p.locator(".reader-overview .book-cover.cover-hero").count()) === 1);
  assert((await p.locator(".reader-synopsis").innerText()).length > 20);
  await snap("book-reader-mobile");
  await p.getByRole("button", { name: "选择章节", exact: true }).click();
  await p.locator(".reader-toc").waitFor();
  await snap("book-reader-mobile-toc");
  await p.getByRole("button", { name: "收起章节目录", exact: true }).click();
  await p.getByRole("button", { name: "返回全部作品", exact: true }).click();
  await p.waitForSelector(".book-reader", { state: "detached" });
  await p.setViewportSize({ width: 1440, height: 900 });

  const deleteTitle = await p.locator(".bookline-main b").first().innerText();
  await p.locator(".book-delete").first().click();
  await p.getByText(`永久删除《${deleteTitle}》？`).waitFor();
  const deleteButton = p.getByRole("button", { name: "永久删除", exact: true });
  assert(await deleteButton.isDisabled());
  await p.getByPlaceholder(deleteTitle).fill(deleteTitle);
  assert(!(await deleteButton.isDisabled()));
  await snap("shelf-delete");
  await deleteButton.click();
  await p.getByText("还没有作品", { exact: true }).waitFor();
  await p.goto(host + "/#extensions");
  await p.waitForSelector(".extensions-page");
  await p.getByText("Yan-W-u/zh-novel-writing-toolkit", {exact:true}).first().waitFor();
  assert((await p.locator(".catalog-card").count()) >= 6);
  await snap("extensions");
  await p.locator(".ext-tabs button").filter({ hasText: "Skills" }).click();
  let styleCard = p
    .locator(".ext-card")
    .filter({ hasText: "style-xuanhuan-main" });
  await styleCard.getByRole("button", { name: "编辑", exact: true }).click();
  await p.getByRole("heading", { name: /编辑题材文风包/ }).waitFor();
  assert.equal(await p.getByLabel("题材名称", { exact: true }).inputValue(), "玄幻");
  await p.getByLabel("文风定位", { exact: true }).fill("配置化玄幻主场文风");
  await p.getByText("叙事、节奏与场景参数", { exact: true }).click();
  await p.getByLabel("中位段长参考（字）", { exact: true }).fill("65");
  await snap("style-pack-config");
  await p.getByRole("button", { name: "保存文风包", exact: true }).click();
  await p.waitForSelector(".ext-modal", { state: "detached" });
  styleCard = p
    .locator(".ext-card")
    .filter({ hasText: "style-xuanhuan-main" });
  await styleCard.getByRole("button", { name: "编辑", exact: true }).click();
  assert.equal(
    await p.getByLabel("文风定位", { exact: true }).inputValue(),
    "配置化玄幻主场文风",
  );
  await p.getByRole("button", { name: "关闭", exact: true }).click();
  await p.locator(".ext-tabs button").filter({hasText:"MCP"}).click();
  await p.getByRole("button", {name:"添加 MCP", exact:true}).click();
  await p.waitForSelector(".ext-modal");
  await p.getByRole("button", {name:"关闭", exact:true}).click();
  await p.goto(host + "/#new");
  await snap("small");
  assert.deepEqual(errors, []);
  await writeFile(
    path.join(outDir, "browser.json"),
    JSON.stringify({
      time: new Date(),
      errors,
      root,
      checks: [
        "stream",
        "pause/reload/resume",
        "graph",
        "state ledger",
        "extensions",
        "configurable theme style pack editor",
        "views/zoom","graph leaf inspection","trace input",
        "role filter",
        "reading density and opening contract",
        "manual planning materials and automatic fallback",
        "xuanhuan main style Skill and style polishing",
        "multi-model profiles and role routing",
        "model catalog dropdown",
        "shelf search",
        "character profiles live create, edit, relationship and archive",
        "character active controls and timeline",
        "character profiles mobile layout",
        "book reader preview",
        "book covers, synopsis and reader overview",
        "wide-screen reader toolbar alignment",
        "reader TOC, navigation, resume position and keyboard controls",
        "reader typography settings and themes",
        "reader lightweight catalog and focus management",
        "reader mobile layout",
        "settings",
        "relationship",
        "chapter",
        "export",
        "mobile",
        "delete book with confirmation",
      ],
    }),
  );
  console.log("PASS");
} finally {
  await browser.close();
  srv.kill();
}
