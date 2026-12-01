// Compare actual bytes with the artifact and explicitly approved edge changes.
export function compareHtml(body, expected, beacon, allowEmailMarkers = false) {
  let compared = body;
  const transformations = [];
  if (!body.equals(expected) && beacon?.length && body.indexOf(beacon) !== -1 &&
      body.indexOf(beacon, body.indexOf(beacon) + beacon.length) === -1 && expected.indexOf(beacon) === -1) {
    const at = body.indexOf(beacon);
    compared = Buffer.concat([body.subarray(0, at), body.subarray(at + beacon.length)]);
    transformations.push('remove-one-exact-known-html-injection');
  }
  if (compared.equals(expected)) return {equal: true, compared, transformations};
  const open = Buffer.from('<!--email_off-->'), close = Buffer.from('<!--/email_off-->');
  const start = expected.indexOf(open), end = expected.indexOf(close);
  if (allowEmailMarkers && start !== -1 && end > start &&
      expected.indexOf(open, start + open.length) === -1 &&
      expected.indexOf(close, end + close.length) === -1) {
    const transformed = Buffer.concat([expected.subarray(0, start),
      expected.subarray(start + open.length, end), expected.subarray(end + close.length)]);
    if (compared.equals(transformed)) {
      transformations.push('cloudflare-removed-one-paired-email-off-marker');
      return {equal: true, compared, transformations};
    }
  }
  return {equal: false, compared, transformations};
}
