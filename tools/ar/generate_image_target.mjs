#!/usr/bin/env node
/**
 * Non-interactive wrapper around @8thwall/image-target-cli.
 *
 * The published CLI is prompt-driven; this script calls the same internal
 * `applyCrop` function with a default centered planar crop so we can drive
 * image-target generation from Python via subprocess.
 *
 * Usage:
 *   node tools/ar/generate_image_target.mjs \
 *       --image path/to/source.png \
 *       --out   "AR OUTPUTS/<slug>/marker_data" \
 *       --name  <slug> \
 *       [--overwrite]
 *
 * On success prints a JSON object to stdout:
 *   {"targetJsonPath":"...", "name":"<slug>", "resources":{...}}
 */

import path from 'path'
import fs from 'fs/promises'
import sharp from 'sharp'

import {applyCrop} from '@8thwall/image-target-cli/src/apply.js'
import {getDefaultCrop} from '@8thwall/image-target-cli/src/crop.js'

function parseArgs(argv) {
  const out = {overwrite: false}
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i]
    if (arg === '--image') out.image = argv[++i]
    else if (arg === '--out') out.out = argv[++i]
    else if (arg === '--name') out.name = argv[++i]
    else if (arg === '--overwrite') out.overwrite = true
    else if (arg === '--help' || arg === '-h') {
      printHelpAndExit(0)
    } else {
      process.stderr.write(`Unknown arg: ${arg}\n`)
      printHelpAndExit(2)
    }
  }
  return out
}

function printHelpAndExit(code) {
  process.stdout.write(
    'Usage: node generate_image_target.mjs --image <path> --out <folder> --name <slug> [--overwrite]\n'
  )
  process.exit(code)
}

async function main() {
  const args = parseArgs(process.argv.slice(2))
  if (!args.image || !args.out || !args.name) {
    process.stderr.write('Missing required flag (--image, --out, --name)\n')
    printHelpAndExit(2)
  }

  await fs.mkdir(args.out, {recursive: true})

  const rawImage = sharp(args.image)
  const meta = await rawImage.metadata()
  if (!meta.width || !meta.height) {
    throw new Error(`Could not read dimensions of image: ${args.image}`)
  }

  // Planar image targets with a default centered 3:4 crop.
  // Portrait sources stay portrait; landscape sources stay landscape.
  const sourceIsLandscape = meta.width >= meta.height
  const geometry = getDefaultCrop(
    {width: meta.width, height: meta.height},
    sourceIsLandscape
  )

  const crop = {type: 'FLAT', geometry}

  const {dataPath} = await applyCrop(
    rawImage,
    crop,
    args.out,
    args.name,
    Boolean(args.overwrite)
  )

  const rawJson = await fs.readFile(dataPath, 'utf8')
  const data = JSON.parse(rawJson)

  process.stdout.write(
    JSON.stringify({
      targetJsonPath: path.resolve(dataPath),
      name: data.name,
      type: data.type,
      resources: data.resources,
      imagePath: data.imagePath,
    }) + '\n'
  )
}

main().catch((err) => {
  process.stderr.write(`[generate_image_target] ${err.stack || err.message}\n`)
  process.exit(1)
})
