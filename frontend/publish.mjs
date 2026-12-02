import { readFile, writeFile } from 'node:fs/promises';

const [html, ...licenses] = await Promise.all([
  readFile(new URL('./dist/index.html', import.meta.url), 'utf8'),
  readFile(new URL('./dist/.vite/license.md', import.meta.url), 'utf8'),
  readFile(new URL('./REACT-BITS-LICENSE.md', import.meta.url), 'utf8'),
  readFile(new URL('./node_modules/@fontsource-variable/dm-sans/LICENSE', import.meta.url), 'utf8'),
  readFile(new URL('./node_modules/@fontsource-variable/newsreader/LICENSE', import.meta.url), 'utf8'),
]);
const notices = licenses.join('\n\n').replaceAll('-->', '-- >');
await writeFile(new URL('../ui.html', import.meta.url), html + '\n<!-- Dashboard package notices\n' + notices + '\n-->\n');
