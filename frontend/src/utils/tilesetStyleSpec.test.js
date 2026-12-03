import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildStyleSpec } from './tilesetStyleSpec.js';

test('tema gelap tanpa simulasi: tanpa gaya', () => {
  assert.equal(buildStyleSpec({ theme: 'gelap' }), null);
});

test('tema terang tanpa simulasi: tanpa gaya, bangunan putih seperti tema gelap', () => {
  assert.equal(buildStyleSpec({ theme: 'terang' }), null);
});

test('dengan simulasi: kondisi simulasi lebih dulu, bangunan lain tetap warna asli', () => {
  const sim = { conditions: [['${id} === "BTG-BLD-000001"', 'color("#08306B")']] };
  for (const theme of ['terang', 'gelap']) {
    const spec = buildStyleSpec({ theme, simulation: sim });
    assert.equal(spec.color.conditions[0][1], 'color("#08306B")');
    assert.deepEqual(spec.color.conditions.at(-1), ['true', 'color("#FFFFFF")']);
  }
});

test('kondisi simulasi yang salah bentuk ditolak', () => {
  assert.throws(() => buildStyleSpec({ theme: 'gelap', simulation: { conditions: [['true']] } }));
  assert.throws(() => buildStyleSpec({ theme: 'gelap', simulation: { conditions: [[1, 2]] } }));
});
