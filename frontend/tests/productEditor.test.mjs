import { test } from 'node:test';
import assert from 'node:assert/strict';
import { planProductSave, productForm } from '../src/utils/productEditor.js';

const product = {
  name: 'Колода', describe: 'История', characteristics: [{ name: 'Цвет', value: 'Синий' }],
  price: 2500, stock: 5, catalog: 1, weight_g: 200, length_cm: 10, width_cm: 8, height_cm: 3,
  is_published: true,
};

test('changing a description preserves stock reserved while the editor was open', () => {
  const form = productForm(product);
  form.describe = 'Новое описание';
  const { fields, publish } = planProductSave(form, product);
  assert.deepEqual(fields, { describe: 'Новое описание' });
  assert.equal(publish, false);
  const afterOrder = { ...product, stock: 3 };
  const updated = { ...afterOrder, ...fields };
  assert.equal(updated.stock, 3);
  assert.deepEqual(planProductSave(productForm(updated), updated).fields, {});
});

test('an explicit stock change to zero and clearing characteristics survive PATCH', () => {
  const form = { ...productForm(product), stock: '0', characteristics: [] };
  assert.deepEqual(planProductSave(form, product).fields, { stock: 0, characteristics: [] });
});

test('unpublishing is part of the first write, before any images are uploaded', () => {
  const form = { ...productForm(product), is_published: false, price: '1200' };
  assert.deepEqual(planProductSave(form, product), {
    fields: { price: 1200, is_published: false }, publish: false,
  });
});

test('new and previously unpublished products wait for images before publication', () => {
  const form = productForm(product);
  const draft = { ...product, is_published: false };
  assert.deepEqual(planProductSave(form, null), { fields: draft, publish: true });
  assert.deepEqual(planProductSave(form, draft), { fields: {}, publish: true });
});

test('editor trims characteristics, excludes local keys and rejects duplicates and empty values', () => {
  const form = productForm(product);
  form.characteristics.push({ key: 'local', name: ' Бумага ', value: ' Матовая ' });
  assert.deepEqual(planProductSave(form, product).fields, {
    characteristics: [...product.characteristics, { name: 'Бумага', value: 'Матовая' }],
  });
  form.characteristics[1].name = ' ЦВЕТ ';
  assert.throws(() => planProductSave(form, product), /не должны повторяться/);
  form.characteristics[1].value = ' ';
  assert.throws(() => planProductSave(form, product), /Заполните/);
});
