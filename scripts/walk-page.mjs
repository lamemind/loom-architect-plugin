#!/usr/bin/env node
import { parseArgs } from 'node:util';

import { openBrowser } from './walk_browser.mjs';
import { UnusableWalk, findWalkedPage } from './walk_files.mjs';
import { walkEveryWidth } from './walk_sections.mjs';

const USAGE = `Walks the page of a part of an architecture in a browser without a window, before the human sees it.

Usage: walk-page.mjs --project <id> --vision AV<n> [--projects <registry.json>]

The page is in architecture/views/<slug>/ of the project of the Vision, with the slug of the file of the Vision. When the
folder holds the versions v<n>/ of a live area, the command opens every HTML file of the one with the highest number,
also when it has no version.json because it is still in preparation. Otherwise the page is the only .html file of the
folder, and the command clicks every element with the attribute data-section. A page without one is a single section.

The walk is done at 1280 and at 1920 pixels. In every section it looks for errors of the console, exceptions, requests
to the network, blocks wider than their place, and texts of an SVG drawing that leave their box, i.e. the <rect> next to
them in the same <g>. An image of every section goes to a temporary folder, which the command prints.

When walk-steps.mjs exists next to part.json, it exports walkSteps(page, report): the steps of this page alone, on the
Playwright page, where report(<text>) adds a problem. In a live area it runs once for every HTML file, already open:
page.url() tells which one. The server of a live area adds the function liveArea.attachAnswers to its pages, so here
they receive one that does nothing.

--projects is the registry, a JSON file with the key projects, id -> root; without it the registry is found by its name
in the folder of Claude Code.

The first run installs Playwright, with a fixed version and its Chromium, in the data folder of the plugin, that is
CLAUDE_PLUGIN_DATA or the one that Claude Code gives to this copy of the plugin. It needs npm and the network.

Exit: 0 no problems · 1 at least one problem, each on its line · 2 wrong usage, or the page or the browser is missing:
the reason is on the standard error.`;

function readArguments() {
  try {
    const { values } = parseArgs({ options: {
      project: { type: 'string' }, vision: { type: 'string' }, projects: { type: 'string' },
      help: { type: 'boolean', short: 'h' },
    } });
    if (!values.help && !(values.project && values.vision)) throw new Error('--project and --vision are required');
    return values;
  } catch (error) {
    throw new UnusableWalk(`${error.message}\n\n${USAGE}`);
  }
}

async function runCommand() {
  const commandArguments = readArguments();
  if (commandArguments.help) {
    console.log(USAGE);
    return 0;
  }
  const { project, vision, projects } = commandArguments;
  const walkedPage = findWalkedPage(project, vision, projects);
  const browser = await openBrowser();
  try {
    const { shotFolder, foundProblems } = await walkEveryWidth(browser, walkedPage);
    console.log(`${project}·${vision} · ${walkedPage.pageLabel}\nimages: ${shotFolder}`);
    console.log(foundProblems.length ? foundProblems.join('\n') : 'no problems');
    return foundProblems.length ? 1 : 0;
  } finally {
    await browser.close();
  }
}

try {
  process.exitCode = await runCommand();
} catch (error) {
  // any other exit code would say that the page has a problem
  console.error(`walk-page: ${error instanceof UnusableWalk ? error.message : error.stack}`);
  process.exitCode = 2;
}
