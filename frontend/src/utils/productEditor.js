import { normalizeCharacteristics } from './format.js';

const numericFields = ['price', 'stock', 'catalog', 'weight_g', 'length_cm', 'width_cm', 'height_cm'];

export function productForm(product) {
  return {
    name: product.name,
    describe: product.describe || '',
    is_published: product.is_published,
    ...Object.fromEntries(numericFields.map(key => [key, String(product[key] ?? 0)])),
    characteristics: normalizeCharacteristics(product.characteristics)
      .map((item, index) => ({ ...item, key: `saved:${index}` })),
  };
}

export function planProductSave(form, original) {
  const characteristics = form.characteristics.map(({ name, value }) =>
    ({ name: name.trim(), value: value.trim() }));
  if (characteristics.some(item => !item.name || !item.value)) {
    throw new Error('Заполните название и значение каждой характеристики или удалите пустую строку.');
  }
  if (new Set(characteristics.map(item => item.name.toLocaleLowerCase('ru'))).size !== characteristics.length) {
    throw new Error('Названия характеристик не должны повторяться.');
  }
  const fields = {
    name: form.name.trim(),
    describe: form.describe.trim(),
    characteristics,
    ...Object.fromEntries(numericFields.map(key => [key, Number(form[key])])),
  };
  if (!fields.name || !fields.catalog || !Number.isInteger(fields.price) || fields.price < 0 ||
      !Number.isInteger(fields.stock) || fields.stock < 0) {
    throw new Error('Проверьте название, каталог, цену и остаток.');
  }

  if (original) {
    // Stock may have changed due to an order since the editor was opened.
    for (const key of [...numericFields, 'name', 'describe']) {
      if (fields[key] === original[key]) delete fields[key];
    }
    if (JSON.stringify(characteristics) === JSON.stringify(normalizeCharacteristics(original.characteristics))) {
      delete fields.characteristics;
    }
  }
  // Hide a product with the first write. Only publish drafts after uploads succeed.
  if (!original || (original.is_published && !form.is_published)) fields.is_published = false;
  return { fields, publish: form.is_published && !original?.is_published };
}
