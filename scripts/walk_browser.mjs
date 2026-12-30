// The browser of the walk: Playwright and its Chromium, in the data folder of the plugin, where an update of the plugin
// does not delete them.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { basename, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { UnusableWalk, claudeFolder } from './walk_files.mjs';

const PLAYWRIGHT_VERSION = '1.66.1';
const BROWSERS_FOLDER = 'browsers';
const PLUGIN_ROOT = dirname(dirname(fileURLToPath(import.meta.url)));

/** CLAUDE_PLUGIN_DATA is missing from the commands that an agent runs, so its value is derived as Claude Code does: a
 * plugin of the cache is in <plugins>/cache/<marketplace>/<plugin>/<version>/, and any other copy is `inline`. */
export function pluginDataFolder(pluginRoot = PLUGIN_ROOT) {
  if (process.env.CLAUDE_PLUGIN_DATA) return process.env.CLAUDE_PLUGIN_DATA;
  const pluginFolder = dirname(pluginRoot), marketplaceFolder = dirname(pluginFolder), cacheFolder = dirname(marketplaceFolder);
  const isCached = basename(cacheFolder) === 'cache' && basename(dirname(cacheFolder)) === 'plugins';
  if (isCached) return join(dirname(cacheFolder), 'data', `${basename(pluginFolder)}-${basename(marketplaceFolder)}`);
  const pluginName = JSON.parse(readFileSync(join(pluginRoot, '.claude-plugin/plugin.json'), 'utf8')).name;
  return join(claudeFolder(), 'plugins/data', `${pluginName}-inline`);
}

function runInstaller(command, commandArguments, folderPath, usesShell = false) {
  const { PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD: _, ...inheritedEnvironment } = process.env;
  const completed = spawnSync(command, commandArguments, {
    cwd: folderPath, encoding: 'utf8', shell: usesShell,
    env: { ...inheritedEnvironment, PLAYWRIGHT_BROWSERS_PATH: join(folderPath, BROWSERS_FOLDER) },
  });
  if (completed.status === 0) return;
  const failureText = completed.error?.message ?? (completed.stderr.trim() || completed.stdout.trim());
  throw new UnusableWalk(`the browser is missing, and \`${command} ${commandArguments.join(' ')}\` failed: ${failureText}`);
}

function installPlaywright(installedFolder) {
  const dataFolder = dirname(installedFolder);
  mkdirSync(dataFolder, { recursive: true });
  // the final name appears only when the installation is complete, also with two walks at the same time
  const stagingFolder = mkdtempSync(`${installedFolder}-`);
  try {
    // without its own package.json npm would install in a folder above
    writeFileSync(join(stagingFolder, 'package.json'), '{"private": true}\n');
    runInstaller('npm', ['install', '--no-audit', '--no-fund', `playwright@${PLAYWRIGHT_VERSION}`], stagingFolder,
      process.platform === 'win32'); // where npm is a .cmd file, which only a shell can start
    runInstaller(process.execPath, ['node_modules/playwright/cli.js', 'install', '--only-shell', 'chromium'], stagingFolder);
    try {
      renameSync(stagingFolder, installedFolder);
    } catch (error) {
      if (!existsSync(installedFolder)) throw error;
    }
  } finally {
    rmSync(stagingFolder, { recursive: true, force: true });
  }
}

export async function openBrowser() {
  const installedFolder = join(pluginDataFolder(), `playwright-${PLAYWRIGHT_VERSION}`);
  if (!existsSync(installedFolder)) {
    console.error(`walk-page: installing Playwright ${PLAYWRIGHT_VERSION} in ${installedFolder}`);
    installPlaywright(installedFolder);
  }
  process.env.PLAYWRIGHT_BROWSERS_PATH = join(installedFolder, BROWSERS_FOLDER); // Playwright reads it when it is loaded
  try {
    const { chromium } = createRequire(join(installedFolder, 'package.json'))('playwright');
    return await chromium.launch();
  } catch (error) {
    throw new UnusableWalk(`the browser of ${installedFolder} does not start; without that folder the next run installs `
      + `it again: ${error.message}`);
  }
}
