// The walk itself: opens every section at every width, looks for what a reader would trip over, and saves an image.
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, join } from 'node:path';
import { pathToFileURL } from 'node:url';

import { findLayoutProblems } from './walk_layout.mjs';

const VIEWPORTS = [{ width: 1280, height: 720 }, { width: 1920, height: 1080 }];
const ACTION_TIMEOUT = 4000;
const LOCAL_ADDRESS = /^(file|data|blob|about):/;
const SECTION_COMMAND = '[data-section]';

const firstLine = (error) => String(error?.message ?? error).split('\n')[0];

function reportPageFailures(context, report) {
  context.on('console', (message) => message.type() === 'error' && report(`console: ${message.text()}`));
  context.on('weberror', (webError) => report(`exception: ${firstLine(webError.error())}`));
  context.on('request', (request) => LOCAL_ADDRESS.test(request.url()) || report(`network: ${request.url()}`));
  context.on('page', (page) => page.on('websocket', (socket) => report(`network: ${socket.url()}`)));
}

/** A walk of the page at one width. Every step reports its own failure, so that the next ones still run. */
class PageWalk {
  constructor(page, shotFolder, widthLabel, report) {
    Object.assign(this, { page, shotFolder, widthLabel, report });
  }

  async tryStep(stepLabel, runStep) {
    try {
      await runStep();
    } catch (error) {
      this.report(`${stepLabel}: ${firstLine(error)}`);
    }
  }

  async lookAt(sectionLabel) {
    for (const problem of await this.page.evaluate(findLayoutProblems)) this.report(`${sectionLabel}: ${problem}`);
    const shotName = `${this.widthLabel}-${sectionLabel.replaceAll(' ', '-')}.png`;
    await this.page.screenshot({ path: join(this.shotFolder, shotName), fullPage: true });
  }

  async openSections() {
    const sectionCount = await this.page.locator(SECTION_COMMAND).count();
    if (!sectionCount) await this.lookAt('page');
    for (let sectionIndex = 0; sectionIndex < sectionCount; sectionIndex += 1) {
      const sectionLabel = `section ${sectionIndex + 1}`;
      await this.tryStep(sectionLabel, async () => {
        await this.page.locator(SECTION_COMMAND).nth(sectionIndex).click();
        await this.lookAt(sectionLabel);
      });
    }
  }

  async runOwnSteps(stepsPath) {
    await this.tryStep(basename(stepsPath), async () => {
      const { walkSteps } = await import(pathToFileURL(stepsPath));
      if (typeof walkSteps !== 'function') throw new Error('it does not export the function walkSteps');
      await walkSteps(this.page, this.report);
    });
  }

  async walkFile(pagePath, { isLiveArea, stepsPath }) {
    const pageName = basename(pagePath);
    await this.tryStep(pageName, async () => {
      await this.page.goto(pathToFileURL(pagePath).href);
      if (isLiveArea) await this.lookAt(pageName);
      else await this.openSections();
    });
    if (stepsPath) await this.runOwnSteps(stepsPath);
  }
}

async function walkOneWidth(browser, walkedPage, viewport, shotFolder) {
  const foundProblems = [], widthLabel = String(viewport.width);
  const report = (problem) => foundProblems.push(`${widthLabel}: ${problem}`);
  const context = await browser.newContext({ viewport, permissions: ['clipboard-read', 'clipboard-write'] });
  context.setDefaultTimeout(ACTION_TIMEOUT);
  reportPageFailures(context, report);
  if (walkedPage.isLiveArea) await context.addInitScript(() => { window.liveArea = { attachAnswers() {} }; });
  const pageWalk = new PageWalk(await context.newPage(), shotFolder, widthLabel, report);
  for (const pagePath of walkedPage.pagePaths) await pageWalk.walkFile(pagePath, walkedPage);
  await context.close();
  return foundProblems;
}

export async function walkEveryWidth(browser, walkedPage) {
  const shotFolder = mkdtempSync(join(tmpdir(), 'walk-page-'));
  const foundProblems = [];
  // one width after the other, because the two contexts share the clipboard of the browser
  for (const viewport of VIEWPORTS) foundProblems.push(...await walkOneWidth(browser, walkedPage, viewport, shotFolder));
  return { shotFolder, foundProblems };
}
