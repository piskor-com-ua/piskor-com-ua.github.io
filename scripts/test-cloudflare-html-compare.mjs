import test from 'node:test';
import assert from 'node:assert/strict';
import {compareHtml} from './cloudflare-html-compare.mjs';

test('permits only the exact known beacon and one paired marker removal', () => {
  const expected = Buffer.from('<body>before<!--email_off--><a>contact</a><!--/email_off-->after</body>');
  const beacon = Buffer.from('<script src="verified-beacon"></script>\n');
  const edge = Buffer.from('<body>before<a>contact</a>after<script src="verified-beacon"></script>\n</body>');
  assert.equal(compareHtml(edge, expected, beacon).equal, false);
  const result = compareHtml(edge, expected, beacon, true);
  assert.equal(result.equal, true);
  assert.deepEqual(result.transformations, ['remove-one-exact-known-html-injection', 'cloudflare-removed-one-paired-email-off-marker']);
  assert.equal(compareHtml(expected, expected, beacon, true).equal, true);
  for (const actual of [
    edge.toString().replace('contact', 'other'),
    edge.toString().replace('<a>', '<!--email_off--><a>'),
    edge.toString().replace('</body>', beacon + '</body>'),
    edge.toString().replace('verified-beacon', 'unknown-beacon'),
  ]) assert.equal(compareHtml(Buffer.from(actual), expected, beacon, true).equal, false);
  const repeated = Buffer.from('<!--email_off-->x<!--/email_off--><!--email_off-->y<!--/email_off-->');
  assert.equal(compareHtml(Buffer.from('xy'), repeated, null, true).equal, false);
  assert.equal(compareHtml(Buffer.from('x'), Buffer.from('<!--/email_off-->x<!--email_off-->'), null, true).equal, false);
});
