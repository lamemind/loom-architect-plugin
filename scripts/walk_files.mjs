// Finds the page of a part. The rules for the registry and for the Vision are the ones of project_files.py and
// part_files.py, which a script in another language cannot import.
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const REGISTRY_NAME = 'loom-projects.json';
const VISIONS_FOLDER = 'architecture/architecture-visions';
const PAGES_FOLDER = 'architecture/views';
const VISION_ID = /^AV[1-9]\d*$/;
const VISION_FILE = /^(AV[1-9]\d*)-(.+)\.md$/;
const VERSION_FOLDER = /^v([1-9]\d*)$/;
const PAGE_SUFFIX = '.html';
const STEPS_FILE = 'walk-steps.mjs';

/** The walk cannot start: the message says what is missing. */
export class UnusableWalk extends Error {}

export const claudeFolder = () => process.env.CLAUDE_CONFIG_DIR ?? join(homedir(), '.claude');
const isFolder = (folderPath) => statSync(folderPath, { throwIfNoEntry: false })?.isDirectory() ?? false;
const namesIn = (folderPath) => (isFolder(folderPath) ? readdirSync(folderPath).sort() : []);

export function findRegistry(givenPath) {
  if (givenPath) return givenPath;
  const parentFolder = claudeFolder();
  const foundPaths = namesIn(parentFolder).map((name) => join(parentFolder, name, REGISTRY_NAME)).filter(existsSync);
  if (foundPaths.length !== 1) {
    throw new UnusableWalk(`${foundPaths.length} registries named ${REGISTRY_NAME} under ${parentFolder}: use --projects`);
  }
  return foundPaths[0];
}

function projectRoot(registryPath, projectId) {
  let registeredProjects;
  try {
    registeredProjects = JSON.parse(readFileSync(registryPath, 'utf8')).projects;
  } catch (error) {
    throw new UnusableWalk(`the registry ${registryPath} is not readable: ${error.message}`);
  }
  const rootPath = new Map(Object.entries(registeredProjects ?? {})).get(projectId);
  if (typeof rootPath !== 'string') throw new UnusableWalk(`project missing from the registry: ${projectId}`);
  return rootPath;
}

function partFolder(rootPath, projectId, visionId) {
  if (!VISION_ID.test(visionId)) throw new UnusableWalk(`not the id of a Vision: ${visionId}`);
  const visionSlugs = namesIn(join(rootPath, VISIONS_FOLDER)).map((name) => VISION_FILE.exec(name))
    .filter((fileMatch) => fileMatch?.[1] === visionId).map((fileMatch) => fileMatch[2]);
  if (visionSlugs.length !== 1) {
    throw new UnusableWalk(`${projectId} has ${visionSlugs.length} files of the Vision ${visionId} in ${VISIONS_FOLDER}/`);
  }
  return `${PAGES_FOLDER}/${visionSlugs[0]}`;
}

export function findWalkedPage(projectId, visionId, givenRegistry) {
  const rootPath = projectRoot(findRegistry(givenRegistry), projectId);
  const partLabel = partFolder(rootPath, projectId, visionId);
  const folderPath = join(rootPath, partLabel);
  const versionNumbers = namesIn(folderPath).filter((name) => isFolder(join(folderPath, name)))
    .flatMap((name) => VERSION_FOLDER.exec(name)?.[1] ?? []).map(Number);
  const isLiveArea = versionNumbers.length > 0;
  const pageFolder = isLiveArea ? `${partLabel}/v${Math.max(...versionNumbers)}` : partLabel;
  const pageNames = namesIn(join(rootPath, pageFolder)).filter((name) => name.endsWith(PAGE_SUFFIX));
  if (!pageNames.length) throw new UnusableWalk(`${pageFolder}/ of ${projectId} has no page`);
  if (!isLiveArea && pageNames.length > 1) {
    throw new UnusableWalk(`${pageFolder}/ of ${projectId} has more than one page: ${pageNames.join(', ')}`);
  }
  const stepsPath = join(folderPath, STEPS_FILE);
  return {
    isLiveArea,
    pageLabel: isLiveArea ? `${pageFolder}/` : `${pageFolder}/${pageNames[0]}`,
    pagePaths: pageNames.map((name) => join(rootPath, pageFolder, name)),
    stepsPath: existsSync(stepsPath) ? stepsPath : null,
  };
}
